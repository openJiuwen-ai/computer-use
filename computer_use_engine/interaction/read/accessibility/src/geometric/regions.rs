// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use std::{borrow::Cow, collections::{HashMap, HashSet}};

use super::{
    alignment::{cmp, LayoutItem},
    evidence::{original_parent, original_role},
    partition::{leaf_memberships, partition, Axis, Region},
    scopes::{pane_columns, pane_members, scope_plan, stable_order, ScopePlan},
    role, synthetic_key, truth, Block, BlockId, Box, GeometricContext, GeometricPlan, GeometryError, NodeId,
    ParentReport, Result, Value,
};

/// A source can participate in several nested region partitions. Store only
/// its memberships so a local check need not scan unrelated partitions.
#[derive(Debug, Default)]
#[cfg_attr(test, derive(Clone))]
pub(super) struct RegionMembership {
    owners: HashSet<BlockId>,
    by_source: HashMap<NodeId, Vec<(BlockId, usize)>>,
}

impl RegionMembership {
    pub(super) fn same_outside(&self, owner: BlockId, left: NodeId, right: NodeId) -> bool {
        // Every partition is recorded once for all of its sources. The
        // vectors therefore have the same order for common ancestors.
        let paths = |id| self.by_source.get(&id).into_iter().flatten().filter(|(key, _)| *key != owner);
        paths(left).eq(paths(right))
    }

    pub(super) fn rooted_at(&self, owner: BlockId) -> bool {
        self.owners.contains(&owner)
    }

    pub(super) fn record(&mut self, owner: BlockId, leaves: HashMap<NodeId, usize>) {
        assert!(self.owners.insert(owner), "one partition per owner");
        for (source, leaf) in leaves {
            self.by_source.entry(source).or_default().push((owner, leaf));
        }
    }
}

#[derive(Default)]
pub(super) struct RegionRun {
    paths: HashMap<BlockId, usize>,
    conflict: bool,
}

impl RegionRun {
    pub(super) fn extend(&mut self, regions: &RegionMembership, sources: &[NodeId]) -> bool {
        if !self.conflict {
            self.conflict = sources.iter().filter_map(|source| regions.by_source.get(source))
                .flatten().any(|&(owner, path)| *self.paths.entry(owner).or_insert(path) != path);
        }
        !self.conflict
    }

    pub(super) fn clear(&mut self) {
        self.paths.clear();
        self.conflict = false;
    }
}

pub(super) fn alignments(plan: &GeometricPlan, context: &GeometricContext<'_>) -> HashMap<BlockId, ScopePlan> {
    plan.active_ids()
        .filter_map(|key| scope_plan(plan, context, key, None).map(|scope| {
            let p = context.projection;
            p.work.count(p.root, "scope_row_visits", scope.alignment().row_visits);
            (key, scope)
        }))
        .collect()
}

pub(super) fn canonicalize(
    plan: &mut GeometricPlan,
    context: &GeometricContext<'_>,
    alignment: &HashMap<BlockId, ScopePlan>,
) -> Result<()> {
    for owner in plan.active_ids().collect::<Vec<_>>() {
        let parent = plan.block(owner).ok_or(GeometryError::MissingBlock(owner))?;
        let prior = alignment.get(&owner);
        let scope = if let Some(scope) = prior.filter(|scope| scope.source_order == parent.children) {
            Cow::Borrowed(scope)
        } else {
            let Some(scope) = scope_plan(plan, context, owner, prior) else { continue };
            Cow::Owned(scope)
        };
        let mut ordered = parent.children.clone();
        let positions: HashMap<_, _> = parent.children.iter().enumerate().map(|(i, &key)| (key, i)).collect();
        for segment in &scope.segments {
            let set: HashSet<_> = segment.iter().copied().collect();
            let candidates: Vec<_> = scope
                .alignment()
                .rows
                .iter()
                .flat_map(|row| row.members.iter().copied())
                .filter(|key| set.contains(key))
                .collect();
            if let Some(local) = stable_order(&candidates, &scope.before) {
                for (&source, replacement) in segment.iter().zip(local) {
                    ordered[positions[&source]] = replacement;
                }
            }
        }
        if !scope.before.is_empty() { ordered = stable_order(&ordered,&scope.before)
            .ok_or(GeometryError::Invalid("cyclic local precedence after condensation"))?; }
        if ordered != parent.children {
            let decision = format!("geometric-source-order:{}", parent.key);
            plan.block_mut(owner).unwrap().children = ordered;
            plan.decisions.push(decision);
        }
    }
    Ok(())
}

