// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Source membership is independent of the set of printed targets. Edges
//! carry native identities and never point through an adopted display name.

use std::collections::{HashMap, HashSet};
use std::num::NonZeroUsize;

use super::{field, rules, CompressionEvidence, Geometry, NodeId, Projection, ProjectionError, Result, Value};

mod flow;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) enum Position {
    #[default]
    Unknown,
    Inside,
    SameRow,
    Stacked,
    Separate,
    Incomparable,
}

impl Position {
    pub(crate) fn name(self) -> &'static str {
        match self {
            Self::Unknown => "unknown",
            Self::Inside => "inside",
            Self::SameRow => "same-row",
            Self::Stacked => "stacked",
            Self::Separate => "separate",
            Self::Incomparable => "incomparable",
        }
    }

    fn between(label: NodeId, target: NodeId, geometry: &Geometry) -> Self {
        let (Some(left), Some(right)) = (geometry.get(&label), geometry.get(&target)) else {
            return Self::Unknown;
        };
        if !left.comparable(right) { Self::Incomparable }
        else if right.contains(left) { Self::Inside }
        else if left.vertical_overlap(right) >= 0.5 { Self::SameRow }
        else { Self::Separate }
    }

    /// A wrapped title above its control is still in the same unit when
    /// their own two-child row contains the complete stack. Wide gaps,
    /// missing bounds and overlap with another row cannot establish this.
    fn stacked(label: NodeId, target: NodeId, parent: NodeId, geometry: &Geometry) -> bool {
        let (Some(top), Some(bottom), Some(row)) =
            (geometry.get(&label), geometry.get(&target), geometry.get(&parent)) else { return false };
        row.contains(top) && row.contains(bottom) && top.horizontal_overlap(bottom) >= 0.5
            && (0.0..=top.height.min(bottom.height)).contains(&(bottom.y - top.bottom()))
    }
}

#[derive(Debug, Clone)]
pub(crate) struct LabelEdge {
    pub(crate) label: NodeId,
    pub(crate) target: NodeId,
    pub(crate) from_title: bool,
    pub(crate) from_label: bool,
    pub(crate) complete: bool,
    pub(crate) local: bool,
    pub(crate) same_region: bool,
    pub(crate) position: Position,
}

#[derive(Debug, Clone, Default)]
pub(crate) struct LabelRelations {
    pub(crate) edges: Vec<LabelEdge>,
    pub(crate) by_target: HashMap<NodeId, Vec<NodeId>>,
    pub(crate) by_label: HashMap<NodeId, Vec<NodeId>>,
    pub(crate) external: HashSet<NodeId>,
    pub(crate) groups: Vec<(NodeId, NodeId)>,
    pub(crate) order: Vec<NodeId>,
    pub(crate) separate: HashSet<NodeId>,
}

impl LabelRelations {
    pub(crate) fn exclusive(&self, label: NodeId, target: NodeId) -> bool {
        !self.external.contains(&label)
            && self.by_label.get(&label).is_some_and(|ids| ids.as_slice() == [target])
    }

    pub(crate) fn linked(&self, id: NodeId) -> bool {
        self.external.contains(&id) || self.by_label.contains_key(&id)
    }

