// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use std::collections::{HashMap, HashSet};

use super::{
    alignment::{cmp, coordinate, Alignment, Anchor},
    BlockId, Box, GeometricPlan,
};

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) struct ColumnSpan {
    pub member: usize,
    pub first: usize,
    pub last: usize,
}

pub(crate) fn span_value(spans: &[ColumnSpan]) -> crate::value::Value {
    use crate::value::Value;
    Value::Seq(
        spans
            .iter()
            .map(|s| Value::Seq([s.member, s.first, s.last].map(|i| Value::Int(i as i64)).into()))
            .collect(),
    )
}

#[derive(Clone, Debug)]
pub(crate) struct ColumnRow {
    pub(crate) members: Vec<BlockId>,
    pub(crate) slots: Vec<Option<usize>>,
    pub(crate) spans: Vec<ColumnSpan>,
}

#[derive(Clone, Debug)]
pub(crate) struct ColumnProjection {
    pub(crate) alignments: Vec<&'static str>,
    pub(crate) rows: Vec<ColumnRow>,
}

fn select_anchors(analysis: &Alignment, work: &mut super::decision::ChoiceWork) -> Vec<Anchor> {
    use super::decision::{residual, Evidence};
    let boxes: HashMap<_, _> = analysis.items.iter().map(|i| (i.key, &i.bounds)).collect();
    let available: HashSet<_> = analysis
        .rows
        .iter()
        .flat_map(|row| row.members.iter().copied())
        .collect();
    let rank = |kind| match kind {
        "left" => 0,
        "right" => 1,
        _ => 2,
    };
    let mut candidates = Vec::<Anchor>::new();
    let mut evidence = Vec::<Evidence>::new();
    let mut equivalent = HashMap::<Vec<BlockId>, usize>::new();
    for anchor in &analysis.anchors {
        if anchor.members.len() < 2
            || !anchor.members.iter().all(|key| available.contains(key))
            || anchor.rows.iter().copied().collect::<HashSet<_>>().len() != anchor.members.len()
        {
            continue;
        }
        let error = super::alignment::median(
            anchor
                .members
                .iter()
                .filter_map(|k| boxes.get(k))
                .map(|b| (coordinate(b, anchor.kind) - anchor.position).abs() / b.height),
        );
        let quality = Evidence {
            support: anchor.rows.len(),
            broken: 0,
            missing: 0,
            residual: residual(error),
        };
        if let Some(&i) = equivalent.get(&anchor.members) {
            if (quality.residual, rank(anchor.kind)) < (evidence[i].residual, rank(candidates[i].kind)) {
                candidates[i] = anchor.clone();
                evidence[i] = quality;
            }
        } else {
            equivalent.insert(anchor.members.clone(), candidates.len());
            candidates.push(anchor.clone());
            evidence.push(quality);
        }
    }
    let mut proposals = HashMap::<BlockId, Vec<usize>>::new();
    for (i, candidate) in candidates.iter().enumerate() {
        for &k in &candidate.members {
            proposals.entry(k).or_default().push(i);
        }
    }
    let mut winners = HashMap::new();
    for (&k, choices) in &proposals {
        if let Some(i) = work.unique(choices, &evidence) {
            winners.insert(k, i);
        }
    }
    let mut selected: Vec<_> = candidates
        .into_iter()
        .enumerate()
        .filter_map(|(i, mut anchor)| {
            let pairs = anchor
                .members
                .into_iter()
                .zip(anchor.rows)
                .filter(|(k, _)| winners.get(k) == Some(&i));
            (anchor.members, anchor.rows) = pairs.unzip();
            (anchor.rows.len() >= 2).then_some(anchor)
        })
        .collect();
    selected.sort_by(|a, b| {
        cmp(a.position, b.position)
            .then_with(|| a.kind.cmp(b.kind))
            .then_with(|| a.members.cmp(&b.members))
    });
    selected
}

fn clear_neighbour<'a>(
    candidate: &Box,
    witness: &Box,
    anchor: &Anchor,
    scale: f64,
    obstacles: impl Iterator<Item = &'a Box>,
) -> bool {
    let (before, after) = if candidate.y < witness.y {
        (candidate, witness)
    } else {
        (witness, candidate)
    };
    let gap = after.y - before.bottom();
    if gap < 0.0 || gap > 3.0 * scale.min(candidate.height).min(witness.height) {
        return false;
    }
    let current = coordinate(candidate, anchor.kind);
    let matching = coordinate(witness, anchor.kind);
    let low = anchor.position.min(current).min(matching);
    let high = anchor.position.max(current).max(matching);
    !obstacles.into_iter().any(|bounds| {
        bounds.y < after.y && bounds.bottom() > before.bottom() && bounds.x < high && bounds.right() > low
    })
}

