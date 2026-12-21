// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Retain complete source blocks while organizing labelled fields.

use std::collections::{HashMap, HashSet};

use super::{
    alignment::{self, LayoutItem}, block_key, evidence::ReadingScope, field_text, ordered_ancestry, reading_scope, role, same_prefix,
    scopes, seq, synthetic_key, truth, Block, BlockId, GeometricContext, GeometricPlan, GeometryError, Result,
};
use crate::{
    numbering::NodeId, projection::{spatial::{atomic_rows, referenceable_caption}, ProjectionNode}, value::Value,
};

pub(super) fn classify_units(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    for reference in plan.target_refs.clone() {
        let node = context.projection.node(reference).ok_or(GeometryError::Invalid("missing projected unit"))?;
        let kind = match role(node) {
            "textField" | "textArea" | "comboBox" | "button" | "menuButton" | "link" | "checkBox" | "radioButton"
            | "switch" | "popUpButton" | "slider" | "incrementor" | "closeButton" | "minimizeButton" | "zoomButton"
                => "control",
            "row" => "record",
            "staticText" | "heading" | "image" => "content",
            _ => continue,
        };
        let id = plan.source_block(reference).ok_or(GeometryError::Invalid("missing source unit"))?;
        plan.block_mut(id).ok_or(GeometryError::MissingBlock(id))?.kind = kind;
    }
    Ok(())
}

pub(super) fn form_control(node: &ProjectionNode, related: bool) -> bool {
    let role = role(node);
    if matches!(role, "textField" | "textArea" | "comboBox" | "popUpButton" | "checkBox" | "radioButton" | "switch") {
        return true;
    }
    matches!(role, "menuButton" | "incrementor" | "slider") && (related
        || ["value", "controlValue", "valueDescription"].into_iter()
            .any(|name| node.field(name).is_some_and(|value| !matches!(value, Value::Null)))
        || role == "menuButton" && field_text(node, "description").is_some_and(|value| !value.trim().is_empty()))
}

fn caption(node: &ProjectionNode) -> bool {
    matches!(role(node), "staticText" | "heading" | "image")
        && ["name", "value", "description"].into_iter().any(|key| field_text(node, key).is_some_and(|value| !value.is_empty()))
}

#[derive(Clone, Copy, Eq, Hash, PartialEq)]
enum Endpoint<'a> {
    Native(NodeId),
    Detached(&'a str),
}

#[derive(Default)]
struct Members<'a> {
    members: HashMap<Endpoint<'a>, HashSet<Endpoint<'a>>>,
    users: HashMap<Endpoint<'a>, HashSet<Endpoint<'a>>>,
    uncertain: HashSet<Endpoint<'a>>,
}

impl<'a> Members<'a> {
    fn link(&mut self, target: Endpoint<'a>, member: Endpoint<'a>) {
        self.members.entry(target).or_default().insert(member);
        self.users.entry(member).or_default().insert(target);
    }

    fn single_user(&self, member: Endpoint<'a>, target: Endpoint<'a>) -> bool {
        self.users.get(&member).is_some_and(|users| users.len() == 1 && users.contains(&target))
    }
}

struct Membership {
    target: NodeId,
    label: Option<NodeId>,
    descriptions: Vec<NodeId>,
    origin: &'static str,
}

fn memberships(plan: &GeometricPlan, context: &GeometricContext<'_>) -> Vec<Membership> {
    let projection = context.projection;
    let positions: HashMap<_, _> = plan.target_refs.iter().enumerate().map(|(i, id)| (*id, i)).collect();
    let named: HashMap<_, _> = projection.source_order.iter().filter_map(|&id| {
        projection.node(id).map(|node| (node.reference.as_str(), Endpoint::Native(id)))
    }).collect();
    let named = |reference| named.get(reference).copied().unwrap_or(Endpoint::Detached(reference));
    let mut labels = Members::default();
    let mut descriptions = Members::default();
    let mut visual = Members::default();
    for &id in &plan.target_refs {
        let Some(node) = projection.node(id) else { continue; };
        let target = Endpoint::Native(id);
        if let Some(label) = field_text(node, "titleRef") { labels.link(target, named(label)); }
        let targets = seq(node.field("labelTargets")).iter().filter_map(Value::as_str).map(named);
        let uncertain = truth(node.field("incompleteLabelRelation"));
        if uncertain { labels.uncertain.insert(target); }
        for other in targets {
            labels.link(other, target);
            if uncertain { labels.uncertain.insert(other); }
        }
        if let Some(label) = field_text(node, "visualLabelRef") { visual.link(target, named(label)); }
    }
    for (index, relation) in plan.native.relations.iter().enumerate() {
        if !plan.native.relevant(index, context) { continue; }
        let members = match relation.kind.as_str() {
            "labelled_by" | "labels" => &mut labels,
            "described_by" | "describes" => &mut descriptions,
            _ => continue,
        };
        let inverse = matches!(relation.kind.as_str(), "labels" | "describes");
        let source = Endpoint::Native(relation.source);
        if (!relation.complete || !relation.confirmed) && !inverse { members.uncertain.insert(source); }
        for &endpoint in &relation.targets {
            let endpoint = Endpoint::Native(endpoint);
            let (target, member) = if inverse { (endpoint, source) } else { (source, endpoint) };
            members.link(target, member);
            if (!relation.complete || !relation.confirmed) && inverse { members.uncertain.insert(target); }
        }
    }
    plan.target_refs.iter().filter_map(|&id| {
        let target = Endpoint::Native(id);
        let node = projection.node(id)?;
        let native = labels.members.get(&target);
        let related = descriptions.members.get(&target);
        if !form_control(node, native.is_some() || related.is_some()) { return None; }
        let mut origin = "native";
        let candidate = if labels.uncertain.contains(&target) {
            None
        } else if let Some(native) = native {
            native.iter().next().copied().filter(|label| native.len() == 1 && labels.single_user(*label, target))
        } else {
            field_text(node, "visualLabelRef").map(named).filter(|label| visual.single_user(*label, target)
                && labels.users.get(label).is_none_or(|users| users.iter().all(|&user| user == target)))
                .inspect(|_| origin = "visual")
        };
        let label = candidate.and_then(|candidate| match candidate {
            Endpoint::Native(label) if positions.contains_key(&label) && projection.node(label).is_some_and(caption) => Some(label),
            _ => None,
        });
        let mut descriptions = if descriptions.uncertain.contains(&target) {
            Vec::new()
        } else {
            related.into_iter().flatten().filter_map(|&member| match member {
                Endpoint::Native(member_id) if positions.contains_key(&member_id) && descriptions.single_user(member, target) => Some(member_id),
                _ => None,
            }).collect()
        };
        descriptions.sort_by_key(|ref_id| positions[ref_id]);
        (label.is_some() || !descriptions.is_empty()).then_some(Membership { target: id, label, descriptions, origin })
    }).collect()
}

