// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use std::collections::{BTreeMap, HashMap, HashSet};

use super::{
    alignment::{cmp, fits_gap, same_row, x_key, LayoutItem, RowExtent},
    block_key, field_text, reading_scope, role,
    scopes::{
        comparable_members, document_flow_scope, linked_members, owners,
        stable_order,
    },
    seq, source_partition, truth, union, Block, BlockId, Box, GeometricContext, GeometricPlan, GeometryError, NodeId,
    Result, Value,
};

pub(crate) struct RowUnit {
    pub(crate) target_ref: NodeId,
    pub(crate) sources: Vec<NodeId>,
    pub(crate) bounds: Box,
}

pub(crate) fn inline_unit_refs(key: BlockId, plan: &GeometricPlan) -> Option<Vec<NodeId>> {
    let block = plan.block(key)?;
    if let Some(source) = block.primary_ref {
        if block.layout == "record-path" && block.source_refs == [source] && block.children.len() == 1 {
            let mut sources = vec![source];
            let mut visited = HashSet::from([key]);
            let mut current = block.children[0];
            while visited.insert(current) {
                let child = plan.block(current)?;
                let primary = child.primary_ref?;
                if child.source_refs != [primary] {
                    return None;
                }
                sources.push(primary);
                if child.children.is_empty() {
                    return (sources.iter().copied().collect::<HashSet<_>>().len() == sources.len()).then_some(sources);
                }
                if child.layout != "record-path" || child.children.len() != 1 {
                    return None;
                }
                current = child.children[0];
            }
            return None;
        }
        return (block.children.is_empty()
            && block.source_refs == [source]
            && !matches!(block.kind, "region" | "window" | "table" | "collection" | "record"))
        .then_some(vec![source]);
    }

    let (target, label) = (block.field_target_ref?, block.label_ref?);
    let roles: HashMap<_, _> = block.member_roles.iter().copied().collect();
    if !block.visual_unit
        || block.kind != "field"
        || !block.source_refs.is_empty()
        || !matches!(block.layout, "fields" | "control-unit")
        || target == label
        || roles.len() != block.member_roles.len()
        || roles.get(&target) != Some(&"control")
        || roles.get(&label) != Some(&"label")
        || roles
            .iter()
            .any(|(&id, &role)| id != target && id != label && role != "content")
    {
        return None;
    }
    let mut sources = Vec::new();
    let mut visited = HashSet::new();
    let mut pending = block.children.iter().rev().copied().collect::<Vec<_>>();
    while let Some(child) = pending.pop() {
        if !visited.insert(child) {
            return None;
        }
        let child = plan.block(child)?;
        let primary = child.primary_ref?;
        if child.source_refs != [primary] {
            return None;
        }
        sources.push(primary);
        pending.extend(child.children.iter().rev().copied());
    }
    let owned: HashSet<_> = sources.iter().copied().collect();
    (owned.len() == sources.len() && owned == roles.keys().copied().collect()).then_some(sources)
}

pub(crate) fn row_unit(key: BlockId, plan: &GeometricPlan, context: &GeometricContext<'_>) -> Option<RowUnit> {
    let sources = inline_unit_refs(key, plan)?;
    let scope = reading_scope(plan, context, *sources.first()?);
    if !plan.same_scope(&sources, context) || sources.iter().any(|&id| reading_scope(plan, context, id) != scope) {
        return None;
    }
    let block = plan.block(key)?;
    let path = block.layout == "record-path";
    // A confirmed key face can take part in a measured row. An independent
    // receiver or another kind of field still needs its own line. The writer
    // binds the complete unit to its control and does not pad these rows.
    if let (Some(target), Some(label)) = (block.field_target_ref, block.label_ref) {
        if plan.evidence.get(&target)?.independent && super::evidence::owned_visual_label(context, target) == Some(label)
            && !(context.projection.options.compact && block.visual_unit
                && role(context.projection.node(target)?) == "button"
                && !context.projection.anchor(label)?.independent
                && context.projection.node(label)?.field("textReadOnly") == Some(&Value::Bool(true)))
        {
            return None;
        }
    }
    let mut boxes = Vec::new();
    for &id in &sources {
        let node = context.projection.node(id)?;
        let evidence = plan.evidence.get(&id)?;
        if evidence.boundary && !path
            || evidence.hidden
            || matches!(
                field_text(node, "subrole"),
                Some("close" | "minimize" | "zoom" | "fullscreen")
            )
            || matches!(role(node), "closeButton" | "minimizeButton" | "zoomButton")
        {
            return None;
        }
        boxes.push(context.geometry.get(&id).cloned());
        if let Some(atoms) = context.shapes.filter(|_| sources.len() > 1) {
            let atom = atoms.get(&id)?;
            if atom.partial || atom.declarations || atom.row_break {
                return None;
            }
        }
    }
    context.projection.work.count(context.projection.root, "row_unit_sources", sources.len());
    Some(RowUnit {
        target_ref: block.primary_ref.or(block.field_target_ref)?,
        sources,
        bounds: union(boxes)?,
    })
}

