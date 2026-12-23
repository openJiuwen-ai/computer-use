// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Source-preserving visual control units and layout frontiers.

use std::collections::{HashMap, HashSet};

use super::{
    block_key, composition::{form_control, MemberIndex}, evidence::{node_evidence, original_parent, original_role},
    field_text, ordered_ancestry, reading_scope, role, scopes::owners,
    seq, truth, Block, BlockId, Box, GeometricContext, GeometricPlan, GeometryError, ParentReport, Result,
};
use crate::{numbering::NodeId, value::Value};

const PASSIVE_CAPABILITIES: &[&str] = &["click", "typeText", "replaceText", "focus"];
const CONTENT_FIELDS: &[&str] = &[
    "name", "description", "value", "help", "placeholder", "selectedText", "documentText", "controlValue",
    "rangeValue", "url", "fullDescription", "valueDescription", "rangeDescription", "shortcut", "landmarkType",
    "localizedLandmarkType",
];
const OWNED_STATE: &[&str] = &[
    "focused", "selected", "selectable", "editable", "pressable", "focusable", "busy", "invalid", "modal",
    "expandable", "expanded", "submenu", "sensitive", "protected", "preserveGroup", "incompleteLabelRelation",
    "actionsUnavailable", "linkedLabel", "titleRef", "visualLabelRef", "labelTargets", "errorRelations",
    "toggleState", "menuMark", "required", "unsaved", "readOnly", "textReadOnly", "rangeReadOnly", "disclosedBy",
];
const STRUCTURAL_FIELDS: &[&str] = &[
    "headingLevel", "rowIndex", "columnIndex", "rowRange", "columnRange", "rowCount", "columnCount",
    "cellPosition", "cellRow", "cellColumn", "cellRowSpan", "cellColumnSpan", "selectedChildCount",
    "selectionRange", "documentReports", "documentUrl", "disclosureLevel", "layoutGroups",
];

pub(super) fn exact_parent(plan: &GeometricPlan, node: NodeId, parent: NodeId) -> bool {
    matches!(plan.native.parent_reports.get(&node), Some(ParentReport::Confirmed(id) | ParentReport::Semantic(Some(id))) if *id == parent)
}

fn allowed_text(value: Option<&Value>, allowed: &[&str]) -> bool {
    match value {
        None | Some(Value::Null) => true,
        Some(Value::Text(text)) => allowed.contains(&text.as_str()),
        _ => false,
    }
}

fn passive_caption_wrapper(plan: &GeometricPlan, context: &GeometricContext<'_>, reference: NodeId) -> bool {
    let Some(node) = context.projection.node(reference) else { return false; };
    let fields = |name| node.field(name);
    let evidence = node_evidence(node);
    let caps = fields("capabilities").and_then(Value::as_map);
    let passive = caps.is_some_and(|caps| {
        !caps.is_empty() && PASSIVE_CAPABILITIES.iter().all(|key| {
            caps.iter().any(|(name, value)| name == key && value.as_str() == Some("unavailable"))
        }) && caps.iter().all(|(_, value)| value.as_str() == Some("unavailable"))
    });
    if role(node) != "group" || evidence.incomplete || evidence.hidden || !passive
        || fields("actions").is_none_or(|actions| truth(Some(actions)))
        || fields("enabled") == Some(&Value::Bool(false))
        || !allowed_text(fields("subrole"), &["", "hostingView"])
        || !allowed_text(fields("roleDescription"), &["", "group", "组", "container"])
        || CONTENT_FIELDS.iter().any(|key| fields(key).is_some_and(|value| !matches!(value, Value::Null) && value.as_str() != Some("")))
        || OWNED_STATE.iter().any(|key| truth(fields(key)))
        || STRUCTURAL_FIELDS.iter().any(|key| fields(key).is_some())
    {
        return false;
    }
    if node.native_children.is_empty() || node.native_children.iter().any(|child| !plan.evidence.contains_key(child)) {
        return false;
    }
    let members: Vec<_> = std::iter::once(reference).chain(node.native_children.iter().copied()).collect();
    plan.same_scope(&members, context)
        && matches!(plan.native.parent_reports.get(&reference), Some(ParentReport::Confirmed(_) | ParentReport::Semantic(_)))
        && node.native_children.iter().all(|child| exact_parent(plan, *child, reference))
        && !plan.native.linked.contains(&reference)
}