fn materialize(
    plan: &mut GeometricPlan,
    region: &Region,
    owner: &str,
    measurements: &HashMap<BlockId, &LayoutItem>,
) -> Vec<BlockId> {
    if region.children.is_empty() {
        return region.keys.clone();
    }
    if region.axis == Some(Axis::Horizontal) {
        return region
            .children
            .iter()
            .flat_map(|child| materialize(plan, child, owner, measurements))
            .collect();
    }
    let left = |child: &Region| {
        child
            .keys
            .iter()
            .map(|key| measurements[key].bounds.x)
            .reduce(f64::min)
            .unwrap()
    };
    let mut physical: Vec<_> = (0..region.children.len()).collect();
    physical.sort_by(|&a, &b| cmp(left(&region.children[a]), left(&region.children[b])));
    let mut children = Vec::new();
    for (index, child) in region.children.iter().enumerate() {
        let keys = child.keys.iter().map(|&key| plan.block(key).expect("measured block").key.as_str()).collect::<Vec<_>>();
        let key = synthetic_key("geometric-region", owner, &keys);
        let members = materialize(plan, child, &key, measurements);
        let position = if physical.first() == Some(&index) { "left" }
            else if physical.last() == Some(&index) { "right" }
            else { "middle" };
        if let [only] = members.as_slice() {
            if plan.block(*only).is_some_and(|block| block.kind == "region" && block.position.as_deref() == Some(position)) {
                children.push(*only);
                continue;
            }
        }
        let mut block = Block::new(key, "region", None, members);
        block.origin = "visual";
        block.position = Some(position.to_owned());
        block.region_role = Some("region");
        children.push(plan.insert(block));
    }
    children
}

