// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Local support for a principal control and its measured inner layers.
//! A shared rectangle says nothing about which command an element receives.
//! Keep layer identities, including those lifted to a source-only block.

mod edges;
mod enclosures;
mod strips;

use super::{
    role, units::exact_parent, BlockId, DeliveryBudget, GeometricContext, GeometricPlan, HashMap, HashSet, NodeId,
    Result,
};
use enclosures::{enclosing_control, records, retained_caption};

#[derive(Clone, Debug)]
pub(crate) struct Enclosure {
    pub(crate) block: BlockId,
    pub(crate) owner: NodeId,
    pub(crate) layers: Vec<NodeId>,
    pub(crate) adjacent_text: bool,
}

#[derive(Clone, Debug, Default)]
pub(crate) struct Footprints {
    pub(crate) enclosures: Vec<Enclosure>,
    pub(crate) divisions: Vec<Division>,
    pub(crate) fitted: Vec<(NodeId, NodeId)>,
    pub(crate) toolbar_strips: Vec<Vec<(NodeId, NodeId)>>,
    pub(crate) narrow_text: Vec<(NodeId, NodeId)>,
    pub(crate) unary_frames: Vec<NodeId>,
    pub(crate) peers: Vec<[NodeId; 2]>,
    pub(crate) command_lines: Vec<Vec<NodeId>>,
    pub(crate) bands: HashMap<BlockId, &'static str>,
    pub(crate) band_commands: HashMap<NodeId, &'static str>,
    pub(crate) landmark_commands: HashMap<NodeId, &'static str>,
    pub(crate) marker_areas: HashSet<NodeId>,
    pub(crate) cell_faces: HashMap<NodeId, CellFace>,
    pub(crate) previous_rows: HashMap<NodeId, NodeId>,
    /// First control in a run of aligned controls. Each control retains its
    /// own state, catalogue and address, including when the cell is folded.
    pub(crate) toggle_columns: HashMap<NodeId, NodeId>,
    pub(crate) record_cells: HashMap<NodeId, RecordCell>,
    pub(crate) text_columns: HashMap<NodeId, [NodeId; 2]>,
    /// For placement within a record only. Never substitute these IDs in
    /// the action catalogue, result, element bindings or change detection.
    pub(crate) caption_positions: HashMap<NodeId, NodeId>,
    /// Source and display ancestry agree on a local, measured line or card.
    pub(crate) records: Vec<(BlockId, Vec<NodeId>)>,
}

#[derive(Clone, Copy, Debug)]
pub(crate) struct RecordCell {
    pub(crate) cell: NodeId,
    pub(crate) command: Option<NodeId>,
}

// A displayed record path alone does not resolve a conflicting parent.
// The sole cell and its command may each occupy the row, independently
// of the other. A row-wide button can extend beyond the inset cell.
fn record_cell(plan: &GeometricPlan, context: &GeometricContext<'_>, row: NodeId) -> Option<RecordCell> {
    let block = plan.block(plan.source_block(row)?)?;
    if block.layout != "record-path" || block.primary_ref != Some(row) {
        return None;
    }
    let source = context.projection.node(row)?;
    let &[cell] = source.native_children.as_slice() else {
        return None;
    };
    let item = context.projection.node(cell)?;
    let &[command] = item.native_children.as_slice() else {
        return None;
    };
    let frame = context.geometry.get(&row)?;
    let fits = |id| {
        plan.same_region(&[row, id])
            && plan.same_scope(&[row, id], context)
            && plan
                .evidence
                .get(&id)
                .is_some_and(|info| !info.hidden && !info.incomplete)
            && context.geometry.get(&id).is_some_and(|bounds| {
                frame.contains_caption(bounds) && frame.intersection_area(bounds) >= 0.8 * frame.area()
            })
    };
    if role(item) != "cell" || item.parent != Some(row) || !exact_parent(plan, cell, row) || !fits(cell) {
        return None;
    }
    let confirmed = context
        .projection
        .node(command)
        .is_some_and(|child| child.parent == Some(cell))
        && exact_parent(plan, command, cell)
        && fits(command);
    Some(RecordCell {
        cell,
        command: confirmed.then_some(command),
    })
}

