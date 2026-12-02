// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Geometric records with independently owned fields and action entries.

use std::collections::{BTreeMap, HashMap, HashSet};

use crate::geometric::{
    alignment::{cmp, horizontal_pair, same_row, LayoutItem, RowExtent},
    block_key,
    evidence::{original_parent, original_role},
    field_text, role,
    rows::inline_unit_refs,
    Block, BlockId, Box, GeometricContext, GeometricPlan, GeometryError, NodeId, Result,
};

struct Candidate<'a> {
    frontier: BlockId,
    source: NodeId,
    scope: NodeId,
    branch: NodeId,
    bounds: &'a Box,
    fields: Vec<BlockId>,
    owners: Vec<NodeId>,
    anchors: Vec<AnchorPoint>,
}

#[derive(Clone, Copy, Eq, PartialEq)]
enum Axis {
    Vertical,
    Horizontal,
}

impl Axis {
    fn along(self, bounds: &Box) -> f64 {
        match self {
            Self::Vertical => bounds.y,
            Self::Horizontal => bounds.x,
        }
    }

    fn end(self, bounds: &Box) -> f64 {
        match self {
            Self::Vertical => bounds.bottom(),
            Self::Horizontal => bounds.right(),
        }
    }

    fn cross(self, bounds: &Box) -> (f64, f64, f64) {
        match self {
            Self::Vertical => (bounds.x, bounds.width, bounds.height),
            Self::Horizontal => (bounds.y, bounds.height, bounds.width),
        }
    }
}

fn covers(outer: &Box, inner: &Box) -> bool {
    let tolerance = 0.035 * outer.width.min(outer.height);
    outer.comparable(inner)
        && outer.x - tolerance <= inner.x
        && outer.y - tolerance <= inner.y
        && outer.right() + tolerance >= inner.right()
        && outer.bottom() + tolerance >= inner.bottom()
}

fn overlaps(left: &Box, right: &Box) -> bool {
    let tolerance = 0.1 * left.height.min(right.height).min(left.width.min(right.width));
    left.comparable(right)
        && left.right().min(right.right()) - left.x.max(right.x) > tolerance
        && left.bottom().min(right.bottom()) - left.y.max(right.y) > tolerance
}

fn belongs_to(plan: &GeometricPlan, mut member: NodeId, owner: NodeId) -> bool {
    let mut visited = HashSet::new();
    while visited.insert(member) {
        let (Some(parent), true) = original_parent(plan, member) else { return false };
        if parent == owner {
            return true;
        }
        member = parent;
    }
    false
}

fn envelope<'a>(
    plan: &GeometricPlan,
    context: &GeometricContext<'a>,
    owner: NodeId,
    child_counts: &HashMap<NodeId, usize>,
    children: &HashMap<NodeId, Vec<usize>>,
) -> Option<(NodeId, NodeId, &'a Box)> {
    let mut child = owner;
    let mut bounds = context.geometry.get(&owner);
    let mut visited = HashSet::new();
    while visited.insert(child) {
        let (Some(parent), true) = original_parent(plan, child) else { return None };
        let parent_role = original_role(context, parent)?;
        if matches!(parent_role.as_str(), "table" | "outline" | "row" | "cell" | "column"
            | "menu" | "menuBar" | "toolbar" | "document") {
            return None;
        }
        if parent_role == "group" && child_counts.get(&parent) == Some(&1) {
            let outer = context.geometry.get(&parent);
            let same_envelope = match (outer, bounds) {
                (Some(outer), Some(inner)) => covers(outer, inner)
                    && inner.width >= outer.width * 0.85 && inner.height >= outer.height * 0.72,
                (None, Some(_)) => true,
                // A confirmed unary wrapper supplies a layout bound, never a
                // clickable point. Original caption bounds are checked later.
                (_, None) => super::confirmed_children(&plan.relations, children, parent, &[child]),
            };
            if same_envelope {
                child = parent;
                bounds = outer.or(bounds);
                continue;
            }
        }
        return Some((parent, child, bounds?));
    }
    None
}

fn text_source(plan: &GeometricPlan, context: &GeometricContext<'_>, key: BlockId) -> Option<NodeId> {
    let block = plan.block(key)?;
    let source = block.primary_ref?;
    let projection = context.projection.node(source)?;
    (block.children.is_empty() && block.source_refs == [source]
        && matches!(role(projection), "staticText" | "heading")
        && !plan.evidence.get(&source)?.hidden && plan.inline_captions.contains(&source)
        && inline_unit_refs(key, plan).is_some()).then_some(source)
}