pub(super) fn same_extent(a: &Box, b: &Box) -> bool {
    a.comparable(b)
        && (a.x - b.x).abs().max((a.right() - b.right()).abs()) <= 0.08 * a.width.min(b.width)
        && (a.y - b.y).abs().max((a.bottom() - b.bottom()).abs()) <= 0.08 * a.height.min(b.height)
}

pub(super) fn frontier_wrapper(plan: &GeometricPlan, context: &GeometricContext<'_>, reference: NodeId) -> bool {
    let Some(node) = context.projection.node(reference) else { return false; };
    let Some(parent) = node.parent else { return false; };
    let Some(evidence) = plan.evidence.get(&reference) else { return false; };
    if role(node) != "group" || evidence.hidden || evidence.boundary
        || !allowed_text(node.field("subrole"), &["", "hostingView"])
        || ["landmarkType", "preserveGroup", "layoutGroups", "spatialPosition", "expanded", "disclosureLevel"]
            .iter().any(|key| truth(node.field(key)))
        || !exact_parent(plan, reference, parent)
        || !plan.same_scope(&[reference, parent], context)
        || node.native_children.is_empty()
        || node.native_children.iter().any(|&child| !exact_parent(plan, child, reference))
    {
        return false;
    }

    let outer = context.geometry.get(&reference);
    if outer.zip(context.geometry.get(&parent)).is_some_and(|(a, b)| same_extent(a, b)) {
        return true;
    }
    let [child] = node.native_children.as_slice() else { return false; };
    if evidence.incomplete {
        // A partial capture does not establish a one-child wrapper.
        return false;
    }
    // A fully known unary wrapper without a declared boundary introduces no
    // sibling partition. An independently measured extent is evidence of a
    // separate region, even when it contains only one element.
    outer.zip(context.geometry.get(child)).is_none_or(|(a, b)| same_extent(a, b))
}