fn transparent(plan: &GeometricPlan, context: &GeometricContext<'_>, reference: NodeId) -> bool {
    let (Some(node), Some(evidence)) = (context.projection.node(reference), plan.evidence.get(&reference)) else {
        return false;
    };
    let content = ["name", "description", "value", "help", "placeholder", "selectedText", "modal", "busy", "invalid", "preserveGroup"];
    role(node) == "group" && !evidence.incomplete && !evidence.hidden && !evidence.independent
        && node.field("capabilities").and_then(Value::as_map).is_some_and(|caps| !caps.is_empty()
            && caps.iter().all(|(_, state)| state.as_str() == Some("unavailable")))
        && node.field("actions").is_some_and(|actions| !truth(Some(actions)))
        && !truth(node.field("actionsUnavailable")) && !content.into_iter().any(|name| truth(node.field(name)))
}

pub(super) struct MemberSpan {
    pub(super) parent: BlockId,
    pub(super) start: usize,
    pub(super) stop: usize,
    pub(super) children: Vec<BlockId>,
}

/// Layout proposals all refer to the same pre-pass tree. Indexed positions
/// stay valid while disjoint replacements are collected. Each affected
/// sibling list is rebuilt once, in source order.
#[derive(Default)]
pub(super) struct MemberIndex {
    parents: Vec<Option<(BlockId, usize)>>,
    reserved: HashSet<BlockId>,
    edits: HashMap<BlockId, Vec<(usize, usize, BlockId)>>,
    links: usize,
    visits: usize,
}

impl MemberIndex {
    pub(super) fn span(
        &mut self, plan: &GeometricPlan, context: &GeometricContext<'_>, refs: &[NodeId],
    ) -> Option<MemberSpan> {
        if self.parents.is_empty() {
            self.parents.resize(plan.blocks.len(), None);
            for parent in plan.active_ids() {
                for (slot, child) in plan.block(parent)?.children.iter().enumerate() {
                    self.parents[child.0] = Some((parent, slot));
                    self.links += 1;
                }
            }
        }
        let mut paths = Vec::with_capacity(refs.len());
        for &reference in refs {
            let mut key = plan.source_block(reference)?;
            let mut path = Vec::new();
            while let Some((parent, slot)) = self.parents[key.0] {
                self.visits += 1;
                if self.reserved.contains(&key) || path.len() >= self.parents.len() { return None; }
                path.push((parent, slot));
                key = parent;
            }
            path.reverse();
            paths.push(path);
        }
        let (depth, &(parent, _)) = paths.first()?.iter().enumerate()
            .take_while(|(i, (owner, _))| paths.iter().all(|p| p.get(*i).is_some_and(|(id, _)| id == owner)))
            .last()?;
        let slots: HashSet<_> = paths.iter().map(|path| path[depth].1).collect();
        let start = *slots.iter().min()?;
        let stop = slots.iter().max()? + 1;
        if stop - start != slots.len() { return None; }
        let children = plan.block(parent)?.children.get(start..stop)?;
        let mut pending = children.to_vec();
        let wanted: HashSet<_> = refs.iter().copied().collect();
        let mut encountered = HashSet::new();
        while let Some(id) = pending.pop() {
            self.visits += 1;
            if self.reserved.contains(&id) { return None; }
            let block = plan.block(id)?;
            block.primary_ref?;
            for &source in &block.source_refs {
                if wanted.contains(&source) { encountered.insert(source); }
                else if !transparent(plan, context, source) { return None; }
            }
            pending.extend(block.children.iter().copied());
        }
        (wanted == encountered).then(|| MemberSpan { parent, start, stop, children: children.to_vec() })
    }

    pub(super) fn reserve(&mut self, parent: BlockId, start: usize, stop: usize, block: BlockId, plan: &GeometricPlan) {
        self.edits.entry(parent).or_default().push((start, stop, block));
        self.reserved.extend(&plan.block(parent).expect("indexed parent").children[start..stop]);
    }

    pub(super) fn apply(self, plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
        let projection = context.projection;
        projection.work.count(projection.root, "member_links", self.links);
        projection.work.count(projection.root, "member_visits", self.visits);
        projection.work.count(projection.root, "member_index_builds", usize::from(!self.parents.is_empty()));
        projection.work.count(projection.root, "member_parent_edits", self.edits.len());
        for (parent, mut edits) in self.edits {
            let children = &mut plan.block_mut(parent).ok_or(GeometryError::MissingBlock(parent))?.children;
            edits.sort_unstable_by_key(|e| e.0);
            let mut output = Vec::with_capacity(children.len());
            let mut prev = 0;
            for (start, stop, block) in edits {
                output.extend_from_slice(&children[prev..start]);
                output.push(block);
                prev = stop;
            }
            output.extend_from_slice(&children[prev..]);
            *children = output;
        }
        Ok(())
    }
}

