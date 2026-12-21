// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Source-bound relationship and containment evidence for geometric scopes.

use std::collections::{HashMap, HashSet};

use super::{
    field_text, region_role_name, role, seq, truth, GeometricContext, GeometricPlan, NodeEvidence, ParentReport,
    Relation,
};
use crate::{
    numbering::NodeId, projection::ProjectionNode, semantic::presentation_role, unicode_tables::RTL_RANGES, value::Value,
};

fn fields<'a>(row: &'a [(String, Value)], key: &str) -> Option<&'a Value> {
    row.iter().find_map(|(name, value)| (name == key).then_some(value))
}

fn is_true(value: Option<&Value>) -> bool {
    value == Some(&Value::Bool(true))
}

fn is_false(value: Option<&Value>) -> bool {
    value == Some(&Value::Bool(false))
}

fn present(value: Option<&Value>) -> bool {
    value.is_some_and(|value| *value != Value::Null)
}

fn integer(value: &Value) -> Option<i128> {
    match value {
        Value::Int(value) => Some(i128::from(*value)),
        Value::BigInt(value) => value.parse().ok(),
        Value::Bool(value) => Some(i128::from(*value)),
        _ => None,
    }
}

fn incomplete(read: Option<&Value>, total: Option<&Value>, count: usize) -> bool {
    let read = read.map(integer).unwrap_or(Some(count as i128));
    let total = total.map(integer).unwrap_or(read);
    matches!((read, total), (Some(read), Some(total)) if read < total)
}

pub(super) fn node_evidence(node: &ProjectionNode) -> NodeEvidence {
    let native = |name| fields(&node.native_fields, name);
    let field = |name| node.field(name);
    NodeEvidence {
        scope: node.scope,
        incomplete: present(field("partialReason"))
            || present(native("partialReason"))
            || incomplete(native("childrenRead"), native("childCount"), node.native_children.len()),
        independent: truth(field("actions"))
            || ["pressable", "selectable", "editable", "focused", "selected"]
                .iter()
                .any(|name| is_true(field(name)))
            || field("capabilities")
                .and_then(Value::as_map)
                .is_some_and(|values| values.iter().any(|(_, value)| value.as_str() == Some("available"))),
        boundary: region_role_name(role(node))
            || matches!(
                role(node),
                "window" | "sheet" | "table" | "list" | "outline" | "row" | "cell" | "column" | "menu" | "menuBar"
            )
            || is_true(field("modal"))
            || matches!(field_text(node, "subrole"), Some("dialog" | "systemDialog" | "popover")),
        hidden: is_false(field("visible")) || is_false(field("showing")) || is_true(field("offscreen")),
    }
}

fn text<'a>(record: &'a Value, name: &str) -> Option<&'a str> {
    record.get(name).and_then(Value::as_str)
}

fn zero_offset(value: Option<&Value>, empty_known: bool) -> bool {
    match value {
        None | Some(Value::Int(0)) => true,
        Some(Value::Null) => empty_known,
        _ => false,
    }
}

fn exact_positions(value: Option<&Value>, count: usize, empty_known: bool) -> bool {
    match value {
        None => true,
        Some(Value::Null) => empty_known,
        Some(Value::Seq(values)) => {
            values.len() == count
                && values
                    .iter()
                    .enumerate()
                    .all(|(i, value)| value.as_i64() == Some(i as i64))
        }
        _ => false,
    }
}

fn total_equals(value: Option<&Value>, count: usize) -> bool {
    value.is_none_or(|value| integer(value) == Some(count as i128))
}

#[derive(Default)]
struct ParentState {
    roots: bool,
    uncertain: bool,
    parents: HashSet<NodeId>,
    missing_parent: bool,
}

/// The spatial pass already identified the caption. Require the original
/// one-child relationship too, so a nearby sibling remains only a hint.
pub(super) fn owned_visual_label(context: &GeometricContext<'_>, target: NodeId) -> Option<NodeId> {
    let control = context.projection.node(target)?;
    let [child] = control.native_children.as_slice() else { return None };
    let label = context.projection.node(*child)?;
    (label.parent == Some(target) && field_text(control, "visualLabelRef") == Some(label.reference.as_str()))
        .then_some(*child)
}