// A column is visible geometry, not a claim that a click anywhere in the
// row will reach its switch. Require the actual edges even through a cell
// that has no printed heading. A second control defeats the single slot.
fn row_toggle(plan: &GeometricPlan, context: &GeometricContext<'_>, row: NodeId) -> Option<NodeId> {
    let source = context.projection.node(row)?;
    let frame = context.geometry.get(&row)?;
    let [first] = source.native_children.as_slice() else {
        return None;
    };
    let item = context.projection.node(*first)?;
    if !exact_parent(plan, *first, row) || item.parent != Some(row) {
        return None;
    }
    let toggle = if role(item) == "cell" {
        let cell = context.geometry.get(first)?;
        if !frame.contains_caption(cell) || cell.intersection_area(frame) < 0.8 * frame.area() {
            return None;
        }
        let id = match item.native_children.as_slice() {
            [one] => *one,
            [a, b] if role(context.projection.node(*a)?) == "staticText" => *b,
            [a, b] if role(context.projection.node(*b)?) == "staticText" => *a,
            _ => return None,
        };
        if !exact_parent(plan, id, *first) || context.projection.node(id)?.parent != Some(*first) {
            return None;
        }
        id
    } else {
        *first
    };
    let node = context.projection.node(toggle)?;
    if !matches!(role(node), "checkBox" | "switch")
        || !plan.evidence.get(&toggle).is_some_and(|e| !e.incomplete && !e.hidden)
        || !plan.same_region(&[row, toggle])
        || !plan.same_scope(&[row, toggle], context)
        || !frame.contains_caption(context.geometry.get(&toggle)?)
    {
        return None;
    }
    Some(toggle)
}

fn extend_toggle_column(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    rows: &[NodeId],
    columns: &mut HashMap<NodeId, NodeId>,
) {
    let Some(previous) = row_toggle(plan, context, rows[0]) else {
        return;
    };
    let Some(next) = row_toggle(plan, context, rows[1]) else {
        return;
    };
    let first = columns.get(&previous).copied().unwrap_or(previous);
    // Neighbour overlap alone lets a diagonal chain drift across a pane.
    let aligned_with = |id| {
        let a = &context.geometry[&id];
        let b = &context.geometry[&next];
        a.horizontal_overlap(b) >= 0.9
            && a.width.min(b.width) >= 0.85 * a.width.max(b.width)
            && a.height.min(b.height) >= 0.85 * a.height.max(b.height)
            && a.y < b.y
            && plan.same_region(&[id, next])
            && plan.same_scope(&[id, next], context)
    };
    if aligned_with(previous) && (first == previous || aligned_with(first)) {
        columns.insert(previous, first);
        columns.insert(next, first);
    }
}

/// A wide band of commands at the edge of the current reading region.
/// Give the reader a local position, never an inferred landmark or an
/// assertion about hit testing. A clipped row can have the same y as the
/// first bar, but provides no reliable evidence of a full-height band.
fn command_band(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    owner: NodeId,
) -> Option<(BlockId, &'static str)> {
    let band = context.projection.sources.bands.get(&owner)?;
    let &key = plan.ref_locations.get(&owner)?;
    let block = plan.block(key)?;
    if block.layout != "tree"
        || block.kind != "tree"
        || block.primary_ref != Some(owner)
        || block.children.is_empty()
        || block.position.is_some()
        || block.source_refs != [owner]
        || !plan
            .evidence
            .get(&owner)
            .is_some_and(|e| !e.incomplete && !e.hidden && !e.boundary)
        || !plan.same_scope(&[owner, band.ends[0], band.ends[1]], context)
        || !band.ends.iter().all(|&id| {
            exact_parent(plan, id, owner)
                && plan.projected_parents.get(&id) == Some(&owner)
                && plan.evidence.get(&id).is_some_and(|e| !e.hidden && !e.incomplete)
        })
    {
        return None;
    }
    Some((key, band.side))
}

