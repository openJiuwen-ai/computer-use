// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Share equivalent child coverage at a displayed ancestor while preserving
//! the original per-target evidence for details and comparison.

use std::collections::{HashMap, HashSet};
use std::hash::Hash;

use super::super::{numbering::NodeId, projection::Projection, render::atoms::{coverage_lines, AtomPlan, Coverage}, value::Value};
use super::has_value;

pub(crate) struct CoverageBlock<'a, B> {
    pub(crate) primary: Option<NodeId>,
    pub(crate) source_refs: &'a [NodeId],
    pub(crate) children: &'a [B],
    pub(crate) logical_records: bool,
}

#[derive(Debug, Eq, PartialEq)]
pub(crate) struct SharedCoverage {
    pub(crate) refs: Vec<NodeId>,
    pub(crate) detail: String,
    pub(crate) scope: NodeId,
    pub(crate) inspection: Inspection,
}

#[derive(Debug, Eq, PartialEq)]
pub(crate) enum Inspection {
    None,
    Row,
    First { start: i64, end: i64, columns: Vec<i64> },
    Following,
}

#[derive(Debug)]
pub(crate) struct CoveragePlan<B> {
    pub(crate) by_block: Vec<(B, Vec<SharedCoverage>)>,
    pub(crate) omitted_refs: HashSet<NodeId>,
}

#[derive(Debug, Eq, PartialEq)]
pub(crate) enum CoverageError {
    MissingSource,
    MissingAtom,
    MissingBlock,
    InvalidForest,
}

impl<B> Default for CoveragePlan<B> {
    fn default() -> Self {
        Self { by_block: Vec::new(), omitted_refs: HashSet::new() }
    }
}

fn boundary(role: Option<&Value>) -> bool {
    matches!(role.and_then(Value::as_str), Some("window" | "sheet" | "menuBar" | "menu"))
}

fn original_scope(source: &Projection, id: NodeId) -> Result<NodeId, CoverageError> {
    let mut current = Some(id);
    let mut visited = HashSet::new();
    while let Some(id) = current {
        if !visited.insert(id) { return Err(CoverageError::InvalidForest); }
        let node = source.node(id).ok_or(CoverageError::MissingSource)?;
        let role = node.native_fields.iter().find(|(key, _)| key == "role").map(|(_, value)| value);
        if boundary(role) { return Ok(id); }
        current = node.parent;
    }
    source.node(id).map(|node| node.scope).ok_or(CoverageError::MissingSource)
}

#[derive(Clone, Copy, Eq, Hash, PartialEq)]
struct Page<'a> {
    total: i64,
    start: i64,
    end: i64,
    read: i64,
    reason: &'a str,
}

fn partial_page<'a>(source: &Projection, coverage: &'a Coverage, id: NodeId) -> Option<Page<'a>> {
    let (start, end, total, read) = (coverage.start?, coverage.end?, coverage.total?, coverage.read?);
    let reason = coverage.reason.as_deref().filter(|reason| !reason.is_empty())?;
    if coverage.unexpanded_menu || coverage.enumeration_unsupported || coverage.next.is_some()
        || !coverage.omissions.is_empty() || !(0 <= start && start <= end && end <= total)
        || !(0 <= read && read <= end - start && read < total)
    {
        return None;
    }
    let node = source.node(id)?;
    let check = |fields: &[(String, Value)], children: &[NodeId]| {
        let field = |key: &str| fields.iter().find(|(name, _)| name == key).map(|(_, value)| value);
        field("childrenStart") == Some(&Value::Int(start)) && field("childrenEnd") == Some(&Value::Int(end))
            && field("childCount") == Some(&Value::Int(total))
            && field("partialReason").and_then(Value::as_str) == Some(reason)
            && !has_value(field("childOmissions")) && field("nextChildOffset").is_none()
            && field("childrenRead").and_then(Value::as_i64).unwrap_or(children.len() as i64) == read
    };
    if !check(&node.fields, &node.children) || !check(&node.native_fields, &node.native_children) { return None; }
    Some(Page { total, start, end, read, reason })
}

fn common_prefix<B: Eq>(shared: &mut Vec<B>, next: &[B]) {
    let common = shared.iter().zip(next).take_while(|(left, right)| left == right).count();
    shared.truncate(common);
}