impl super::SourceRelations {
    pub(super) fn from_context(context: &GeometricContext<'_>) -> Self {
        if let Some(snapshot) = context.facts {
            return Self::capture(snapshot);
        }
        let mut graph = Self::default();
        for &id in &context.projection.source_order {
            let Some(node) = context.projection.node(id) else { continue };
            graph.parent_reports.insert(node.id, ParentReport::Semantic(node.parent));
        }
        graph
    }

    pub(crate) fn capture(snapshot: &crate::facts::FactSnapshot) -> Self {
        let nodes = snapshot
            .observation
            .get("nodes")
            .and_then(Value::as_map)
            .unwrap_or_default();
        let ids: HashMap<_, _> = nodes
            .iter()
            .enumerate()
            .map(|(index, (token, _))| (token.as_str(), NodeId(index)))
            .collect();
        let mut states: HashMap<_, ParentState> = ids.values().map(|id| (*id, ParentState::default())).collect();
        let mut graph = Self::default();
        for relation in seq(snapshot.facts.get("relations")) {
            let source = text(relation, "source").and_then(|token| ids.get(token)).copied();
            let Some(kind) = text(relation, "kind") else { continue };
            let raw_targets = seq(relation.get("targets"));
            let targets = raw_targets
                .iter()
                .filter_map(|value| value.as_str().and_then(|token| ids.get(token)))
                .copied()
                .collect::<Vec<_>>();
            let confirmed = text(relation, "certainty") == Some("confirmed");
            let state = text(relation, "state");
            let enumerated = relation
                .get("enumeration")
                .is_none_or(|value| value.as_str() == Some("enumerated"));
            let empty_known = raw_targets.is_empty() && relation.get("total").and_then(integer) == Some(0);
            let absent = state == Some("absent") && confirmed && empty_known;
            let complete = (state == Some("complete") || absent)
                && targets.len() == raw_targets.len()
                && zero_offset(relation.get("offset"), empty_known)
                && total_equals(relation.get("total"), targets.len())
                && exact_positions(relation.get("positions"), targets.len(), empty_known);
            // A reported endpoint may be usable even when enumeration was partial.
            // Failed probes and missing endpoints contribute no printing constraint.
            if matches!(kind, "flows_to" | "flows_from") && !(confirmed
                && matches!(state, Some("complete" | "partial")) && !targets.is_empty()) { continue; }
            let unsupported = matches!(kind, "labelled_by" | "labels") && state == Some("unsupported")
                && raw_targets.is_empty() && total_equals(relation.get("total"), 0);
            if kind == "parent" {
                if let Some(report) = source.and_then(|id| states.get_mut(&id)) {
                    let reliable = confirmed
                        && matches!(state, Some("complete" | "absent"))
                        && enumerated
                        && zero_offset(relation.get("offset"), false)
                        && total_equals(relation.get("total"), raw_targets.len())
                        && exact_positions(relation.get("positions"), raw_targets.len(), false);
                    if !reliable {
                        report.uncertain = true;
                    } else if raw_targets.is_empty() {
                        report.roots = true;
                    } else {
                        report.parents.extend(targets.iter().copied());
                        report.missing_parent |= targets.len() != raw_targets.len();
                    }
                }
            } else if kind == "children" {
                // A sampled children relation can have unavailable slots. Its
                // confirmed targets still establish ownership for those slots;
                // collection-level coverage remains in Relation::complete.
                let reliable = confirmed && matches!(state, Some("complete" | "partial"));
                for target in &targets {
                    let report = states.get_mut(target).expect("known source");
                    match (reliable, source) {
                        (true, Some(source)) => {
                            report.parents.insert(source);
                        }
                        (true, None) => report.missing_parent = true,
                        _ => report.uncertain = true,
                    }
                }
            }
            if let Some(source) = source {
                graph.push(Relation {
                    source,
                    property: text(relation, "property").unwrap_or_default().to_owned(),
                    kind: kind.to_owned(),
                    targets,
                    complete,
                    confirmed,
                }, unsupported);
            }
        }
        graph.parent_reports = states
            .into_iter()
            .map(|(id, state)| {
                let report = if state.parents.len() > 1
                    || state.roots && (!state.parents.is_empty() || state.missing_parent)
                    || state.missing_parent && !state.parents.is_empty()
                {
                    ParentReport::Conflict
                } else if let Some(parent) = state.parents.into_iter().next() {
                    // A partial read on another relationship is not evidence of a
                    // different parent when a captured edge is already confirmed.
                    ParentReport::Confirmed(parent)
                } else if state.roots && !state.uncertain {
                    ParentReport::Root
                } else {
                    ParentReport::Unknown
                };
                (id, report)
            })
            .collect();
        graph
    }
}