pub(super) fn expand_transparent_frontier(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<Vec<BlockId>> {
    let mut expanded = Vec::new();
    if !plan.enabled { return Ok(expanded); }
    let mut protected = HashSet::new();
    let mut pending: Vec<_> = plan.active_ids().filter(|id| plan.block(*id).is_some_and(|block| block.visual_unit)).collect();
    while let Some(key) = pending.pop() {
        if protected.insert(key) {
            let block = plan.block(key).ok_or(GeometryError::MissingBlock(key))?;
            pending.extend(&block.children);
        }
    }
    let mut seen = HashSet::new();
    let mut pending: Vec<_> = plan.roots.iter().rev().copied().collect();
    while let Some(key) = pending.pop() {
        if !seen.insert(key) { return Err(GeometryError::Invalid("frontier block occurrence")); }
        let parent = plan.block(key).ok_or(GeometryError::MissingBlock(key))?;
        let parent_role = parent.primary_ref.and_then(|reference| context.projection.node(reference)).map(role);
        if protected.contains(&key) || matches!(parent.kind, "control" | "field" | "collection" | "table" | "record")
            || matches!(parent_role, Some("list" | "outline" | "table" | "row" | "cell" | "column" | "menu" | "menuBar" | "document"))
        {
            pending.extend(parent.children.iter().rev().copied());
            continue;
        }
        let mut frontier: Vec<_> = parent.children.iter().rev().copied().collect();
        let mut children = Vec::new();
        let mut retained = Vec::new();
        while let Some(child) = frontier.pop() {
            let block = plan.block(child).ok_or(GeometryError::MissingBlock(child))?;
            let reference = block.primary_ref.filter(|reference| {
                !protected.contains(&child) && block.source_refs == [*reference]
                    && !block.children.is_empty() && block.layout == "tree"
                    && frontier_wrapper(plan, context, *reference)
            });
            if let Some(reference) = reference {
                if !seen.insert(child) { return Err(GeometryError::Invalid("frontier wrapper occurrence")); }
                frontier.extend(block.children.iter().rev().copied());
                retained.push(child);
                let block = plan.block_mut(child).expect("inspected frontier wrapper");
                block.children.clear();
                block.layout = "source-only";
                let node = context.projection.node(reference).ok_or(GeometryError::Invalid("transparent frontier source"))?;
                plan.decisions.push(format!("geometric-transparent-frontier:{}", node.reference));
            } else {
                children.push(child);
            }
        }
        pending.extend(children.iter().rev().copied());
        if !retained.is_empty() {
            expanded.push(key);
            children.extend(retained);
            plan.block_mut(key).expect("inspected frontier parent").children = children;
        }
    }
    Ok(expanded)
}

/// A frontier lets geometry see through a wrapper when joining peers. When an
/// entire branch still stands on its own, printing its wrappers at the end of
/// the window separates headings from their contents and shifts every line of
/// the branch whenever one wrapper gains provider evidence. Restore only
/// complete single-child paths, in the position of the intact subtree.
pub(super) fn restore_tree_branches(
    plan: &mut GeometricPlan, context: &GeometricContext<'_>, expanded: Vec<BlockId>,
) {
    for owner in expanded {
        let Some(block) = plan.block(owner).filter(|b| b.origin == "native" && b.layout == "tree") else { continue };
        let Some(root) = block.primary_ref else { continue };
        let mut links = HashMap::new();
        for (index, &key) in block.children.iter().enumerate() {
            let Some(wrapper) = plan.block(key).filter(|b| b.layout == "source-only") else { continue };
            let Some(node) = wrapper.primary_ref.and_then(|id| context.projection.node(id)) else { continue };
            // The projection may already have folded an empty intermediate group.
            if let ([_], [child]) = (node.native_children.as_slice(), node.children.as_slice()) {
                links.insert(*child, (node.id, key, index));
            }
        }
        if links.is_empty() { continue; }
        let mut children: Vec<_> = block.children.iter().copied().map(Some).collect();
        let mut path = Vec::new();
        for slot in 0..children.len() {
            let Some(mut key) = children[slot] else { continue };
            let Some(branch) = plan.block(key).filter(|b| {
                b.origin == "native" && b.kind == "tree" && b.layout == "tree"
                    && !b.children.is_empty() && !b.visual_unit && b.position.is_none()
            }) else { continue };
            let Some(mut child) = branch.primary_ref else { continue };
            path.clear();
            while let Some((id, wrapper, index)) = links.remove(&child) {
                path.push((wrapper, index));
                child = id;
            }
            if path.is_empty() || plan.projected_parents.get(&child) != Some(&root) { continue; }
            for &(wrapper, position) in &path {
                let group = plan.block_mut(wrapper).expect("retained group");
                group.layout = "tree";
                group.children.push(key);
                children[position] = None;
                key = wrapper;
            }
            children[slot] = Some(key);
        }
        if children.contains(&None) {
            plan.block_mut(owner).expect("expanded frontier").children = children.into_iter().flatten().collect();
        }
    }
}

fn native_record<'a>(context: &GeometricContext<'a>, reference: NodeId) -> Option<(&'a str, &'a Value)> {
    let (token, node) = context.facts?.observation.get("nodes")?.as_map()?.get(reference.0)?;
    Some((token.as_str(), node))
}

fn local_boundary(plan: &GeometricPlan, context: &GeometricContext<'_>, target: NodeId) -> Option<NodeId> {
    let mut current = Some(target);
    let mut seen = HashSet::new();
    while let Some(id) = current.filter(|id| seen.insert(*id)) {
        let role = original_role(context, id)?;
        let node = context.projection.node(id);
        let native = native_record(context, id).and_then(|(_, node)| node.get("states"));
        let field = |key| match node {
            Some(node) => node.native_fields.iter().find(|(name, _)| name == key).map(|(_, value)| value),
            None => native.and_then(|states| states.get(key)),
        };
        if field("visible") == Some(&Value::Bool(false)) || field("showing") == Some(&Value::Bool(false))
            || field("offscreen") == Some(&Value::Bool(true))
        {
            return None;
        }
        if matches!(role.as_str(), "list" | "outline" | "table" | "row" | "cell" | "column" | "document"
            | "webArea" | "menu" | "menuBar" | "toolbar" | "tabGroup" | "window" | "sheet" | "scrollArea")
        {
            return Some(id);
        }
        let (parent, known) = original_parent(plan, id);
        if !known { return None; }
        current = parent;
    }
    None
}