pub(super) fn associate_field_labels(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    if !plan.enabled { return Ok(()); }
    let mut index = MemberIndex::default();
    for member in memberships(plan, context) {
        let descriptions: Vec<_> = member.descriptions.into_iter()
            .filter(|ref_id| *ref_id != member.target && Some(*ref_id) != member.label).collect();
        let mut refs = vec![member.target];
        refs.extend(member.label.filter(|label| *label != member.target));
        refs.extend(descriptions.iter().copied());
        if refs.len() < 2 || !plan.same_scope(&refs, context) || refs.iter().any(|id| {
            plan.evidence.get(id).is_none_or(|evidence| evidence.incomplete || evidence.hidden)
        }) { continue; }
        let Some(span) = index.span(plan, context, &refs) else { continue; };
        let parent = plan.block(span.parent).ok_or(GeometryError::MissingBlock(span.parent))?;
        if parent.kind == "field" { continue; }
        let children = span.children.iter().map(|id| plan.block(*id).ok_or(GeometryError::MissingBlock(*id)))
            .collect::<Result<Vec<_>>>()?;
        let key = block_key(plan, "field-row", span.parent, &span.children)?;
        let simple = children.len() == 2 && children.iter().all(|child| child.children.is_empty());
        let mut block = Block::new(key, "field", None, span.children);
        block.layout = if simple && descriptions.is_empty() { "inline" } else { "fields" };
        block.origin = member.origin;
        block.label_ref = member.label;
        block.field_target_ref = Some(member.target);
        block.member_roles.push((member.target, "control"));
        block.member_roles.extend(member.label.map(|label| (label, "label")));
        block.member_roles.extend(descriptions.into_iter().map(|description| (description, "help")));
        let block = plan.insert(block);
        index.reserve(span.parent, span.start, span.stop, block, plan);
        let target = context.projection.node(member.target).ok_or(GeometryError::Invalid("missing field target"))?;
        let decision = if member.label.is_some() { "field-label" } else { "field-description" };
        plan.decisions.push(format!("{decision}:{}", target.reference));
    }
    index.apply(plan, context)
}

#[derive(Clone, Copy)]
enum HeadingChild {
    Block(BlockId),
    Section(usize),
}

struct HeadingSection {
    heading: BlockId,
    children: Vec<HeadingChild>,
}

struct OpenSection {
    level: i64,
    children: Vec<HeadingChild>,
    location: HeadingLocation,
}

#[derive(Clone, Copy, Default)]
struct HeadingLocation {
    reading: Option<ReadingScope>,
    lane: Option<usize>,
}

impl HeadingLocation {
    fn separate(self, other: Self) -> bool {
        self.reading.zip(other.reading).is_some_and(|(left, right)| left != right)
            || self.lane.zip(other.lane).is_some_and(|(left, right)| left != right)
    }

    fn within(self, parent: Self) -> Self {
        Self { reading: self.reading.or(parent.reading), lane: self.lane.or(parent.lane) }
    }
}

struct HeadingUnit<'a> {
    id: BlockId,
    node: Option<&'a ProjectionNode>,
    outside_scope: bool,
    location: HeadingLocation,
}

fn close_section(stack: &mut Vec<OpenSection>, sections: &mut Vec<HeadingSection>) {
    let completed = stack.pop().expect("open heading section");
    let parent = &mut stack.last_mut().expect("section has parent").children;
    if completed.children.len() > 1 {
        let HeadingChild::Block(heading) = completed.children[0] else { unreachable!("a section begins with its heading") };
        parent.push(HeadingChild::Section(sections.len()));
        sections.push(HeadingSection { heading, children: completed.children });
    } else {
        parent.extend(completed.children);
    }
}