/// No cursor or read count can be invented for missing children. Share
/// only the explanation, with the actual recovery call for every member.
fn unread_cell<'a>(source: &Projection, coverage: &'a Coverage, id: NodeId) -> Option<(NodeId, &'a str, Option<i64>)> {
    if coverage.total.is_some() || coverage.read.is_some_and(|n| n != 0)
        || coverage.start.is_some() || coverage.end.is_some() || coverage.next.is_some()
        || coverage.unexpanded_menu || coverage.enumeration_unsupported || coverage.observation_only
        || !coverage.omissions.is_empty()
    { return None; }
    let reason = coverage.reason.as_deref().filter(|s| !s.is_empty())?;
    let node = source.node(id)?;
    let parent = node.parent?;
    if !node.children.is_empty() || node.field("role")?.as_str() != Some("cell")
        || node.field("partialReason")?.as_str() != Some(reason)
        || node.field("blockedBy") != source.node(parent)?.field("blockedBy")
        || node.scope != source.node(parent)?.scope
    { return None; }
    Some((parent, reason, coverage.read))
}

/// Keep the recipients on their own records. Only share the reason and a
/// concrete call when a rectangle of observed, unit-span cells has the same gap.
fn cell_run(source: &Projection, group: &SharedCoverage) -> Option<(NodeId, i64, Vec<i64>)> {
    let first = source.node(*group.refs.first()?)?;
    let table = first.parent?;
    let mut row = None;
    let mut columns = Vec::with_capacity(group.refs.len());
    for &id in &group.refs {
        let cell = source.node(id)?;
        if cell.parent != Some(table) || cell.scope != group.scope { return None; }
        let coordinate = |key| {
            let range = cell.field(key)?;
            let start = range.get("location")?.as_i64()?.checked_add(1)?;
            (start > 0 && range.get("length")?.as_i64()? == 1).then_some(start)
        };
        let current = coordinate("rowRange")?;
        let column = coordinate("columnRange")?;
        if *row.get_or_insert(current) != current || columns.last().is_some_and(|last| *last >= column) {
            return None;
        }
        columns.push(column);
    }
    Some((table, row?, columns))
}

fn factor_cell_runs<B>(source: &Projection, rows: &mut [(B, Vec<SharedCoverage>)]) {
    if rows.len() < 3 { return; }
    let mut run = 0;
    while run < rows.len() {
        let [first] = rows[run].1.as_slice() else { run += 1; continue };
        let Some((table, start, columns)) = cell_run(source, first) else { run += 1; continue };
        let mut stop = run + 1;
        let mut end = start;
        while let Some((_, groups)) = rows.get(stop) {
            let [next] = groups.as_slice() else { break };
            if first.scope != next.scope || first.detail != next.detail { break; }
            let Some((parent, number, slots)) = cell_run(source, next) else { break };
            if table != parent || end.checked_add(1) != Some(number) || columns != slots { break; }
            end = number;
            stop += 1;
        }
        if stop - run >= 3 && columns.len() <= 8 {
            rows[run].1[0].inspection = Inspection::First { start, end, columns };
            for (_, groups) in &mut rows[run + 1..stop] {
                groups[0].inspection = Inspection::Following;
            }
        }
        run = stop;
    }
}