fn refine_floating(
    analysis: &Alignment,
    anchors: &[&Anchor],
    rows: &[ColumnRow],
    assigned: &HashMap<BlockId, usize>,
    conflicting: &HashSet<usize>,
) -> Vec<ColumnRow> {
    let boxes: HashMap<_, _> = analysis.items.iter().map(|item| (item.key, &item.bounds)).collect();
    if analysis.scale <= 0.0
        || boxes.keys().copied().collect::<HashSet<_>>()
            != rows.iter().flat_map(|row| row.members.iter().copied()).collect()
        || boxes.values().map(|bounds| &bounds.space).collect::<HashSet<_>>().len() != 1
    {
        return rows.to_vec();
    }
    let mut result = Vec::with_capacity(rows.len());
    for (row_index, row) in rows.iter().enumerate() {
        if conflicting.contains(&row_index) {
            result.push(row.clone());
            continue;
        }
        let neighbours: Vec<_> = [row_index.checked_sub(1), Some(row_index + 1)]
            .into_iter()
            .flatten()
            .filter_map(|i| rows.get(i))
            .flat_map(|row| {
                row.members
                    .iter()
                    .copied()
                    .zip(&row.slots)
                    .filter_map(|(key, slot)| Some(((*slot)?, key)))
            })
            .collect();
        let mut proposals = Vec::<(usize, usize)>::new();
        for (member_index, (&key, current)) in row.members.iter().zip(&row.slots).enumerate() {
            if current.is_some() || assigned.contains_key(&key) {
                continue;
            }
            let bounds = boxes[&key];
            let mut candidates = HashSet::new();
            for &(column, witness_key) in &neighbours {
                if row.slots.contains(&Some(column))
                    || row.slots.iter().enumerate().any(|(index, slot)| {
                        slot.is_some_and(|slot| {
                            if index < member_index {
                                slot >= column
                            } else {
                                slot <= column
                            }
                        })
                    })
                {
                    continue;
                }
                let anchor = anchors[column];
                let witness = boxes[&witness_key];
                let tolerance = 0.4 * analysis.scale.min(bounds.height).min(witness.height);
                if (coordinate(bounds, anchor.kind) - anchor.position).abs() > tolerance {
                    continue;
                }
                if neighbours.iter().any(|&(other_column, other_key)| {
                    let other = boxes[&other_key];
                    other_column != column
                        && bounds.right().min(other.right()) - bounds.x.max(other.x)
                            > 0.35 * bounds.width.min(other.width)
                }) {
                    continue;
                }
                if clear_neighbour(
                    bounds,
                    witness,
                    anchor,
                    analysis.scale,
                    boxes
                        .iter()
                        .filter_map(|(&id, &item)| (id != key && id != witness_key).then_some(item)),
                ) {
                    candidates.insert(column);
                }
            }
            if candidates.len() == 1 {
                proposals.push((member_index, candidates.into_iter().next().unwrap()));
            }
        }
        let mut output = row.clone();
        for &(index, column) in &proposals {
            if !proposals
                .iter()
                .any(|&(other, target)| index != other && (column == target || (index < other) != (column < target)))
            {
                output.slots[index] = Some(column);
            }
        }
        result.push(output);
    }
    result
}