fn heading_sections(children: &[HeadingUnit<'_>]) -> (Vec<HeadingChild>, Vec<HeadingSection>) {
    let levels_known = children.iter().filter_map(|unit| unit.node).filter(|node| role(node) == "heading")
        .all(|node| node.field("headingLevel").and_then(Value::as_i64).is_some_and(|level| level > 0));
    let mut stack = vec![OpenSection { level: -1, children: Vec::new(), location: HeadingLocation::default() }];
    let mut sections = Vec::new();
    for &HeadingUnit { id, node, outside_scope, location } in children {
        while stack.len() > 1 && stack.last().is_some_and(|open| open.location.separate(location)) {
            close_section(&mut stack, &mut sections);
        }
        let node_role = node.map(role);
        let subrole = node.and_then(|node| field_text(node, "subrole"));
        let modal = node.and_then(|node| node.field("modal")).and_then(Value::as_bool) == Some(true);
        if outside_scope
            || matches!(node_role, Some("toolbar" | "menu" | "menuBar" | "scrollBar" | "splitter" | "separator"
                | "navigation" | "closeButton" | "zoomButton" | "minimizeButton" | "window" | "sheet"))
            || node_role == Some("button") && matches!(subrole, Some("close" | "minimize" | "zoom" | "fullscreen"))
            || modal || matches!(subrole, Some("dialog" | "alert" | "systemDialog" | "popover"))
        {
            while stack.len() > 1 { close_section(&mut stack, &mut sections); }
            stack[0].children.push(HeadingChild::Block(id));
        } else if node_role == Some("heading") {
            let level = if levels_known {
                node.and_then(|node| node.field("headingLevel")).and_then(Value::as_i64).unwrap_or(0)
            } else {
                0
            };
            while stack.len() > 1 && stack.last().is_some_and(|open| open.level >= level) {
                close_section(&mut stack, &mut sections);
            }
            let location = location.within(stack.last().expect("root section").location);
            stack.push(OpenSection { level, children: vec![HeadingChild::Block(id)], location });
        } else {
            stack.last_mut().expect("root section").children.push(HeadingChild::Block(id));
        }
    }
    while stack.len() > 1 { close_section(&mut stack, &mut sections); }
    (stack.pop().expect("root section").children, sections)
}

fn insert_section(
    plan: &mut GeometricPlan, heading: BlockId, owner_ref: &str, members: Vec<BlockId>, document_flow: bool,
) -> Result<BlockId> {
    let keys = members.iter().map(|&id| plan.block(id).map(|block| block.key.as_str()).ok_or(GeometryError::MissingBlock(id)))
        .collect::<Result<Vec<_>>>()?;
    let key = synthetic_key("section", owner_ref, &keys);
    let mut block = Block::new(key, "region", None, members);
    block.label_ref = plan.block(heading).and_then(|heading| heading.primary_ref);
    block.region_role = Some("region");
    if document_flow {
        // Synthetic section ownership preserves the source document's
        // sibling order. Independent panels inside it still have their own layout.
        block.layout = "sequence";
    }
    Ok(plan.insert(block))
}

fn section_blocks(children: &[HeadingChild], sections: &[BlockId]) -> Vec<BlockId> {
    children.iter().map(|child| match child {
        HeadingChild::Block(id) => *id,
        HeadingChild::Section(index) => sections[*index],
    }).collect()
}

fn materialize_sections(
    plan: &mut GeometricPlan, roots: &[HeadingChild], sections: &[HeadingSection], owner: &ProjectionNode,
    document_flow: bool,
) -> Result<Vec<BlockId>> {
    // Sections are closed in postorder. Each child scope has already been
    // checked at the heading boundary, so nested sections need no rescan.
    let mut blocks = Vec::with_capacity(sections.len());
    for section in sections {
        let members = section_blocks(&section.children, &blocks);
        blocks.push(insert_section(plan, section.heading, &owner.reference, members, document_flow)?);
    }
    Ok(section_blocks(roots, &blocks))
}

fn heading_lanes(
    plan: &GeometricPlan, context: &GeometricContext<'_>, scope: &scopes::ScopePlan,
) -> HashMap<BlockId, usize> {
    struct Lane<'a> {
        items: Vec<&'a LayoutItem>,
        right: f64,
    }

    let alignment = scope.alignment();
    let mut items: Vec<_> = alignment.items.iter().collect();
    items.sort_by(|a, b| alignment::cmp(a.bounds.x, b.bounds.x).then_with(|| a.key.cmp(&b.key)));
    let mut lanes: Vec<Lane<'_>> = Vec::new();
    let gutter = 1.25 * alignment.scale;
    for item in items {
        if let Some(lane) = lanes.last_mut().filter(|lane| item.bounds.x < lane.right + gutter) {
            lane.right = lane.right.max(item.bounds.right());
            lane.items.push(item);
        } else {
            lanes.push(Lane { items: vec![item], right: item.bounds.right() });
        }
    }
    if lanes.len() < 2 { return HashMap::new(); }

    let membership: HashMap<_, _> = lanes.iter().enumerate()
        .flat_map(|(lane, items)| items.items.iter().map(move |item| (item.key, lane)))
        .collect();
    let mut linked = HashSet::new();
    for group in &scope.keep_together {
        let mut assigned = group.iter().filter_map(|id| membership.get(id).copied());
        let Some(first) = assigned.next() else { continue };
        for lane in assigned.filter(|&lane| lane != first) {
            linked.extend([first, lane]);
        }
    }

    let pane: HashSet<_> = scopes::pane_members(&scope.source_order, plan, context).into_iter().collect();
    let mut supported = Vec::new();
    for (id, lane) in lanes.iter().enumerate().filter(|(id, _)| !linked.contains(id)) {
        let (mut top, mut bottom) = (f64::INFINITY, f64::NEG_INFINITY);
        let (mut first_bottom, mut last_top) = (f64::INFINITY, f64::NEG_INFINITY);
        let mut contains_pane = false;
        for item in &lane.items {
            if plan.block(item.key).and_then(|block| block.primary_ref)
                .and_then(|source| context.projection.node(source)).is_some_and(|node| role(node) == "heading")
            {
                continue;
            }
            top = top.min(item.bounds.y);
            bottom = bottom.max(item.bounds.bottom());
            first_bottom = first_bottom.min(item.bounds.bottom());
            last_top = last_top.max(item.bounds.y);
            contains_pane |= pane.contains(&item.key);
        }
        if first_bottom <= last_top || contains_pane {
            supported.push((id, top, bottom));
        }
    }
    let mut independent = HashSet::new();
    // Separation needs two independent vertical runs that share screen
    // height. A horizontal gap by itself could be indentation or a form gap.
    for pair in supported.windows(2) {
        let [(left, top, bottom), (right, other_top, other_bottom)] = pair else { unreachable!() };
        if bottom.min(*other_bottom) - top.max(*other_top) >= 0.6 * (bottom - top).min(other_bottom - other_top) {
            independent.extend([*left, *right]);
        }
    }
    membership.into_iter().filter(|(_, lane)| independent.contains(lane)).collect()
}

pub(super) fn group_heading_sections(
    plan: &mut GeometricPlan, context: &GeometricContext<'_>, alignments: &HashMap<BlockId, scopes::ScopePlan>,
) -> Result<()> {
    if !plan.enabled { return Ok(()); }
    for reference in plan.target_refs.clone() {
        let Some(owner) = context.projection.node(reference) else { continue; };
        if truth(owner.field("layoutGroups"))
            || !matches!(role(owner), "group" | "window" | "sheet" | "scrollArea" | "webArea" | "document" | "tabPanel")
            || plan.evidence.get(&reference).is_none_or(|evidence| evidence.hidden)
        { continue; }
        let Some(parent) = plan.source_block(reference) else { continue; };
        let children = plan.block(parent).ok_or(GeometryError::MissingBlock(parent))?.children.clone();
        let primary_node = |id| plan.block(id).and_then(|block| block.primary_ref)
            .and_then(|reference| context.projection.node(reference));
        if !children.iter().any(|&id| primary_node(id).is_some_and(|node| role(node) == "heading")) { continue; }
        let lanes = alignments.get(&parent).filter(|scope| scope.source_order == children)
            .map(|scope| heading_lanes(plan, context, scope)).unwrap_or_default();
        let source_children: Vec<_> = children.iter().map(|&id| {
            let block = plan.block(id);
            let retained = block.is_some_and(|block| block.layout == "source-only");
            let mut sources = plan.block_sources(id);
            let node = primary_node(id);
            let reading = node.map(|node| reading_scope(plan, context, node.id)).filter(|scope| scope.resolved());
            sources.push(reference);
            HeadingUnit {
                id, node, outside_scope: retained || !plan.same_scope(&sources, context),
                location: HeadingLocation { reading, lane: lanes.get(&id).copied() },
            }
        }).collect();
        let (roots, sections) = heading_sections(&source_children);
        let document_flow = !sections.is_empty() && scopes::document_flow_scope(plan, context, parent);
        let replacement = materialize_sections(plan, &roots, &sections, owner, document_flow)?;
        if replacement != children {
            plan.block_mut(parent).ok_or(GeometryError::MissingBlock(parent))?.children = replacement;
            plan.decisions.push(format!("heading-sections:{}", owner.reference));
        }
    }
    Ok(())
}