pub(super) fn arrange(
    plan: &mut GeometricPlan,
    context: &GeometricContext<'_>,
    alignments: &HashMap<BlockId, ScopePlan>,
) -> Result<()> {
    identify_sibling_panes(plan, context)?;
    for key in plan.active_ids().collect::<Vec<_>>() {
        let parent = plan.block(key).ok_or(GeometryError::MissingBlock(key))?.clone();
        if parent.kind == "field" || plan.regions.rooted_at(key) {
            continue;
        }
        let prior = alignments.get(&key);
        let Some(scope) = scope_plan(plan, context, key, prior) else {
            continue;
        };
        // Respect the original region segmentation when its membership,
        // order and measured geometry are still valid.
        let relations = prior.filter(|prior| {
            prior.source_order == scope.source_order
                && prior.sources == scope.sources
                && prior.same_geometry(&scope)
                && prior.before == scope.before
                && prior.keep_together == scope.keep_together
        }).unwrap_or(&scope);
        let alignment = scope.alignment();
        let measured: HashMap<_, _> = alignment.items.iter().map(|item| (item.key, item)).collect();
        let unit_sources = &scope.sources;
        let mut replacements = HashMap::new();
        let mut consumed = HashSet::new();
        let mut trees = HashMap::new();
        let mut segment_members = HashSet::new();
        for segment in &relations.segments {
            let set: HashSet<_> = segment.iter().copied().collect();
            segment_members.extend(set.iter().copied());
            if relations
                .keep_together
                .iter()
                .any(|group| group.iter().any(|id| set.contains(id)) && !group.iter().all(|id| set.contains(id)))
            {
                trees.insert(segment[0], Region::leaf(segment.clone()));
                continue;
            }
            let items: Vec<_> = segment.iter().map(|id| measured[id].clone()).collect();
            let groups: Vec<_> = relations
                .keep_together
                .iter()
                .filter(|group| group.iter().all(|id| set.contains(id)))
                .cloned()
                .collect();
            let edges: Vec<_> = relations
                .before
                .iter()
                .filter(|(a, b)| set.contains(a) && set.contains(b))
                .copied()
                .collect();
            let pane_ids = pane_members(segment, plan, context);
            let reusable = (items.len() == alignment.items.len()).then_some(alignment);
            let region = partition(&items, &groups, &edges, reusable, &pane_ids)?;
            replacements.insert(segment[0], materialize(plan, &region, &parent.key, &measured));
            trees.insert(segment[0], region);
            consumed.extend(set);
        }
        let mut forest = Vec::new();
        let mut unplaced = Vec::new();
        for id in &parent.children {
            if let Some(region) = trees.remove(id) {
                if !unplaced.is_empty() {
                    forest.push(Region::leaf(std::mem::take(&mut unplaced)));
                }
                forest.push(region);
            } else if !segment_members.contains(id) {
                // Adjacent unresolved units share a local fallback scope.
                // Unknown bounds establish no partition between them.
                unplaced.push(*id);
            }
        }
        if !unplaced.is_empty() {
            forest.push(Region::leaf(unplaced));
        }
        let memberships = leaf_memberships(&forest)?;
        if memberships.len() != parent.children.len() || memberships.iter().any(|(id, _)| !unit_sources.contains_key(id)) {
            return Err(GeometryError::Invalid(
                "geometric region forest lost an original reading unit",
            ));
        }
        let mut leaves = HashMap::new();
        for (child, leaf) in memberships {
            for &source in &unit_sources[&child] {
                if leaves.insert(source, leaf).is_some() {
                    return Err(GeometryError::Invalid(
                        "geometric region source appears in multiple units",
                    ));
                }
            }
        }
        plan.regions.record(key, leaves);
        let mut children = Vec::new();
        for &child in &parent.children {
            if let Some(units) = replacements.remove(&child) {
                children.extend(units);
            } else if !consumed.contains(&child) {
                children.push(child);
            }
        }
        if children != parent.children {
            plan.block_mut(key).unwrap().children = children;
            plan.decisions.push(format!("geometric-regions:{}", parent.key));
        }
    }
    describe_panes(plan, context)?;
    organize_native_panes(plan, context)
}

fn confirmed_parent(plan: &GeometricPlan, source: NodeId) -> Option<NodeId> {
    match plan.native.parent_reports.get(&source)? {
        ParentReport::Confirmed(parent) => Some(*parent),
        _ => None,
    }
}

fn pane_role(role: &str) -> bool {
    matches!(role, "group" | "splitGroup" | "scrollArea" | "webArea" | "document")
}

fn enclosing_pane_frame(frame: &Box, scene: Option<&Box>) -> bool {
    !scene.is_some_and(|scene| scene.comparable(frame)
        && (frame.width < scene.width * 0.5 || frame.height < scene.height * 0.45))
}

fn pane_frame(frame: &Box, bounds: &Box) -> bool {
    frame.contains(bounds) && bounds.height >= frame.height * 0.9
        && bounds.width >= frame.width * 0.02
}

fn native_pane_candidate(
    context: &GeometricContext<'_>, nodes: &[(String, Value)], source: NodeId, parent: NodeId,
) -> bool {
    let (Some(frame), Some(bounds)) = (context.geometry.get(&parent), context.geometry.get(&source)) else {
        return false;
    };
    let Some((_, node)) = nodes.get(source.0) else { return false; };
    pane_frame(frame, bounds) && bounds.width <= frame.width * 0.98
        && original_role(context, source).is_some_and(|role| pane_role(&role))
        && !truth(node.get("states").and_then(|states| states.get("modal")))
}

