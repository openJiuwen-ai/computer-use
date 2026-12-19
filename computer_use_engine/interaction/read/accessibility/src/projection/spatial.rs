// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Geometry-assisted organization of an already scoped projection.

use std::cmp::Ordering;
use std::collections::{HashMap, HashSet};

use crate::geometry::{Box, Geometry};

use super::{field, put, truthy, CompressionEvidence, Fields, NodeId, Projection, ProjectionError, ProjectionNode, Result, Value};

mod association;
mod rows;
pub(crate) use association::referenceable_caption;
pub(crate) use rows::atomic_rows;
#[cfg(test)]
mod tests;

const REGIONS: &[&str] = &["group", "webArea", "document", "scrollArea", "window", "splitGroup"];
const FORM_FIELDS: &[&str] = &["textField", "textArea", "comboBox", "popUpButton", "checkBox", "radioButton", "switch"];
pub(super) const COLLECTIONS: &[&str] = &["list", "outline", "table", "row", "cell", "column"];
const TABLE_FIELDS: &[&str] = &[
    "rowRange", "columnRange", "rowCount", "columnCount", "index", "cellPosition", "selectedChildCount",
    "cellRow", "cellColumn", "cellRowSpan", "cellColumnSpan",
];

fn role(fields: &Fields) -> &str {
    field(fields, "role").and_then(Value::as_str).unwrap_or("")
}

fn any(fields: &Fields, names: &[&str]) -> bool {
    names.iter().any(|name| field(fields, name).is_some_and(truthy))
}

pub(crate) fn hidden(fields: &Fields) -> bool {
    matches!(field(fields, "visible"), Some(Value::Bool(false)))
        || matches!(field(fields, "showing"), Some(Value::Bool(false)))
        || matches!(field(fields, "offscreen"), Some(Value::Bool(true)))
}

fn incomplete_children(fields: &Fields, children: &[NodeId]) -> Result<bool> {
    if ["partialReason", "nextChildOffset", "childrenStart", "childrenEnd"]
        .iter().any(|name| field(fields, name).is_some())
        || any(fields, &["childOmissions"])
    {
        return Ok(true);
    }
    let Some(total) = field(fields, "childCount") else { return Ok(false) };
    let count = |value: &Value| match value {
        Value::Int(value) => Ok(*value),
        Value::Bool(value) => Ok(i64::from(*value)),
        _ => Err(ProjectionError::Invalid("spatial child coverage must use integer counts")),
    };
    let observed = field(fields, "childrenRead").map(count).transpose()?.unwrap_or(children.len() as i64);
    Ok(observed < count(total)?)
}

fn complete_visible(fields: &Fields, children: &[NodeId]) -> Result<bool> {
    Ok(!hidden(fields) && !incomplete_children(fields, children)?)
}

fn available_region(node: &ProjectionNode) -> Result<bool> {
    let fields = &node.fields;
    Ok(REGIONS.contains(&role(fields))
        && complete_visible(fields, &node.children)?
        && !any(fields, &["modal"])
        && !matches!(field(fields, "subrole").and_then(Value::as_str), Some("dialog" | "systemDialog")))
}

pub(super) fn logical_structure(fields: &Fields) -> bool {
    field(fields, "disclosureLevel").is_some() || structural_membership(fields)
}

fn structural_membership(fields: &Fields) -> bool {
    let role = role(fields);
    COLLECTIONS.contains(&role)
        || matches!(role, "menu" | "menuBar" | "menuItem" | "menuBarItem")
        || TABLE_FIELDS.iter().chain(["disclosedBy", "incompleteDisclosureRelation"].iter())
            .any(|name| field(fields, name).is_some())
}

impl ProjectionNode {
    pub(crate) fn only_root_level(&self) -> bool {
        field(&self.native_fields, "disclosureLevel") == Some(&Value::Int(0))
            && !structural_membership(&self.native_fields)
    }
}

fn visible_source_path(projection: &Projection, id: NodeId) -> Result<bool> {
    projection.anchor(id).map(|a| a.visible_path).ok_or(ProjectionError::Invalid("unknown spatial source"))
}

fn blocking(node: &ProjectionNode) -> Result<Vec<&str>> {
    let Some(value) = node.field("blockedBy") else { return Ok(Vec::new()) };
    let values = value.as_seq().ok_or(ProjectionError::Invalid("spatial blocking path must be ordered"))?;
    values.iter().map(|value| {
        value.as_str().ok_or(ProjectionError::Invalid("spatial blocking reference must be text"))
    }).collect()
}

fn same_blocking(left: &ProjectionNode, right: &ProjectionNode) -> Result<bool> {
    Ok(blocking(left)? == blocking(right)?)
}