fn single_line(node: &ProjectionNode) -> bool {
    ["name", "description", "value", "help", "placeholder", "selectedText", "fullDescription", "valueDescription", "rangeDescription"]
        .into_iter().all(|name| field_text(node, name).is_none_or(|text| !text.contains(['\n', '\r', '\t', '|'])))
}

fn control_role(role: &str) -> bool {
    matches!(role, "button" | "menuButton" | "link" | "checkBox" | "radioButton" | "switch" | "popUpButton"
        | "comboBox" | "slider" | "incrementor" | "closeButton" | "minimizeButton" | "zoomButton")
}

fn row_members(node: &ProjectionNode, context: &GeometricContext<'_>) -> Option<Vec<Vec<NodeId>>> {
    let groups = seq(node.field("layoutGroups"));
    let refs: HashMap<_, _> = node.children.iter().filter_map(|&id| {
        context.projection.node(id).map(|child| (child.reference.as_str(), id))
    }).collect();
    groups.iter().map(|group| {
        if group.get("kind").and_then(Value::as_str) != Some("row") { return None; }
        seq(group.get("members")).iter().map(|member| refs.get(member.as_str()?).copied()).collect()
    }).collect()
}

pub(super) fn build_records(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    if !plan.enabled { return Ok(()); }
    for reference in plan.target_refs.clone() {
        let node = context.projection.node(reference).ok_or(GeometryError::Invalid("missing record source"))?;
        let parent_id = plan.source_block(reference).ok_or(GeometryError::Invalid("missing record parent"))?;
        let parent = plan.block(parent_id).ok_or(GeometryError::MissingBlock(parent_id))?;
        let expected = node.children.iter().map(|&child| plan.source_block(child)).collect::<Option<Vec<_>>>();
        if expected.as_deref() != Some(parent.children.as_slice()) { continue; }
        let Some(mut rows) = row_members(node, context) else { continue; };
        // Atomic rows need at least two children, before any source-ancestry evidence.
        if rows.is_empty() && node.children.len() >= 2
            && matches!(role(node), "window" | "sheet" | "group" | "splitGroup" | "tabPanel" | "scrollArea")
            && plan.evidence.get(&reference).is_some_and(|item| !item.incomplete)
            && !ordered_ancestry(plan, context, reference, true, true)
            && node.children.iter().all(|child| {
                context.projection.node(*child).is_some_and(|child| child.parent == Some(reference))
                    && plan.evidence.get(child).is_some_and(|item| !item.boundary)
            })
            && scopes::comparable_members(&parent.children, plan, context).is_some()
        {
            rows = atomic_rows(context.projection, &node.children, context.geometry, 1)
                .map_err(|_| GeometryError::Invalid("invalid atomic rows"))?;
        }
        let Some(width) = rows.first().map(Vec::len) else { continue; };
        if !(2..=8).contains(&width) || rows.iter().any(|row| row.len() != width) { continue; }
        let members: Vec<_> = rows.iter().flatten().copied().collect();
        if members != node.children || members.iter().collect::<HashSet<_>>().len() != members.len() { continue; }
        let scopes: Vec<_> = std::iter::once(reference).chain(members.iter().copied()).collect();
        if !plan.same_scope(&scopes, context) || !plan.same_region(&members) || members.iter().any(|member| {
            plan.evidence.get(member).is_none_or(|item| item.incomplete || item.hidden)
                || context.projection.node(*member).is_none_or(|node| !node.children.is_empty() || !single_line(node))
        }) { continue; }
        let Some(space) = context.geometry.get(&members[0]).map(|bounds| bounds.space.as_str()) else { continue; };
        if members.iter().any(|member| context.geometry.get(member).is_none_or(|bounds| bounds.space != space)) { continue; }
        let mut columns = Vec::with_capacity(width);
        let mut prefixes = Vec::with_capacity(width);
        for column in 0..width {
            let first = rows[0][column];
            let actions = rows.iter().all(|row| context.projection.node(row[column]).is_some_and(|node| control_role(role(node))));
            columns.push(if actions { "Actions".into() } else { format!("Content {}", column + 1) });
            prefixes.push(rows.iter().all(|row| same_prefix(context, first, row[column])).then_some(first));
        }
        let row_count = rows.len();
        let mut records = Vec::with_capacity(row_count);
        for row in rows {
            let sources = row.iter().map(|id| context.projection.node(*id).map(|node| node.reference.as_str()))
                .collect::<Option<Vec<_>>>().ok_or(GeometryError::Invalid("missing record member"))?;
            let children = row.iter().map(|&id| plan.source_block(id)).collect::<Option<Vec<_>>>()
                .ok_or(GeometryError::Invalid("missing record block"))?;
            let key = synthetic_key("record", &node.reference, &sources);
            let mut record = Block::new(key, "record", None, children);
            record.layout = "inline";
            record.origin = "visual";
            records.push(plan.insert(record));
        }
        let decision = if row_count == 1 {
            plan.block_mut(parent_id).ok_or(GeometryError::MissingBlock(parent_id))?.children = records;
            "visual-row"
        } else {
            let refs = members.iter().map(|&id| context.projection.node(id).map(|node| node.reference.as_str()))
                .collect::<Option<Vec<_>>>().ok_or(GeometryError::Invalid("missing record member"))?;
            let mut collection = Block::new(synthetic_key("records", &node.reference, &refs), "collection", None, records);
            collection.layout = "records";
            collection.origin = "visual";
            collection.columns = columns;
            collection.column_prefix_refs = prefixes;
            let collection_id = plan.insert(collection);
            plan.block_mut(parent_id).ok_or(GeometryError::MissingBlock(parent_id))?.children = vec![collection_id];
            "visual-records"
        };
        plan.decisions.push(format!("{decision}:{}", node.reference));
    }
    Ok(())
}

struct FormBand {
    label: NodeId,
    children: Vec<BlockId>,
}