pub(super) fn original_parent(plan: &GeometricPlan, id: NodeId) -> (Option<NodeId>, bool) {
    match plan.native.parent_reports.get(&id) {
        Some(ParentReport::Confirmed(id)) => (Some(*id), true),
        Some(ParentReport::Root) => (None, true),
        Some(ParentReport::Semantic(id)) => (*id, true),
        _ => (None, false),
    }
}

pub(super) fn original_role(context: &GeometricContext<'_>, id: NodeId) -> Option<String> {
    if let Some(node) = context.projection.node(id) {
        return fields(&node.native_fields, "role")
            .and_then(Value::as_str)
            .map(str::to_owned);
    }
    let nodes = context.facts?.observation.get("nodes")?.as_map()?;
    let native = &nodes.get(id.0)?.1;
    Some(presentation_role(text(native, "role")))
}

fn ordered_role(role: &str, web_area: bool) -> bool {
    matches!(
        role,
        "list"
            | "outline"
            | "table"
            | "row"
            | "cell"
            | "column"
            | "document"
            | "menu"
            | "menuBar"
            | "toolbar"
            | "tabGroup"
    ) || web_area && role == "webArea"
}

pub(crate) fn ordered_ancestry(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    source: NodeId,
    include_source: bool,
    web_area: bool,
) -> bool {
    let (mut current, known) = if include_source {
        (Some(source), true)
    } else {
        original_parent(plan, source)
    };
    if !known {
        return true;
    }
    let mut seen = HashSet::new();
    while let Some(id) = current {
        if !seen.insert(id) {
            return true;
        }
        let Some(role) = original_role(context, id) else {
            return true;
        };
        if ordered_role(&role, web_area) {
            return true;
        }
        if matches!(role.as_str(), "window" | "sheet") {
            return false;
        }
        let (parent, known) = original_parent(plan, id);
        if !known {
            return true;
        }
        current = parent;
    }
    false
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub(crate) struct ReadingScope {
    first_boundary: Option<NodeId>,
    unresolved: Option<NodeId>,
}

impl ReadingScope {
    pub(crate) fn resolved(self) -> bool { self.unresolved.is_none() }

    fn within(self, id: NodeId, boundary: bool) -> Self {
        if boundary { Self { first_boundary: Some(id), ..self } } else { self }
    }
}

fn scope_step(plan: &GeometricPlan, context: &GeometricContext<'_>, id: NodeId) -> (bool, Option<NodeId>, Option<NodeId>) {
    let Some(role) = original_role(context, id) else { return (false, None, Some(id)) };
    if matches!(role.as_str(), "window" | "sheet") {
        return (true, None, None);
    }
    let isolated = context.projection.node(id).is_some_and(|node| {
        is_true(fields(&node.native_fields, "modal"))
            || matches!(
                fields(&node.native_fields, "subrole").and_then(Value::as_str),
                Some("dialog" | "alert" | "systemDialog" | "popover")
            )
    });
    let boundary = matches!(role.as_str(), "scrollArea" | "menu" | "menuBar") || isolated;
    let (parent, known) = original_parent(plan, id);
    (boundary, parent, (!known).then_some(id))
}

pub(super) fn reading_scopes(plan: &GeometricPlan, context: &GeometricContext<'_>) -> HashMap<NodeId, ReadingScope> {
    // Given the first boundary and the point where the walk became uncertain,
    // the original parent graph determines the entire sequence of boundaries.
    // Keep that pair per source without copying a long chain for every child.
    let mut scopes = HashMap::with_capacity(plan.native.parent_reports.len());
    let mut path: Vec<(NodeId, bool)> = Vec::new();
    let mut visiting = HashMap::new();
    for &source in plan.native.parent_reports.keys().chain(&plan.target_refs) {
        if scopes.contains_key(&source) { continue; }
        let mut current = source;
        let mut scope = loop {
            if let Some(&known) = scopes.get(&current) { break known; }
            if let Some(start) = visiting.insert(current, path.len()) {
                // For nodes on the cycle the traversal ends when it meets its
                // own starting point again. Find each node's first boundary
                // with one backward walk, including boundaries before the wrap.
                let cycle = &path[start..];
                let mut first = cycle.iter().find_map(|&(id, boundary)| boundary.then_some(id));
                for &(id, boundary) in cycle.iter().rev() {
                    if boundary { first = Some(id); }
                    scopes.insert(id, ReadingScope { first_boundary: first, unresolved: Some(id) });
                    visiting.remove(&id);
                }
                path.truncate(start);
                break scopes[&current];
            }
            let (boundary, parent, unresolved) = scope_step(plan, context, current);
            path.push((current, boundary));
            let Some(parent) = parent else {
                break ReadingScope { first_boundary: None, unresolved };
            };
            current = parent;
        };
        for (id, boundary) in path.drain(..).rev() {
            scope = scope.within(id, boundary);
            scopes.insert(id, scope);
            visiting.remove(&id);
        }
    }
    scopes
}

pub(crate) fn reading_scope(plan: &GeometricPlan, context: &GeometricContext<'_>, source: NodeId) -> ReadingScope {
    plan.reading_scopes.get(&source).copied().unwrap_or_else(|| {
        let (boundary, _, unresolved) = scope_step(plan, context, source);
        ReadingScope { first_boundary: boundary.then_some(source), unresolved }
    })
}

pub(crate) fn source_partition(plan: &GeometricPlan, context: &GeometricContext<'_>, source: NodeId) -> Option<NodeId> {
    let (mut parent, mut known) = original_parent(plan, source);
    let mut seen = HashSet::new();
    while let Some(id) = parent.filter(|_| known) {
        if !seen.insert(id) {
            return None;
        }
        let node = context.projection.node(id)?;
        let field = |name| fields(&node.native_fields, name);
        if is_false(field("visible"))
            || is_false(field("showing"))
            || is_true(field("offscreen"))
        {
            return None;
        }
        let flattened = plan.source_block(id).and_then(|key| plan.block(key)).is_some_and(|block| block.layout == "source-only");
        let branching = node.native_children.len() != 1
            || field("childCount").and_then(integer).is_some_and(|total| total > 1);
        if !flattened && branching {
            return Some(id);
        }
        (parent, known) = original_parent(plan, id);
    }
    None
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(super) enum ReadingDirection { LeftToRight, RightToLeft, Source }

/// A reported direction applies to its reading scope. Text is only a hint
/// to keep the source order when no direction was explicitly supplied.
pub(super) fn directions(context: &GeometricContext<'_>) -> HashMap<NodeId, ReadingDirection> {
    let mut known = HashMap::new();
    // No comparison is possible for a single source. Its complete document
    // may be several MiB and is not needed to place a second item.
    if context.projection.source_order.len() < 2 { return known; }
    let mut pending: Vec<_> = context.projection.roots.iter().map(|&id| (id, None)).collect();
    let mut seen = HashSet::new();
    while let Some((id, inherited)) = pending.pop() {
        if !seen.insert(id) {
            continue;
        }
        let Some(node) = context.projection.node(id) else {
            continue;
        };
        let declared = match node.field("writingDirection").and_then(Value::as_str) {
            Some("rtl" | "right-to-left") => Some(ReadingDirection::RightToLeft),
            Some("ltr" | "left-to-right") => Some(ReadingDirection::LeftToRight),
            _ => inherited,
        };
        let hint = declared.or_else(|| {
            ["name", "value", "description", "help", "placeholder"]
                .iter()
                .filter_map(|key| fields(&node.native_fields, key).and_then(Value::as_str))
                .any(rtl)
                .then_some(ReadingDirection::Source)
        });
        if let Some(d) = hint {
            known.insert(id, d);
        }
        pending.extend(node.children.iter().filter_map(|&child| {
            let inner = context.projection.node(child)?;
            Some((child, if inner.scope == node.scope { declared } else { None }))
        }));
    }
    known
}

pub(super) fn row_direction(plan: &GeometricPlan, sources: impl Iterator<Item = NodeId>) -> ReadingDirection {
    let mut agreed = None;
    for d in sources.filter_map(|id| plan.directions.get(&id).copied()) {
        if d == ReadingDirection::Source || agreed.is_some_and(|prior| prior != d) {
            return ReadingDirection::Source;
        }
        agreed = Some(d);
    }
    agreed.unwrap_or(ReadingDirection::LeftToRight)
}

// Generated from exactly the same intervals as the full Unicode check.
// A negative page saves a binary search per ordinary document character.
const RTL_PAGES: [bool; 0x1100] = {
    let mut pages = [false; 0x1100];
    let mut i = 0;
    while i < RTL_RANGES.len() {
        let (start, end) = RTL_RANGES[i];
        let mut page = start >> 8;
        while page <= end >> 8 {
            pages[page as usize] = true;
            page += 1;
        }
        i += 1;
    }
    pages
};

pub(super) fn rtl(value: &str) -> bool {
    if value.is_ascii() { return false; }
    value.chars().any(|character| {
        let code = character as u32;
        RTL_PAGES[(code >> 8) as usize] && RTL_RANGES
            .binary_search_by(|&(start, end)| {
                if code < start {
                    std::cmp::Ordering::Greater
                } else if code > end {
                    std::cmp::Ordering::Less
                } else {
                    std::cmp::Ordering::Equal
                }
            })
            .is_ok()
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{facts::FactSnapshot, geometry::Geometry, projection::{Projection, ProjectionOptions}, wire::decode_json};

    #[test]
    fn direction_hint_agrees_with_all_unicode_rtl_intervals() {
        let mut ranges = RTL_RANGES.iter().peekable();
        for c in char::MIN..=char::MAX {
            let code = c as u32;
            while ranges.peek().is_some_and(|(_, last)| *last < code) { ranges.next(); }
            let expected = ranges.peek().is_some_and(|(start, _)| *start <= code);
            assert_eq!(rtl(c.encode_utf8(&mut [0; 4])), expected, "{code:x}");
        }
    }

    #[test]
    fn reading_scope_keeps_explicit_boundaries_and_local_parent_uncertainty() {
        let source = decode_json(br#"{"ref":"0","role":"window","children":[
            {"ref":"1","role":"group","children":[]},
            {"ref":"2","role":"scrollArea","children":[
             {"ref":"3","role":"button","children":[]},
             {"ref":"4","role":"button","children":[]}]},
            {"ref":"5","role":"menu","children":[{"ref":"6","role":"menuItem","children":[]}]}]}"#).unwrap();
        let aliases = (0..7).map(|id| (id.to_string(), NodeId(id))).collect();
        let projection = Projection::prepare(source, &aliases, ProjectionOptions::default()).unwrap();
        let geometry = Geometry::new();
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        let scope = |plan: &GeometricPlan, id| reading_scope(plan, &context, NodeId(id));
        assert_eq!(scope(&plan, 0), scope(&plan, 1));
        assert_eq!(scope(&plan, 2), scope(&plan, 3));
        assert_ne!(scope(&plan, 3), scope(&plan, 0));
        assert!(scope(&plan, 6).resolved());

        // Captured edges can contain a conflicting cycle. A descendant has
        // the same unresolved scope as its entry point into that cycle.
        std::sync::Arc::make_mut(&mut plan.native).parent_reports.insert(NodeId(2), ParentReport::Confirmed(NodeId(5)));
        std::sync::Arc::make_mut(&mut plan.native).parent_reports.insert(NodeId(5), ParentReport::Confirmed(NodeId(2)));
        plan.reading_scopes = reading_scopes(&plan, &context);
        assert_eq!(scope(&plan, 2), scope(&plan, 4));
        assert_eq!(scope(&plan, 5), scope(&plan, 6));
        assert_ne!(scope(&plan, 4), scope(&plan, 6));
        assert!(!scope(&plan, 4).resolved());
        assert!(scope(&plan, 1).resolved());

        std::sync::Arc::make_mut(&mut plan.native).parent_reports.insert(NodeId(2), ParentReport::Unknown);
        plan.reading_scopes = reading_scopes(&plan, &context);
        assert_eq!(scope(&plan, 2), scope(&plan, 4));
        assert_ne!(scope(&plan, 4), scope(&plan, 6));
        assert!(!scope(&plan, 6).resolved());
    }

    #[test]
    fn partial_parent_keeps_captured_siblings_in_the_same_partition() {
        let source = decode_json(br#"{"ref":"0","role":"window","partialReason":"time budget",
            "childCount":3,"childrenRead":2,"children":[
             {"ref":"1","role":"button","name":"Run","children":[]},
             {"ref":"2","role":"button","name":"Cancel","children":[]}]}"#).unwrap();
        let aliases = (0..3).map(|id| (id.to_string(), NodeId(id))).collect();
        let projection = Projection::prepare(source, &aliases, ProjectionOptions::default()).unwrap();
        let geometry = Geometry::new();
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
        let plan = GeometricPlan::seed(&context, true).unwrap();
        assert_eq!(source_partition(&plan, &context, NodeId(1)), Some(NodeId(0)));
        assert_eq!(source_partition(&plan, &context, NodeId(2)), Some(NodeId(0)));
    }

    #[test]
    fn unsupported_reading_flow_has_no_layout_endpoint() {
        let json = |s: &str| decode_json(s.as_bytes()).unwrap();
        let aliases = [("0".into(), NodeId(0)), ("1".into(), NodeId(1))].into_iter().collect();
        let projection = Projection::prepare(json(r#"{"ref":"0","role":"window","children":[
            {"ref":"1","role":"button","children":[]}]}"#), &aliases, ProjectionOptions::default()).unwrap();
        let snapshot = FactSnapshot {
            observation: json(r#"{"nodes":{"a":{},"b":{}}}"#),
            facts: json(r#"{"relations":[
                {"source":"a","kind":"flows_to","state":"unsupported","targets":[]},
                {"source":"b","kind":"flows_from","state":"unsupported","targets":[]},
                {"source":"a","kind":"flows_to","state":"partial","certainty":"confirmed","targets":["b"]},
                {"source":"b","kind":"flows_from","state":"partial","certainty":"confirmed","targets":["unresolved"]}
            ]}"#),
            metadata: Value::Null, query: Value::Null,
        };
        let geometry = Geometry::new();
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: Some(&snapshot), shapes: None };
        let relations = super::super::SourceRelations::from_context(&context).relations;
        assert_eq!(relations.len(), 1);
        assert_eq!(relations[0].targets, [NodeId(1)]);
        assert!(!relations[0].complete);
    }

    #[test]
    fn sampled_children_establish_ownership_for_confirmed_targets_only() {
        fn value(json: &str) -> Value { decode_json(json.as_bytes()).unwrap() }
        let aliases = (0..3).map(|id| (id.to_string(), NodeId(id))).collect();
        let projection = Projection::prepare(value(r#"{"ref":"0","role":"window","children":[
            {"ref":"1","role":"button","children":[]},
            {"ref":"2","role":"button","children":[]}]}"#), &aliases, ProjectionOptions::default()).unwrap();
        let geometry = Geometry::new();
        let snapshot = FactSnapshot {
            observation: value(r#"{"nodes":{"a":{},"b":{},"c":{}}}"#),
            facts: value(r#"{"relations":[
                {"source":"a","kind":"children","state":"partial","certainty":"confirmed",
                 "enumeration":"sampled","targets":["b"],"total":2,"positions":[0]},
                {"source":"b","kind":"parent","state":"unavailable","targets":[]},
                {"source":"a","kind":"children","state":"partial","certainty":"candidate",
                 "enumeration":"sampled","targets":["c"],"total":2,"positions":[1]}
            ]}"#),
            metadata: Value::Null,
            query: Value::Null,
        };
        let context = GeometricContext { projection: &projection, geometry: &geometry, facts: Some(&snapshot), shapes: None };
        let graph = super::super::SourceRelations::from_context(&context);
        let (relations, parents) = (graph.relations, graph.parent_reports);
        assert!(matches!(parents[&NodeId(1)], ParentReport::Confirmed(NodeId(0))));
        assert!(matches!(parents[&NodeId(2)], ParentReport::Unknown));
        assert!(relations.iter().all(|relation| !relation.complete));
    }
}