// A platform may expose a full-window view around only one of two panes.
// While the native path is intact, find the first real pane on that arm.
// Only a branching parent calls this function, and each walk ends at the
// next branch. No descendant is promoted or rebound by this inspection.
fn pane_source(
    projection: &Projection, parent: &ProjectionNode, mut id: NodeId, geometry: &Geometry,
    evidence: &CompressionEvidence,
) -> Result<NodeId> {
    let Some(viewport) = geometry.get(&parent.id) else { return Ok(id) };
    loop {
        let group = projection.display_node(id)?;
        let [child] = group.children.as_slice() else { break };
        if role(&group.fields) != "group" || group.scope != parent.scope { break; }
        let transparent_bounds = match geometry.get(&id) {
            Some(area) => area == viewport,
            None => evidence.spatial.get(id.0).is_some_and(|report| {
                report.shape == crate::geometry::Shape::Missing && !report.excluded()
            }),
        };
        if !transparent_bounds || !same_blocking(parent, group)?
            || !evidence.reports.get(id.0).is_some_and(|report| report.passive())
            || projection.keep(id) || projection.options.focused == Some(id)
            || evidence.semantic_regions.contains(&id) || evidence.incomplete_children.contains(&id)
            || evidence.contested_sources.contains(&id) || evidence.independent_endpoints.contains(&id)
            || !super::rules::anonymous(group, false)?
        {
            break;
        }
        projection.work.count(projection.root, "region_wrapper_visits", 1);
        id = *child;
    }
    Ok(id)
}

fn parallel_regions(
    projection: &Projection, id: NodeId, geometry: &Geometry, native: Option<&CompressionEvidence>,
) -> Result<Vec<NodeId>> {
    let parent = projection.display_node(id)?;
    if parent.children.len() < 2 || !available_region(parent)? || !visible_source_path(projection, id)?
        || projection.anchor(id).is_some_and(|anchor| anchor.in_collection)
    {
        return Ok(Vec::new());
    }
    let mut regions = Vec::new();
    let mut dividers = Vec::new();
    let mut space = None;
    let mut partition = None;
    for &child_id in &parent.children {
        let child_id = match native {
            Some(evidence) => pane_source(projection, parent, child_id, geometry, evidence)?,
            None => child_id,
        };
        let child = projection.display_node(child_id)?;
        if child.scope != parent.scope || !same_blocking(parent, child)?
            || !complete_visible(&child.fields, &child.children)? || !visible_source_path(projection, child_id)?
        {
            return Ok(Vec::new());
        }
        let Some(box_) = geometry.get(&child_id) else { return Ok(Vec::new()) };
        if available_region(child)? && !child.children.is_empty() {
            regions.push((child_id, box_));
        } else if matches!(role(&child.fields), "separator" | "growArea") {
            dividers.push((child_id, box_));
        } else {
            return Ok(Vec::new());
        }
        if let Some(space) = space {
            if space != &box_.space {
                return Ok(Vec::new());
            }
        } else {
            space = Some(&box_.space);
        }
        let Some(source) = projection.source_partition(id, child_id) else { return Ok(Vec::new()) };
        if let Some(partition) = &partition {
            if *partition != source {
                return Ok(Vec::new());
            }
        } else {
            partition = Some(source);
        }
    }
    if !matches!(regions.len(), 2 | 3) {
        return Ok(Vec::new());
    }
    regions.sort_by(|(_, left), (_, right)| left.x.partial_cmp(&right.x).unwrap_or(Ordering::Equal));
    if regions.windows(2).any(|pair| pair[0].1.right() > pair[1].1.x || pair[0].1.vertical_overlap(pair[1].1) < 0.75) {
        return Ok(Vec::new());
    }
    if geometry.get(&id).is_some_and(|parent| {
        regions.iter().chain(&dividers).any(|(_, child)| !parent.contains(child))
    }) {
        return Ok(Vec::new());
    }
    for (_, divider) in dividers {
        if !regions.windows(2).any(|pair| {
            let (left, right) = (pair[0].1, pair[1].1);
            left.right() <= divider.x && divider.right() <= right.x
                && divider.width <= left.width.min(right.width) * 0.08
                && divider.vertical_overlap(left) >= 0.75 && divider.vertical_overlap(right) >= 0.75
        }) {
            return Ok(Vec::new());
        }
    }
    Ok(regions.into_iter().map(|(id, _)| id).collect())
}

fn annotate(projection: &mut Projection, id: NodeId, name: &str, value: Value) -> Result<()> {
    put(&mut projection.node_mut(id)?.fields, name, value);
    Ok(())
}

fn add_context(projection: &mut Projection, id: NodeId, values: &[Value]) -> Result<()> {
    let node = projection.node_mut(id)?;
    let prior = node.field("_contextRefs").and_then(Value::as_seq).unwrap_or_default();
    let mut contexts = Vec::new();
    for value in prior.iter().chain(values) {
        if !contexts.contains(value) {
            contexts.push(value.clone());
        }
    }
    put(&mut node.fields, "_contextRefs", Value::Seq(contexts));
    Ok(())
}

fn reference(projection: &Projection, id: NodeId) -> Result<Value> {
    Ok(Value::text(projection.display_node(id)?.reference.clone()))
}