fn projected_pane_owner(
    plan: &GeometricPlan, mut source: NodeId, known: &mut HashMap<NodeId, Option<(NodeId, BlockId)>>,
) -> Option<(NodeId, BlockId)> {
    let mut path = Vec::new();
    let owner = loop {
        if let Some(&owner) = known.get(&source) { break owner; }
        known.insert(source, None);
        path.push(source);
        if let Some((id, block)) = plan.source_block(source).and_then(|id| Some((id, plan.block(id)?))) {
            if block.layout != "source-only" {
                break (block.layout == "tree").then_some((source, id));
            }
        }
        let Some(parent) = confirmed_parent(plan, source) else { break None; };
        source = parent;
    };
    for source in path {
        known.insert(source, owner);
    }
    owner
}

fn native_pane_member(
    plan: &GeometricPlan, owner: NodeId, parents: &HashSet<NodeId>, source: NodeId,
    known: &mut HashMap<NodeId, Option<(NodeId, NodeId)>>,
) -> Option<(NodeId, NodeId)> {
    let mut path = Vec::new();
    let mut cursor = source;
    let pane = loop {
        if cursor == owner { break None; }
        if let Some(&pane) = known.get(&cursor) { break pane; }
        // Mark the path while walking so cycles also resolve to unknown.
        known.insert(cursor, None);
        path.push(cursor);
        let Some(parent) = confirmed_parent(plan, cursor) else { break None; };
        if parents.contains(&parent) { break Some((parent, cursor)); }
        cursor = parent;
    };
    for source in path {
        known.insert(source, pane);
    }
    pane
}

