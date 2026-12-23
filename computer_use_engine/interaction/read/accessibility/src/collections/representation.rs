// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Presentation representatives for complete single-column outlines.

use super::{
    presentation::typed_equal, text, Geometry, NodeId, OutlineCellPresentation, Slot, Source,
    TablePlan, TableRowPlan, Value,
};
use crate::render::atoms::{AtomPlan, Format, Placement};
use std::collections::{HashMap, HashSet};

// Unknown action catalogues and independent capabilities keep their own target.
pub(super) fn passive_target(source: &Source<'_>, id: NodeId) -> bool {
    let (Some(node), Some(native)) = (source.projected(id), source.native_node(id)) else {
        return false;
    };
    source.projection.options.focused != Some(id)
        && node.field("actionsUnavailable") != Some(&Value::Bool(true))
        && !super::items(node.field("actions")).iter().any(|action| {
            action.get("available") != Some(&Value::Bool(false)) || action.get("name").is_some()
        })
        && source.clean(id, &["actions"]) && native.get("actions").and_then(Value::as_seq).is_some_and(|actions| {
            actions.iter().all(|action| action.get("key").is_none()
                && action.get("available").and_then(Value::as_bool) == Some(false))
        })
        && !node.field("capabilities").and_then(Value::as_map).is_some_and(|items| {
            items.iter().any(|(_, status)| status.as_str() == Some("available"))
        })
}

// A projected control may already carry the text of a native sibling. Require
// the original exclusive label edge as well as the projection's fold.
fn sibling_label(source: &Source<'_>, label: NodeId, target: NodeId) -> bool {
    let (Some(label), Some(target)) = (source.node(label), source.node(target)) else { return false };
    label.scope == target.scope && matches!(label.field("labelTargets").and_then(Value::as_seq),
        Some([only]) if only.as_str() == Some(&target.reference))
}

fn record_caption(
    atoms: &AtomPlan, source: &Source<'_>, row: &TableRowPlan,
) -> Option<(NodeId, Slot)> {
    let [cell] = row.cells.as_slice() else { return None };
    let [target] = cell.children.as_slice() else { return None };
    if row.partial { return None; }
    let native = source.relation(cell.reference, "children", false)?;
    let mut labels = native.iter().filter(|&&id| {
        source.projection.resolved_elision(id).is_some_and(|owners| owners == [*target]) && sibling_label(source, id, *target)
    });
    let label = *labels.next()?;
    if labels.next().is_some() || !native.contains(target) { return None; }
    let slot = atoms.atoms.get(target)?.slots.iter().find(|slot| {
        slot.placement == Placement::Caption && slot.format == Format::Text && slot.protection.is_none()
            && !slot.has_preview() && slot.facts.iter().any(|fact| fact.key.source == label)
    })?;
    if [row.reference, cell.reference].iter().filter_map(|&id| atoms.atoms.get(&id)).flat_map(|atom| &atom.slots)
        .any(|existing| existing.placement == Placement::Caption && !typed_equal(&existing.value, &slot.value)) {
        return None;
    }
    Some((*target, slot.clone()))
}

