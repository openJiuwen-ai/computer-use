// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Lay out only complete native rows that can be matched to a captured header strip.

use super::*;
use crate::geometry::headings::{correspondence, discover, MeasuredRow};

pub(super) fn header_text(source: &Source<'_>, id: NodeId) -> Option<(NodeId, String)> {
    let single_line = |value: &str| !value.trim().is_empty() && !value.contains(['\r', '\n']);
    let header = source.native_node(id)?;
    if source.clean(id, &["name"]) {
        if let Some(name) = text(header, "name").filter(|name| single_line(name)) {
            return Some((id, name.to_owned()));
        }
    }
    if text(header, "role") == Some("static_text") && source.clean(id, &["control_value", "value"]) {
        if let Some(value) = header
            .get("control_value")
            .and_then(|v| text(v, "value"))
            .filter(|s| single_line(s))
        {
            return Some((id, value.to_owned()));
        }
    }
    let scope = source.node(id)?.scope;
    let children = source.relation(id, "children", false)?;
    let mut labels = children.into_iter().filter_map(|child| {
        let node = source.native_node(child)?;
        if text(node, "role") != Some("static_text")
            || source.node(child)?.scope != scope
            || source.relation(child, "parent", false).as_deref() != Some(&[id])
            || !source.clean(child, &["control_value", "value"])
        {
            return None;
        }
        let value = text(node.get("control_value")?, "value")?;
        single_line(value).then(|| (child, value.to_owned()))
    });
    let label = labels.next()?;
    labels.next().is_none().then_some(label)
}

/// The provider's visible set can change on scroll while every row and
/// selection target stays captured. Report this independently of measured
/// clipping and never turn a sampled candidate list into a viewport claim.
pub(super) fn reported(source: &Source<'_>, owner: NodeId) -> Vec<ReportedMembers> {
    let mut result = Vec::new();
    for (kind, unit) in [("visible_rows", "rows"), ("visible_columns", "columns"), ("visible_cells", "cells")] {
        let (targets, mut partial) = if let Some(targets) = source.relation_targets(owner, kind, false) {
            (targets, false)
        } else if let Some(targets) = source.relation_targets(owner, kind, true) {
            (targets, true)
        } else { continue };
        let mut members = Vec::new();
        let mut seen = HashSet::new();
        for target in targets {
            let Some(&id) = target.as_str().and_then(|token| source.aliases.get(token)) else {
                partial = true;
                continue;
            };
            let contained = source.member(id, owner) || unit == "cells"
                && source.atom(id).and_then(|atom| atom.parent)
                    .is_some_and(|row| source.member(id, row) && source.member(row, owner));
            if contained && seen.insert(id) {
                members.push(id);
            } else {
                partial = true;
            }
        }
        if !members.is_empty() || !partial {
            result.push(ReportedMembers { kind: unit, members, partial });
        }
    }
    result
}