fn organize_native_panes(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    let Some(nodes) = context.facts.and_then(|facts| facts.observation.get("nodes")).and_then(Value::as_map) else {
        return Ok(());
    };
    let mut native_owners = HashSet::new();
    let mut owner_cache = HashMap::new();
    let mut projected_owners = HashMap::<(NodeId, BlockId), HashSet<NodeId>>::new();
    // The submitted parent edges also include native panes outside the
    // semantic display branch. A printed pane was handled by describe_panes.
    for &source in plan.native.children.keys() {
        if plan.source_block(source).is_some_and(|key| plan.block(key).is_some_and(|b| b.layout != "source-only"))
            || context.projection.anchor(source).is_some_and(|a| !a.visible_path)
        {
            continue;
        }
        let Some(parent) = confirmed_parent(plan, source).filter(|parent| !native_owners.contains(parent)) else {
            continue;
        };
        if !native_pane_candidate(context, nodes, source, parent) {
            continue;
        }
        native_owners.insert(parent);
        let Some((source, owner)) = projected_pane_owner(plan, parent, &mut owner_cache) else { continue };
        let Some(frame) = context.geometry.get(&source) else { continue };
        let Some(node) = context.projection.node(source) else { continue };
        if plan.block(owner).is_none_or(|block| block.children.len() < 2)
            || !(role(node) == "window" || pane_role(role(node)))
            || !frame.contains(&context.geometry[&parent])
            || !enclosing_pane_frame(&context.geometry[&parent], context.geometry.get(&plan.evidence[&source].scope))
        {
            continue;
        }
        projected_owners.entry((source, owner)).or_default().insert(parent);
    }
    let mut owners: Vec<_> = projected_owners.into_iter().collect();
    owners.sort_by_key(|((source, _), _)| source.0);
    for ((source, owner), native_parents) in owners {
        let children = plan.block(owner).ok_or(GeometryError::MissingBlock(owner))?.children.clone();
        let mut known = HashMap::new();
        let mut pane_cache = HashMap::new();
        let mut families = HashMap::<NodeId, HashSet<NodeId>>::new();
        let mut backing_sources = HashMap::new();
        let mut members = Vec::with_capacity(children.len());
        for &child in &children {
            let member = (|| {
                let block = plan.block(child)?;
                let target = block.primary_ref?;
                if block.layout == "source-only" || !plan.same_scope(&[source, target], context) {
                    return None;
                }
                let (parent, pane) = native_pane_member(plan, source, &native_parents, target, &mut known)?;
                let (Some(pane_bounds), Some(target_bounds)) = (context.geometry.get(&pane), context.geometry.get(&target)) else {
                    return None;
                };
                if !pane_bounds.contains(target_bounds)
                    || !*pane_cache.entry(pane).or_insert_with(|| native_pane_candidate(context, nodes, pane, parent))
                {
                    return None;
                }
                let sources = plan.block_sources(child);
                let same_pane = plan.same_scope(&sources, context) && sources.iter().all(|&source_ref| {
                    native_pane_member(plan, source, &native_parents, source_ref, &mut known) == Some((parent, pane))
                });
                backing_sources.insert(child, sources);
                if !same_pane {
                    return None;
                }
                families.entry(parent).or_default().insert(pane);
                Some(pane)
            })();
            members.push(member);
        }
        let mut positions = HashMap::new();
        for (parent, panes) in families {
            let frame = &context.geometry[&parent];
            let mut panes: Vec<_> = panes.into_iter().collect();
            panes.sort_by(|left, right| cmp(context.geometry[left].x, context.geometry[right].x));
            if panes.len() < 2
                || panes.iter().map(|pane| context.geometry[pane].width).sum::<f64>() < frame.width * 0.85
                || panes.windows(2).any(|pair| context.geometry[&pair[0]].right() > context.geometry[&pair[1]].x)
            {
                continue;
            }
            for (index, &pane) in panes.iter().enumerate() {
                positions.insert(pane, pane_position(index, panes.len()));
            }
        }
        if positions.is_empty() { continue; }
        let owner_key = plan.block(owner).unwrap().key.clone();
        let mut output = Vec::new();
        let mut leaves = HashMap::new();
        let mut used = HashSet::new();
        let mut wrapped = false;
        let mut offset = 0;
        for group in members.chunk_by(|left, right| left.is_some() && left == right) {
            let run = &children[offset..offset + group.len()];
            offset += group.len();
            let pane = group[0].and_then(|pane| positions.get(&pane).map(|&position| (pane, position)));
            let sources: Vec<_> = run.iter().flat_map(|&child| {
                backing_sources.remove(&child).unwrap_or_else(|| plan.block_sources(child))
            }).collect();
            leaves.extend(sources.into_iter().map(|source| (source, offset)));
            let Some((pane, position)) = pane.filter(|(pane, _)| used.insert(*pane)) else {
                output.extend_from_slice(run);
                continue;
            };
            // Preserve established subregions when their complete blocks are
            // consecutive in the same confirmed native pane.
            wrapped = true;
            if let [only] = *run {
                let block = plan.block_mut(only).ok_or(GeometryError::MissingBlock(only))?;
                if block.primary_ref == Some(pane) {
                    block.kind = "region";
                    block.position = Some(position.to_owned());
                    block.region_role.get_or_insert("region");
                    output.push(only);
                    continue;
                }
            }
            let key = synthetic_key("native-pane", &owner_key, &[nodes[pane.0].0.as_str()]);
            let mut region = Block::new(key, "region", None, run.to_vec());
            region.origin = "visual";
            region.layout = "regions";
            region.position = Some(position.to_owned());
            region.region_role = Some("region");
            output.push(plan.insert(region));
        }
        if wrapped {
            plan.block_mut(owner).unwrap().children = output;
            if !plan.regions.rooted_at(owner) {
                plan.regions.record(owner, leaves);
            }
            plan.decisions.push(format!("geometric-elided-panes:{owner_key}"));
        }
    }
    Ok(())
}

fn pane_position(index: usize, count: usize) -> &'static str {
    if index == 0 { "left" } else if index + 1 == count { "right" } else { "middle" }
}