    fn collect(projection: &Projection) -> Result<Self> {
        let mut graph = Self::default();
        let mut pairs: HashMap<(NodeId, NodeId), usize> = HashMap::new();
        let mut insert = |label: NodeId, target: NodeId, title: bool| -> Result<()> {
            let index = pairs.entry((label, target)).or_insert(graph.edges.len());
            if *index == graph.edges.len() {
                let source = projection.display_node(label)?;
                let owner = projection.display_node(target)?;
                let local = source.scope == owner.scope && label != target
                    && !matches!(rules::role(owner), "staticText" | "application" | "window" | "sheet" | "menuBar");
                let complete = !rules::truth(source, "incompleteLabelRelation")
                    && !rules::truth(owner, "incompleteLabelRelation");
                graph.edges.push(LabelEdge {
                    label, target, local, complete, from_title: false, from_label: false,
                    same_region: false, position: Position::Unknown,
                });
                let targets = graph.by_label.entry(label).or_default();
                if targets.is_empty() { graph.order.push(label); }
                targets.push(target);
            }
            let edge = &mut graph.edges[*index];
            if title { edge.from_title = true; } else { edge.from_label = true; }
            Ok(())
        };
        for &id in &projection.display_order {
            let node = projection.display_node(id)?;
            if rules::role(node) == "staticText" {
                if let Some(values) = node.field("labelTargets") {
                    for target in values.as_seq().ok_or(ProjectionError::Invalid("label targets must be ordered"))? {
                        let reference = target.as_str().ok_or(ProjectionError::Invalid("label target must be text"))?;
                        if let Some(owner) = projection.by_reference(reference).filter(|n| !n.fields.is_empty()) {
                            insert(id, owner.id, false)?;
                        } else {
                            graph.external.insert(id);
                        }
                    }
                }
            }
            if let Some(title) = node.field("titleRef").and_then(Value::as_str) {
                let Some(label) = projection.by_reference(title).filter(|label| !label.fields.is_empty()) else { continue };
                if rules::role(label) == "staticText" {
                    insert(label.id, id, true)?;
                } else if rules::role(label) == "group" && label.id != id && label.scope == node.scope {
                    graph.groups.push((label.id, id));
                }
            }
        }
        // Use the first appearance of each label, not map iteration order.
        for &label in &graph.order {
            for &target in &graph.by_label[&label] {
                let edge = &graph.edges[pairs[&(label, target)]];
                if edge.local { graph.by_target.entry(target).or_default().push(label); }
            }
        }
        Ok(graph)
    }
}

/// One small record per native occurrence. The source node owns the text,
/// parent, children and scope. The capture owns the actual rectangle.
#[derive(Debug, Clone, Copy)]
pub(crate) struct Anchor {
    pub(crate) region: NodeId,
    pub(crate) boundary: bool,
    pub(crate) positional: bool,
    pub(crate) independent: bool,
    pub(crate) text: bool,
    pub(crate) visible_path: bool,
    pub(crate) in_collection: bool,
    pub(crate) in_structure: bool,
    pub(crate) document_flow: bool,
    pub(crate) fills_parent: bool,
    // One-based slots reuse the anchor's existing two words of storage.
    pub(super) fold_index: Option<NonZeroUsize>,
    pub(super) elision_index: Option<NonZeroUsize>,
    pub(crate) caption: bool,
    last: usize,
    branch: usize,
    blocked: Option<usize>,
}

/// The native group may be anonymous, or its region may get spliced.
/// Preserve two witnesses on the original edges. The final block still
/// has to own both in the same scope before it can print a position.
#[derive(Debug, Clone, Copy)]
pub(crate) struct CommandBand {
    pub(crate) side: &'static str,
    pub(crate) ends: [NodeId; 2],
}

fn command_band(projection: &Projection, geometry: &Geometry, owner: NodeId, region: NodeId) -> Option<CommandBand> {
    let node = projection.node(owner)?;
    if owner == region || node.native_children.len() < 2 || rules::role(node) != "group" { return None; }
    let area = projection.node(region)?;
    if node.scope != area.scope || !rules::same_blocking(node, area) { return None; }
    let area = geometry.get(&region)?;
    let band = geometry.get(&owner)?;
    if !area.contains(band) || band.width < 0.8 * area.width || band.width < 4.0 * band.height
        || !(0.015..=0.18).contains(&(band.height / area.height))
    { return None; }
    let side = if band.y - area.y <= 0.15 * band.height { "top" }
        else if area.bottom() - band.bottom() <= 0.15 * band.height { "bottom" }
        else { return None; };
    let mut left = (band.right(), owner);
    let mut right = (band.x, owner);
    for &id in &node.native_children {
        let Some(child) = projection.node(id) else { continue };
        if !matches!(rules::role(child), "button" | "link" | "menuButton" | "popUpButton" | "radioButton" | "checkBox")
            || child.parent != Some(owner) || !projection.anchor(id).is_some_and(|a| a.visible_path)
        { continue; }
        let Some(rect) = geometry.get(&id) else { continue };
        let (x, y) = rect.center();
        if !band.contains(rect) || rect.height < 0.35 * band.height || (y - band.center().1).abs() > 0.2 * band.height {
            continue;
        }
        if x < left.0 { left = (x, id); }
        if x > right.0 { right = (x, id); }
    }
    (right.0 - left.0 >= 0.6 * band.width).then_some(CommandBand { side, ends: [left.1, right.1] })
}