fn passive_cell(
    atoms: &AtomPlan, source: &Source<'_>,
    table: &TablePlan,
    row: &TableRowPlan,
    geometry: &Geometry,
    details: &HashSet<(NodeId, &str)>,
) -> Option<OutlineCellPresentation> {
    let [cell] = row.cells.as_slice() else { return None; };
    let reference = cell.reference;
    let cell_node = source.node(reference)?;
    let row_atom = atoms.atoms.get(&row.reference)?;
    let cell_atom = atoms.atoms.get(&reference)?;
    let native = source.native_node(reference)?;
    let block = source.interface.block(*source.interface.ref_locations.get(&reference)?)?;
    if block.primary_ref != Some(reference) || block.source_refs != [reference] {
        return None;
    }
    // For a complete labelled pair the native row/cell/column establishes
    // membership even when the provider displaces the row rectangle.
    let children = source.relation(reference, "children", false)?;
    let local_label = |id: &NodeId| source.projection.resolved_elision(*id).is_some_and(|targets| {
        matches!(targets, [target] if cell.children.contains(target) && children.contains(target)
            && sibling_label(source, *id, *target))
    });
    let row_caption_child = |id: &NodeId| source.native_node(*id).and_then(|node| text(node, "role")) == Some("static_text")
        && source.projection.resolved_elision(*id).is_some_and(|owners| owners == [row.reference]);
    let spatially_contained = geometry.get(&row.reference).zip(geometry.get(&reference))
        .is_some_and(|(parent, child)| parent.contains(child));
    let selected = source.native_node(row.reference)?.get("states")?.get("selected")?.as_bool()?;
    if text(native, "role") != Some("cell") || row.partial
        || !source.clean(row.reference, &["states", "selected"])
        || !source.clean(reference, &["states", "selected"])
        || native.get("states")?.get("selected")?.as_bool() != Some(selected)
        || !(spatially_contained || children.iter().any(local_label)
            || !cell.children.is_empty() && children.iter().any(row_caption_child))
        || !children.iter().all(|child| {
            cell.children.contains(child) || local_label(child) || source.projection.resolved_elision(*child).is_some_and(|destinations| {
                matches!(destinations, [owner] if *owner == reference || *owner == row.reference)
            })
        })
        || !cell_atom.declarations.is_empty()
        || cell_atom.coverage.enumeration_unsupported
        || cell_atom.coverage.unexpanded_menu
    {
        return None;
    }
    if cell.action_refs.contains(&reference) || !passive_target(source, reference) {
        return None;
    }
    // Column headings retain a focus report shared by the cells. The actual
    // focused element was checked above, independently of the outline's focus.
    let shared_cell_focus = table.column_prefixes.first().and_then(Option::as_ref)
        .is_some_and(|prefix| prefix.states.iter().any(|state| state == "reports focus"));
    if cell_atom.states.iter().any(|state| {
        !(state == "selected" && row_atom.states.contains(state)
            || state == "reports focus" && shared_cell_focus)
    }) {
        return None;
    }
    let mut fields: Vec<Slot> = Vec::new();
    for slot in &cell_atom.slots {
        if details.contains(&(reference, slot.key.as_str())) {
            continue;
        }
        if slot.key == "value"
            && slot.format == Format::Unavailable
            && slot.facts.is_empty()
            && cell_node.field("valueExpected").and_then(Value::as_bool) != Some(true)
            && source.clean(reference, &["control_value", "value"])
        {
            continue;
        }
        if !(slot.key == "name" && slot.placement == Placement::Caption || slot.key == "description")
            || slot.format != Format::Text || slot.protection.is_some() || slot.has_preview()
        {
            return None;
        }
        let existing = row_atom.slots.iter().find(|item| item.key == slot.key
            || slot.placement == Placement::Caption && item.placement == Placement::Caption);
        match existing {
            Some(existing) if !typed_equal(&existing.value, &slot.value) => return None,
            Some(_) => (),
            None => fields.push(slot.clone()),
        }
    }
    // A one-cell record can borrow its title from an independently
    // actionable text. Prefer the original value next to its receiver.
    // The final row still has to show both in full on the same line.
    let label_value = match children.as_slice() {
        [id] if spatially_contained && cell.children == [*id] && cell.descendant_refs == [*id]
            && source.projected(*id).is_some_and(|n| super::role(n) == "staticText"
                && n.parent == Some(reference) && n.children.is_empty() && n.scope == cell_node.scope)
            && geometry.get(&reference).zip(geometry.get(id)).is_some_and(|(outer, title)| outer.contains_caption(title))
            && source.clean(*id, &["control_value", "value"]) => Some(*id),
        _ => None,
    };
    Some(OutlineCellPresentation { reference, fields, label_value, folded_wrappers: Vec::new() })
}

// A single-child presentation wrapper can repeat the row's label while its
// child contributes a badge or a real button. Fold only the repeated wrapper.
fn repeated_wrapper(
    atoms: &AtomPlan, source: &Source<'_>, id: NodeId, row: NodeId, cell: &OutlineCellPresentation, geometry: &Geometry,
) -> Option<NodeId> {
    let node = source.node(id)?;
    let [child] = node.children.as_slice() else { return None; };
    let atom = atoms.atoms.get(&id)?;
    let row_atom = atoms.atoms.get(&row)?;
    let native = source.native_node(id)?;
    if !matches!(text(native, "role"), Some("group" | "unknown" | "static_text"))
        || !geometry.get(&row)?.contains(geometry.get(&id)?)
        || !source.relation(id, "children", false)?.iter().all(|native_child| {
            native_child == child || source.projection.resolved_elision(*native_child).is_some_and(|destinations| {
                matches!(destinations, [owner] if *owner == id || *owner == row || *owner == cell.reference)
            })
        })
        || !passive_target(source, id) || !atom.states.is_empty() || !atom.declarations.is_empty()
        || atom.coverage.partial() || atom.coverage.enumeration_unsupported || atom.coverage.unexpanded_menu
        || !atom.slots.iter().all(|slot| {
            matches!(slot.key.as_str(), "name" | "description") && slot.format == Format::Text
                && slot.protection.is_none() && !slot.has_preview()
                && row_atom.slots.iter().chain(&cell.fields).any(|shown| {
                    matches!(shown.key.as_str(), "name" | "description") && shown.format == Format::Text
                        && shown.protection.is_none() && !shown.has_preview() && typed_equal(&shown.value, &slot.value)
                })
        })
    {
        return None;
    }
    Some(*child)
}