fn form_bands(plan: &GeometricPlan, context: &GeometricContext<'_>, parent: &Block) -> Vec<FormBand> {
    let Some(root) = parent.primary_ref.and_then(|id| context.projection.node(id)) else { return Vec::new(); };
    if parent.layout != "tree"
        || !matches!(role(root), "window" | "sheet" | "group" | "splitGroup" | "tabPanel" | "scrollArea" | "webArea")
        || plan.evidence.get(&root.id).is_none_or(|item| item.hidden)
    { return Vec::new(); }
    let primary = |id| plan.block(id).and_then(|block| block.primary_ref);
    let children = &parent.children;
    let candidates: Vec<_> = children.windows(2).enumerate().filter_map(|(index, pair)| {
        let label = plan.block(pair[0])?;
        let id = label.primary_ref?;
        let node = context.projection.node(id)?;
        if label.layout == "source-only" || !label.children.is_empty() || !referenceable_caption(node).ok()? { return None; }
        let (label, content) = (context.geometry.get(&id)?, context.geometry.get(&primary(pair[1])?)?);
        let gap = content.x - label.right();
        (label.comparable(content) && gap >= 0.0 && gap <= 2.0 * label.height
            && label.y - 0.5 * label.height <= content.y && content.y <= label.bottom() + label.height)
            .then_some((pair[0], index, label))
    }).collect();
    // A viewport layout measures only its own units. Form ownership can
    // extend beyond that viewport while the fields remain in the capture.
    let items: Vec<_> = candidates.iter().map(|(key, _, bounds)| LayoutItem {
        key: *key, bounds: (*bounds).clone(),
    }).collect();
    let Some(alignment) = alignment::analyze(&items) else { return Vec::new(); };
    let positions: HashMap<_, _> = candidates.iter().map(|(key, index, _)| (*key, *index)).collect();
    let rank = |kind| match kind { "left" => 0, "right" => 1, _ => 2 };
    let mut anchors: Vec<_> = alignment.anchors.iter().collect();
    anchors.sort_by(|left, right| {
        let count = |anchor: &alignment::Anchor| anchor.members.iter().filter(|key| positions.contains_key(key)).count();
        count(right).cmp(&count(left)).then_with(|| rank(left.kind).cmp(&rank(right.kind)))
            .then_with(|| alignment::cmp(left.position, right.position))
    });
    let mut claimed = HashSet::new();
    let mut output = Vec::new();
    for anchor in anchors {
        let mut column: Vec<_> = anchor.members.iter().filter_map(|key| positions.get(key).copied())
            .filter(|index| !claimed.contains(index)).collect();
        if column.len() < 3 { continue; }
        column.sort_unstable();
        claimed.extend(column.iter().copied());
        let mut proposed = Vec::new();
        let mut control_rows = 0;
        for (offset, &start) in column.iter().enumerate() {
            let Some(label_ref) = primary(children[start]) else { continue; };
            let Some(label) = context.geometry.get(&label_ref) else { continue; };
            let stop = column.get(offset + 1).copied().unwrap_or(children.len());
            let next = children.get(stop).and_then(|&key| primary(key)).and_then(|id| context.geometry.get(&id));
            if next.is_some_and(|next| next.y < label.bottom()) { continue; }
            let mut refs = vec![label_ref];
            let mut members = vec![children[start]];
            let mut bottom = label.bottom();
            let scope = reading_scope(plan, context, label_ref);
            let parent = context.projection.node(label_ref).and_then(|node| node.parent);
            for &key in &children[start + 1..stop] {
                let Some(id) = primary(key) else { break; };
                let Some(bounds) = context.geometry.get(&id) else { break; };
                let available = |source| plan.evidence.get(&source).is_some_and(|item| !item.boundary && !item.incomplete && !item.hidden);
                if !available(id) || !plan.same_scope(&[label_ref, id], context)
                    || plan.block_sources(key).into_iter().any(|source| !available(source) || reading_scope(plan, context, source) != scope)
                    || reading_scope(plan, context, id) != scope
                    || context.projection.node(id).and_then(|node| node.parent) != parent
                    || !bounds.comparable(label) || bounds.x < label.right() || bounds.y < label.y - 0.5 * label.height
                    || next.is_some_and(|next| bounds.bottom() > next.y) || bounds.y - bottom > 3.0 * label.height
                    || bounds.bottom() < bottom - label.height
                { break; }
                refs.push(id);
                members.push(key);
                bottom = bottom.max(bounds.bottom());
            }
            if members.len() < 2 { continue; }
            let related: HashSet<_> = refs.iter().copied().collect();
            if refs.iter().flat_map(|&id| plan.native.captions_at(id, context)).any(|relation| {
                matches!(relation.kind.as_str(), "labelled_by" | "labels" | "described_by" | "describes")
                    && (related.contains(&relation.source) || relation.targets.iter().any(|target| related.contains(target)))
                    && (!relation.complete || !relation.confirmed || !related.contains(&relation.source)
                        || relation.targets.iter().any(|target| !related.contains(target)))
            }) { continue; }
            proposed.push(FormBand { label: label_ref, children: members });
            if refs[1..].iter().any(|&id| context.projection.node(id).is_some_and(|node| form_control(node, false))) {
                control_rows += 1;
            }
        }
        if proposed.len() >= 3 && control_rows >= 2 { output.extend(proposed); }
    }
    let mut counts = HashMap::<_, usize>::new();
    for &child in output.iter().flat_map(|band| &band.children) { *counts.entry(child).or_default() += 1; }
    output.retain(|band| band.children.iter().all(|child| counts[child] == 1));
    output
}