fn contained_caption_path(plan: &GeometricPlan, context: &GeometricContext<'_>, target: NodeId) -> Option<Vec<NodeId>> {
    let mut path = vec![target];
    let mut visited = HashSet::from([target]);
    let mut reference = target;
    loop {
        let node = context.projection.node(reference)?;
        let [child] = node.children.as_slice() else { return None; };
        if node.native_children != [*child] || !visited.insert(*child)
            || plan.projected_parents.get(child) != Some(&reference) || !exact_parent(plan, *child, reference)
        {
            return None;
        }
        let next = context.projection.node(*child)?;
        if next.parent != Some(reference) { return None; }
        path.push(*child);
        if role(next) == "staticText" && next.children.is_empty() { return Some(path); }
        if !passive_caption_wrapper(plan, context, *child) { return None; }
        reference = *child;
    }
}

fn conflicts(
    plan: &GeometricPlan, context: &GeometricContext<'_>, target: NodeId, label: NodeId, measured_parts: bool,
) -> bool {
    let Some(target_node) = context.projection.node(target) else { return true; };
    let Some(label_node) = context.projection.node(label) else { return true; };
    if ["titleRef", "visualLabelRef"].iter().any(|name| {
        field_text(target_node, name).is_some_and(|reference| reference != label_node.reference)
    }) || seq(label_node.field("labelTargets")).iter().any(|linked| linked.as_str() != Some(&target_node.reference))
        || truth(target_node.field("incompleteLabelRelation")) || truth(label_node.field("incompleteLabelRelation"))
    {
        return true;
    }
    // An unsupported, empty reverse-label probe has no receiver. It cannot
    // contradict a verified child edge inside one measured control. Keep
    // actual partial edges and all constraints on external labels.
    [target, label].into_iter().flat_map(|id| plan.native.caption_index.get(&id).into_iter().flatten())
        .filter(|i| if measured_parts { !plan.native.unsupported_labels.contains(i) } else { plan.native.relevant(**i, context) })
        .map(|i| &plan.native.relations[*i])
        .filter(|relation| matches!(relation.kind.as_str(), "labels" | "labelled_by")).any(|relation| {
        if relation.targets.is_empty() {
            return (relation.source == target || relation.source == label) && (!relation.complete || !relation.confirmed);
        }
        relation.targets.iter().any(|endpoint| {
            let (unit, caption) = if relation.kind == "labels" { (*endpoint, relation.source) } else { (relation.source, *endpoint) };
            (unit == target || caption == label) && (!relation.complete || !relation.confirmed || unit != target || caption != label)
        })
    })
}

fn same_visual_control(
    plan: &GeometricPlan, context: &GeometricContext<'_>, target: NodeId, label: NodeId, measured_parts: bool,
) -> bool {
    let (Some(control), Some(caption)) = (context.projection.node(target), context.projection.node(label)) else { return false; };
    if target == label { return false; }
    let role_name = role(control);
    let selection_row = matches!(role_name, "row" | "cell") && ["selectable", "selected"].iter()
        .any(|name| control.field(name) == Some(&Value::Bool(true)));
    let field_like = form_control(control, false);
    if !matches!(role_name, "button" | "menuButton" | "link") && !field_like && !selection_row
        || role(caption) != "staticText" || !caption.children.is_empty()
        || !["name", "value", "description"].iter().any(|name| field_text(caption, name).is_some_and(|text| {
            !text.trim_matches(|character: char| character.is_whitespace() || matches!(character, '\u{1c}'..='\u{1f}')).is_empty()
        }))
        || [target, label].iter().any(|id| plan.evidence.get(id).is_none_or(|evidence| {
            evidence.hidden || evidence.incomplete || evidence.boundary && !(selection_row && *id == target)
        }))
        || !plan.same_scope(&[target, label], context)
    {
        return false;
    }
    let scope = reading_scope(plan, context, target);
    if scope != reading_scope(plan, context, label) || !scope.resolved() { return false; }
    let boundary = local_boundary(plan, context, target);
    let label_boundary = local_boundary(plan, context, label);
    if boundary.is_none() || boundary != label_boundary
        && !(selection_row && contained_caption_path(plan, context, target).is_some_and(|path| path.contains(&label)))
    {
        return false;
    }
    if conflicts(plan, context, target, label, measured_parts) { return false; }
    let (Some(control), Some(caption)) = (context.geometry.get(&target), context.geometry.get(&label)) else { return false; };
    if control.contains(caption) { return true; }
    let gap = caption.x - control.right();
    field_like && matches!(role_name, "checkBox" | "radioButton" | "switch") && control.comparable(caption)
        && control.intersection_area(caption) == 0.0 && caption.vertical_overlap(control) >= 0.75
        && 0.0 <= gap && gap <= 2.0 * caption.height
}