fn identify_sibling_panes(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    let mut layouts = Vec::new();
    for owner in plan.active_ids() {
        let parent = plan.block(owner).ok_or(GeometryError::MissingBlock(owner))?;
        let Some(source) = parent.primary_ref else { continue };
        let Some(node) = context.projection.node(source) else { continue };
        let Some(frame) = context.geometry.get(&source) else { continue };
        let scene = context.geometry.get(&plan.evidence[&source].scope);
        // Require pane-sized branches when the enclosing window was measured.
        if parent.children.len() < 2
            || !matches!(role(node), "window" | "group" | "webArea" | "document" | "splitGroup" | "scrollArea")
            || !enclosing_pane_frame(frame, scene)
        {
            continue;
        }
        let mut columns: Vec<_> = parent.children.iter().filter_map(|&id| {
            let pane = plan.block(id)?;
            let ref_ = pane.primary_ref?;
            let pane_node = context.projection.node(ref_)?;
            let bounds = context.geometry.get(&ref_)?;
            if pane.layout != "tree" || pane.children.is_empty()
                || !pane_role(role(pane_node))
                || truth(pane_node.field("modal"))
                || plan.evidence[&ref_].hidden
                || original_parent(plan, ref_) != (Some(source), true)
                || !pane_frame(frame, bounds)
            {
                return None;
            }
            Some((id, ref_, bounds))
        }).collect();
        if columns.len() < 2
            || !columns.iter().any(|(id, _, _)| plan.block(*id).is_some_and(|block| block.kind == "tree"))
            || columns.iter().map(|(_, _, bounds)| bounds.width).sum::<f64>() < frame.width * 0.85
        {
            continue;
        }
        columns.sort_by(|a, b| cmp(a.2.x, b.2.x));
        if columns.windows(2).any(|pair| pair[0].2.right() > pair[1].2.x)
            || !plan.same_scope(&columns.iter().map(|(_, id, _)| *id).collect::<Vec<_>>(), context)
        {
            continue;
        }
        layouts.push(columns.into_iter().map(|(id, _, _)| id).collect::<Vec<_>>());
    }
    for panes in layouts {
        for (index, &id) in panes.iter().enumerate() {
            let position = pane_position(index, panes.len());
            let block = plan.block_mut(id).ok_or(GeometryError::MissingBlock(id))?;
            block.kind = "region";
            block.position = Some(position.to_owned());
            block.region_role.get_or_insert("region");
            let decision = format!("geometric-native-pane:{}:{position}", block.key);
            plan.decisions.push(decision);
        }
    }
    Ok(())
}