fn prepared_rows(parent: &Block, plan: &GeometricPlan, context: &GeometricContext<'_>) -> Option<Vec<Vec<BlockId>>> {
    let node = context.projection.node(parent.primary_ref?)?;
    if !parent
        .children
        .iter()
        .any(|&child| plan.block(child).is_some_and(|block| block.visual_unit))
    {
        return None;
    }
    let groups = seq(node.field("layoutGroups"));
    if groups.is_empty()
        || groups
            .iter()
            .any(|item| item.get("kind").and_then(Value::as_str) != Some("row"))
    {
        return None;
    }
    let mut owned = HashSet::new();
    let sources = parent
        .children
        .iter()
        .map(|&key| {
            let refs = inline_unit_refs(key, plan)?;
            if !refs.iter().all(|id| owned.insert(*id)) {
                return None;
            }
            Some((key, refs))
        })
        .collect::<Option<Vec<_>>>()?;
    let mut source_rows = HashMap::new();
    for (index, group) in groups.iter().enumerate() {
        let members = seq(group.get("members"));
        if members.is_empty() {
            return None;
        }
        for member in members {
            let id = context.projection.by_reference(member.as_str()?)?.id;
            if source_rows.insert(id, index).is_some() {
                return None;
            }
        }
    }
    if owned != source_rows.keys().copied().collect() {
        return None;
    }
    let mut rows = Vec::new();
    let mut current = Vec::new();
    let mut visited = HashSet::new();
    let mut previous = None;
    for (key, refs) in sources {
        let index = source_rows[refs.first()?];
        if refs.iter().any(|id| source_rows[id] != index) {
            return None;
        }
        if Some(index) != previous {
            if !visited.insert(index) {
                return None;
            }
            if !current.is_empty() {
                rows.push(std::mem::take(&mut current));
            }
            previous = Some(index);
        }
        current.push(key);
    }
    if !current.is_empty() {
        rows.push(current);
    }
    Some(rows)
}

pub(crate) fn local_parent(
    parent: &Block,
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    minimum: usize,
) -> bool {
    if parent.visual_unit
        || matches!(
            parent.layout,
            "records" | "logical-records" | "record-blocks" | "record-path" | "inline" | "visual-row" | "sequence"
        )
        || matches!(parent.kind, "table" | "collection" | "record")
        || parent.children.len() < minimum
    {
        return false;
    }
    let Some(id) = parent.primary_ref else {
        return matches!(parent.kind, "field" | "region");
    };
    let Some(node) = context.projection.node(id) else {
        return false;
    };
    let Some(evidence) = plan.evidence.get(&id) else {
        return false;
    };
    matches!(
        role(node),
        "window" | "sheet" | "group" | "splitGroup" | "tabPanel" | "scrollArea" | "navigation" | "webArea"
            | "application" | "unknown"
    ) && (!truth(node.field("layoutGroups")) || prepared_rows(parent, plan, context).is_some())
        && !evidence.hidden
}