fn duplicate_child_caption(plan: &GeometricPlan, context: &GeometricContext<'_>, target: NodeId) -> Option<NodeId> {
    let node = context.projection.node(target)?;
    let atoms = context.shapes?;
    if !matches!(role(node), "button" | "link")
        || node.field("capabilities").and_then(|caps| caps.get("click")).and_then(Value::as_str) != Some("available")
    {
        return None;
    }
    let path = contained_caption_path(plan, context, target)?;
    let child = *path.last()?;
    if context.facts.is_some() {
        let boundary = local_boundary(plan, context, target).and_then(|id| native_record(context, id)).map(|(token, _)| token);
        for reference in [target, child] {
            let Some((_, native)) = native_record(context, reference) else { continue; };
            if native.get("relations").and_then(Value::as_map).is_some_and(|relations| relations.iter().any(|(_, relation)| {
                let targets = seq(relation.get("targets"));
                relation.get("kind").and_then(Value::as_str) == Some("window") && !targets.is_empty()
                    && (targets.len() != 1 || boundary.is_none() || targets[0].as_str() != boundary)
            })) {
                return None;
            }
        }
    }
    let caption = field_text(node, "name").filter(|caption| !caption.is_empty())?;
    let original = context.projection.node(child)?;
    if atoms.get(&child)?.single_text(original) != Some(caption) { return None; }
    Some(child)
}

/// Establish a local visual unit, without deciding which of its sources may
/// be omitted. An empty offscreen text can be a member of the native branch
/// but supplies no location evidence. Only the visible face anchors the unit.
fn contained_parts(
    plan: &GeometricPlan, context: &GeometricContext<'_>, target: NodeId,
) -> Option<NodeId> {
    let owner = context.projection.node(target)?;
    if !matches!(role(owner), "button" | "menuButton" | "popUpButton" | "link" | "radioButton" | "checkBox" | "switch")
        || owner.children.is_empty() || owner.native_children != owner.children
        || !plan.same_scope(&owner.children, context)
    { return None; }
    if let [id] = owner.children.as_slice() {
        // A repeated caption can be the only inner source. Leave ordinary
        // single visual labels to the relation path (including its checks).
        if field_text(owner, "visualLabelRef").is_some()
            || context.projection.node(*id)?.field("textReadOnly") != Some(&Value::Bool(true))
        { return None; }
    }
    let bounds = context.geometry.get(&target)?;
    let shapes = context.shapes?;
    let explicit = field_text(owner, "visualLabelRef");
    let title = field_text(owner, "name")?;
    let mut label = None;
    for &id in &owner.children {
        let child = context.projection.node(id)?;
        let shape = shapes.get(&id)?;
        let evidence = plan.evidence.get(&id)?;
        if role(child) != "staticText" || !child.native_children.is_empty() || !child.children.is_empty()
            || child.parent != Some(target) || !exact_parent(plan, id, target)
            || plan.projected_parents.get(&id) != Some(&target) || evidence.incomplete || evidence.boundary
            || shape.declarations || shape.multiline || shape.partial
        { return None; }
        if evidence.hidden {
            if child.field("offscreen") != Some(&Value::Bool(true)) { return None; }
            continue;
        }
        if !bounds.contains(context.geometry.get(&id)?) { return None; }
        let matches = match explicit {
            Some(reference) => child.reference == reference,
            None => shape.single_text(child) == Some(title),
        };
        // Two plausible faces can represent e.g. the before/after values.
        if matches && label.replace(id).is_some() { return None; }
    }
    label
}