#[derive(Default)]
struct CaptionFields {
    independent: Vec<BlockId>,
    original: HashSet<NodeId>,
}

fn fields(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    frontier: BlockId,
    owner: NodeId,
    bounds: &Box,
) -> CaptionFields {
    let mut pending = vec![frontier];
    let mut found = CaptionFields::default();
    let in_record = |source| {
        context.geometry.get(&source).is_some_and(|field| covers(bounds, field)) && belongs_to(plan, source, owner)
    };
    while let Some(key) = pending.pop() {
        let block = plan.block(key).unwrap();
        if matches!(block.kind, "field" | "region" | "window" | "collection" | "record" | "table")
            || !matches!(block.layout, "tree" | "source-only")
        {
            continue;
        }
        if let Some(source) = text_source(plan, context, key) {
            if in_record(source) && plan.same_scope(&[source, owner], context) {
                found.independent.push(key);
                found.original.insert(source);
            }
        }
        if let Some(node) = block.primary_ref.and_then(|source| context.projection.node(source)) {
            // A native click capability can turn a group into an ordinary
            // control for semantic caption folding. Its displayed atom still
            // carries the exact source of each caption. Use those origins to
            // recognize the record without making the captions visible twice.
            for caption in &node.text_sources {
                let source = caption.fact.source;
                let original = context.projection.node(source);
                let represented = context.atoms.and_then(|atoms| atoms.get(&node.id)).is_some_and(|atom| {
                    atom.slots.iter().any(|slot| slot.key == caption.field)
                });
                if source != node.id && plan.source_block(source).is_none() && represented
                    && caption.text.as_str().is_some_and(|text| !text.trim().is_empty())
                    && original.is_some_and(|original| original.native_children.is_empty() && original.scope == node.scope
                        && original.native_fields.iter().any(|(key, value)| key == "role"
                            && matches!(value.as_str(), Some("staticText" | "heading"))))
                    && in_record(source)
                {
                    found.original.insert(source);
                }
            }
        }
        pending.extend(block.children.iter().copied());
    }
    found
}

fn record_owners(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    frontier: BlockId,
    bounds: &Box,
    field_sources: &HashSet<NodeId>,
) -> Vec<NodeId> {
    let mut pending = vec![frontier];
    let mut owners = Vec::new();
    while let Some(key) = pending.pop() {
        let block = plan.block(key).expect("record frontier is in the layout");
        if let Some(source) = block.primary_ref {
            let covers_fields = field_sources.iter().all(|&field| belongs_to(plan, field, source));
            if !covers_fields {
                continue;
            }
            let owns_entry = match context.geometry.get(&source) {
                Some(frame) => {
                    covers(bounds, frame) && frame.width >= bounds.width * 0.85 && frame.height >= bounds.height * 0.72
                }
                None => key == frontier,
            };
            if owns_entry {
                owners.push(source);
            }
        }
        pending.extend(block.children.iter().copied());
    }
    owners
}

fn candidate<'a>(
    plan: &GeometricPlan,
    context: &GeometricContext<'a>,
    frontier: BlockId,
    child_counts: &HashMap<NodeId, usize>,
    children: &HashMap<NodeId, Vec<usize>>,
) -> Option<Candidate<'a>> {
    let block = plan.block(frontier)?;
    let source = block.primary_ref?;
    let node = context.projection.node(source)?;
    if block.layout != "tree" || block.kind != "tree" || role(node) != "group"
        || plan.evidence.get(&source)?.hidden
        || field_text(node, "subrole").is_some_and(|kind| matches!(kind, "dialog" | "popover" | "systemDialog"))
    {
        return None;
    }
    let (scope, branch, bounds) = envelope(plan, context, source, child_counts, children)?;
    let fields = fields(plan, context, frontier, source, bounds);
    if fields.original.len() < 2 {
        return None;
    }
    let owners = record_owners(plan, context, frontier, bounds, &fields.original);
    let mut anchors: Vec<_> = fields.original.iter().filter_map(|id| context.geometry.get(id))
        .map(|field| AnchorPoint::new(bounds, field)).collect();
    anchors.sort_by(|a,b| cmp(a.top,b.top).then_with(|| cmp(a.left,b.left)));
    Some(Candidate { frontier, source, scope, branch, bounds, fields: fields.independent, owners, anchors })
}