// A long toolbar's heading can be many lines away from a command. Walk
// original child edges, including silent wrappers. Stop at every competing
// band or region so a nested bar and its parents never rescan one another.
fn band_commands(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    owner: NodeId,
    side: &'static str,
    budget: &mut DeliveryBudget<'_>,
    positions: &mut HashMap<NodeId, &'static str>,
) -> Result<()> {
    let Some(root) = context.projection.node(owner) else {
        return Ok(());
    };
    let Some(band) = context.geometry.get(&owner) else {
        return Ok(());
    };
    let mut pending = vec![root];
    let mut visits = 0;
    while let Some(parent) = pending.pop() {
        let Some(outer) = context.geometry.get(&parent.id) else {
            continue;
        };
        for &id in &parent.native_children {
            budget.step()?;
            visits += 1;
            let Some(node) = context.projection.node(id) else {
                continue;
            };
            let Some(anchor) = context.projection.anchor(id) else {
                continue;
            };
            let Some(rect) = context.geometry.get(&id) else {
                continue;
            };
            if !anchor.visible_path
                || node.parent != Some(parent.id)
                || node.scope != root.scope
                || !exact_parent(plan, id, parent.id)
                || !outer.contains(rect)
                || !band.contains(rect)
            {
                continue;
            }
            if role(node) == "group" && !anchor.boundary && !context.projection.sources.bands.contains_key(&id) {
                pending.push(node);
                continue;
            }
            if !matches!(
                role(node),
                "button" | "menuButton" | "popUpButton" | "link" | "radioButton" | "checkBox"
            ) || rect.height < 0.35 * band.height
                || (rect.center().1 - band.center().1).abs() > 0.2 * band.height
                || !plan.same_scope(&[owner, id], context)
                || !plan.evidence.get(&id).is_some_and(|e| !e.hidden && !e.incomplete)
            {
                continue;
            }
            let x = (rect.center().0 - band.x) / band.width;
            let place = match (side, x < 1.0 / 3.0, x > 2.0 / 3.0) {
                ("top", true, _) => "top left",
                ("top", _, true) => "top right",
                ("bottom", true, _) => "bottom left",
                ("bottom", _, true) => "bottom right",
                _ => side,
            };
            positions.insert(id, place);
        }
    }
    context
        .projection
        .work
        .count(context.projection.root, "context_band_visits", visits);
    Ok(())
}

pub(crate) fn landmark(node: &crate::projection::ProjectionNode) -> Option<&'static str> {
    match super::field_text(node, "landmarkType").unwrap_or_else(|| role(node)) {
        "navigation" => Some("in navigation"),
        "search" => Some("in search"),
        "form" => Some("in form"),
        "main" => Some("in main area"),
        "toolbar" => Some("in toolbar"),
        _ => None,
    }
}

/// The landmark names an area, not a particular command. Require both
/// a confirmed path and containment on that path. Descend through plain
/// wrappers only, so nested landmarks do not rescan the same subtree.
fn landmark_commands(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    owner: NodeId,
    location: &'static str,
    budget: &mut DeliveryBudget<'_>,
    positions: &mut HashMap<NodeId, &'static str>,
) -> Result<()> {
    let Some(root) = context.projection.node(owner) else {
        return Ok(());
    };
    if !context
        .projection
        .anchor(owner)
        .is_some_and(|a| a.visible_path && a.positional)
        || !plan.evidence.get(&owner).is_some_and(|e| !e.hidden && !e.incomplete)
    {
        return Ok(());
    }
    let mut pending = vec![root];
    while let Some(parent) = pending.pop() {
        let Some(outer) = context.geometry.get(&parent.id) else {
            continue;
        };
        for &id in &parent.native_children {
            budget.step()?;
            let Some(node) = context.projection.node(id) else {
                continue;
            };
            let Some(anchor) = context.projection.anchor(id) else {
                continue;
            };
            if anchor.region != owner
                || !anchor.visible_path
                || node.parent != Some(parent.id)
                || !exact_parent(plan, id, parent.id)
                || !context.geometry.get(&id).is_some_and(|inner| outer.contains(inner))
                || !plan.evidence.get(&id).is_some_and(|e| !e.hidden && !e.incomplete)
                || !plan.same_scope(&[owner, id], context)
            {
                continue;
            }
            match role(node) {
                "group" if !anchor.boundary => pending.push(node),
                "button" | "menuButton" | "popUpButton" | "link" | "radioButton" | "checkBox" | "switch" => {
                    positions.entry(id).or_insert(location);
                }
                _ => {}
            }
        }
    }
    Ok(())
}