fn unit_order(plan: &GeometricPlan, context: &GeometricContext<'_>, children: Vec<BlockId>, target: NodeId) -> Vec<BlockId> {
    let owners = owners(plan, &children);
    if children.len() < 2 || owners.keys().any(|id| ordered_ancestry(plan, context, *id, true, true))
    {
        return children;
    }
    let mut canonical = children.clone();
    canonical.sort_by(|a, b| (Some(a) != owners.get(&target)).cmp(&(Some(b) != owners.get(&target))).then_with(|| {
        let key = |id| plan.block(id).map(|block| block.key.as_str());
        key(*a).cmp(&key(*b))
    }));
    canonical
}

pub(super) fn compose_control_units(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    if !plan.enabled { return Ok(()); }
    let mut labels = HashMap::new();
    let mut users = HashMap::<_, usize>::new();
    for &target in &plan.target_refs {
        let node = context.projection.node(target).ok_or(GeometryError::Invalid("control unit target"))?;
        let parts = contained_parts(plan, context, target);
        let label = parts.or_else(|| {
            match field_text(node, "visualLabelRef") {
                Some(reference) => context.projection.by_reference(reference).map(|label| label.id),
                None => duplicate_child_caption(plan, context, target),
            }
        });
        if let Some(label) = label {
            labels.insert(target, (label, parts.is_some()));
            *users.entry(label).or_default() += 1;
        }
    }
    let mut used = HashSet::new();
    let mut index = MemberIndex::default();
    for target in plan.target_refs.clone() {
        let Some(&(label, measured_parts)) = labels.get(&target) else { continue; };
        if users[&label] != 1 || used.contains(&target) || used.contains(&label)
            || !same_visual_control(plan, context, target, label, measured_parts)
        {
            continue;
        }
        let mut refs = vec![target, label];
        if measured_parts {
            let owner = context.projection.node(target).ok_or(GeometryError::Invalid("control owner"))?;
            refs.extend(owner.children.iter().copied().filter(|&id| id != label));
            if refs.iter().skip(2).any(|id| used.contains(id) || users.contains_key(id)) { continue; }
        }
        let Some(span) = index.span(plan, context, &refs) else { continue; };
        if plan.block(span.parent).ok_or(GeometryError::MissingBlock(span.parent))?.kind == "field" { continue; }
        let children = unit_order(plan, context, span.children, target);
        let key = block_key(plan, "control-unit", span.parent, &children)?;
        let mut block = Block::new(key, "field", None, children);
        block.layout = "fields";
        block.origin = "visual";
        block.label_ref = Some(label);
        block.field_target_ref = Some(target);
        block.member_roles = vec![(target, "control"), (label, "label")];
        block.member_roles.extend(block.children.iter().flat_map(|child| plan.block_sources(*child))
            .filter(|id| *id != target && *id != label).map(|id| (id, "content")));
        block.visual_unit = true;
        let key = plan.insert(block);
        index.reserve(span.parent, span.start, span.stop, key, plan);
        used.extend(refs);
        let node = context.projection.node(target).ok_or(GeometryError::Invalid("control unit target"))?;
        plan.decisions.push(format!("geometric-control-unit:{}", node.reference));
    }
    index.apply(plan, context)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        geometry::{Box, Geometry},
        projection::{Projection, ProjectionOptions},
        wire::decode_json,
    };

    fn projection(source: &str, count: usize) -> Projection {
        let aliases = (0..count).map(|id| (id.to_string(), NodeId(id))).collect();
        Projection::prepare(decode_json(source.as_bytes()).unwrap(), &aliases, ProjectionOptions::default()).unwrap()
    }

    #[test]
    fn visual_unit_keeps_caption_reference_and_canonicalizes_only_unordered_siblings() {
        let projection = projection(r#"{"ref":"0","role":"window","children":[
            {"ref":"1","role":"staticText","name":"Enable","children":[]},
            {"ref":"2","role":"checkBox","visualLabelRef":"1","children":[]}] }"#, 3);
        let geometry = Geometry::from_iter([
            (NodeId(1), Box { space: "screen".to_owned(), x: 12.0, y: 2.0, width: 20.0, height: 12.0 }),
            (NodeId(2), Box { space: "screen".to_owned(), x: 0.0, y: 0.0, width: 50.0, height: 18.0 }),
        ]);
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        compose_control_units(&mut plan, &context).unwrap();
        let parent = plan.block(plan.roots[0]).unwrap();
        let [unit] = parent.children.as_slice() else { panic!("one complete visual unit") };
        let unit = plan.block(*unit).unwrap();
        assert!(unit.visual_unit);
        assert_eq!(unit.field_target_ref, Some(NodeId(2)));
        assert_eq!(unit.label_ref, Some(NodeId(1)));
        assert_eq!(unit.children, [plan.source_block(NodeId(2)).unwrap(), plan.source_block(NodeId(1)).unwrap()]);
        assert_eq!(unit.member_roles, [(NodeId(2), "control"), (NodeId(1), "label")]);
    }

    #[test]
    fn frontier_lifts_coextensive_wrappers_without_removing_their_actions() {
        let projection = projection(r#"{"ref":"0","role":"window","children":[
          {"ref":"1","role":"group","name":"Content container","capabilities":{"focus":"available"},
           "actions":[{"name":"AXShowMenu"}],"children":[
             {"ref":"2","role":"group","name":"Client container","children":[
               {"ref":"3","role":"group","name":"Main pane","children":[
                 {"ref":"4","role":"button","name":"Run","children":[]},
                 {"ref":"5","role":"button","name":"Cancel","children":[]}]}]}]}]}"#, 6);
        let geometry = Geometry::from_iter([
            (0, 0.0, 0.0, 300.0, 200.0),
            (1, 0.0, 0.0, 300.0, 200.0),
            (2, 0.0, 0.0, 300.0, 200.0),
            (3, 10.0, 10.0, 160.0, 150.0),
            (4, 20.0, 30.0, 70.0, 30.0),
            (5, 20.0, 70.0, 70.0, 30.0),
        ].map(|(id, x, y, width, height)| (
            NodeId(id), Box { space: "screen".to_owned(), x, y, width, height },
        )));
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        let ids: Vec<_> = (0..6).map(|id| plan.source_block(NodeId(id)).unwrap()).collect();
        expand_transparent_frontier(&mut plan, &context).unwrap();
        assert_eq!(plan.block(ids[0]).unwrap().children[0], ids[3]);
        assert_eq!(plan.block(ids[3]).unwrap().children, [ids[4], ids[5]]);
        assert_eq!(plan.block(ids[1]).unwrap().layout, "source-only");
        assert_eq!(plan.block(ids[2]).unwrap().layout, "source-only");
        assert!(truth(projection.node(NodeId(1)).unwrap().field("actions")));
        assert_eq!(plan.validate_sources().unwrap().len(), 6);
    }

    #[test]
    fn frontier_uses_unary_structure_when_geometry_is_missing() {
        let projection = projection(r#"{"ref":"0","role":"window","children":[
          {"ref":"1","role":"group","capabilities":{"click":"unavailable","focus":"unavailable",
          "typeText":"unavailable","replaceText":"unavailable"},"actions":[],"children":[
            {"ref":"2","role":"button","name":"Run","children":[]}]},
          {"ref":"3","role":"group","capabilities":{"click":"unavailable"},"actions":[],"children":[
            {"ref":"4","role":"button","name":"Cancel","children":[]}]}] }"#, 5);
        let geometry = Geometry::new();
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        let ids: Vec<_> = (0..5).map(|id| plan.source_block(NodeId(id)).unwrap()).collect();
        expand_transparent_frontier(&mut plan, &context).unwrap();
        assert_eq!(plan.block(ids[0]).unwrap().children, [ids[2], ids[4], ids[1], ids[3]]);
        let retained = plan.block(ids[1]).unwrap();
        assert_eq!(retained.primary_ref, Some(NodeId(1)));
        assert_eq!(retained.layout, "source-only");
        assert!(retained.children.is_empty());
        assert_eq!(plan.block(ids[3]).unwrap().layout, "source-only");
        assert!(plan.block(ids[3]).unwrap().children.is_empty());
    }
}
