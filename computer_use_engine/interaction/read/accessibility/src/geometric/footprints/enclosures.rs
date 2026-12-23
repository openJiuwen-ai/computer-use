// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Match final layout members to their original enclosing controls or
//! records. Inspect both the projected and the native edges.

use super::{
    exact_parent, role, BlockId, DeliveryBudget, Enclosure, GeometricContext, GeometricPlan, HashMap, HashSet, NodeId,
    Result,
};

pub(super) fn retained_caption(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    record: BlockId,
    wrapper: NodeId,
    text: NodeId,
) -> bool {
    let (Some(holder), Some(leaf)) = (context.projection.node(wrapper), context.projection.node(text)) else {
        return false;
    };
    if role(holder) != "group"
        || role(leaf) != "staticText"
        || !leaf.native_children.is_empty()
        || holder.children != [text]
        || holder.native_children != [text]
        || leaf.parent != Some(wrapper)
        || !plan
            .ref_locations
            .get(&wrapper)
            .and_then(|&key| plan.block(key))
            .is_some_and(|block| block.layout == "source-only" && block.source_refs == [wrapper])
        || !plan.regions.same_outside(record, wrapper, text)
    {
        return false;
    }
    let (Some(band), Some(label)) = (
        super::edges::extent(context, wrapper),
        super::edges::extent(context, text),
    ) else {
        return false;
    };
    band.contains_caption(label)
        && if band.height == 0. {
            label.height == 0. && label.width >= 0.8 * band.width
        } else {
            band.intersection_area(label) >= 0.8 * band.area()
        }
}

/// Only the positive text rectangles establish the two columns. Wrappers
/// may span the entire record, and unplaced siblings do not vote.
pub(super) fn text_columns(context: &GeometricContext<'_>, members: &[NodeId]) -> Option<[NodeId; 2]> {
    let &[owner, first, left, second, right] = members else {
        return None;
    };
    let source = context.projection.node(owner)?;
    if role(source) != "group" || source.children != source.native_children {
        return None;
    }
    for (group, label) in [(first, left), (second, right)] {
        let wrapper = context.projection.node(group)?;
        let text = context.projection.node(label)?;
        if wrapper.parent != Some(owner)
            || role(wrapper) != "group"
            || wrapper.native_children != [label]
            || wrapper.children != [label]
            || text.parent != Some(group)
            || role(text) != "staticText"
            || !text.native_children.is_empty()
        {
            return None;
        }
    }
    let a = context.geometry.get(&left)?;
    let b = context.geometry.get(&right)?;
    (a.right() <= b.x && a.vertical_overlap(b) >= 0.75).then_some([left, right])
}

/// Index each block once. A nested record owns its own subtree even
/// when an ancestor has an equally convincing band of measured peers.
pub(super) fn records(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    roots: &HashSet<NodeId>,
    budget: &mut DeliveryBudget<'_>,
    visits: &mut usize,
) -> Result<Vec<(BlockId, Vec<NodeId>)>> {
    if roots.is_empty() {
        return Ok(Vec::new());
    }
    // A source-only wrapper can be a sibling of its projected child. Index
    // final membership independently of the native walk below.
    let mut locations = HashMap::new();
    let mut pending: Vec<_> = plan.roots.iter().map(|&key| (key, None)).collect();
    while let Some((key, outer)) = pending.pop() {
        budget.step()?;
        *visits += 1;
        let Some(block) = plan.block(key) else { continue };
        let owner = block.primary_ref.filter(|id| roots.contains(id)).or(outer);
        if let (Some(record), [member]) = (owner, block.source_refs.as_slice()) {
            locations.insert(*member, record);
        }
        pending.extend(block.children.iter().map(|&child| (child, owner)));
    }
    let mut output = Vec::new();
    for &owner in plan.target_refs.iter().filter(|id| roots.contains(id)) {
        let Some(&key) = plan.ref_locations.get(&owner) else {
            continue;
        };
        let Some(root) = plan.block(key) else { continue };
        let Some(area) = super::edges::extent(context, owner) else {
            continue;
        };
        let Some(anchor) = context.projection.anchor(owner) else {
            continue;
        };
        if root.layout != "tree"
            || root.primary_ref != Some(owner)
            || root.children.is_empty()
            || root.source_refs != [owner]
            || area.height > area.width
        {
            continue;
        }
        let mut members = Vec::new();
        let mut branch = vec![owner];
        while let Some(id) = branch.pop() {
            budget.step()?;
            *visits += 1;
            let Some(node) = context.projection.node(id) else {
                continue;
            };
            let Some(info) = plan.evidence.get(&id) else { continue };
            if info.hidden || info.incomplete || locations.get(&id) != Some(&owner) {
                continue;
            }
            if id != owner {
                let Some(parent) = node.parent else { continue };
                if info.boundary
                    || !matches!(role(node), "group" | "staticText" | "image")
                    || !context
                        .projection
                        .anchor(id)
                        .is_some_and(|a| a.region == anchor.region && a.visible_path)
                    || plan.projected_parents.get(&id) != Some(&parent)
                    || !exact_parent(plan, id, parent)
                    || !plan.same_scope(&[id, owner], context)
                    || !plan.same_region(&[id, owner])
                    || !super::edges::extent(context, id).is_some_and(|bounds| {
                        (area.height == 0.) == (bounds.height == 0.) && area.contains_caption(bounds)
                    })
                {
                    continue;
                }
            }
            members.push(id);
            branch.extend(node.children.iter().rev().copied());
        }
        if members.len() >= 3 {
            output.push((key, members));
        }
    }
    Ok(output)
}