pub(crate) fn row_geometry(
    keys: &[BlockId],
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    require_order: bool,
) -> bool {
    let Some(units) = keys
        .iter()
        .map(|&key| row_unit(key, plan, context))
        .collect::<Option<Vec<_>>>()
    else {
        return false;
    };
    let refs: Vec<_> = units.iter().flat_map(|unit| unit.sources.iter().copied()).collect();
    if refs.iter().copied().collect::<HashSet<_>>().len() != refs.len()
        || !plan.same_scope(&refs, context)
        || !plan.same_region(&refs)
    {
        return false;
    }
    let Some(&first) = refs.first() else { return false };
    let scope = reading_scope(plan, context, first);
    let Some(partition) = source_partition(plan, context, first) else {
        return false;
    };
    if refs
        .iter()
        .any(|&id| reading_scope(plan, context, id) != scope || source_partition(plan, context, id) != Some(partition))
    {
        return false;
    }
    let items: Vec<_> = keys
        .iter()
        .copied()
        .zip(units)
        .map(|(key, unit)| LayoutItem {
            key,
            bounds: unit.bounds,
        })
        .collect();
    same_row(&items, require_order)
}

fn flush(
    owner: BlockId,
    pending: &mut Vec<BlockId>,
    assembled: &mut Vec<BlockId>,
    plan: &mut GeometricPlan,
    context: &GeometricContext<'_>,
) -> Result<()> {
    if pending.len() < 2 {
        assembled.append(pending);
    } else {
        let key = block_key(plan, "visual-row", owner, pending)?;
        let mut row = Block::new(key, "content", None, std::mem::take(pending));
        row.layout = "visual-row";
        row.origin = "visual";
        assembled.push(plan.insert(row));
        let refs = plan.block_sources(*assembled.last().unwrap())
            .iter()
            .filter_map(|&id| {
                context
                    .projection
                    .node(id)
                    .map(|node| node.reference.as_str())
            })
            .collect::<Vec<_>>()
            .join(",");
        plan.decisions.push(format!("visual-row:{refs}"));
    }
    Ok(())
}

/// Incremental equivalent of row_geometry(..., false) while forming a
/// run. The finished row is still checked by the independent validator.
/// On a conflict the caller discards the whole proof and starts afresh.
#[derive(Default)]
struct RowRun {
    first: Option<(NodeId, NodeId, super::evidence::ReadingScope)>,
    members: HashSet<NodeId>,
    regions: super::regions::RegionRun,
    band: Option<RowExtent>,
    occupied: BTreeMap<u64, Box>,
}

impl RowRun {
    fn extend(&mut self, unit: &RowUnit, plan: &GeometricPlan, context: &GeometricContext<'_>) -> bool {
        let bounds = &unit.bounds;
        let band = self.band.map_or_else(|| RowExtent::new(bounds), |b| b.including(bounds));
        if !band.fits() || self.occupied.first_key_value().is_some_and(|(_, first)| !first.comparable(bounds))
            || !fits_gap(&self.occupied, bounds, |b| b) || !self.regions.extend(&plan.regions, &unit.sources)
        { return false; }
        for &id in &unit.sources {
            if !self.members.insert(id) { return false; }
            let Some(partition) = source_partition(plan, context, id) else { return false };
            let scope = reading_scope(plan, context, id);
            if let Some((first, original, reading)) = self.first {
                if partition != original || scope != reading || !plan.same_scope(&[first, id], context) { return false; }
            } else {
                self.first = Some((id, partition, scope));
            }
        }
        self.band = Some(band);
        self.occupied.insert(x_key(bounds.x), bounds.clone());
        true
    }
}