pub(super) fn group_form_bands(
    plan: &mut GeometricPlan, context: &GeometricContext<'_>,
) -> Result<()> {
    if !plan.enabled { return Ok(()); }
    let bands: Vec<_> = plan.active_ids().filter_map(|parent| {
        let block = plan.block(parent)?;
        let bands = form_bands(plan, context, block);
        (!bands.is_empty()).then_some((parent, block.children.clone(), bands))
    }).collect();
    for (parent, siblings, bands) in bands {
        let starts: HashMap<_, _> = bands.into_iter().map(|band| (band.children[0], band)).collect();
        let mut children = Vec::new();
        let mut index = 0;
        while let Some(&child) = siblings.get(index) {
            let Some(band) = starts.get(&child) else { children.push(child); index += 1; continue; };
            let key = block_key(plan, "form-band", parent, &band.children)?;
            let mut block = Block::new(key, "field", None, band.children.clone());
            block.layout = "fields";
            block.origin = "visual";
            block.label_ref = Some(band.label);
            children.push(plan.insert(block));
            let label = context.projection.node(band.label).ok_or(GeometryError::Invalid("missing form label"))?;
            plan.decisions.push(format!("form-band:{}", label.reference));
            index += band.children.len();
        }
        plan.block_mut(parent).ok_or(GeometryError::MissingBlock(parent))?.children = children;
    }
    Ok(())
}

fn readonly_value(plan: &GeometricPlan, context: &GeometricContext<'_>, id: BlockId) -> Option<NodeId> {
    let block = plan.block(id)?;
    let (target, label) = (block.field_target_ref?, block.label_ref?);
    if block.kind != "field" || block.visual_unit || block.children.len() != 2
        || block.children.iter().any(|&child| plan.block(child).is_none_or(|block| !block.children.is_empty()))
        || plan.block_sources(id).into_iter().collect::<HashSet<_>>() != HashSet::from([target, label])
    { return None; }
    let node = context.projection.node(target)?;
    (matches!(role(node), "textField" | "textArea") && node.field("value").is_some()
        && (node.field("enabled").and_then(Value::as_bool) == Some(false)
            || ["readOnly", "textReadOnly"].iter().any(|name| node.field(name).and_then(Value::as_bool) == Some(true))))
        .then_some(target)
}

fn selector(plan: &GeometricPlan, context: &GeometricContext<'_>, id: BlockId) -> Option<NodeId> {
    let block = plan.block(id)?;
    let reference = block.primary_ref?;
    let node = context.projection.node(reference)?;
    (block.children.is_empty() && matches!(role(node), "button" | "menuButton" | "popUpButton")
        && node.field("enabled").and_then(Value::as_bool) != Some(false)
        && !matches!(field_text(node, "subrole"), Some("close" | "minimize" | "zoom" | "fullscreen"))
        && node.field("capabilities").and_then(|caps| caps.get("click")).and_then(Value::as_str) == Some("available"))
        .then_some(reference)
}

fn adjacent_selector(
    plan: &GeometricPlan, context: &GeometricContext<'_>, siblings: &[BlockId], index: usize,
) -> Option<(NodeId, NodeId)> {
    let keys = [siblings[index], *siblings.get(index + 1)?];
    let (value, trigger) = (readonly_value(plan, context, keys[0])?, selector(plan, context, keys[1])?);
    let node = context.projection.node(trigger)?;
    let label = plan.block(keys[0])?.label_ref.and_then(|id| context.projection.node(id));
    let refs: Vec<_> = plan.block_sources(keys[0]).into_iter().chain([trigger]).collect();
    scopes::comparable_members(&keys, plan, context)?;
    let (value_box, trigger_box) = (context.geometry.get(&value)?, context.geometry.get(&trigger)?);
    if !plan.same_scope(&refs, context) || !plan.same_region(&refs) || refs.iter().any(|&id| {
        plan.evidence.get(&id).is_none_or(|item| item.incomplete || item.hidden || item.boundary)
            || ordered_ancestry(plan, context, id, true, true)
    }) || ["titleRef", "visualLabelRef"].into_iter().filter_map(|name| field_text(node, name))
        .any(|caption| !caption.is_empty() && label.is_none_or(|label| label.reference != caption))
        || truth(node.field("incompleteLabelRelation"))
    { return None; }
    let other_box = siblings.get(index + 2).and_then(|&id| selector(plan, context, id))
        .and_then(|id| context.geometry.get(&id));
    let competing = other_box.is_some_and(|other| {
        value_box.comparable(other) && value_box.vertical_overlap(other) >= 0.75
            && (0.0..=value_box.height).contains(&(other.x - trigger_box.right()))
    });
    (!competing && value_box.comparable(trigger_box) && value_box.vertical_overlap(trigger_box) >= 0.75
        && (0.0..=value_box.height).contains(&(trigger_box.x - value_box.right()))
        && trigger_box.width <= 2.0 * value_box.height && trigger_box.height <= 1.5 * value_box.height)
        .then_some((value, trigger))
}