fn layer(plan: &GeometricPlan, context: &GeometricContext<'_>, owner: NodeId, key: BlockId) -> Option<NodeId> {
    let part = plan.block(key)?;
    let id = part.primary_ref?;
    let node = context.projection.node(id)?;
    let parent = node.parent?;
    let evidence = plan.evidence.get(&id)?;
    if part.source_refs != [id]
        || !matches!(part.layout, "tree" | "source-only")
        || !matches!(role(node), "group" | "staticText" | "image")
        || evidence.boundary
        || evidence.hidden
        || evidence.incomplete
        || part.position.is_some()
        || !plan.same_scope(&[owner, id], context)
        || !plan.same_region(&[owner, id])
        || !exact_parent(plan, id, parent)
        || plan.projected_parents.get(&id) != Some(&parent)
        || !context
            .geometry
            .get(&owner)?
            .contains_caption(context.geometry.get(&id)?)
    {
        return None;
    }
    Some(id)
}

/// A visual row can have a second, synthetic row holding just the native
/// wrappers of its lifted text. Find each wrapper's actual position by
/// following a single measured edge at a time, from leaves back to roots.
/// Refuse to bridge two visible rows or any outer partition.
fn place_lifted_row(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    row: (BlockId, BlockId),
    ordered: &[NodeId],
    budget: &mut DeliveryBudget<'_>,
    visits: &mut usize,
    positions: &mut HashMap<NodeId, NodeId>,
) -> Result<bool> {
    let (parent, row) = row;
    let Some(line) = plan.block(row) else { return Ok(false) };
    let mut visible = HashSet::new();
    for &key in &line.children {
        budget.step()?;
        *visits += 1;
        let Some(part) = plan.block(key) else { return Ok(false) };
        let Some(id) = part.primary_ref else { return Ok(false) };
        if part.layout != "tree" || part.source_refs != [id] {
            return Ok(false);
        }
        visible.insert(id);
    }
    let mut anchors = HashMap::new();
    let mut placed = Vec::with_capacity(ordered.len());
    for &id in ordered.iter().rev() {
        budget.step()?;
        *visits += 1;
        let Some(source) = context.projection.node(id) else {
            return Ok(false);
        };
        let Some(block) = plan.ref_locations.get(&id).and_then(|&key| plan.block(key)) else {
            return Ok(false);
        };
        if block.layout == "source-only" {
            let &[child] = source.children.as_slice() else {
                return Ok(false);
            };
            let caption = anchors.get(&child).copied().unwrap_or(child);
            if role(source) != "group"
                || !visible.contains(&caption)
                || !context
                    .projection
                    .node(caption)
                    .is_some_and(|n| role(n) == "staticText" && n.children.is_empty())
                || !plan.regions.same_outside(parent, id, caption)
                || !context
                    .geometry
                    .get(&id)
                    .zip(context.geometry.get(&child))
                    .is_some_and(|(a, b)| a.contains_caption(b))
            {
                return Ok(false);
            }
            anchors.insert(id, caption);
        } else {
            placed.push(id);
        }
    }
    if anchors.is_empty() || !plan.same_region(&placed) {
        return Ok(false);
    }
    positions.extend(anchors);
    Ok(true)
}