#[derive(Debug, Default, Clone)]
pub(crate) struct SourceLayout {
    pub(crate) labels: LabelRelations,
    pub(crate) anchors: Vec<Anchor>,
    pub(crate) bands: HashMap<NodeId, CommandBand>,
    pub(crate) segments: std::sync::Arc<crate::geometry::HorizontalSegments>,
    pub(crate) native: Option<std::sync::Arc<crate::geometric::SourceRelations>>,
}

impl SourceLayout {
    pub(crate) fn capture(projection: &Projection) -> Result<Self> {
        let labels = LabelRelations::collect(projection)?;
        let mut anchors: Vec<Anchor> = Vec::with_capacity(projection.source_order.len());
        for (index, &id) in projection.source_order.iter().enumerate() {
            let node = projection.node(id).ok_or(ProjectionError::Invalid("source layout member"))?;
            let fields = &node.native_fields;
            let role = field(fields, "role").and_then(Value::as_str);
            let collection = role.is_some_and(|role| super::spatial::COLLECTIONS.contains(&role));
            let boundary = collection || matches!(role, Some("window" | "sheet" | "menu" | "menuBar" | "toolbar"
                | "scrollArea" | "webArea" | "document")) || rules::truth(node, "modal");
            let parent = node.parent.and_then(|parent| projection.indexes.get(&parent)).map(|index| anchors[*index]);
            let region = if boundary { id } else { parent.map_or(node.scope, |p| p.region) };
            let visible = !super::spatial::hidden(fields);
            let incomplete = rules::incomplete_fields(fields, node.native_children.len()).unwrap_or(true);
            anchors.push(Anchor {
                region, boundary,
                positional: false,
                fills_parent: false,
                fold_index: None,
                elision_index: None,
                caption: matches!(role, Some("staticText" | "heading")) && node.native_children.is_empty()
                    && ["name", "description", "value"].iter().any(|name| {
                        field(fields, name).and_then(Value::as_str).is_some_and(|s| !s.trim().is_empty())
                    }),
                // A partial action descriptor still owns its source. Analysis
                // must not require additional fields from a provider.
                independent: rules::independent_actions(node).unwrap_or(true) || rules::truth(node, "focused")
                    || projection.options.focused == Some(id),
                text: matches!(role, Some("staticText" | "heading")) || !node.text_sources.is_empty(),
                visible_path: visible && parent.is_none_or(|p| p.visible_path),
                in_collection: collection || parent.is_some_and(|p| p.in_collection),
                in_structure: super::spatial::logical_structure(fields) || parent.is_some_and(|p| p.in_structure),
                document_flow: false,
                last: index,
                branch: if node.native_children.len() > 1 { index } else { parent.map_or(0, |p| p.branch) },
                blocked: if incomplete || !visible { Some(index) } else { parent.and_then(|p| p.blocked) },
            });
        }
        // Source order is pre-order. Every subtree is a contiguous interval
        // even when its surviving display rows are later moved or split.
        for (index, node) in projection.nodes.iter().enumerate().rev() {
            if let Some(parent) = node.parent {
                let parent = projection.indexes[&parent];
                anchors[parent].last = anchors[parent].last.max(anchors[index].last);
            }
        }
        flow::index(projection, &mut anchors);
        Ok(Self { labels, anchors, ..Self::default() })
    }
}