pub(super) fn associate_value_controls(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    if !plan.enabled { return Ok(()); }
    let mut replacements = Vec::new();
    for id in plan.active_ids() {
        let parent = plan.block(id).ok_or(GeometryError::MissingBlock(id))?;
        let Some(source) = parent.primary_ref else { continue; };
        if matches!(parent.kind, "field" | "table" | "collection" | "record") || parent.layout != "tree"
            || ordered_ancestry(plan, context, source, true, true)
            || plan.evidence.get(&source).is_none_or(|item| item.incomplete || item.hidden)
        { continue; }
        let mut index = 0;
        let mut children = Vec::new();
        let mut paired = Vec::new();
        while index < parent.children.len() {
            let key = parent.children[index];
            children.push(key);
            if let Some((value, trigger)) = adjacent_selector(plan, context, &parent.children, index) {
                paired.push((key, parent.children[index + 1], value, trigger));
                index += 2;
            } else {
                index += 1;
            }
        }
        if !paired.is_empty() { replacements.push((id, children, paired)); }
    }
    for (parent, children, pairs) in replacements {
        for (field_id, child, value, trigger) in pairs {
            let field = plan.block_mut(field_id).ok_or(GeometryError::MissingBlock(field_id))?;
            field.children.push(child);
            field.layout = "fields";
            field.origin = "visual";
            field.field_target_ref = None;
            field.member_roles.push((trigger, "control"));
            let value = &context.projection.node(value).ok_or(GeometryError::Invalid("missing readonly value"))?.reference;
            let trigger = &context.projection.node(trigger).ok_or(GeometryError::Invalid("missing value selector"))?.reference;
            plan.decisions.push(format!("geometric-value-control:{value}:{trigger}"));
        }
        plan.block_mut(parent).ok_or(GeometryError::MissingBlock(parent))?.children = children;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{geometry::{Box, Geometry}, projection::{Projection, ProjectionOptions}, wire::decode_json};

    #[test]
    fn heading_does_not_capture_unrelated_column() {
        let source = r#"{"ref":"0","role":"window","children":[
            {"ref":"1","role":"heading","name":"Left heading","children":[]},
            {"ref":"2","role":"staticText","name":"First left item","children":[]},
            {"ref":"3","role":"staticText","name":"Second left item","children":[]},
            {"ref":"4","role":"button","name":"First unrelated item","children":[]},
            {"ref":"5","role":"button","name":"Second unrelated item","children":[]}]}"#;
        let aliases = (0..6).map(|id| (id.to_string(), NodeId(id))).collect();
        let geometry = Geometry::from_iter([
            (0, 0.0, 0.0, 500.0, 300.0),
            (1, 15.0, 15.0, 100.0, 20.0),
            (2, 15.0, 50.0, 100.0, 20.0),
            (3, 15.0, 85.0, 100.0, 20.0),
            (4, 320.0, 50.0, 160.0, 20.0),
            (5, 320.0, 85.0, 160.0, 20.0),
        ].into_iter().map(|(id, x, y, width, height)| (NodeId(id), Box { space: "screen".into(), x, y, width, height })));
        for (source, length) in [(source.to_owned(), 3), (source.replacen("window", "document", 1), 5)] {
            let source = decode_json(source.as_bytes()).unwrap();
            let projection = Projection::prepare(source, &aliases, ProjectionOptions::default()).unwrap();
            let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
            let plan = GeometricPlan::build(&context, true).unwrap();
            let section = plan.active_ids().find(|&id| plan.block(id).unwrap().label_ref == Some(NodeId(1))).unwrap();
            assert_eq!(plan.block_sources(section), (1..=length).map(NodeId).collect::<Vec<_>>());
        }
    }

    #[test]
    fn heading_does_not_capture_independent_reading_scope_without_geometry() {
        let source = decode_json(br#"{"ref":"0","role":"window","children":[
            {"ref":"1","role":"heading","name":"Preferences","children":[]},
            {"ref":"2","role":"button","name":"Reset","children":[]},
            {"ref":"3","role":"scrollArea","children":[{"ref":"4","role":"staticText","children":[]}]}]}"#).unwrap();
        let aliases = (0..5).map(|id| (id.to_string(), NodeId(id))).collect();
        let projection = Projection::prepare(source, &aliases, ProjectionOptions::default()).unwrap();
        let geometry = Geometry::new();
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
        let plan = GeometricPlan::build(&context, true).unwrap();
        let section = plan.active_ids().find(|&id| plan.block(id).unwrap().label_ref == Some(NodeId(1))).unwrap();
        assert_eq!(plan.block_sources(section), [NodeId(1), NodeId(2)]);
    }

    #[test]
    fn scrollbar_stays_outside_heading_section() {
        let source = decode_json(br#"{"ref":"0","role":"scrollArea","children":[
            {"ref":"1","role":"heading","name":"Settings","children":[]},
            {"ref":"2","role":"button","name":"Reset","children":[]},
            {"ref":"3","role":"scrollBar","children":[]}]}"#).unwrap();
        let aliases = (0..4).map(|id| (id.to_string(), NodeId(id))).collect();
        let projection = Projection::prepare(source, &aliases, ProjectionOptions::default()).unwrap();
        let geometry = Geometry::new();
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        group_heading_sections(&mut plan, &context, &HashMap::new()).unwrap();
        let root = plan.block(plan.roots[0]).unwrap();
        let [section, scrollbar] = root.children.as_slice() else { panic!("section and separate scrollbar") };
        assert_eq!(plan.block(*section).unwrap().label_ref, Some(NodeId(1)));
        assert_eq!(plan.block(*scrollbar).unwrap().primary_ref, Some(NodeId(3)));
        assert_eq!(plan.block_sources(*section), [NodeId(1), NodeId(2)]);
    }

    #[test]
    fn form_band_ownership_includes_captured_labels_outside_viewport() {
        let source = decode_json(br#"{"ref":"0","role":"window","children":[
            {"ref":"1","role":"staticText","value":"Topic","_completeTextValues":["value"],"children":[]},
            {"ref":"2","role":"textField","name":"Subject","children":[]},
            {"ref":"3","role":"staticText","value":"Start","_completeTextValues":["value"],"children":[]},
            {"ref":"4","role":"textField","name":"Start date","children":[]},
            {"ref":"5","role":"staticText","value":"End","_completeTextValues":["value"],"children":[]},
            {"ref":"6","role":"textField","name":"End date","children":[]}]}"#).unwrap();
        let aliases = (0..7).map(|id| (id.to_string(), NodeId(id))).collect();
        let projection = Projection::prepare(source, &aliases, ProjectionOptions::default()).unwrap();
        let geometry = Geometry::from_iter([
            (0, 0.0, 0.0, 200.0, 28.0),
            (1, 10.0, 4.0, 40.0, 18.0),
            (2, 60.0, 4.0, 50.0, 18.0),
            (3, 10.0, 34.0, 40.0, 18.0),
            (4, 60.0, 34.0, 50.0, 18.0),
            (5, 10.0, 64.0, 40.0, 18.0),
            (6, 60.0, 64.0, 50.0, 18.0),
        ].map(|(id, x, y, width, height)| (NodeId(id), Box { space: "screen".into(), x, y, width, height })));
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        group_form_bands(&mut plan, &context).unwrap();
        let root = plan.block(plan.roots[0]).unwrap();
        let groups: Vec<_> = root.children.iter().map(|&key| {
            let block = plan.block(key).unwrap();
            assert_eq!(block.kind, "field");
            (block.label_ref.unwrap(), plan.block_sources(key))
        }).collect();
        assert_eq!(groups, [
            (NodeId(1), vec![NodeId(1), NodeId(2)]),
            (NodeId(3), vec![NodeId(3), NodeId(4)]),
            (NodeId(5), vec![NodeId(5), NodeId(6)]),
        ]);
    }
}