fn describe_panes(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    let parents = plan
        .active_ids()
        .map(|key| plan.block(key).unwrap().clone())
        .collect::<Vec<_>>();
    for parent in parents {
        if matches!(parent.kind, "table" | "collection" | "record") {
            continue;
        }
        let panes = pane_columns(&parent.children, plan, context);
        for (index, id) in panes.iter().copied().enumerate() {
            let position = if index == 0 {
                "left"
            } else if index + 1 == panes.len() {
                "right"
            } else {
                "middle"
            };
            let block = plan.block_mut(id).ok_or(GeometryError::MissingBlock(id))?;
            if block.position.as_deref() != Some(position) {
                block.position = Some(position.to_owned());
                let decision = format!("geometric-native-pane:{}:{position}", block.key);
                plan.decisions.push(decision);
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        facts::FactSnapshot,
        projection::{Projection, ProjectionOptions},
        wire::decode_json,
    };

    #[test]
    fn original_panes_need_no_elision_log_and_cannot_rebind_or_cross_unknown_members() {
        let value = |text: &str| decode_json(text.as_bytes()).unwrap();
        let aliases = (0..12).map(|id| (id.to_string(), NodeId(id))).collect();
        let projection = Projection::prepare(value(r#"{
            "ref":"0", "role":"window", "children":[
                {"ref":"5", "role":"group", "name":"Left one", "children":[
                    {"ref":"10", "role":"button", "name":"Inside A", "children":[]},
                    {"ref":"11", "role":"button", "name":"Inside B", "children":[]}
                ]},
                {"ref":"6", "role":"button", "name":"Left two", "children":[]},
                {"ref":"4", "role":"button", "name":"Between", "children":[]},
                {"ref":"8", "role":"button", "name":"Left interrupted", "children":[]},
                {"ref":"7", "role":"button", "name":"Right one", "children":[]},
                {"ref":"9", "role":"button", "name":"Ambiguous", "children":[]}
            ]
        }"#), &aliases, ProjectionOptions::default()).unwrap();
        let snapshot = FactSnapshot {
            observation: value(r#"{"nodes":{
                "0":{"role":"window"}, "1":{"role":"group"}, "2":{"role":"group"}, "3":{"role":"group"},
                "4":{"role":"button"}, "5":{"role":"button"}, "6":{"role":"button"},
                "7":{"role":"button"}, "8":{"role":"button"}, "9":{"role":"button"},
                "10":{"role":"button"}, "11":{"role":"button"}
            }}"#),
            facts: value(r#"{"relations":[
                {"source":"0", "kind":"children", "state":"complete", "certainty":"confirmed", "targets":["1","4"]},
                {"source":"1", "kind":"children", "state":"complete", "certainty":"confirmed", "targets":["2","3"]},
                {"source":"2", "kind":"children", "state":"complete", "certainty":"confirmed", "targets":["5","6","8","9"]},
                {"source":"3", "kind":"children", "state":"complete", "certainty":"confirmed", "targets":["7","9"]},
                {"source":"5", "kind":"children", "state":"complete", "certainty":"confirmed", "targets":["10","11"]}
            ]}"#),
            metadata: Value::Null,
            query: Value::Null,
        };
        let geometry = [
            (0, 0., 0., 1000., 600.), (1, 0., 20., 1000., 580.),
            (2, 0., 20., 450., 580.), (3, 450., 20., 550., 580.),
            (4, 250., 5., 60., 20.), (5, 10., 80., 60., 20.), (6, 10., 110., 60., 20.),
            (7, 475., 80., 60., 20.), (8, 10., 140., 60., 20.), (9, 475., 120., 60., 20.),
            (10, 15., 80., 25., 20.), (11, 40., 80., 30., 20.),
        ].into_iter().map(|(source, x, y, width, height)| {
            (NodeId(source), Box { space: "window".into(), x, y, width, height })
        }).collect();
        let context = GeometricContext {
            projection: &projection, geometry: &geometry, facts: Some(&snapshot), shapes: None,
        };
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        let inner = plan.source_block(NodeId(5)).unwrap();
        plan.regions.record(inner, HashMap::from([(NodeId(10), 0), (NodeId(11), 1)]));
        let root = plan.roots[0];
        let original_order = plan.block_sources(root);
        organize_native_panes(&mut plan, &context).unwrap();
        let plan = plan.freeze().unwrap();
        let members = &plan.block(root).unwrap().children;
        assert_eq!(members.len(), 5);
        assert_eq!(plan.block_sources(root), original_order);
        for (index, position, refs) in [(0, "left", vec![5, 10, 11, 6]), (3, "right", vec![7])] {
            let region = plan.block(members[index]).unwrap();
            assert_eq!(region.position.as_deref(), Some(position));
            assert!(region.primary_ref.is_none() && region.source_refs.is_empty());
            assert_eq!(plan.block_sources(members[index]), refs.into_iter().map(NodeId).collect::<Vec<_>>());
        }
        for (index, original) in [(1, 4), (2, 8), (4, 9)] {
            assert_eq!(plan.block(members[index]).unwrap().primary_ref, Some(NodeId(original)));
        }

        let mut mixed = GeometricPlan::seed(&context, true).unwrap();
        let root = mixed.roots[0];
        let left = mixed.source_block(NodeId(5)).unwrap();
        let ambiguous = mixed.source_block(NodeId(9)).unwrap();
        mixed.block_mut(left).unwrap().children.push(ambiguous);
        mixed.block_mut(root).unwrap().children.retain(|&child| child != ambiguous);
        organize_native_panes(&mut mixed, &context).unwrap();
        assert_eq!(mixed.block(root).unwrap().children[0], left);
        assert_eq!(mixed.block_sources(left), [NodeId(5), NodeId(10), NodeId(11), NodeId(9)]);

        let mut overlapping = geometry.clone();
        overlapping.get_mut(&NodeId(3)).unwrap().x = 430.;
        let context = GeometricContext { geometry: &overlapping, ..context };
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        let root = plan.roots[0];
        organize_native_panes(&mut plan, &context).unwrap();
        assert_eq!(plan.block(root).unwrap().children.len(), 6);
        assert_eq!(plan.block_sources(root), original_order);
    }
}