/// A visual span needs at least two other rows that show these columns as
/// separate cells. It refers back to one member even across several bands.
fn infer_spans(rows: &mut [ColumnRow], columns: usize, analysis: &Alignment) {
    let boxes: HashMap<_, _> = analysis.items.iter().map(|item| (item.key, &item.bounds)).collect();
    let witnesses: Vec<HashSet<_>> = rows
        .iter()
        .map(|r| r.slots.iter().flatten().copied().collect())
        .collect();
    let mut intervals = vec![Vec::new(); columns];
    for row in rows.iter().filter(|r| r.slots.iter().flatten().count() >= 2) {
        for (&member, slot) in row.members.iter().zip(&row.slots) {
            if let Some(i) = *slot {
                intervals[i].push(boxes[&member]);
            }
        }
    }
    let bands: Vec<_> = intervals
        .iter()
        .map(|items| {
            (items.len() >= 2).then(|| {
                (
                    super::alignment::median(items.iter().map(|b| b.x)),
                    super::alignment::median(items.iter().map(|b| b.right())),
                )
            })
        })
        .collect();
    for (row_index, row) in rows.iter_mut().enumerate() {
        for (i, key) in row.members.iter().enumerate() {
            let b = boxes[key];
            let covered: Vec<_> = bands
                .iter()
                .enumerate()
                .filter_map(|(j, band)| {
                    let (l, r) = (*band)?;
                    (r > l && (r.min(b.right()) - l.max(b.x)) >= 0.85 * (r - l)).then_some(j)
                })
                .collect();
            let (Some(&first), Some(&last)) = (covered.first(), covered.last()) else {
                continue;
            };
            if first == last
                || last - first + 1 != covered.len()
                || witnesses
                    .iter()
                    .enumerate()
                    .filter(|(r, s)| *r != row_index && covered.iter().all(|j| s.contains(j)))
                    .take(2)
                    .count()
                    < 2
                || covered
                    .windows(2)
                    .any(|w| bands[w[0]].unwrap().1 > bands[w[1]].unwrap().0)
                || row
                    .slots
                    .iter()
                    .enumerate()
                    .any(|(j, s)| j != i && s.is_some_and(|s| (first..=last).contains(&s)))
                || row
                    .members
                    .iter()
                    .enumerate()
                    .any(|(j, k)| j != i && b.horizontal_overlap(boxes[k]) > 0.0)
                || row.slots[i].is_some_and(|s| !(first..=last).contains(&s))
            {
                continue;
            }
            row.slots[i] = Some(first);
            row.spans.push(ColumnSpan { member: i, first, last });
        }
    }
}

pub(crate) fn project_columns(
    analysis: &Alignment, projection: Option<&crate::projection::Projection>,
) -> Option<ColumnProjection> {
    if analysis.rows.len() < 2 {
        return None;
    }
    let mut work = super::decision::ChoiceWork::default();
    let selected = select_anchors(analysis, &mut work);
    if let Some(projection) = projection { work.record(projection); }
    if selected.len() < 2 {
        return None;
    }
    let column_for: HashMap<_, _> = selected
        .iter()
        .enumerate()
        .flat_map(|(i, anchor)| anchor.members.iter().map(move |&key| (key, i)))
        .collect();
    let mut conflicting = HashSet::new();
    let mut rows = Vec::new();
    for (index, row) in analysis.rows.iter().enumerate() {
        let mut slots: Vec<_> = row.members.iter().map(|key| column_for.get(key).copied()).collect();
        let known: Vec<_> = slots.iter().flatten().copied().collect();
        if known.windows(2).any(|pair| pair[0] >= pair[1]) {
            slots.fill(None);
            conflicting.insert(index);
        }
        rows.push(ColumnRow {
            members: row.members.clone(),
            slots,
            spans: Vec::new(),
        });
    }
    let retained: Vec<_> = (0..selected.len())
        .filter(|&column| rows.iter().filter(|row| row.slots.contains(&Some(column))).count() >= 2)
        .collect();
    if retained.len() < 2 {
        return None;
    }
    let remap: HashMap<_, _> = retained.iter().enumerate().map(|(new, &old)| (old, new)).collect();
    for row in &mut rows {
        for slot in &mut row.slots {
            *slot = slot.and_then(|old| remap.get(&old).copied());
        }
    }
    if rows.iter().filter(|row| row.slots.iter().flatten().count() > 1).count() < 2 {
        return None;
    }
    let anchors: Vec<_> = retained.iter().map(|&column| &selected[column]).collect();
    let mut rows = refine_floating(analysis, &anchors, &rows, &column_for, &conflicting);
    infer_spans(&mut rows, anchors.len(), analysis);
    Some(ColumnProjection {
        alignments: anchors.iter().map(|anchor| anchor.kind).collect(),
        rows,
    })
}

use super::{
    alignment::{analyze, LayoutItem},
    block_key, role,
    rows::{row_unit, RowUnit},
    same_prefix,
    scopes::comparable_members,
    Block, GeometricContext, GeometryError, NodeId, Result,
};

fn column_row(row: &Block) -> bool {
    row.primary_ref.is_none()
        && row.source_refs.is_empty()
        && !row.children.is_empty()
        && matches!(row.layout, "visual-row" | "inline")
}

fn control_role(role: &str) -> bool {
    matches!(
        role,
        "button"
            | "menuButton"
            | "link"
            | "checkBox"
            | "radioButton"
            | "switch"
            | "popUpButton"
            | "comboBox"
            | "slider"
            | "incrementor"
            | "closeButton"
            | "minimizeButton"
            | "zoomButton"
    )
}