pub(super) fn select_row_representatives(plan: &mut TablePlan, atoms: &AtomPlan, source: &Source<'_>, geometry: &Geometry) {
    if !source.projection.options.compact || plan.layout != "outline" {
        return;
    }
    let details: HashSet<_> = plan.detail_fields.iter().map(|field| (field.reference, field.key)).collect();
    let endpoints: HashSet<_> = source.interface.native.reading_edges.iter().flat_map(|&(a, b)| [a, b]).collect();
    let represented: Vec<_> = plan.rows.iter().map(|row| {
        if row.cells.iter().any(|cell| endpoints.contains(&cell.reference)) { return None; }
        let mut presentation = passive_cell(atoms, source, plan, row, geometry, &details)?;
        if let [first] = row.cells[0].children.as_slice() {
            let mut current = *first;
            while !endpoints.contains(&current) {
                let Some(child) = repeated_wrapper(atoms, source, current, row.reference, &presentation, geometry) else { break; };
                presentation.folded_wrappers.push(current);
                current = child;
            }
        }
        Some(presentation)
    }).collect();
    for (row, cell) in plan.rows.iter_mut().zip(represented) {
        row.record_caption = record_caption(atoms, source, row);
        row.represented_cell = cell;
    }
}

/// Only reorder complete peer records inside one effective clip. Tree levels,
/// native reading constraints and nested scopes retain their supplied order.
#[derive(Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub(crate) enum RecordVisibility { Inside, Edge, Outside, Unknown }

impl RecordVisibility {
    pub(crate) fn label(self) -> &'static str {
        match self {
            Self::Inside => "Inside viewport",
            Self::Edge => "Partly visible",
            Self::Outside => "Outside viewport",
            Self::Unknown => "Visibility unknown",
        }
    }
}

pub(crate) fn prioritize_visible_records(
    tables: &mut super::CollectionDocument, range: &crate::geometry::ViewportRange,
    interface: &crate::geometric::GeometricPlan, atoms: &crate::render::atoms::AtomPlan,
) {
    use RecordVisibility::{Edge, Inside, Outside, Unknown};
    if range.outside.is_empty() && range.intersects_edge.is_empty() { return; }
    let visibility: HashMap<_, _> = [(Inside, &range.inside), (Edge, &range.intersects_edge),
        (Outside, &range.outside), (Unknown, &range.unknown)].into_iter()
        .flat_map(|(class, ids)| ids.iter().map(move |&id| (id, class))).collect();
    let endpoints: HashSet<_> = interface.native.reading_edges.iter().flat_map(|&(a,b)| [a,b]).collect();
    for table in tables.tables.values_mut() {
        if table.layout != "outline" || !table.outline_level_runs.is_empty()
            || !table.rows.iter().any(|row| row.record_caption.is_some()
                || row.cells.iter().any(|cell| !cell.action_refs.is_empty()))
            || !table.rows.iter().all(|row| row.outline_level == table.rows[0].outline_level
                && atoms.atoms.get(&row.reference).is_some_and(|atom|
                    !atom.states.iter().any(|s| matches!(s.as_str(), "expanded" | "collapsed" | "partially expanded"))
                    && !atom.slots.iter().any(|s| s.key == "disclosedBy"))
                && visibility.contains_key(&row.reference)
                && !endpoints.contains(&row.reference)
                && row.cells.iter().all(|cell| !endpoints.contains(&cell.reference)
                    && cell.descendant_refs.iter().all(|id| !endpoints.contains(id))))
        { continue; }
        let classes: Vec<_> = table.rows.iter().map(|row| {
            // The group describes every control in the record, including nested
            // controls whose provider omitted the action catalogue.
            let members = std::iter::once(&row.reference).chain(row.cells.iter().flat_map(|cell| {
                std::iter::once(&cell.reference).chain(&cell.descendant_refs)
            }));
            let mut observed = None;
            let mut incomplete = false;
            for id in members {
                let class = visibility.get(id).copied().unwrap_or(Unknown);
                if class == Unknown {
                    incomplete = true;
                } else if class == Edge || observed.is_some_and(|previous| previous != class) {
                    return Edge;
                } else {
                    observed = Some(class);
                }
            }
            if incomplete { Unknown } else { observed.unwrap_or(Unknown) }
        }).collect();
        if classes.windows(2).any(|pair| pair[0] != pair[1]) {
            for (row, class) in table.rows.iter_mut().zip(classes) { row.viewport_group = Some(class); }
        }
    }
}