/// Anchors are measured from both sides of each record so wrapped text
/// can change its width and variable-height cards can share a footer.
struct AnchorPoint { left: f64, right: f64, top: f64, bottom: f64, height: f64 }
impl AnchorPoint {
    fn new(owner: &Box, field: &Box) -> Self {
        Self { left: field.x - owner.x, right: owner.right() - field.right(), top: field.y - owner.y,
            bottom: owner.bottom() - field.bottom(), height: field.height }
    }
    fn matches(&self, other: &Self) -> bool {
        let scale = self.height.min(other.height);
        let dx = (self.left - other.left).abs().min((self.right - other.right).abs());
        let dy = (self.top - other.top).abs().min((self.bottom - other.bottom).abs());
        dx <= 0.6 * scale && dy <= 0.55 * scale
    }
}

fn repeated_fields(first: &[AnchorPoint], second: &[AnchorPoint]) -> bool {
    // Two different agreements are required. A single wide caption cannot
    // witness two anchors. Equally placed duplicate labels count only once.
    let mut witness: Option<(usize, usize)> = None;
    for (i, a) in first.iter().enumerate() {
        for (j, b) in second.iter().enumerate().filter(|(_, b)| a.matches(b)) {
            if let Some((p, q)) = witness {
                if i != p && j != q && !a.matches(&first[p]) && !b.matches(&second[q]) {
                    return true;
                }
            } else {
                witness = Some((i, j));
            }
        }
    }
    false
}

// Each pair must fit both members' tolerances. The intersection of all
// established ranges and the extreme observed coordinates preserve that
// complete-link test without revisiting every previous member.
#[derive(Clone, Copy)]
struct Spread {
    low: f64,
    high: f64,
    permitted_low: f64,
    permitted_high: f64,
}

impl Spread {
    fn start(value: f64, tolerance: f64) -> Self {
        Self { low: value, high: value, permitted_low: value - tolerance, permitted_high: value + tolerance }
    }

    fn admits(self, value: f64, tolerance: f64) -> bool {
        value >= self.permitted_low && value <= self.permitted_high
            && value - tolerance <= self.low && value + tolerance >= self.high
    }

    fn include(&mut self, value: f64, tolerance: f64) {
        self.low = self.low.min(value);
        self.high = self.high.max(value);
        self.permitted_low = self.permitted_low.max(value - tolerance);
        self.permitted_high = self.permitted_high.min(value + tolerance);
    }
}

struct Family {
    constraints: [Spread; 2],
    members: Vec<usize>,
}

fn lane_coordinates(axis: Axis, bounds: &Box) -> [(f64, f64); 2] {
    let (start, width, height) = axis.cross(bounds);
    [
        (start, (width * 0.04).max(height.min(width) * 0.08)),
        (width, width * 0.11),
    ]
}

fn intersecting(bounds: &[&Box], axis: Axis) -> HashSet<usize> {
    let mut order: Vec<_> = (0..bounds.len()).collect();
    order.sort_by(|&a, &b| cmp(axis.along(bounds[a]), axis.along(bounds[b])));
    let mut conflicts = HashSet::new();
    for (position, &first) in order.iter().enumerate() {
        for &other in &order[position + 1..] {
            if axis.along(bounds[other]) >= axis.end(bounds[first]) {
                break;
            }
            if overlaps(bounds[first], bounds[other]) {
                conflicts.extend([first, other]);
            }
        }
    }
    conflicts
}