pub(super) fn enclosing_control(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    owner: NodeId,
    budget: &mut DeliveryBudget<'_>,
    visits: &mut usize,
    positions: &mut HashMap<NodeId, NodeId>,
) -> Result<Option<Enclosure>> {
    let Some(primary) = context.projection.node(owner) else {
        return Ok(None);
    };
    if primary.children.is_empty() || primary.native_children != primary.children {
        return Ok(None);
    }
    let kind = match role(primary) {
        "row" => "record",
        // A generic container may itself be the button surrounding an
        // icon. Inspect only this single edge, never arbitrary group trees.
        "group"
            if primary.children.len() == 1
                && context
                    .projection
                    .node(primary.children[0])
                    .is_some_and(|child| role(child) == "image" && child.native_children.is_empty()) =>
        {
            "tree"
        }
        "button" | "link" | "radioButton" | "checkBox" | "switch" | "menuButton" | "popUpButton" => "control",
        _ => return Ok(None),
    };
    let Some(&block) = plan.ref_locations.get(&owner) else {
        return Ok(None);
    };
    let Some(root) = plan.block(block) else { return Ok(None) };
    let Some(source) = plan.evidence.get(&owner) else {
        return Ok(None);
    };
    if root.children.is_empty()
        || root.layout != "tree"
        || root.kind != kind
        || root.source_refs != [owner]
        || source.hidden
        || source.incomplete
        || source.boundary && kind != "record"
        || context.geometry.get(&owner).is_none()
    {
        return Ok(None);
    }

    // A branch stops at any other control or record, so nested owners
    // never scan one another's internals. Count rejected candidates too.
    let mut pending: Vec<_> = root.children.iter().rev().map(|&key| (block, key)).collect();
    let mut layers = Vec::new();
    let mut region = super::super::regions::RegionRun::default();
    let mut together = true;
    let mut row = None;
    while let Some((parent, key)) = pending.pop() {
        budget.step()?;
        *visits += 1;
        let Some(part) = plan.block(key) else { return Ok(None) };
        if kind == "record"
            && part.kind == "content"
            && part.layout == "visual-row"
            && part.primary_ref.is_none()
            && part.source_refs.is_empty()
            && part.label_ref.is_none()
            && part.position.is_none()
            && part.children.len() > 1
        {
            let detached = part
                .children
                .iter()
                .all(|&key| plan.block(key).is_some_and(|b| b.layout == "source-only"));
            if !detached && row.replace((parent, key)).is_some() {
                return Ok(None);
            }
        } else {
            let Some(member) = layer(plan, context, owner, key) else {
                return Ok(None);
            };
            // A lifted label leaves the wrapper in an unplaced bucket.
            // Compare only its position via the measured, sole caption.
            // Both sources still have to pass layer() and native checks.
            let position = if part.layout == "source-only" {
                context
                    .projection
                    .node(member)
                    .and_then(|node| node.children.first().copied())
                    .filter(|&text| retained_caption(plan, context, parent, member, text))
                    .unwrap_or(member)
            } else {
                member
            };
            together &= region.extend(&plan.regions, &[position]);
            layers.push(member);
        }
        pending.extend(part.children.iter().rev().map(|&child| (key, child)));
    }
    // Traversing the final layout proves what would be consumed. Check
    // that it describes exactly the original local set in native order.
    let mut native: Vec<_> = primary.children.iter().rev().copied().collect();
    let mut ordered = Vec::with_capacity(layers.len());
    while let Some(id) = native.pop() {
        budget.step()?;
        *visits += 1;
        let Some(node) = context.projection.node(id) else {
            return Ok(None);
        };
        if node.native_children != node.children || !matches!(role(node), "group" | "staticText" | "image") {
            return Ok(None);
        }
        ordered.push(id);
        native.extend(node.children.iter().rev());
        if native.len() + ordered.len() > layers.len() {
            return Ok(None);
        }
    }
    if ordered.len() != layers.len() {
        return Ok(None);
    }
    if ordered != layers {
        let members: HashSet<_> = layers.iter().copied().collect();
        if !ordered.iter().all(|id| members.contains(id)) {
            return Ok(None);
        }
    }
    if let Some(row) = row {
        if !place_lifted_row(plan, context, row, &ordered, budget, visits, positions)? {
            return Ok(None);
        }
    } else if !together {
        return Ok(None);
    }
    // An assembled name can cover two distinct runs (e.g. a tab
    // title and its count). Native siblings, left-to-right placement
    // and measured containment must agree before comparing the text.
    let adjacent_text = match ordered.as_slice() {
        [a, b]
            if ordered == primary.children
                && [a, b].iter().all(|&&id| {
                    context
                        .projection
                        .node(id)
                        .is_some_and(|n| role(n) == "staticText" && n.native_children.is_empty())
                }) =>
        {
            context
                .geometry
                .get(a)
                .zip(context.geometry.get(b))
                .is_some_and(|(left, right)| left.right() <= right.x && left.vertical_overlap(right) >= 0.75)
        }
        _ => false,
    };
    Ok(Some(Enclosure {
        block,
        owner,
        layers: ordered,
        adjacent_text,
    }))
}