fn event(
    projection: &mut Projection,
    source: NodeId,
    kind: &str,
    fields: impl IntoIterator<Item = (&'static str, Value)>,
) -> Result<()> {
    let mut change = vec![
        ("sourceRef".to_owned(), reference(projection, source)?),
        ("kind".to_owned(), Value::text(kind.to_owned())),
    ];
    change.extend(fields.into_iter().map(|(name, value)| (name.to_owned(), value)));
    projection.changes.push(Value::Map(change));
    Ok(())
}

fn describe_regions(projection: &mut Projection, geometry: &Geometry, native: Option<&CompressionEvidence>) -> Result<()> {
    for parent in projection.visible_order()? {
        let ordered = parallel_regions(projection, parent, geometry, native)?;
        for (index, &child) in ordered.iter().enumerate() {
            if native.is_some() {
                projection.sources.anchors[projection.indexes[&child]].boundary = true;
            }
            if native.is_some() && !any(&projection.display_node(child)?.fields, &["preserveGroup"]) {
                annotate(projection, child, "preserveGroup", Value::Bool(true))?;
                let sources = ordered.iter().map(|&id| reference(projection, id)).collect::<Result<Vec<_>>>()?;
                event(projection, child, "spatial-region", [("geometrySources", Value::Seq(sources))])?;
            }
            if !any(&projection.display_node(child)?.fields, &["name", "description", "spatialPosition"]) {
                let position = if index == 0 { "left" } else if index == ordered.len() - 1 { "right" } else { "middle" };
                let position = Value::text(position.to_owned());
                annotate(projection, child, "spatialPosition", position.clone())?;
                event(projection, child, "spatial-position", [("position", position)])?;
            }
        }
    }
    Ok(())
}

pub(super) fn protect_regions(
    projection: &mut Projection, geometry: &Geometry, evidence: &CompressionEvidence,
) -> Result<()> {
    if projection.options.compact {
        describe_regions(projection, geometry, Some(evidence))?;
    }
    Ok(())
}

fn contained_caption(role: &str) -> bool {
    FORM_FIELDS.contains(&role) || matches!(role, "button" | "menuButton" | "link")
}

fn tight_containment(parent: &Box, child: &Box) -> bool {
    parent.contains(child) && child.width >= parent.width * 0.8 && child.height >= parent.height * 0.8
        && (child.x - parent.x).max(child.y - parent.y)
            .max(parent.right() - child.right()).max(parent.bottom() - child.bottom())
            <= child.width.min(child.height) / 4.0
}

fn mark_visual_chains(projection: &mut Projection, geometry: &Geometry) -> Result<()> {
    let protected = ["layoutGroups", "spatialPosition", "blockedBy", "modal"];
    for id in projection.visible_order()? {
        let parent = projection.display_node(id)?;
        let [child_id] = parent.children.as_slice() else { continue };
        if role(&parent.fields) != "group" || parent.native_children.len() != 1
            || any(&parent.fields, &protected)
            || !complete_visible(&parent.fields, &parent.children)? || !visible_source_path(projection, id)?
        {
            continue;
        }
        let child = projection.display_node(*child_id)?;
        let child_role = role(&child.fields);
        if (child_role != "group" && !contained_caption(child_role)) || any(&child.fields, &protected)
            || !complete_visible(&child.fields, &child.children)? || !visible_source_path(projection, *child_id)?
            || parent.scope != child.scope
        {
            continue;
        }
        let (Some(outer), Some(inner)) = (geometry.get(&id), geometry.get(child_id)) else { continue };
        if tight_containment(outer, inner) {
            let child_ref = reference(projection, *child_id)?;
            annotate(projection, id, "visualChainChild", child_ref.clone())?;
            event(projection, id, "visual-chain", [("childRef", child_ref)])?;
        }
    }
    Ok(())
}

pub(super) fn organize(projection: &mut Projection, geometry: &Geometry, evidence: &CompressionEvidence) -> Result<()> {
    projection.run_rule("associate_spatial_labels", |projection| association::associate_labels(projection, geometry, evidence))?;
    if !projection.options.defer_visual_composition {
        projection.run_rule("group_spatial_rows", |projection| rows::group_rows(projection, geometry))?;
        projection.run_rule("describe_spatial_regions", |projection| describe_regions(projection, geometry, None))?;
        projection.run_rule("mark_visual_chains", |projection| mark_visual_chains(projection, geometry))?;
    }
    Ok(())
}

pub(super) fn numbering_order(projection: &Projection, geometry: &Geometry) -> Result<Vec<NodeId>> {
    let mut pending: Vec<_> = projection.roots.iter().rev().copied().collect();
    let mut output = Vec::with_capacity(projection.display_order.len());
    while let Some(id) = pending.pop() {
        if projection.numbering_captions.contains(&id) { continue; }
        output.push(id);
        let children = &projection.display_node(id)?.children;
        let filtered;
        let visible = if children.len() >= 4 && !projection.numbering_captions.is_empty() {
            filtered = children.iter().copied().filter(|id| !projection.numbering_captions.contains(id)).collect::<Vec<_>>();
            &filtered
        } else { children };
        let groups = rows::ordered_groups(projection, id, visible, geometry)?;
        if groups.is_empty() {
            pending.extend(visible.iter().rev().copied());
        } else {
            pending.extend(groups.into_iter().flatten().rev());
        }
    }
    Ok(output)
}