pub(super) fn group_rows(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    if !plan.enabled {
        return Ok(());
    }
    let parents = plan
        .active_ids()
        .map(|id| (id, plan.block(id).unwrap().clone()))
        .collect::<Vec<_>>();
    for (owner, parent) in parents {
        if !local_parent(&parent, plan, context, 2) {
            continue;
        }
        let candidate_rows = prepared_rows(&parent, plan, context).unwrap_or_default();
        let rows: HashMap<_, _> = candidate_rows
            .iter()
            .enumerate()
            .flat_map(|(i, row)| row.iter().map(move |&key| (key, i)))
            .collect();
        let mut output = Vec::new();
        let mut run = Vec::new();
        let mut previous: Option<RowUnit> = None;
        let mut proof = RowRun::default();
        for &key in &parent.children {
            let child = plan.block(key).ok_or(GeometryError::MissingBlock(key))?;
            let unit = if parent.label_ref.is_some() && child.primary_ref == parent.label_ref {
                None
            } else {
                row_unit(key, plan, context)
            };
            let Some(unit) = unit else {
                flush(owner, &mut run, &mut output, plan, context)?;
                output.push(key);
                previous = None;
                proof = RowRun::default();
                continue;
            };
            if let (Some(last), Some(previous)) = (run.last(), previous.as_ref()) {
                // A common vertical span is required for a row. Ignore
                // the expensive full group checks for ordinary columns.
                if previous.bounds.bottom() <= unit.bounds.y || unit.bounds.bottom() <= previous.bounds.y
                    || !rows.is_empty() && rows.get(last) != rows.get(&key)
                    || run.len() == 1 && !proof.extend(previous, plan, context)
                    || !proof.extend(&unit, plan, context)
                {
                    flush(owner, &mut run, &mut output, plan, context)?;
                    proof = RowRun::default();
                }
            }
            previous = Some(unit);
            run.push(key);
        }
        flush(owner, &mut run, &mut output, plan, context)?;
        if output != parent.children {
            plan.block_mut(owner).unwrap().children = output;
        }
    }
    Ok(())
}

fn order_children(
    keys: &[BlockId],
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    geometry: bool,
) -> Vec<BlockId> {
    if keys.len() < 2 {
        return keys.to_vec();
    }
    let owners = owners(plan, keys);
    let Some(measured) = (geometry
        && !linked_members(&owners, plan, context))
        .then(|| comparable_members(keys, plan, context))
        .flatten()
    else {
        return keys.to_vec();
    };
    vertical_order(keys, &measured)
}

fn vertically_precedes(before: &Box, after: &Box) -> bool {
    after.y - before.bottom() >= 0.25 * before.height.min(after.height) && before.horizontal_overlap(after) >= 0.6
}

fn vertical_order(keys: &[BlockId], measured: &HashMap<BlockId, Box>) -> Vec<BlockId> {
    if keys
        .windows(2)
        .all(|pair| measured[&pair[0]].y <= measured[&pair[1]].y)
    {
        // Adding forward edges preserves the existing stable topological order.
        return keys.to_vec();
    }
    // All members cross a common horizontal line. No positive vertical
    // gap can establish precedence, even if the tops differ slightly.
    let lowest_top = keys.iter().map(|k| measured[k].y).fold(f64::NEG_INFINITY, f64::max);
    if keys.iter().all(|key| measured[key].bottom() >= lowest_top) {
        return keys.to_vec();
    }
    let mut vertical = keys.to_vec();
    vertical.sort_by(|a, b| cmp(measured[a].y, measured[b].y));
    if vertical
            .windows(2)
            .all(|pair| vertically_precedes(&measured[&pair[0]], &measured[&pair[1]]))
    {
        // Consecutive gaps certify non-overlap and the chain already implies
        // every other forward edge. A column needs no pairwise graph.
        return vertical;
    }
    let mut overlapping = HashSet::new();
    for (i, key) in vertical.iter().enumerate() {
        let first = &measured[key];
        for other in vertical[i + 1..]
            .iter()
            .take_while(|other| measured[other].y < first.bottom())
        {
            if first.intersection_area(&measured[other]) > 0.0 {
                overlapping.extend([*key, *other]);
            }
        }
    }
    let mut weak = Vec::new();
    for (i, before) in vertical
        .iter()
        .enumerate()
        .filter(|(_, key)| !overlapping.contains(key))
    {
        for after in &vertical[i + 1..] {
            if !overlapping.contains(after) && vertically_precedes(&measured[before], &measured[after]) {
                weak.push((*before, *after));
            }
        }
    }
    stable_order(keys, &weak).expect("strict vertical geometry is acyclic")
}