pub(super) fn prepare(source: &Source<'_>, reference: NodeId, geometry: &Geometry) -> Option<TablePlan> {
    let node = source.node(reference)?;
    let native = source.native_node(reference)?;
    let kind = match text(native, "role") {
        Some("table") => "table",
        Some("tree") => "outline",
        _ => return None,
    };
    let scope = source.node(source.scope(reference)?)?;
    let viewport = node.parent?;
    if text(source.native_node(viewport)?, "role") != Some("scroll_area")
        || source.relation(reference, "parent", false).as_deref() != Some(&[viewport])
        || source.node(viewport)?.scope != scope.id
        || !source.children_match(reference, true)
    {
        return None;
    }
    let children = source.relation(viewport, "children", false)?;
    if !children.contains(&reference)
        || children.iter().any(|&id| {
            id != reference
                && matches!(
                    source.native_node(id).and_then(|node| text(node, "role")),
                    Some("table" | "tree")
                )
        })
    {
        return None;
    }
    let frame = geometry.get(&viewport)?;
    let rows: HashSet<_> = source.relation(reference, "rows", true)?.into_iter().collect();
    let visible = source.relation(reference, "visible_rows", false)?;
    // Scrolled outlines can report clipped rows behind the fixed header.
    // A header strip precedes the first in-bounds data row. Its actual column
    // membership is established below from repeated, indexed cell bounds.
    let first_row_bottom = visible
        .iter()
        .filter(|id| rows.contains(id))
        .filter_map(|id| geometry.get(id))
        .filter(|bounds| frame.contains(bounds))
        .map(|bounds| bounds.bottom())
        .reduce(f64::min)?;
    // Geometry places declared headers. When the relation is unavailable,
    // only a native header role establishes the meaning of a viewport sibling.
    let declared = source.relation_targets(reference, "column_headers", false)
        .map(|targets| targets.iter().filter_map(Value::as_str).collect::<HashSet<_>>());
    if declared.is_none() && native.get("relations").and_then(Value::as_map).is_some_and(|relations| {
        relations.iter().any(|(_, edge)| text(edge, "kind") == Some("column_headers")
            && !items(edge.get("targets")).is_empty())
    }) {
        // A partial or conflicting declaration still names specific objects.
        return None;
    }
    let candidates: Vec<_> = children
        .iter()
        .copied()
        .filter_map(|id| {
            let area = geometry.get(&id)?;
            let eligible = match &declared {
                Some(members) => source.original_tokens.get(&id).is_some_and(|token| members.contains(token)),
                None => text(source.native_node(id)?, "role") == Some("column_header") && source.clean(id, &["role"]),
            };
            (eligible
                && frame.contains(area)
                && source.relation(id, "parent", false).as_deref() == Some(&[viewport])
                && source.node(id)?.scope == node.scope)
                .then_some((id, area))
        })
        .collect();
    let mut distinct = HashSet::new();
    let mut measured = Vec::new();
    let mut data = Vec::new();
    for id in visible {
        if !rows.contains(&id) || !distinct.insert(id) {
            return None;
        }
        if let Some(bounds) = geometry.get(&id).filter(|b| frame.contains(b)) {
            if let Some(row) = row(source, id, reference, false).filter(|row| !row.partial) {
                if row
                    .cells
                    .iter()
                    .enumerate()
                    .all(|(i, c)| c.column == i && c.column_span == 1 && c.row_span == 1)
                {
                    measured.push(MeasuredRow {
                        bounds,
                        cells: row.cells.iter().map(|c| geometry.get(&c.reference)).collect(),
                    });
                    data.push(row);
                }
            }
        }
    }
    let strip = discover(&candidates, &measured, first_row_bottom)?;
    let header_bottom = strip.iter().flatten().map(|h| h.1.bottom()).reduce(f64::max)?;
    let mut projected = Vec::new();
    let mut selected = HashSet::new();
    let mut last = None;
    for (row, footprint) in data.into_iter().zip(measured) {
        let bounds = footprint.bounds;
        let id = row.reference;
        if bounds.y < header_bottom || row.cells.len() != strip.len() || !correspondence(&footprint, &strip) {
            continue;
        }
        if last.is_some_and(|(bottom, logical)| bottom > bounds.y || logical >= row.cells[0].row) {
            return None;
        }
        last = Some((bounds.bottom(), row.cells[0].row));
        selected.insert(id);
        projected.push(row);
    }
    if projected.len() < 2 || !compact_cells(source, &projected) {
        return None;
    }
    let consumed_refs: Vec<_> = projected.iter().flat_map(TableRowPlan::members).collect();
    let action_refs = source.actions(std::iter::once(reference).chain(consumed_refs.iter().copied()));
    let headings: Vec<_> = strip
        .into_iter()
        .map(|heading| {
            heading.map(|(reference, _)| {
                let (label_source, label) = header_text(source, reference).unwrap_or((reference, String::new()));
                TableHeading {
                    reference,
                    label_source,
                    label,
                }
            })
        })
        .collect();
    let partial = source.atom(reference)?.coverage.partial() || projected.len() < rows.len();
    let mut reports = reported(source, reference);
    reports.retain(|set| set.kind != "rows" || set.partial
        || !set.members.iter().copied().eq(projected.iter().map(|row| row.reference)));
    let mut plan = TablePlan {
        reference,
        kind,
        scope: [
            text(source.native, "session")?.to_owned(),
            text(source.native, "id")?.to_owned(),
            scope.reference.clone(),
        ],
        rows: projected,
        columns: Vec::new(),
        unread_row_indices: rows
            .iter()
            .filter(|id| !selected.contains(id))
            .filter_map(|&id| Some((id, source.unread_index(id)?)))
            .collect(),
        leading_refs: Vec::new(),
        remaining_refs: node
            .children
            .iter()
            .copied()
            .filter(|id| !selected.contains(id))
            .collect(),
        consumed_refs,
        action_refs,
        row_count: source.count(reference, "row_count"),
        column_count: source.count(reference, "column_count"),
        partial,
        layout: "viewport-table",
        column_indices: Vec::new(),
        column_labels: Vec::new(),
        headings,
        visible: reports,
        row_prefix: None,
        column_prefixes: Vec::new(),
        detail_fields: Vec::new(),
        outline_level_runs: Vec::new(),
    };
    presentation::share_prefixes(&mut plan, source);
    presentation::defer_matching_row_extents(&mut plan, source.atoms);
    Some(plan)
}