fn repeated_lanes(candidates: &[Candidate<'_>], axis: Axis) -> Vec<Vec<usize>> {
    let mut domains = BTreeMap::<_, Vec<_>>::new();
    for (index, candidate) in candidates.iter().enumerate() {
        domains
            .entry((candidate.scope, candidate.bounds.space.as_str()))
            .or_default()
            .push(index);
    }
    let mut families = Vec::new();
    for mut domain in domains.into_values() {
        let mut active: Vec<Family> = Vec::new();
        domain.sort_by(|&a, &b| {
            cmp(axis.cross(candidates[a].bounds).0, axis.cross(candidates[b].bounds).0)
                .then_with(|| cmp(axis.along(candidates[a].bounds), axis.along(candidates[b].bounds)))
        });
        for index in domain {
            let coordinates = lane_coordinates(axis, candidates[index].bounds);
            active.retain_mut(|family| {
                if family.constraints[0].permitted_high < coordinates[0].0 {
                    families.push(std::mem::take(&mut family.members));
                    false
                } else {
                    true
                }
            });
            let mut matching = active.iter_mut().filter(|family| {
                family
                    .constraints
                    .iter()
                    .zip(coordinates)
                    .all(|(spread, (value, tolerance))| spread.admits(value, tolerance))
            });
            if let Some(family) = matching.next() {
                if matching.next().is_none() {
                    for (spread, (value, tolerance)) in family.constraints.iter_mut().zip(coordinates) {
                        spread.include(value, tolerance);
                    }
                    family.members.push(index);
                }
            } else {
                active.push(Family {
                    constraints: coordinates.map(|(value, tolerance)| Spread::start(value, tolerance)),
                    members: vec![index],
                });
            }
        }
        families.extend(active.into_iter().map(|family| family.members));
    }
    for members in families.iter_mut().filter(|members| members.len() >= 2) {
        let bounds: Vec<_> = members.iter().map(|&index| candidates[index].bounds).collect();
        let conflicts = intersecting(&bounds, axis);
        let mut position = 0;
        members.retain(|_| {
            let keep = !conflicts.contains(&position);
            position += 1;
            keep
        });
        members.sort_by(|&a, &b| cmp(axis.along(candidates[a].bounds), axis.along(candidates[b].bounds)));
    }
    // Envelope alignment proposes a lane. Its internal relative field pattern
    // distinguishes genuine repetitions from equal-width unrelated panels.
    let mut runs = Vec::new();
    for family in families {
        let mut run = Vec::new();
        for i in family {
            if run
                .first()
                .is_some_and(|&start: &usize| !repeated_fields(&candidates[start].anchors, &candidates[i].anchors))
            {
                if run.len() >= 2 {
                    runs.push(std::mem::take(&mut run));
                } else {
                    run.clear();
                }
            }
            run.push(i);
        }
        if run.len() >= 2 {
            runs.push(run);
        }
    }
    runs
}

fn sweep_axis(bounds: &[&Box]) -> Axis {
    let mut x = (f64::INFINITY, f64::NEG_INFINITY, 0.0);
    let mut y = x;
    for bounds in bounds {
        x = (x.0.min(bounds.x), x.1.max(bounds.x), x.2 + bounds.width);
        y = (y.0.min(bounds.y), y.1.max(bounds.y), y.2 + bounds.height);
    }
    if (x.1 - x.0) * y.2 > (y.1 - y.0) * x.2 { Axis::Horizontal } else { Axis::Vertical }
}

struct TextBand {
    extent: RowExtent,
    items: Vec<LayoutItem>,
}

fn visual_rows(plan: &GeometricPlan, context: &GeometricContext<'_>, fields: &[BlockId]) -> Vec<Vec<BlockId>> {
    let mut items: Vec<_> = fields.iter().map(|&key| {
        let source = plan.block(key).unwrap().primary_ref.unwrap();
        LayoutItem { key, bounds: context.geometry[&source].clone() }
    }).collect();
    items.sort_by(|a,b| cmp(a.bounds.y, b.bounds.y).then_with(|| cmp(a.bounds.x, b.bounds.x)));
    let bounds: Vec<_> = items.iter().map(|item| &item.bounds).collect();
    let conflicts = intersecting(&bounds, sweep_axis(&bounds));
    let mut active: Vec<TextBand> = Vec::new();
    let mut bands = Vec::new();
    for (position, item) in items.into_iter().enumerate() {
        if conflicts.contains(&position) {
            continue;
        }
        active.retain_mut(|band| {
            if band.extent.bottom <= item.bounds.y {
                bands.push(std::mem::take(&mut band.items));
                false
            } else {
                true
            }
        });
        let mut matching = active.iter_mut().filter_map(|band| {
            let extent = band.extent.including(&item.bounds);
            extent.fits().then_some((band, extent))
        });
        if let Some((band, extent)) = matching.next() {
            if matching.next().is_none() {
                band.extent = extent;
                band.items.push(item);
                continue;
            }
        }
        active.push(TextBand { extent: RowExtent::new(&item.bounds), items: vec![item] });
    }
    bands.extend(active.into_iter().map(|band| band.items));
    bands.sort_by(|a,b| cmp(a[0].bounds.y, b[0].bounds.y).then_with(|| cmp(a[0].bounds.x, b[0].bounds.x)));
    let mut rows = Vec::new();
    for mut band in bands.into_iter().filter(|band| band.len() > 1) {
        band.sort_by(|a,b| cmp(a.bounds.x, b.bounds.x));
        // A near-edge physical overlap may still have an unambiguous first
        // half. Keep separate runs when exact horizontal order disagrees.
        for run in band.chunk_by(|a,b| horizontal_pair(&a.bounds, &b.bounds)) {
            let keys: Vec<_> = run.iter().map(|item| item.key).collect();
            if keys.len() > 1 && same_row(run, true) {
                rows.push(keys);
            }
        }
    }
    rows
}

fn place_record(
    plan: &mut GeometricPlan, context: &GeometricContext<'_>, record: &Candidate<'_>, covered: &mut HashSet<BlockId>,
) -> Result<()> {
    let rows = visual_rows(plan, context, &record.fields);
    let moved: HashSet<_> = rows.iter().flatten().copied().collect();
    let mut pending = vec![record.frontier];
    while let Some(key) = pending.pop() {
        covered.insert(key);
        let block = plan.block_mut(key).ok_or(GeometryError::MissingBlock(key))?;
        pending.extend(block.children.iter().copied());
        block.children.retain(|key| !moved.contains(key));
    }
    let mut groups = Vec::new();
    for children in rows {
        let key = block_key(plan, "record-row", record.frontier, &children)?;
        let mut row = Block::new(key, "record", None, children);
        row.layout = "record-row";
        row.origin = "visual";
        groups.push(plan.insert(row));
    }
    let block = plan.block_mut(record.frontier).ok_or(GeometryError::MissingBlock(record.frontier))?;
    block.kind = "record";
    block.layout = "visual-record";
    block.record_owners = record.owners.clone();
    block.children.splice(0..0, groups);
    Ok(())
}

/// A run of certified native siblings can survive a geometric partition
/// when a presentation frontier was flattened across the native container.
fn consecutive_native_records(
    plan: &GeometricPlan, index: &HashMap<NodeId, Vec<usize>>, peers: &[&Candidate<'_>],
) -> bool {
    let parent = peers[0].scope;
    let Some(relations) = index.get(&parent) else { return false };
    let branches: Vec<_> = peers.iter().map(|peer| peer.branch).collect();
    relations.iter().all(|&position| {
        let relation = &plan.relations[position];
        relation.complete && relation.confirmed
            && relation.targets.windows(branches.len()).any(|run| run == branches)
    })
}

pub(super) fn build(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    let mut child_counts = HashMap::new();
    for &source in plan.parent_reports.keys() {
        if let (Some(parent), true) = original_parent(plan, source) {
            *child_counts.entry(parent).or_default() += 1;
        }
    }
    let child_relations = super::child_relations(&plan.relations);
    let parents: Vec<_> = plan.active_ids().collect();
    let mut covered = HashSet::new();
    for parent in parents {
        if covered.contains(&parent) {
            continue;
        }
        let block = plan.block(parent).ok_or(GeometryError::MissingBlock(parent))?;
        if block.children.len() < 2
            || !matches!(block.kind, "tree" | "region")
            || !matches!(block.layout, "tree" | "regions")
        {
            continue;
        }
        let source_parent = block.primary_ref;
        let children = block.children.clone();
        let candidates: Vec<_> = children
            .iter()
            .filter_map(|&key| candidate(plan, context, key, &child_counts, &child_relations))
            .collect();
        let mut lanes = repeated_lanes(&candidates, Axis::Vertical);
        lanes.extend(repeated_lanes(&candidates, Axis::Horizontal));
        // A record can be certain even when its collection direction is ambiguous.
        // Score before placing anything, then compare only lanes sharing a member.
        let mut membership = vec![Vec::new(); candidates.len()];
        let mut evidence = Vec::new();
        lanes.retain(|lane| {
            let peers: Vec<_> = lane.iter().map(|&i| &candidates[i]).collect();
            let native = consecutive_native_records(plan, &child_relations, &peers);
            native || lane.len() >= 3
        });
        for (index, lane) in lanes.iter().enumerate() {
            let peers: Vec<_> = lane.iter().map(|&i| &candidates[i]).collect();
            let native = consecutive_native_records(plan, &child_relations, &peers);
            // Members in a repeated lane establish records. Only independent
            // ownership evidence distinguishes cross-cutting collections.
            evidence.push(crate::geometric::decision::Evidence {
                support: 1 + usize::from(native),
                broken: 0,
                missing: 0,
                residual: 0,
            });
            for &member in lane {
                membership[member].push(index);
            }
        }
        let winners: Vec<_> = membership
            .iter()
            .map(|indices| {
                let mut best = crate::geometric::decision::frontier(indices, &evidence);
                best.next().filter(|_| best.next().is_none())
            })
            .collect();
        let mut runs = HashMap::new();
        let mut grouped_members = HashSet::new();
        for (index, lane) in lanes.iter().enumerate() {
            if !lane.iter().all(|&member| winners[member] == Some(index)) {
                continue;
            }
            let peers: Vec<_> = lane.iter().map(|&index| &candidates[index]).collect();
            let sources: Vec<_> = peers.iter().map(|member| member.source).collect();
            // A partition inside a confirmed native record container can
            // reflect scrolling or separate measured runs within the list.
            // Keep the partition check when layout brought different native
            // nesting into the same display frontier.
            let native_container = source_parent == Some(peers[0].scope);
            if !plan.same_scope(&sources, context) {
                continue;
            }
            let members: Vec<_> = peers.iter().map(|member| member.frontier).collect();
            // Each record already owns its fields and action. The partition
            // and flow proofs govern moving records into one collection only.
            let common_container = native_container
                || plan.same_region(&sources)
                || consecutive_native_records(plan, &child_relations, &peers);
            if common_container {
                let key = block_key(plan, "record-blocks", parent, &members)?;
                let first = children
                    .iter()
                    .find(|key| members.contains(key))
                    .copied()
                    .ok_or(GeometryError::Invalid("visual record placement"))?;
                grouped_members.extend(members.iter().copied());
                let mut collection = Block::new(key, "collection", None, members);
                collection.layout = "record-blocks";
                collection.origin = "visual";
                runs.insert(first, plan.insert(collection));
            }
        }
        for (i, candidate) in candidates.iter().enumerate() {
            if !membership[i].is_empty() {
                place_record(plan, context, candidate, &mut covered)?;
            }
        }
        if !runs.is_empty() {
            let children = children
                .into_iter()
                .filter_map(|key| {
                    runs.remove(&key)
                        .or_else(|| (!grouped_members.contains(&key)).then_some(key))
                })
                .collect();
            plan.block_mut(parent).unwrap().children = children;
        }
    }
    Ok(())
}

pub(in crate::geometric) fn record_issue(block: &Block, plan: &GeometricPlan, context: &GeometricContext<'_>) -> Option<&'static str> {
    let Some(source) = block.primary_ref else { return Some("visual record has no original boundary") };
    if block.kind != "record" || block.source_refs != [source]
        || block.record_owners.iter().any(|&entry| entry != source && !belongs_to(plan, entry, source))
    {
        return Some("visual record changed its original operation target");
    }
    for row in block.children.iter().filter_map(|&id| plan.block(id)).filter(|child| child.layout == "record-row") {
        if !row.children.iter().all(|&id| {
            text_source(plan, context, id).is_some_and(|atom| belongs_to(plan, atom, source))
        }) {
            return Some("visual record row crosses original ownership");
        }
    }
    None
}

pub(in crate::geometric) fn record_row_issue(block: &Block, plan: &GeometricPlan, context: &GeometricContext<'_>) -> Option<&'static str> {
    let found: Option<Vec<_>> = block.children.iter().map(|&key| {
        let source = text_source(plan, context, key)?;
        let bounds = context.geometry.get(&source)?.clone();
        Some(LayoutItem { key, bounds })
    }).collect();
    if block.primary_ref.is_some() || !block.source_refs.is_empty() || block.children.len() < 2
        || !found.is_some_and(|items| same_row(&items, true))
    {
        return Some("visual record row lacks separate original text elements in one band");
    }
    None
}