/// Repeated, individually numbered objects on a measured surface.
/// They can be scattered or overlap. This records no order, equivalence,
/// hit target or inheritance of any command from the surface.
fn marker_area(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    owner: NodeId,
    budget: &mut DeliveryBudget<'_>,
) -> Result<bool> {
    let Some(root) = context.projection.node(owner) else {
        return Ok(false);
    };
    let Some(outer) = context.geometry.get(&owner) else {
        return Ok(false);
    };
    if root.children.len() < 3
        || root.native_children != root.children
        || !plan.evidence.get(&owner).is_some_and(|e| !e.hidden && !e.incomplete)
    {
        return Ok(false);
    }
    let first = root.children[0];
    let Some(shape) = context.geometry.get(&first) else {
        return Ok(false);
    };
    let Some(kind) = context.projection.node(first).map(role) else {
        return Ok(false);
    };
    if !matches!(kind, "unknown" | "image" | "link" | "staticText") {
        return Ok(false);
    }
    let similar = |a: f64, b: f64| a.min(b) >= 0.95 * a.max(b);
    for &id in &root.children {
        budget.step()?;
        let Some(node) = context.projection.node(id) else {
            return Ok(false);
        };
        let Some(rect) = context.geometry.get(&id) else {
            return Ok(false);
        };
        let (x, y) = rect.center();
        if role(node) != kind
            || node.parent != Some(owner)
            || !node.native_children.is_empty()
            || !exact_parent(plan, id, owner)
            || plan.projected_parents.get(&id) != Some(&owner)
            || !context.projection.anchor(id).is_some_and(|a| a.visible_path)
            || !plan.same_scope(&[owner, id], context)
            || !outer.comparable(rect)
            || !(outer.x..=outer.right()).contains(&x)
            || !(outer.y..=outer.bottom()).contains(&y)
            || !similar(shape.width, rect.width)
            || !similar(shape.height, rect.height)
        {
            return Ok(false);
        }
    }
    Ok(true)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum CellFace {
    Primary(NodeId),
    LeadingImage(NodeId, NodeId),
}

/// Recognize two measured parts within a cell, without inferring a
/// name, reading order or click recipient.
/// Allow small border overhangs but reject overlays and other columns.
fn cell_face(plan: &GeometricPlan, context: &GeometricContext<'_>, owner: NodeId) -> Option<CellFace> {
    let cell = context.projection.node(owner)?;
    let &[a, b] = cell.native_children.as_slice() else {
        return None;
    };
    if cell.children != [a, b] || !plan.same_scope(&[owner, a, b], context) {
        return None;
    }
    let bounds = context.geometry.get(&owner)?;
    let area = bounds.area();
    let part = |id| {
        let node = context.projection.node(id)?;
        if !node.native_children.is_empty()
            || node.parent != Some(owner)
            || !exact_parent(plan, id, owner)
            || plan.projected_parents.get(&id) != Some(&owner)
            || !plan.evidence.get(&id).is_some_and(|e| !e.hidden && !e.incomplete)
        {
            return None;
        }
        let rect = context.geometry.get(&id)?;
        let covered = bounds.intersection_area(rect);
        (covered >= 0.94 * rect.area()).then_some((role(node), rect, covered))
    };
    let ((left, x, first), (right, y, second)) = (part(a)?, part(b)?);
    match (left, right) {
        ("image", "staticText" | "textField" | "link")
            if x.right() <= y.x && x.vertical_overlap(y) >= 0.75 && x.width <= 0.3 * bounds.width =>
        {
            Some(CellFace::LeadingImage(a, b))
        }
        ("cell", "cell")
            if x.overlap(y) <= 0.05 && first + second >= 0.85 * area && first.max(second) >= 0.65 * area =>
        {
            Some(CellFace::Primary(if first >= second { a } else { b }))
        }
        _ => None,
    }
}

// A narrow text box can still hold a digit, a badge or a menu. Only
// describe its shape here. The content stage decides whether it is empty.
fn narrow_text(plan: &GeometricPlan, context: &GeometricContext<'_>, owner: NodeId) -> Option<(NodeId, NodeId)> {
    let parent = context.projection.node(owner)?;
    let &[a, b] = parent.children.as_slice() else {
        return None;
    };
    if !matches!(role(parent), "group" | "statusBar" | "toolbar") || parent.native_children != parent.children {
        return None;
    }
    let outer = plan.block(*plan.ref_locations.get(&owner)?)?;
    let &[child] = outer.children.as_slice() else {
        return None;
    };
    let row = plan.block(child)?;
    if row.layout != "visual-row"
        || row.children.len() != 2
        || !plan.same_scope(&[owner, a, b], context)
        || !plan.same_region(&[owner, a, b])
    {
        return None;
    }
    let bounds = context.geometry.get(&owner)?;
    for id in [a, b] {
        let item = context.projection.node(id)?;
        let block = plan.block(*plan.ref_locations.get(&id)?)?;
        let evidence = plan.evidence.get(&id)?;
        if role(item) != "staticText"
            || !item.native_children.is_empty()
            || item.parent != Some(owner)
            || !exact_parent(plan, id, owner)
            || block.source_refs != [id]
            || !block.children.is_empty()
            || evidence.boundary
            || evidence.hidden
            || evidence.incomplete
            || plan.native.linked.contains(&id)
            || !bounds.contains_caption(context.geometry.get(&id)?)
        {
            return None;
        }
    }
    let left = context.geometry.get(&a)?;
    let right = context.geometry.get(&b)?;
    let height = left.height.min(right.height);
    if left.vertical_overlap(right) < 0.8
        || height < left.height.max(right.height) * 0.8
        || left.x.max(right.x) - left.right().min(right.right()) < height
    {
        return None;
    }
    if left.width <= height * 0.25 && right.width >= height {
        Some((a, b))
    } else if right.width <= height * 0.25 && left.width >= height {
        Some((b, a))
    } else {
        None
    }
}

/// The middle of a unary path occupies the same space as
/// one of its neighbours. Verify both layout edges even when the
/// descendant is a partial read. Never consume that descendant.
fn unary_frame(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    parent: NodeId,
    position: usize,
    id: NodeId,
) -> Option<NodeId> {
    let frame = context.projection.node(id)?;
    if role(frame) != "group" || frame.parent != Some(parent) {
        return None;
    }
    let &[child] = frame.children.as_slice() else {
        return None;
    };
    let owner = context.projection.node(parent)?;
    let region = context.projection.anchor(id)?.region;
    if region == id
        || frame.native_children != [child]
        || owner.native_children.get(position) != Some(&id)
        || owner.native_children.len() != owner.children.len()
        || plan.native.linked.contains(&id)
        || !exact_parent(plan, id, parent)
        || !exact_parent(plan, child, id)
        || !plan.same_scope(&[parent, id, child], context)
        || !plan.same_region(&[parent, id, child])
        || plan.evidence.get(&id)?.incomplete
        || plan.evidence.get(&id)?.boundary
    {
        return None;
    }
    // A child may begin a new list or scroll area at exactly the
    // wrapper's bounds. Its own identity, scope and coverage remain.
    let child_region = context.projection.anchor(child)?.region;
    let enters_region = child_region != region;
    if enters_region && (child_region != child || !plan.evidence.get(&child)?.boundary) {
        return None;
    }
    let mut previous = None;
    for member in [child, id, parent] {
        let anchor = context.projection.anchor(member)?;
        let key = *plan.ref_locations.get(&member)?;
        let block = plan.block(key)?;
        if member != child && anchor.region != region
            || !anchor.visible_path
            || plan.evidence.get(&member)?.hidden
            || block.layout != "tree"
            || block.source_refs != [member]
            || block.primary_ref != Some(member)
            || previous.is_some_and(|inner| {
                if member == parent {
                    block.children.len() != owner.children.len() || block.children.get(position) != Some(&inner)
                } else {
                    block.children != [inner]
                }
            })
            || member == id && (block.kind != "tree" || block.position.is_some() || block.visual_unit)
        {
            return None;
        }
        previous = Some(key);
    }
    let outer = context.geometry.get(&parent)?;
    let current = context.geometry.get(&id)?;
    let inner = context.geometry.get(&child)?;
    (outer.contains_caption(current)
        && current.contains_caption(inner)
        && (super::units::same_extent(current, inner)
            || owner.children.len() == 1 && !enters_region && super::units::same_extent(outer, current)))
    .then_some(id)
}

fn fitted_control(plan: &GeometricPlan, context: &GeometricContext<'_>, owner: NodeId) -> Option<NodeId> {
    let shell = context.projection.node(owner)?;
    let &[id] = shell.children.as_slice() else { return None };
    let control = context.projection.node(id)?;
    if !matches!(role(shell), "row" | "toolbar")
        || shell.native_children != [id]
        || !matches!(
            role(control),
            "button" | "checkBox" | "switch" | "radioButton" | "menuButton" | "link"
        )
        || control.parent != Some(owner)
        || !exact_parent(plan, id, owner)
        || !plan.same_scope(&[owner, id], context)
        || !plan.same_region(&[owner, id])
        || context.projection.anchor(owner)?.region != context.projection.anchor(id)?.region
        || [owner, id]
            .iter()
            .any(|x| !plan.evidence.get(x).is_some_and(|e| !e.hidden && !e.incomplete))
    {
        return None;
    }
    let area = context.geometry.get(&owner)?;
    let inner = context.geometry.get(&id)?;
    (area.contains_caption(inner) && area.intersection_area(inner) >= 0.8 * area.area()).then_some(id)
}

fn adjacent_commands(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    parent: NodeId,
    left: NodeId,
    right: NodeId,
) -> bool {
    let (Some(first), Some(second)) = (context.projection.node(left), context.projection.node(right)) else {
        return false;
    };
    if !matches!(
        role(first),
        "button" | "link" | "radioButton" | "menuButton" | "popUpButton"
    ) || role(first) != role(second)
        || [left, right].iter().any(|&id| {
            !exact_parent(plan, id, parent) || !plan.evidence.get(&id).is_some_and(|e| !e.incomplete && !e.hidden)
        })
    {
        return false;
    }
    let (Some(a), Some(b)) = (context.geometry.get(&left), context.geometry.get(&right)) else {
        return false;
    };
    let horizontal = a.vertical_overlap(b) >= 0.8
        && a.height.min(b.height) >= a.height.max(b.height) * 0.8
        && a.x.max(b.x) - a.right().min(b.right()) <= a.width.max(b.width);
    let vertical = a.horizontal_overlap(b) >= 0.8
        && a.width.min(b.width) >= a.width.max(b.width) * 0.8
        && a.y.max(b.y) - a.bottom().min(b.bottom()) <= a.height.max(b.height);
    (horizontal || vertical)
        && a.overlap(b) <= 0.025
        && plan.same_region(&[left, right])
        && plan.same_scope(&[left, right], context)
}

// Check the entire uninterrupted line against the first control. Merely
// following adjacent pairs can turn a corner or cross a pane boundary.
// A longer run keeps the conventional per-button display throughout.
fn command_lines(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    peers: &[[NodeId; 2]],
    budget: &mut DeliveryBudget<'_>,
) -> Result<Vec<Vec<NodeId>>> {
    const MAX_CONTROLS: usize = 8;
    let mut lines = Vec::new();
    if peers.is_empty() {
        return Ok(lines);
    }
    // A grid is read as a single collection. Clarifying just the row
    // containing an exception would assign a different convention to
    // identical keys in the next row and amplify each state change.
    let mut grid_members = HashSet::new();
    for block in plan.active_ids().filter_map(|id| plan.block(id)) {
        budget.step()?;
        if block.layout == "visual-grid" {
            for row in block.children.iter().filter_map(|&id| plan.block(id)) {
                budget.batch(row.children.len())?;
                grid_members.extend(row.children.iter().filter_map(|&id| {
                    let cell = plan.block(id)?;
                    cell.field_target_ref.or(cell.primary_ref)
                }));
            }
        }
    }
    for run in peers.chunk_by(|a, b| a[1] == b[0]) {
        budget.batch(run.len())?;
        let [first, second] = run[0];
        let Some(node) = context.projection.node(first) else {
            continue;
        };
        if run.len() >= MAX_CONTROLS
            || !matches!(role(node), "button" | "menuButton" | "popUpButton")
            || node
                .parent
                .and_then(|id| context.projection.node(id))
                .is_some_and(|owner| matches!(role(owner), "list" | "outline" | "grid" | "table"))
            || grid_members.contains(&first)
            || run.iter().any(|pair| grid_members.contains(&pair[1]))
        {
            continue;
        }
        let anchor = &context.geometry[&first];
        let horizontal = anchor.vertical_overlap(&context.geometry[&second]) >= 0.8;
        let forward = |a, b| {
            let (a, b) = (&context.geometry[&a], &context.geometry[&b]);
            if horizontal {
                a.x < b.x
            } else {
                a.y < b.y
            }
        };
        let direction = forward(first, second);
        if !run.iter().all(|&[before, id]| {
            let other = &context.geometry[&id];
            forward(before, id) == direction
                && if horizontal {
                    anchor.vertical_overlap(other) >= 0.8
                } else {
                    anchor.horizontal_overlap(other) >= 0.8
                }
        }) {
            continue;
        }
        let ids: Vec<_> = std::iter::once(first).chain(run.iter().map(|pair| pair[1])).collect();
        if plan.same_region(&ids) && plan.same_scope(&ids, context) {
            lines.push(ids);
        }
    }
    Ok(lines)
}

/// Two disjoint, independently addressable zones that tile their owner.
/// Position describes the current layout, never what clicking a zone does.
#[derive(Clone, Debug)]
pub(crate) struct Division {
    pub(crate) owner: NodeId,
    pub(crate) parts: [(NodeId, &'static str); 2],
}

fn division(plan: &GeometricPlan, context: &GeometricContext<'_>, owner: NodeId) -> Option<Division> {
    let node = context.projection.node(owner)?;
    let &[first, second] = node.children.as_slice() else {
        return None;
    };
    let ids = [owner, first, second];
    if !matches!(role(node), "button" | "menuButton" | "popUpButton")
        || node.native_children != node.children
        || !plan.same_scope(&ids, context)
        || !plan.same_region(&ids)
        || !ids.iter().all(|id| {
            plan.evidence
                .get(id)
                .is_some_and(|e| !e.hidden && !e.incomplete && !e.boundary)
        })
        || ![first, second].iter().all(|id| {
            context
                .projection
                .node(*id)
                .is_some_and(|child| role(child) == "button" && child.parent == Some(owner))
                && exact_parent(plan, *id, owner)
                && plan.projected_parents.get(id) == Some(&owner)
        })
    {
        return None;
    }
    let area = context.geometry.get(&owner)?;
    let a = context.geometry.get(&first)?;
    let b = context.geometry.get(&second)?;
    // The two parts must cover the surface in the same coordinate space,
    // including the case where the provider rounded a shared edge.
    let overlap = a.intersection_area(b);
    if !area.contains_caption(a)
        || !area.contains_caption(b)
        || overlap > 0.04 * a.area().min(b.area())
        || area.intersection_area(a) + area.intersection_area(b) - overlap < 0.94 * area.area()
    {
        return None;
    }
    let (before, start, end) = if a.height.min(b.height) >= 0.9 * area.height {
        (a.x < b.x, "left part", "right part")
    } else if a.width.min(b.width) >= 0.9 * area.width {
        (a.y < b.y, "top part", "bottom part")
    } else {
        return None;
    };
    let (left, right) = if before { (first, second) } else { (second, first) };
    Some(Division {
        owner,
        parts: [(left, start), (right, end)],
    })
}

fn aligned(plan: &GeometricPlan, context: &GeometricContext<'_>, pair: &[NodeId], overlap: f64) -> bool {
    let (Some(a), Some(b)) = (context.geometry.get(&pair[0]), context.geometry.get(&pair[1])) else {
        return false;
    };
    let gap = a.y.max(b.y) - a.bottom().min(b.bottom());
    // A snapped shared edge may overlap slightly. Scale the tolerance with
    // the smaller band so clipping two rows to a sliver never unites them.
    gap >= -overlap * a.height.min(b.height)
        && gap <= a.height.max(b.height)
        && a.width.min(b.width) >= 0.85 * a.width.max(b.width)
        && a.horizontal_overlap(b) >= 0.9
        && plan.same_region(pair)
        && plan.same_scope(pair, context)
}

/// Compare only adjacent pairs. No global proximity matrix is needed
/// for a repeated run of controls or a vertical stack of records.
pub(super) fn analyse(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    budget: &mut DeliveryBudget<'_>,
) -> Result<Footprints> {
    let mut output = Footprints::default();
    if !plan.enabled {
        return Ok(output);
    }
    let mut parents = 0;
    let mut pairs = 0;
    let mut layer_visits = 0;
    let mut record_visits = 0;
    let mut roots = HashSet::new();
    for &id in &plan.target_refs {
        budget.step()?;
        let Some(node) = context.projection.node(id) else {
            continue;
        };
        // These candidates all depend on direct children. A leaf still
        // participates as a label, a peer and a member of its parent's row.
        if node.children.is_empty() {
            continue;
        }
        parents += 1;
        let kind = role(node);
        match node.children.len() {
            1 => output
                .fitted
                .extend(fitted_control(plan, context, id).map(|child| (id, child))),
            2 => {
                output.narrow_text.extend(narrow_text(plan, context, id));
                output.divisions.extend(division(plan, context, id));
            }
            _ if matches!(kind, "image" | "group" | "canvas") && marker_area(plan, context, id, budget)? => {
                output.marker_areas.insert(id);
            }
            _ => {}
        }
        if let Some(enclosure) = enclosing_control(
            plan,
            context,
            id,
            budget,
            &mut layer_visits,
            &mut output.caption_positions,
        )? {
            output.enclosures.push(enclosure);
        }
        if kind == "row" && context.geometry.get(&id).is_some() {
            roots.insert(id);
            if let Some(cell) = record_cell(plan, context, id) {
                output.record_cells.insert(id, cell);
            }
        }
        if kind == "cell" {
            if let Some(face) = cell_face(plan, context, id) {
                output.cell_faces.insert(id, face);
            }
        }
        if kind == "group" {
            if let Some((key, side)) = command_band(plan, context, id) {
                output.bands.insert(key, side);
                band_commands(plan, context, id, side, budget, &mut output.band_commands)?;
            }
        }
        if let Some(location) = landmark(node) {
            landmark_commands(plan, context, id, location, budget, &mut output.landmark_commands)?;
        }
        pairs += node.children.len() - 1;
        // Use the child's existing ordinal to check against its native
        // and layout siblings. A wide parent is visited only once.
        for (position, &child) in node.children.iter().enumerate() {
            budget.step()?;
            if let Some(frame) = unary_frame(plan, context, id, position, child) {
                output.unary_frames.push(frame);
            }
            if position == 0 {
                continue;
            }
            let pair = &node.children[position - 1..=position];
            if adjacent_commands(plan, context, id, pair[0], pair[1]) {
                output.peers.push([pair[0], pair[1]]);
            }
            if pair.iter().all(|&kid| {
                context.projection.node(kid).is_some_and(|n| {
                    role(n) == "row"
                        && n.parent == Some(id)
                        && exact_parent(plan, kid, id)
                        && plan.projected_parents.get(&kid) == Some(&id)
                })
            }) && aligned(plan, context, pair, 0.05)
                && context.geometry[&pair[0]].y < context.geometry[&pair[1]].y
            {
                output.previous_rows.insert(pair[1], pair[0]);
                if matches!(kind, "list" | "outline" | "grid" | "table") {
                    extend_toggle_column(plan, context, pair, &mut output.toggle_columns);
                }
            }
            if pair.iter().all(|kid| {
                context
                    .projection
                    .node(*kid)
                    .is_some_and(|n| n.children.len() >= 2 && role(n) == "group" && exact_parent(plan, *kid, id))
            }) && aligned(plan, context, pair, 0.025)
            {
                roots.extend(pair.iter().copied());
                let (a, b) = (&context.geometry[&pair[0]], &context.geometry[&pair[1]]);
                if a.y < b.y && a.height.min(b.height) >= 0.85 * a.height.max(b.height) {
                    output.previous_rows.insert(pair[1], pair[0]);
                }
            }
        }
    }
    output.command_lines = command_lines(plan, context, &output.peers, budget)?;
    output.toolbar_strips = strips::collect(plan, context, &output.fitted, budget)?;
    edges::recover(plan, context, &mut roots, budget)?;
    output.records = records(plan, context, &roots, budget, &mut record_visits)?;
    // The partition's trailing unplaced bucket includes source-only
    // wrappers. A measured sole caption anchors that wrapper within the
    // record; the unplaced bucket is not a physical pane. Both members
    // already passed the exact edge and scope checks in records().
    for (block, members) in &output.records {
        if let Some(columns) = enclosures::text_columns(context, members) {
            output.text_columns.insert(members[0], columns);
        }
        for pair in members.windows(2) {
            budget.step()?;
            record_visits += 1;
            if retained_caption(plan, context, *block, pair[0], pair[1]) {
                output.caption_positions.insert(pair[0], pair[1]);
            }
        }
    }
    let projection = context.projection;
    projection
        .work
        .count(projection.root, "context_sources", plan.target_refs.len());
    projection.work.count(projection.root, "context_parents", parents);
    projection.work.count(projection.root, "context_adjacent_pairs", pairs);
    projection
        .work
        .count(projection.root, "context_layer_visits", layer_visits);
    projection
        .work
        .count(projection.root, "context_record_visits", record_visits);
    Ok(output)
}