pub(crate) fn plan<'a, B: Copy + Eq + Hash + 'a>(
    source: &Projection,
    atoms: &AtomPlan,
    roots: &[B],
    target_refs: &[NodeId],
    block: impl Fn(B) -> Option<CoverageBlock<'a, B>>,
) -> Result<CoveragePlan<B>, CoverageError> {
    let mut pages = HashMap::new();
    let mut unread = HashMap::new();
    for &reference in target_refs {
        let coverage = &atoms.atoms.get(&reference).ok_or(CoverageError::MissingAtom)?.coverage;
        if let Some(page) = partial_page(source, coverage, reference) {
            pages.insert(reference, page);
        } else if let Some(cell) = unread_cell(source, coverage, reference) {
            unread.insert(reference, cell);
        }
    }
    if pages.len() < 2 && unread.len() < 2 { return Ok(CoveragePlan::default()); }
    let mut plan = CoveragePlan::default();
    let mut paths = HashMap::<NodeId, Vec<B>>::new();
    let mut scopes = HashMap::new();
    let mut visited = HashSet::new();
    // Retain a single DFS stack. Complete branches never need a path copy.
    let mut path = Vec::new();
    let mut pending: Vec<_> = roots.iter().rev().map(|id| (*id, 0, *id)).collect();
    while let Some((id, depth, mut scope)) = pending.pop() {
        if !visited.insert(id) { return Err(CoverageError::InvalidForest); }
        let entry = block(id).ok_or(CoverageError::MissingBlock)?;
        if let Some(reference) = entry.primary {
            let node = source.node(reference).ok_or(CoverageError::MissingSource)?;
            if boundary(node.field("role")) { scope = id; }
        }
        path.truncate(depth);
        path.push(id);
        for reference in entry.source_refs {
            if !pages.contains_key(reference) { continue; }
            paths.insert(*reference, path.clone());
            scopes.insert(*reference, scope);
        }
        // Only the logical table writer emits a row/column coverage
        // heading. Never infer a table from some native range fields, or
        // allow two separate table blocks to share an explanation.
        if entry.logical_records && unread.len() >= 2 {
            let first = plan.by_block.len();
            for &row in entry.children {
                let record = block(row).ok_or(CoverageError::MissingBlock)?;
                let mut groups = Vec::<Vec<NodeId>>::new();
                let mut positions = HashMap::new();
                for &child in record.children {
                    let Some(reference) = block(child).and_then(|cell| cell.primary) else { continue };
                    let Some(&key) = unread.get(&reference) else { continue };
                    let index = *positions.entry(key).or_insert_with(|| { groups.push(Vec::new()); groups.len() - 1 });
                    groups[index].push(reference);
                }
                let mut shared = Vec::new();
                for refs in groups.into_iter().filter(|group| group.len() >= 2) {
                    let atom = &atoms.atoms[&refs[0]];
                    let lines = coverage_lines(atom);
                    let [detail, _] = lines.as_slice() else { continue };
                    let Some(detail) = detail.strip_prefix("Children: ") else { continue };
                    let scope = source.node(refs[0]).ok_or(CoverageError::MissingSource)?.scope;
                    plan.omitted_refs.extend(refs.iter().copied());
                    shared.push(SharedCoverage { refs, scope, detail: detail.to_owned(), inspection: Inspection::Row });
                }
                if !shared.is_empty() { plan.by_block.push((row, shared)); }
            }
            factor_cell_runs(source, &mut plan.by_block[first..]);
        }
        pending.extend(entry.children.iter().rev().map(|child| (*child, depth + 1, scope)));
    }
    let mut keys = HashMap::new();
    let mut candidates: Vec<(NodeId, Vec<NodeId>)> = Vec::new();
    for reference in target_refs {
        let Some(&page) = pages.get(reference) else { continue };
        let scope = original_scope(source, *reference)?;
        let shown_scope = scopes.get(reference).ok_or(CoverageError::MissingBlock)?;
        let index = *keys.entry((scope, *shown_scope, page)).or_insert_with(|| {
            candidates.push((scope, Vec::new()));
            candidates.len() - 1
        });
        candidates[index].1.push(*reference);
    }
    let mut owner_indexes = HashMap::new();
    for (scope, refs) in candidates {
        if refs.len() < 2 { continue; }
        let mut common = paths.get(&refs[0]).ok_or(CoverageError::MissingBlock)?.clone();
        let mut references_cost = 0usize;
        for reference in &refs {
            common_prefix(&mut common, paths.get(reference).ok_or(CoverageError::MissingBlock)?);
            let reference = &source.node(*reference).ok_or(CoverageError::MissingSource)?.reference;
            references_cost = references_cost.saturating_add(reference.chars().count() + 2);
        }
        let Some(owner) = common.last().copied() else { continue };
        let atom = atoms.atoms.get(&refs[0]).ok_or(CoverageError::MissingAtom)?;
        let Some(detail) = coverage_lines(atom).into_iter().next() else { continue };
        let detail = detail.strip_prefix("Children: ").unwrap_or(&detail);
        let width = detail.chars().count();
        let separate = refs.len().saturating_mul(10 + width);
        let shared = 24usize.saturating_add(width).saturating_add(references_cost);
        if shared >= separate { continue; }
        let index = *owner_indexes.entry(owner).or_insert_with(|| {
            plan.by_block.push((owner, Vec::new()));
            plan.by_block.len() - 1
        });
        plan.omitted_refs.extend(refs.iter().copied());
        plan.by_block[index].1.push(SharedCoverage { refs, detail: detail.to_owned(), scope, inspection: Inspection::None });
    }
    Ok(plan)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn node(reference: &str, role: &str, children: Vec<Value>, inspected: Option<i64>) -> Value {
        let mut data = vec![
            ("ref".to_owned(), Value::text(reference.to_owned())),
            ("role".to_owned(), Value::text(role.to_owned())),
            ("children".to_owned(), Value::Seq(children)),
        ];
        if let Some(inspected) = inspected {
            data.extend([
                ("childrenStart".to_owned(), Value::Int(0)),
                ("childrenEnd".to_owned(), Value::Int(inspected)),
                ("childCount".to_owned(), Value::Int(20)),
                ("partialReason".to_owned(), Value::text("gap".to_owned())),
            ]);
        }
        Value::Map(data)
    }

    #[test]
    fn a_complete_tree_does_not_need_a_second_ancestry_index() {
        let aliases = (0..2).map(|n| (n.to_string(), NodeId(n))).collect();
        let source = Projection::prepare(node("0", "window", vec![
            node("1", "group", vec![], None),
        ], None), &aliases, Default::default()).unwrap();
        let atoms = crate::render::atoms::plan_atoms(&source, &Default::default()).unwrap();
        let result = plan(&source, &atoms, &[0], &atoms.order, |_| panic!("no coverage claim to place")).unwrap();
        assert!(result.by_block.is_empty());
    }

    #[test]
    fn nearest_common_ancestor_receives_equivalent_hints_without_menu_boundary_leaks() {
        let aliases = (0..4).map(|id| (id.to_string(), NodeId(id))).collect();
        let source = Projection::prepare(node("0", "window", vec![
            node("1", "menuItem", vec![], Some(0)),
            node("2", "menuItem", vec![], Some(0)),
            node("3", "menuBarItem", vec![], Some(0)),
        ], None), &aliases, Default::default()).unwrap();
        let refs = [NodeId(0), NodeId(1), NodeId(2), NodeId(3)];
        let blocks = [1, 2, 3];
        let atoms = crate::render::atoms::plan_atoms(&source, &Default::default()).unwrap();
        let plan = plan(&source, &atoms, &[0], &refs, |id| {
            refs.get(id).map(|reference| CoverageBlock {
                primary: Some(*reference),
                logical_records: false,
                source_refs: std::slice::from_ref(reference),
                children: if id == 0 { &blocks } else { &[] },
            })
        }).unwrap();
        assert_eq!(plan.by_block.len(), 1);
        assert_eq!(plan.by_block[0].0, 0);
        assert_eq!(plan.by_block[0].1[0].refs, [NodeId(1), NodeId(2)]);
        assert_eq!(plan.omitted_refs, HashSet::from([NodeId(1), NodeId(2)]));
    }

    #[test]
    fn groups_equal_coverage_with_unavailable_native_slots() {
        let aliases = (0..4).map(|id| (id.to_string(), NodeId(id))).collect();
        let source = Projection::prepare(node("0", "window", vec![
            node("1", "group", vec![], Some(20)),
            node("2", "group", vec![], Some(20)),
            node("3", "group", vec![], Some(1)),
        ], None), &aliases, Default::default()).unwrap();
        let refs = [NodeId(0), NodeId(1), NodeId(2), NodeId(3)];
        let children = [1, 2, 3];
        let atoms = crate::render::atoms::plan_atoms(&source, &Default::default()).unwrap();
        let result = plan(&source, &atoms, &[0], &refs, |id| {
            refs.get(id).map(|reference| CoverageBlock {
                primary: Some(*reference),
                logical_records: false,
                source_refs: std::slice::from_ref(reference),
                children: if id == 0 { &children } else { &[] },
            })
        }).unwrap();
        assert_eq!(result.omitted_refs, HashSet::from([NodeId(1), NodeId(2)]));
    }
}