/// Repeated row tops and column left edges can establish a grid even
/// when reported vertical extents overlap. This does not infer heights
/// or change the original geometry used for viewport and input.
fn columns_from_positions(
    rows: &[&Block],
    units: &HashMap<BlockId, RowUnit>,
) -> Option<ColumnProjection> {
    let exemplar = rows.iter().max_by_key(|row| row.children.len())?;
    if exemplar.children.len() < 2 {
        return None;
    }
    let anchors: Vec<_> = exemplar.children.iter()
        .map(|key| &units[key].bounds).collect();
    if anchors.windows(2).any(|pair| pair[0].right() > pair[1].x) {
        return None;
    }
    let mut output = Vec::new();
    let mut column_support = vec![0; anchors.len()];
    let mut previous = None::<(f64, f64)>;
    let mut overlap = false;
    let mut paired_rows = 0;
    for row in rows {
        let bounds = &units[row.children.first()?].bounds;
        let top = bounds.y;
        let tolerance_y = bounds.width * 0.02;
        if previous.is_some_and(|(last, _)| top - last <= tolerance_y) {
            return None;
        }
        overlap |= previous.is_some_and(|(_, bottom)| bottom > top);
        let mut bottom = top;
        let mut slots = Vec::with_capacity(row.children.len());
        for key in &row.children {
            let rect = &units[key].bounds;
            if (rect.y - top).abs() > tolerance_y {
                return None;
            }
            let mut matching = anchors.iter().enumerate().filter(|(_, anchor)| {
                (anchor.x - rect.x).abs() <= 0.1 * anchor.width.min(rect.width)
            });
            let (slot, _) = matching.next()?;
            if matching.next().is_some() || slots.last().is_some_and(|&prev| prev >= Some(slot)) {
                return None;
            }
            if let Some(index) = slots.len().checked_sub(1) {
                let neighbour = &units[&row.children[index]].bounds;
                if neighbour.right() > rect.x {
                    return None;
                }
            }
            slots.push(Some(slot));
            column_support[slot] += 1;
            bottom = bottom.max(rect.bottom());
        }
        paired_rows += usize::from(slots.len() >= 2);
        output.push(ColumnRow { members: row.children.clone(), slots, spans: Vec::new() });
        previous = Some((top, bottom));
    }
    if !overlap || paired_rows < 2 || column_support.iter().any(|&count| count < 2) {
        return None;
    }
    Some(ColumnProjection { alignments: vec!["left"; anchors.len()], rows: output })
}