impl Projection {
    pub(super) fn place_sources(&mut self, evidence: &CompressionEvidence, geometry: &Geometry) {
        self.sources.native = evidence.native.clone();
        self.sources.segments = std::sync::Arc::clone(&evidence.segments);
        let mut edges = self.sources.labels.edges.len();
        for (index, node) in self.nodes.iter().enumerate() {
            let anchor = &mut self.sources.anchors[index];
            anchor.independent |= evidence.reports.get(node.id.0).is_some_and(|report| report.interaction);
            anchor.positional = geometry.contains_key(&node.id);
            anchor.fills_parent = anchor.positional && node.parent.is_some_and(|parent| {
                geometry.get(&node.id) == geometry.get(&parent)
            });
            if evidence.semantic_regions.contains(&node.id) { anchor.boundary = true; }
            if anchor.boundary {
                anchor.region = node.id;
            } else if let Some(parent) = node.parent {
                self.sources.anchors[index].region = self.sources.anchors[self.indexes[&parent]].region;
            }
            let anchor = self.sources.anchors[index];
            if self.options.compact && self.options.defer_visual_composition && anchor.visible_path && anchor.positional {
                if node.native_children.len() >= 2 {
                    if let Some(band) = command_band(self, geometry, node.id, anchor.region) {
                        self.sources.bands.insert(node.id, band);
                    }
                } else if anchor.caption {
                    // An implicit repeated title can have a second visual
                    // location, even without a provider label relation.
                    // Missing geometry alone does not contradict ownership.
                    if let Some(parent) = node.parent.and_then(|id| self.node(id)) {
                        if matches!(rules::role(parent), "button" | "menuButton" | "link" | "popUpButton")
                            && geometry.get(&parent.id).zip(geometry.get(&node.id))
                                .is_some_and(|(control, label)| control.intersection_area(label) == 0.0)
                        { self.sources.labels.separate.insert(node.id); }
                    }
                }
            }
            edges += node.native_children.len();
        }
        let labels = &mut self.sources.labels;
        for edge in &mut labels.edges {
            edge.position = Position::between(edge.label, edge.target, geometry);
            let anchor = self.sources.anchors[self.indexes[&edge.label]];
            let receiver = self.sources.anchors[self.indexes[&edge.target]];
            edge.same_region = anchor.region == receiver.region;
            // Native membership proves the relationship. Geometry only
            // decides if the label also needs a separate display location.
            if edge.position == Position::Separate && edge.same_region && edge.local && edge.complete
                && edge.from_title && edge.from_label && anchor.blocked.is_none() && receiver.blocked.is_none()
                && labels.by_label[&edge.label].len() == 1 && labels.by_target[&edge.target].len() == 1
                && evidence.reports.get(edge.label.0).is_some_and(|report| report.passive())
            {
                let label = &self.nodes[self.indexes[&edge.label]];
                let owner = &self.nodes[self.indexes[&edge.target]];
                if let Some(parent) = label.parent.filter(|id| Some(*id) == owner.parent) {
                    let row = &self.nodes[self.indexes[&parent]];
                    if row.native_children.len() == 2 && matches!(rules::role(row), "group" | "row" | "cell")
                        && Position::stacked(edge.label, edge.target, parent, geometry)
                    {
                        edge.position = Position::Stacked;
                    }
                }
            }
            if !edge.complete || !edge.local || !edge.same_region
                || anchor.independent || evidence.contested_sources.contains(&edge.label)
                || matches!(edge.position, Position::Separate | Position::Incomparable)
            {
                labels.separate.insert(edge.label);
            }
        }
        self.work.count(self.root, "source_edges", edges);
        self.work.count(self.root, "source_visits", self.sources.anchors.len());
    }

    /// For a fixed ancestor, equality of native partitions is equivalent to
    /// equality of the innermost branching node on each unbroken path.
    pub(super) fn source_partition(&self, parent: NodeId, leaf: NodeId) -> Option<NodeId> {
        if parent == leaf { return Some(parent); }
        let index = *self.indexes.get(&parent)?;
        let child = *self.indexes.get(&leaf)?;
        if child <= index || child > self.sources.anchors[index].last { return None; }
        let path = self.anchor(self.nodes[child].parent?)?;
        if path.blocked.is_some_and(|at| at > index) { return None; }
        Some(self.source_order[index.max(path.branch)])
    }
}

impl Projection {
    pub(crate) fn anchor(&self, id: NodeId) -> Option<&Anchor> {
        self.sources.anchors.get(*self.indexes.get(&id)?)
    }

    pub(super) fn folded_owner(&self, id: NodeId) -> Option<NodeId> {
        self.folded_into.get(self.anchor(id)?.fold_index?.get() - 1).map(|&(_, owner)| owner)
    }

    pub(super) fn elision_index(&self, id: NodeId) -> Option<usize> {
        Some(self.anchor(id)?.elision_index?.get() - 1)
    }

    pub(crate) fn resolved_elision(&self, id: NodeId) -> Option<&[NodeId]> {
        self.elisions.get(self.elision_index(id)?)?.resolved()
    }
}