pub(super) fn order_regions(plan: &mut GeometricPlan, context: &GeometricContext<'_>) {
    if !plan.enabled {
        return;
    }
    for id in plan.active_ids().collect::<Vec<_>>() {
        let block = plan.block(id).unwrap();
        if block.children.len() < 2
            || matches!(block.kind, "table" | "collection" | "record")
            || block.layout != "tree"
        {
            continue;
        }
        let refs: Vec<_> = block
            .children
            .iter()
            .flat_map(|&child| plan.block_sources(child))
            .collect();
        let Some(&first) = refs.first() else { continue };
        let scope = reading_scope(plan, context, first);
        if !plan.same_region(&refs)
            || refs.iter().any(|&ref_id| {
                reading_scope(plan, context, ref_id) != scope
            })
        {
            continue;
        }
        let bounds = block.primary_ref.and_then(|id| context.geometry.get(&id));
        let inside = bounds.is_none_or(|bounds| {
            block.children.iter().all(|&id| {
                plan.block_bounds(id, context.geometry)
                    .is_some_and(|member| bounds.contains(&member))
            })
        });
        let ordered_children = block.primary_ref
            .and_then(|id| context.projection.node(id))
            .is_some_and(|node| matches!(role(node),
                "list" | "outline" | "table" | "row" | "cell" | "column"
                    | "menu" | "menuBar" | "toolbar" | "tabGroup"
            )) || document_flow_scope(plan, context, id);
        let ordered = order_children(
            &block.children, plan, context, !ordered_children && block.label_ref.is_none() && inside,
        );
        if ordered != block.children {
            let decision = format!("interface-reading-order:{}", block.key);
            plan.block_mut(id).unwrap().children = ordered;
            plan.decisions.push(decision);
        }
    }
}