fn project_run(
    parent_id: BlockId,
    parent: &Block,
    row_keys: &[BlockId],
    plan: &mut GeometricPlan,
    context: &GeometricContext<'_>,
) -> Result<Option<BlockId>> {
    let rows = row_keys
        .iter()
        .map(|&key| plan.block(key).ok_or(GeometryError::MissingBlock(key)))
        .collect::<Result<Vec<_>>>()?;
    if rows.len() < 2 || rows.iter().any(|row| !column_row(row)) {
        return Ok(None);
    }
    let keys: Vec<_> = rows.iter().flat_map(|row| row.children.iter().copied()).collect();
    let refs: Vec<_> = keys.iter().flat_map(|&key| plan.block_sources(key)).collect();
    if keys.iter().copied().collect::<HashSet<_>>().len() != keys.len()
        || !plan.same_region(&refs)
        || comparable_members(&keys, plan, context).is_none()
    {
        return Ok(None);
    }
    let Some(units) = keys
        .iter()
        .map(|&key| Some((key, row_unit(key, plan, context)?)))
        .collect::<Option<HashMap<_, _>>>()
    else {
        return Ok(None);
    };
    let items: Vec<_> = keys
        .iter()
        .map(|&key| LayoutItem {
            key,
            bounds: units[&key].bounds.clone(),
        })
        .collect();
    let projected = analyze(&items)
        .and_then(|analysis| project_columns(&analysis, Some(context.projection)))
        .filter(|columns| columns.rows.iter().map(|row| &row.members).eq(rows.iter().map(|row| &row.children)))
        .or_else(|| columns_from_positions(&rows, &units));
    let Some(projected) = projected else {
        return Ok(None);
    };
    let roles: Vec<_> = projected
        .rows
        .iter()
        .flat_map(|row| {
            row.members
                .iter()
                .zip(&row.slots)
                .filter_map(|(key, slot)| slot.and_then(|_| context.projection.node(units[key].target_ref).map(role)))
        })
        .collect();
    let atomic = keys.iter().all(|&key| {
        plan.block(key)
            .is_some_and(|block| block.primary_ref.is_some() && block.children.is_empty())
    });
    let mut record = atomic && projected.rows.iter().all(|r| r.spans.is_empty())
        && (parent.layout == "records"
            || roles.iter().any(|role| matches!(*role, "staticText" | "heading"))
                && roles
                    .iter()
                    .any(|role| control_role(role) || matches!(*role, "textField" | "textArea" | "comboBox")));
    if !record
        && rows
            .iter()
            .all(|row| row.layout == "inline" && row.shared_prefix_ref.is_some())
        && projected
            .rows
            .iter()
            .all(|row| row.slots.len() == projected.alignments.len() && !row.slots.contains(&None))
    {
        return Ok(None);
    }
    let mut columns = Vec::<Vec<NodeId>>::new();
    for index in 0..projected.alignments.len() {
        let refs: Vec<_> = projected
            .rows
            .iter()
            .flat_map(|row| {
                row.members
                    .iter()
                    .zip(&row.slots)
                    .filter_map(|(key, slot)| (*slot == Some(index)).then_some(units[key].target_ref))
            })
            .collect();
        if parent.layout != "records"
            && refs
                .iter()
                .filter_map(|&id| context.projection.node(id).map(role))
                .collect::<HashSet<_>>()
                .len()
                != 1
        {
            record = false;
        }
        columns.push(refs);
    }
    let mut prefixes = Vec::new();
    let mut labels = Vec::new();
    for (index, refs) in columns.iter().enumerate() {
        let first = refs
            .first()
            .copied()
            .ok_or(GeometryError::Invalid("empty projected column"))?;
        prefixes.push((record && refs.iter().all(|&id| same_prefix(context, first, id))).then_some(first));
        labels.push(
            if refs
                .iter()
                .all(|&id| context.projection.node(id).is_some_and(|node| control_role(role(node))))
            {
                "Actions".to_owned()
            } else {
                format!("Content {}", index + 1)
            },
        );
    }
    for (&key, row) in row_keys.iter().zip(projected.rows) {
        let block = plan.block_mut(key).ok_or(GeometryError::MissingBlock(key))?;
        block.kind = if record { "record" } else { "content" };
        block.layout = if record { "inline" } else { "visual-row" };
        block.shared_prefix_ref = None;
        block.column_slots = row.slots;
        block.column_spans = row.spans;
    }
    let kind = if record { "geometric-columns" } else { "geometric-grid" };
    let key = if parent.layout == "records" {
        parent_id
    } else {
        let key = block_key(plan, kind, parent_id, &keys)?;
        let mut block = Block::new(
            key,
            if record { "collection" } else { "content" },
            None,
            row_keys.to_vec(),
        );
        block.layout = if record { "records" } else { "visual-grid" };
        block.origin = "visual";
        plan.insert(block)
    };
    let block = plan.block_mut(key).unwrap();
    block.columns = labels;
    block.column_prefix_refs = prefixes;
    block.column_alignments = projected.alignments;
    plan.decisions.push(format!("{kind}:{}", parent.key));
    Ok(Some(key))
}

fn flush(
    owner: BlockId,
    parent: &Block,
    run: &mut Vec<BlockId>,
    output: &mut Vec<BlockId>,
    plan: &mut GeometricPlan,
    context: &GeometricContext<'_>,
) -> Result<()> {
    if let Some(group) = project_run(owner, parent, run, plan, context)? {
        output.push(group);
        run.clear();
    } else {
        output.append(run);
    }
    Ok(())
}

pub(super) fn plan_columns(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    if !plan.enabled {
        return Ok(());
    }
    let parents = plan
        .active_ids()
        .map(|id| (id, plan.block(id).unwrap().clone()))
        .collect::<Vec<_>>();
    for (owner, parent) in parents {
        if matches!(parent.kind, "field" | "table" | "record") || !matches!(parent.layout, "tree" | "records") {
            continue;
        }
        if parent.layout == "records" {
            project_run(owner, &parent, &parent.children, plan, context)?;
            continue;
        }
        let mut output = Vec::new();
        let mut run = Vec::new();
        let mut regions = super::regions::RegionRun::default();
        for &child in &parent.children {
            if column_row(plan.block(child).ok_or(GeometryError::MissingBlock(child))?) {
                let sources = plan.block_sources(child);
                if !regions.extend(&plan.regions, &sources) && !run.is_empty() {
                    flush(owner, &parent, &mut run, &mut output, plan, context)?;
                    regions.clear();
                    regions.extend(&plan.regions, &sources);
                }
                run.push(child);
            } else {
                flush(owner, &parent, &mut run, &mut output, plan, context)?;
                regions.clear();
                output.push(child);
            }
        }
        flush(owner, &parent, &mut run, &mut output, plan, context)?;
        if output != parent.children {
            plan.block_mut(owner).unwrap().children = output;
        }
    }
    Ok(())
}