pub(super) fn order_rows(plan: &mut GeometricPlan, context: &GeometricContext<'_>) {
    if !plan.enabled {
        return;
    }
    for id in plan.active_ids().collect::<Vec<_>>() {
        let block = plan.block(id).unwrap();
        let keys = &block.children;
        if block.layout != "visual-row"
            || block.primary_ref.is_some()
            || !block.source_refs.is_empty()
            || keys.len() < 2
            || !row_geometry(keys, plan, context, false)
        {
            continue;
        }
        let Some(measured) = comparable_members(keys, plan, context) else {
            continue;
        };
        let owners = owners(plan, keys);
        let direction = super::evidence::row_direction(plan, owners.keys().copied());
        if direction == super::evidence::ReadingDirection::Source {
            continue;
        }
        let mut horizontal = keys.clone();
        horizontal.sort_by(|a, b| cmp(measured[a].x, measured[b].x));
        if direction == super::evidence::ReadingDirection::RightToLeft { horizontal.reverse(); }
        let ordered = horizontal;
        if ordered != *keys {
            let decision = format!("geometric-row-order:{}", block.key);
            plan.block_mut(id).unwrap().children = ordered;
            plan.decisions.push(decision);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{projection::Projection, wire::decode_json};

    fn measured_boxes(positions: [(f64, f64); 4]) -> HashMap<BlockId, Box> {
        positions.into_iter().enumerate().map(|(index, (x, y))| {
            (BlockId(index), Box { space: "window".to_owned(), x, y, width: 40.0, height: 20.0 })
        }).collect()
    }

    #[test]
    fn vertical_precedence_across_mixed_and_conflicting_bounds() {
        let [a, b, c, d] = [BlockId(0), BlockId(1), BlockId(2), BlockId(3)];
        let reverse = [d, c, b, a];
        let column = measured_boxes([(0.0, 0.0), (0.0, 30.0), (0.0, 60.0), (0.0, 90.0)]);
        assert_eq!(vertical_order(&reverse, &column), [a, b, c, d]);
        let columns = measured_boxes([(0.0, 0.0), (100.0, 0.0), (0.0, 40.0), (100.0, 40.0)]);
        assert_eq!(vertical_order(&reverse, &columns), [b, d, a, c]);
    }

    #[test]
    fn geometric_region_order_is_independent_of_cross_panel_reading_flow() {
        let projection = Projection::prepare(
            decode_json(br#"{"ref":"0","role":"window","children":[
                {"ref":"1","role":"group","children":[
                    {"ref":"2","role":"button","children":[]},
                    {"ref":"3","role":"button","children":[]}
                ]},
                {"ref":"4","role":"scrollArea","children":[{"ref":"5","role":"button","children":[]}]},
                {"ref":"6","role":"group","children":[
                    {"ref":"7","role":"button","children":[]},
                    {"ref":"8","role":"button","children":[]}
                ]}
            ]}"#).unwrap(),
            &(0..9).map(|id| (id.to_string(), NodeId(id))).collect(),
            Default::default(),
        ).unwrap();
        let geometry = [
            (1, 10.0, 10.0, 80.0, 100.0), (2, 20.0, 70.0, 40.0, 20.0),
            (3, 20.0, 20.0, 40.0, 20.0), (4, 100.0, 10.0, 80.0, 100.0),
            (5, 110.0, 20.0, 40.0, 20.0), (6, 190.0, 10.0, 80.0, 100.0),
            (7, 200.0, 70.0, 40.0, 20.0), (8, 200.0, 20.0, 40.0, 20.0),
        ].into_iter().map(|(id, x, y, width, height)| {
            (NodeId(id), Box { space: "window".to_owned(), x, y, width, height })
        }).collect();
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        // The separate unconfirmed incoming edge provides no order evidence.
        plan.set_relations([(2, 5, true), (5, 3, true), (5, 8, false)].into_iter().map(|(source, target, confirmed)| super::super::Relation {
            source: NodeId(source), property: "FlowsTo".to_owned(), kind: "flows_to".to_owned(),
            targets: vec![NodeId(target)], complete: true, confirmed,
        }).collect());
        order_regions(&mut plan, &context);

        let children = |parent| plan.block(plan.source_block(NodeId(parent)).unwrap()).unwrap().children.as_slice();
        let key = |id| plan.source_block(NodeId(id)).unwrap();
        assert_eq!(children(1), [key(3), key(2)]);
        assert_eq!(children(6), [key(8), key(7)]);

        use crate::render::{atoms::{plan_atoms, AtomOptions}, geometric::{render_geometric, WriterOptions}};
        let atoms = plan_atoms(&projection, &AtomOptions::default()).unwrap();
        let section = render_geometric(&plan, &projection, &atoms, &WriterOptions::default(), &mut Default::default()).unwrap().section;
        let position = |id: &str| section.nodes.iter().position(|node| node.reference == id).unwrap();
        assert!(position("2") < position("5") && position("5") < position("3"), "{}", section.text);
        assert!(section.text.contains("Within element 1:"), "{}", section.text);
        assert!(position("8") < position("7"));

    }

    #[test]
    fn provider_container_with_unknown_role_can_have_a_local_row() {
        let projection = Projection::prepare(
            decode_json(br#"{"ref":"0","role":"window","children":[
                {"ref":"1","role":"unknown","roleDescription":"Title Bar","children":[
                    {"ref":"2","role":"button","name":"Minimize","children":[]},
                    {"ref":"3","role":"button","name":"Maximize","children":[]},
                    {"ref":"4","role":"button","name":"Close","children":[]}
                ]},
                {"ref":"5","role":"button","name":"Body action","children":[]},
                {"ref":"6","role":"closeButton","children":[]}
            ]}"#).unwrap(),
            &(0..7).map(|id| (id.to_string(), NodeId(id))).collect(),
            Default::default(),
        ).unwrap();
        // The title bar's own native frame is narrower and shorter than its
        // caption-button extents. Their confirmed container still owns them.
        let geometry = [
            (0, 0.0, 0.0, 300.0, 220.0), (1, 10.0, 12.0, 280.0, 35.0),
            (2, 205.0, 1.0, 31.0, 45.0), (3, 236.0, 1.0, 31.0, 45.0),
            (4, 267.0, 1.0, 31.0, 45.0), (5, 170.0, 1.0, 35.0, 45.0),
            (6, 131.0, 1.0, 31.0, 45.0),
        ].into_iter().map(|(id, x, y, width, height)| {
            (NodeId(id), Box { space: "window".to_owned(), x, y, width, height })
        }).collect();
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
        let plan = GeometricPlan::build(&context, true).unwrap();
        let root = plan.block(plan.roots[0]).unwrap();
        let titlebar = plan.block(plan.source_block(NodeId(1)).unwrap()).unwrap();
        let [row] = titlebar.children.as_slice() else { panic!("caption buttons form one row") };
        assert_eq!(plan.block(*row).unwrap().layout, "visual-row");
        assert_eq!(plan.block_sources(*row), [NodeId(2), NodeId(3), NodeId(4)]);
        assert!(root.children.contains(&plan.source_block(NodeId(5)).unwrap()));
        assert!(root.children.contains(&plan.source_block(NodeId(6)).unwrap()));
    }
}
