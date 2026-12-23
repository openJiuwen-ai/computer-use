// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Comparison rows assembled from the final retained presentation evidence.

use std::collections::{HashMap, HashSet};

use crate::delivery_budget::{DeliveryBudget, DeliveryInterrupted};

use super::{
    signature::{sequence, Digest}, ComparisonNode, ComparisonTree, ContextNode, CurrentTree,
    DisplayOptions, DisplayRoot, InvalidContext, LayoutOrders, RootContexts, Scope, Signatures, Value,
};
use super::super::projection::Projection;

#[path = "prepared/compact.rs"]
mod compact;

pub(crate) use compact::prepare_compact_comparison;

type Fields = Vec<(String, Value)>;
type Result<T> = std::result::Result<T, InvalidPreparedComparison>;

#[derive(Debug, Eq, PartialEq)]
pub(crate) enum InvalidPreparedComparison {
    Evidence(&'static str),
    Context(InvalidContext),
    Interrupted,
}

impl From<DeliveryInterrupted> for InvalidPreparedComparison {
    fn from(_: DeliveryInterrupted) -> Self {
        Self::Interrupted
    }
}

/// All plans are owned Rust records and retain the corresponding interface
/// contract's field names and sequence order. A failed root supplies its exact
/// original member list and no projection.
pub(crate) struct PreparedRoot<'a> {
    pub reference: &'a str,
    pub members: &'a [String],
    pub projection: Option<&'a Projection>,
    pub interface: Option<&'a Value>,
    pub readable: Option<&'a Value>,
    pub groups: Option<&'a Value>,
    pub fields: Option<&'a Value>,
    pub atoms: Option<&'a Value>,
    pub outside_window_fields: &'a HashSet<String>,
}

fn required<'a>(row: &'a Value, key: &'static str) -> Result<&'a Value> {
    row.get(key).ok_or(InvalidPreparedComparison::Evidence(key))
}

fn rows<'a>(row: &'a Value, key: &'static str) -> Result<&'a [Value]> {
    required(row, key)?.as_seq().ok_or(InvalidPreparedComparison::Evidence(key))
}

fn fields<'a>(row: &'a Value, key: &'static str) -> Result<&'a [(String, Value)]> {
    required(row, key)?.as_map().ok_or(InvalidPreparedComparison::Evidence(key))
}

fn text<'a>(row: &'a Value, key: &'static str) -> Result<&'a str> {
    required(row, key)?.as_str().ok_or(InvalidPreparedComparison::Evidence(key))
}

fn tuple<const N: usize>(row: &Value, keys: [&'static str; N]) -> Result<Value> {
    Ok(Value::Seq(keys.into_iter().map(|key| required(row, key).cloned()).collect::<Result<_>>()?))
}

fn put(fields: &mut Fields, key: &str, value: Value) {
    if let Some((_, current)) = fields.iter_mut().find(|(name, _)| name == key) {
        *current = value;
    } else {
        fields.push((key.to_owned(), value));
    }
}

fn pair(key: &str, value: Value) -> Value {
    Value::Seq(vec![Value::text(key.to_owned()), value])
}

fn anchored_region(kind: &str, synthetic: bool, position: Option<&str>, labelled: bool) -> bool {
    synthetic && kind == "region" && (labelled || matches!(position, Some("left" | "right")))
}

fn block_signature(block: &Value, pattern: Option<&Value>) -> Result<Value> {
    const KEYS: [&str; 20] = [
        "key", "kind", "layout", "primary_ref", "source_refs", "children", "origin", "position", "label_ref",
        "shared_prefix_ref", "columns", "column_prefix_refs", "region_role", "field_target_ref", "member_roles",
        "heading_style", "visual_unit", "column_slots", "column_alignments", "record_entry_ref",
    ];
    // A region with a spatial or semantic anchor is still the same
    // containing region when its child membership changes.
    let synthetic = matches!(required(block, "primary_ref")?, Value::Null);
    let anchored = anchored_region(
        text(block, "kind")?, synthetic, block.get("position").and_then(Value::as_str),
        block.get("label_ref").and_then(Value::as_str).is_some(),
    );
    let logical_records = text(block, "layout")? == "logical-records";
    let mut result = Vec::with_capacity(KEYS.len() + 4 * usize::from(pattern.is_some()));
    for key in KEYS {
        let value = match key {
            "key" if anchored => Value::Null,
            "children" if !synthetic || anchored || logical_records => Value::Seq(Vec::new()),
            "visual_unit" if super::truth(block.get(key)) => Value::text("control".to_owned()),
            "visual_unit" => Value::Null,
            "record_entry_ref" => block.get(key).cloned().unwrap_or(Value::Null),
            _ => required(block, key)?.clone(),
        };
        result.push(pair(key, value));
    }
    if let Some(spans) = block.get("column_spans").filter(|v| v.as_seq().is_some_and(|s| !s.is_empty())) {
        result.push(pair("column_spans", spans.clone()));
    }
    if let Some(pattern) = pattern {
        result.push(pair("pattern_kind", required(pattern, "kind")?.clone()));
        result.push(pair("pattern_columns", required(pattern, "column_count")?.clone()));
        // The logical row path already records its own members and slots.
        // A change in that row has no effect on the table's other rows.
        if text(pattern, "kind")? != "logical-cells" {
            let pattern_rows = rows(pattern, "rows")?.iter().map(|row| tuple(row, ["key", "ref", "members", "slots"]));
            result.push(pair("pattern_rows", Value::Seq(pattern_rows.collect::<Result<_>>()?)));
            result.push(pair("pattern_remaining", required(pattern, "remaining_keys")?.clone()));
        }
    }
    Ok(Value::Seq(result))
}

fn layout_signatures(interface: &Value, out: &mut HashMap<String, Digest>) -> Result<()> {
    enum Visit<'a> { Enter(&'a str), Exit }
    let blocks: HashMap<_, _> = fields(interface, "blocks")?.iter().map(|(key, block)| (key.as_str(), block)).collect();
    let mut patterns = HashMap::new();
    for pattern in rows(interface, "geometric_patterns")? {
        patterns.insert(text(pattern, "owner_key")?, pattern);
    }
    let mut pending = Vec::new();
    fn push_layout_keys<'a>(pending: &mut Vec<Visit<'a>>, keys: &'a [Value]) -> Result<()> {
        for key in keys.iter().rev() {
            pending.push(Visit::Enter(key.as_str().ok_or(InvalidPreparedComparison::Evidence("block key"))?));
        }
        Ok(())
    }
    push_layout_keys(&mut pending, rows(interface, "roots")?)?;
    let mut path = Vec::new();
    let mut active = HashSet::new();
    let mut active_keys = Vec::new();
    while let Some(visit) = pending.pop() {
        let key = match visit {
            Visit::Enter(key) => key,
            Visit::Exit => {
                path.pop();
                active.remove(active_keys.pop().expect("entered layout path"));
                continue;
            }
        };
        if !active.insert(key) {
            return Err(InvalidPreparedComparison::Evidence("cyclic layout path"));
        }
        active_keys.push(key);
        let block = *blocks.get(key).ok_or(InvalidPreparedComparison::Evidence("layout block"))?;
        let signature = block_signature(block, patterns.get(key).copied())?;
        path.push(Signatures::default().value(&signature));
        let digest = sequence(&path);
        for reference in rows(block, "source_refs")? {
            let reference = reference.as_str().ok_or(InvalidPreparedComparison::Evidence("layout source reference"))?;
            out.insert(reference.to_owned(), digest);
        }
        pending.push(Visit::Exit);
        push_layout_keys(&mut pending, rows(block, "children")?)?;
    }
    Ok(())
}

fn readable_signatures(plan: &Value, out: &mut HashMap<String, Value>) -> Result<()> {
    let headings = fields(plan, "headings")?;
    for (reference, style) in fields(plan, "nodes")? {
        let style = tuple(style, ["note_slots", "block_slots", "note_actions", "toggle_slot", "glyph", "notes_only", "visual_row"])?;
        let mut related = Vec::new();
        for (key, heading) in headings {
            let owner = text(heading, "ref")?;
            let sources = rows(heading, "sources")?;
            if owner == reference || sources.iter().any(|source| source.as_str() == Some(reference)) {
                let caption = match required(heading, "caption")? {
                    Value::Null => Value::Null,
                    caption => tuple(caption, ["key", "value"] )?,
                };
                related.push(Value::Seq(vec![
                    Value::text(key.clone()), Value::text(owner.to_owned()), caption, Value::Seq(sources.to_vec()),
                    required(heading, "shared_index")?.clone(), required(heading, "transparent")?.clone(),
                ]));
            }
        }
        out.insert(reference.clone(), Value::Seq(vec![style, Value::Seq(related)]));
    }
    Ok(())
}

fn group_signatures(plan: &Value, out: &mut HashMap<String, Value>) -> Result<()> {
    for group in rows(plan, "groups")? {
        let references = rows(group, "projected_refs")?;
        let fragments = rows(group, "head")?.iter().chain(rows(group, "tail")?).map(|row| tuple(row, ["ref", "slot_key", "start", "end"]));
        let outline = rows(group, "outline")?.iter().map(|row| tuple(row, ["ref", "slot_key"]));
        let mut signature = vec![
            required(group, "kind")?.clone(), Value::Seq(references.to_vec()), required(group, "captured_records")?.clone(),
            Value::Seq(fragments.collect::<Result<_>>()?), Value::Seq(outline.collect::<Result<_>>()?),
        ];
        if text(group, "kind")? == "background" {
            for key in ["window_ref", "blockers", "directory_complete", "important_refs", "uncertain_refs", "nested_windows", "state_facts"] {
                signature.push(required(group, key)?.clone());
            }
        }
        let signature = Value::Seq(signature);
        for reference in references {
            let reference = reference.as_str().ok_or(InvalidPreparedComparison::Evidence("group source reference"))?;
            out.insert(reference.to_owned(), signature.clone());
        }
    }
    Ok(())
}

fn field_signatures(plan: &Value, out: &mut HashMap<String, Value>) -> Result<()> {
    for (_, field) in fields(plan, "fields")? {
        let target = text(field, "target_ref")?;
        let slots = rows(field, "target_slots")?.iter().map(|slot| tuple(slot, ["key", "label", "value", "format", "placement"]));
        out.insert(target.to_owned(), Value::Seq(slots.collect::<Result<_>>()?));
        for member in rows(field, "members")? {
            out.insert(text(member, "ref")?.to_owned(), Value::Seq(vec![
                Value::text(target.to_owned()), required(member, "mode")?.clone(), required(member, "consumed_slots")?.clone(),
            ]));
        }
    }
    Ok(())
}

fn covers_selection(interval: &(Value, Value), value: &Value) -> bool {
    let exact_integer = |value: &Value| matches!(value, Value::Int(_) | Value::BigInt(_));
    value.as_map().is_some_and(|fields| fields.len() == 2)
        && value.get("location").is_some_and(|value| exact_integer(value) && *value == interval.0)
        && value.get("length").is_some_and(|value| exact_integer(value) && *value == interval.1)
}

fn selection_claims<'a>(
    atoms: &'a Value,
    inactive_selections: &HashMap<String, (Value, Value)>,
    out: &mut HashSet<String>,
) -> Result<()> {
    for claim in rows(atoms, "field_claims")? {
        let reference = text(claim, "ref")?;
        if text(claim, "kind")? == "text-selection-summary"
            && text(claim, "field")? == "selectionRange"
            && claim.get("target").and_then(Value::as_str) == Some(reference)
            && inactive_selections.get(reference).is_some_and(|interval| {
                claim.get("value").is_some_and(|value| covers_selection(interval, value))
            })
        {
            out.insert(reference.to_owned());
        }
    }
    Ok(())
}

fn root_contexts(semantic: &Value) -> Result<RootContexts> {
    fields(semantic, "root_contexts")?.iter().map(|(reference, entries)| {
        let values = entries.as_seq().ok_or(InvalidPreparedComparison::Evidence("root context"))?;
        let mut context = Vec::with_capacity(values.len());
        for value in values {
            let pair = value.as_seq().ok_or(InvalidPreparedComparison::Evidence("root context owner"))?;
            let [owner, kind] = pair else { return Err(InvalidPreparedComparison::Evidence("root context owner")); };
            let owner = owner.as_str().ok_or(InvalidPreparedComparison::Evidence("root context owner"))?;
            let kind = kind.as_str().ok_or(InvalidPreparedComparison::Evidence("root context kind"))?;
            context.push((owner.to_owned(), kind.to_owned()));
        }
        Ok((reference.clone(), context))
    }).collect()
}

struct PreparedRow {
    reference: String,
    parent: Option<String>,
    depth: i64,
    fields: Fields,
    layout: Option<Digest>,
}

#[derive(Default)]
struct ComparisonEvidence {
    layouts: HashMap<String, Digest>,
    layout_orders: LayoutOrders,
    viewport_columns: HashMap<String, String>,
    field_layouts: HashMap<String, Value>,
    group_layouts: HashMap<String, Value>,
    readable_layouts: HashMap<String, Value>,
    collection_details: HashMap<crate::numbering::NodeId, HashSet<String>>,
    outline_levels: HashMap<crate::numbering::NodeId, Value>,
    row_cell_fields: HashMap<crate::numbering::NodeId, Value>,
    viewport_notes: HashMap<String, Vec<crate::compact::ViewportNote>>,
    outside: HashSet<String>,
    selected: HashSet<String>,
    versions: HashMap<String, Option<String>>,
}

struct ComparisonRoot<'a> {
    reference: &'a str,
    members: &'a [String],
    projection: Option<&'a Projection>,
    compact: Option<&'a crate::compact::CompactRoot>,
}

fn comparison_fields(
    node: &crate::projection::ProjectionNode, root: &ComparisonRoot<'_>, details: bool,
    evidence: &ComparisonEvidence,
) -> Result<Fields> {
    let mut fields: Fields = node.fields.iter().filter(|(key, _)| !matches!(key.as_str(), "children" | "native"))
        .cloned().collect();
    if let Some(compact) = root.compact.filter(|_| !details) {
        let actions = match compact.atoms.atoms.get(&node.id) {
            Some(atom) => atom.actions.as_slice(),
            None if !compact.atoms.demand.full(node.id) => &[],
            None => return Err(InvalidPreparedComparison::Evidence("comparison display atom")),
        };
        // Control membership guides composition. The resulting caption, editor
        // owner and layout are compared independently of their hidden carriers.
        fields.retain(|(key, _)| key != "control");
        // Use the same admitted actions as the compact tree. Keep whether the
        // owner's catalogue was observed as a separate coverage fact.
        if node.field("actions").is_some() {
            put(&mut fields, "actions", Value::Seq(Vec::new()));
        }
        if !actions.is_empty() {
            let actions = actions.iter().map(|action| Value::Seq(vec![
                Value::text(action.reference.clone()), Value::text(action.name.clone()),
                Value::text(action.label.clone()), Value::Bool(action.ambiguous), Value::Bool(action.item_invoke),
                action.record.get("description").cloned().unwrap_or(Value::Null),
            ])).collect();
            put(&mut fields, "_secondaryActions", Value::Seq(actions));
        }
        if let Some(omitted) = evidence.collection_details.get(&node.id) {
            fields.retain(|(key, _)| !omitted.contains(key));
        }
        if let Some(level) = evidence.outline_levels.get(&node.id) {
            put(&mut fields, "_outlineHeading", level.clone());
        }
        if let Some(cell_fields) = evidence.row_cell_fields.get(&node.id) {
            put(&mut fields, "_outlineCellFields", cell_fields.clone());
        }
        return Ok(fields);
    }
    let projection = root.projection.ok_or(InvalidPreparedComparison::Evidence("comparison source projection"))?;
    let source_ref = |id| projection.node(id).map(|source| Value::text(source.reference.clone()))
        .ok_or(InvalidPreparedComparison::Evidence("comparison source reference"));
    let source_refs = node.source_refs.iter().copied().map(source_ref).collect::<Result<_>>()?;
    let text_sources = node.text_sources.iter().map(|part| Ok(Value::Map(vec![
        ("sourceRef".to_owned(), source_ref(part.fact.source)?),
        ("attribute".to_owned(), Value::text(part.fact.attribute.clone())),
        ("field".to_owned(), Value::text(part.field.clone())), ("text".to_owned(), part.text.clone()),
    ]))).collect::<Result<_>>()?;
    put(&mut fields, "sourceRefs", Value::Seq(source_refs));
    put(&mut fields, "textSources", Value::Seq(text_sources));
    Ok(fields)
}

/// Keep native coverage distinctions that the display's child counts cannot
/// represent. Issue ordinals and cursor tokens belong to a single capture.
pub(super) fn relation_coverage<'a>(facts: &'a Value) -> HashMap<&'a str, Vec<Value>> {
    const COVERAGE_FIELDS: &[&str] = &[
        "property", "kind", "state", "certainty", "enumeration", "detail", "offset", "total",
        "positions", "inspectedCount", "unavailablePositions", "consistency", "targets",
    ];
    let mut by_source: HashMap<_, Vec<_>> = HashMap::new();
    for relation in facts.get("relations").and_then(Value::as_seq).unwrap_or_default() {
        let field = |key| relation.get(key).and_then(Value::as_str);
        let sampled = field("enumeration") == Some("sampled");
        let incomplete_children = field("kind") == Some("children")
            && (field("state") != Some("complete") || field("certainty") != Some("confirmed"));
        if !(sampled || incomplete_children) || matches!(field("state"), Some("absent" | "unsupported")) {
            continue;
        }
        if let Some(source) = field("source") {
            let mut coverage: Vec<_> = COVERAGE_FIELDS.iter().filter_map(|&key| {
                relation.get(key).map(|value| (key.to_owned(), value.clone()))
            }).collect();
            coverage.push(("canContinue".to_owned(), Value::Bool(relation.get("cursor").is_some())));
            by_source.entry(source).or_default().push(Value::Map(coverage));
        }
    }
    by_source
}

/// Materialize the same pre-text node facts used by the existing baseline. A
/// selection is eligible only when the caller owns the exact inactive interval
/// proof from the summary plan and this root publishes the matching atom claim.
pub(crate) fn prepare_comparison_tree(
    scope: Scope,
    options: DisplayOptions,
    indent: i64,
    semantic: &Value,
    facts: &Value,
    roots: &[PreparedRoot<'_>],
    inactive_selections: Option<&HashMap<String, (Value, Value)>>,
    budget: &mut DeliveryBudget<'_>,
) -> Result<CurrentTree> {
    let mut evidence = ComparisonEvidence::default();
    for root in roots {
        let version = if let Some(interface) = root.interface {
            layout_signatures(interface, &mut evidence.layouts)?;
            Some(text(interface, "format_version")?.to_owned())
        } else { None };
        evidence.versions.insert(root.reference.to_owned(), version);
        evidence.outside.extend(root.outside_window_fields.iter().cloned());
        if let (Some(atoms), Some(intervals)) = (root.atoms, inactive_selections) {
            selection_claims(atoms, intervals, &mut evidence.selected)?;
        }
        if let Some(readable) = root.readable { readable_signatures(readable, &mut evidence.readable_layouts)?; }
        if let Some(groups) = root.groups { group_signatures(groups, &mut evidence.group_layouts)?; }
        if let Some(fields) = root.fields { field_signatures(fields, &mut evidence.field_layouts)?; }
    }
    let roots: Vec<_> = roots.iter().map(|root| ComparisonRoot {
        reference: root.reference, members: root.members, projection: root.projection, compact: None,
    }).collect();
    compare_rows(scope, options, indent, semantic, facts, &roots, evidence, inactive_selections, budget)
}

fn compare_rows(
    scope: Scope,
    options: DisplayOptions,
    indent: i64,
    semantic: &Value,
    facts: &Value,
    roots: &[ComparisonRoot<'_>],
    evidence: ComparisonEvidence,
    inactive_selections: Option<&HashMap<String, (Value, Value)>>,
    budget: &mut DeliveryBudget<'_>,
) -> Result<CurrentTree> {
    let mut fallback = None;
    let mut coverage = relation_coverage(facts);
    let bindings: HashMap<_, _> = fields(semantic, "refs")?.iter()
        .filter_map(|(reference, token)| token.as_str().map(|token| (reference.as_str(), token))).collect();
    let mut result = Vec::new();
    for root in roots {
        if let Some(projection) = root.projection {
            let mut pending: Vec<_> = projection.roots.iter().rev().map(|id| (*id, None, indent)).collect();
            let mut visited = HashSet::new();
            while let Some((id, parent, depth)) = pending.pop() {
                budget.step()?;
                if !visited.insert(id) {
                    return Err(InvalidPreparedComparison::Evidence("duplicate projected node"));
                }
                let node = projection.node(id).ok_or(InvalidPreparedComparison::Evidence("projected node"))?;
                if root.compact.is_some_and(|compact| compact.represented_by_outline_row(id)) {
                    pending.extend(node.children.iter().rev().map(|&child| (child, parent, depth)));
                    continue;
                }
                let reference = node.reference.as_str();
                let mut fields = comparison_fields(node, root, options.details, &evidence)?;
                if evidence.selected.contains(reference) {
                    let interval = &inactive_selections.expect("matched claim has a selection proof")[reference];
                    fields.retain(|(key, value)| key != "selectionRange" || !covers_selection(interval, value));
                }
                for (name, source) in [
                    ("_interfaceField", &evidence.field_layouts), ("_interfaceDisclosure", &evidence.group_layouts),
                    ("_interfaceReadable", &evidence.readable_layouts),
                ] {
                    if let Some(value) = source.get(reference) { put(&mut fields, name, value.clone()); }
                }
                if evidence.outside.contains(reference) { put(&mut fields, "_boundsOutsideWindow", Value::Bool(true)); }
                if let Some(coverage) = bindings.get(reference).and_then(|token| coverage.remove(token)) {
                    put(&mut fields, "_relationCoverage", Value::Seq(coverage));
                }
                result.push(PreparedRow {
                    reference: reference.to_owned(), parent: parent.map(str::to_owned), depth, fields,
                    layout: evidence.layouts.get(reference).copied(),
                });
                let child_depth = depth.checked_add(1).ok_or(InvalidPreparedComparison::Evidence("projected depth"))?;
                pending.extend(node.children.iter().rev().map(|child| (*child, Some(reference), child_depth)));
            }
        } else {
            if fallback.is_none() {
                let native: HashMap<_, _> = rows(facts, "nodes")?.iter().map(|row| Ok((text(row, "node")?, row)))
                    .collect::<Result<_>>()?;
                let refs: HashMap<_, _> = fields(semantic, "refs")?.iter()
                    .map(|(reference, token)| (reference.as_str(), token)).collect();
                fallback = Some((native, refs));
            }
            let (native, refs) = fallback.as_ref().expect("fallback facts initialized");
            for reference in root.members {
                budget.step()?;
                let token = refs.get(reference.as_str()).and_then(|value| value.as_str())
                    .ok_or(InvalidPreparedComparison::Evidence("fallback source reference"))?;
                let mut fields = native.get(token).and_then(|row| row.as_map())
                    .ok_or(InvalidPreparedComparison::Evidence("fallback native row"))?.to_vec();
                let relations = rows(facts, "relations")?.iter().filter(|relation| {
                    relation.get("source").and_then(Value::as_str) == Some(token)
                }).cloned().collect();
                put(&mut fields, "_relations", Value::Seq(relations));
                result.push(PreparedRow { reference: reference.clone(), parent: None, depth: indent, fields, layout: None });
            }
        }
    }
    let mut signatures = Signatures::default();
    let mut nodes = Vec::with_capacity(result.len());
    let mut context = Vec::with_capacity(result.len());
    for row in &result {
        budget.step()?;
        let (signature, content, coverage) = signatures.capture_with_layout(&row.fields, row.layout);
        context.push(ContextNode::from_fields(&row.fields).map_err(InvalidPreparedComparison::Context)?);
        let action_catalogue_complete = row.fields.iter().any(|(key, _)| key == "actions").then(|| {
            !row.fields.iter().any(|(key, value)| key == "actionsUnavailable" && super::truth(Some(value)))
        });
        nodes.push(ComparisonNode {
            reference: row.reference.clone(), parent: row.parent.clone(), depth: row.depth, signature, content, coverage,
            action_catalogue_complete,
            receiver_enablement: None,
            implicit_invocation: None,
        });
    }
    let comparison = ComparisonTree {
        visible_lines: None, shared: Vec::new(), local_status: Vec::new(),
        scope, nodes, options, root_contexts: root_contexts(semantic)?, versions: evidence.versions,
        layout_orders: evidence.layout_orders,
        viewport_columns: evidence.viewport_columns,
        viewport_notes: evidence.viewport_notes,
        reading_predecessors: Default::default(),
        model_notes: Default::default(),
        failed: roots.iter().any(|root| root.projection.is_none()),
    };
    let roots = roots.iter().map(|root| DisplayRoot { reference: root.reference.to_owned(), members: root.members.to_vec() }).collect();
    Ok(CurrentTree { comparison: comparison.into(), context, roots, ..Default::default() })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::wire::decode_json;

    fn json(source: &str) -> Value { decode_json(source.as_bytes()).unwrap() }

    #[test]
    fn prehashed_layout_path_matches_the_exact_tuple_signature() {
        let block = json(r#"{"key":"element:1","kind":"window","layout":"tree","primary_ref":"1","source_refs":["1"],
        "children":["not-part-of-this-native-signature"],"origin":"native","position":null,"label_ref":null,
        "shared_prefix_ref":null,"columns":[],"column_prefix_refs":[],"region_role":null,"field_target_ref":null,
        "member_roles":[],"heading_style":"atom","visual_unit":false,"column_slots":[],"column_alignments":[]}"#);
        let signature = block_signature(&block, None).unwrap();
        assert_eq!(signature.as_seq().unwrap()[5], pair("children", Value::Seq(Vec::new())));
        assert_eq!(signature.as_seq().unwrap()[16], pair("visual_unit", Value::Null));
        let layout = Value::Seq(vec![signature.clone()]);
        let digest = sequence(&[Signatures::default().value(&signature)]);
        let mut expected = vec![("name".to_owned(), Value::text("Window".to_owned()))];
        let fields = expected.clone();
        expected.push(("_interfaceLayout".to_owned(), layout));
        assert_eq!(Signatures::default().capture(&expected), Signatures::default().capture_with_layout(&fields, Some(digest)));
    }

    #[test]
    fn adding_a_member_does_not_refresh_other_members_of_the_same_region() {
        fn layout(members: &[&str], position: &str) -> HashMap<String, Digest> {
            let block = |key: String, kind: &str, primary: Value, children: Vec<Value>, position: Value| {
                Value::Map(vec![
                    ("key".into(), Value::text(key)),
                    ("kind".into(), Value::Text(kind.into())),
                    ("layout".into(), Value::Text("tree".into())),
                    ("source_refs".into(), Value::Seq(if primary == Value::Null { vec![] } else { vec![primary.clone()] })),
                    ("primary_ref".into(), primary),
                    ("children".into(), Value::Seq(children)),
                    ("origin".into(), Value::Text("visual".into())),
                    ("position".into(), position),
                    ("label_ref".into(), Value::Null),
                    ("shared_prefix_ref".into(), Value::Null),
                    ("columns".into(), Value::Seq(vec![])),
                    ("column_prefix_refs".into(), Value::Seq(vec![])),
                    ("region_role".into(), Value::Null),
                    ("field_target_ref".into(), Value::Null),
                    ("member_roles".into(), Value::Seq(vec![])),
                    ("heading_style".into(), Value::Text("atom".into())),
                    ("visual_unit".into(), Value::Bool(false)),
                    ("column_slots".into(), Value::Seq(vec![])),
                    ("column_alignments".into(), Value::Seq(vec![])),
                ])
            };
            let key = format!("region:{}", members.join(","));
            let children = members.iter().map(|id| Value::Text((*id).into())).collect();
            let mut blocks = vec![(key.clone(), block(key.clone(), "region", Value::Null, children, Value::Text(position.into())))];
            blocks.extend(members.iter().map(|id| {
                let id = (*id).to_owned();
                (id.clone(), block(id.clone(), "element", Value::text(id), vec![], Value::Null))
            }));
            let interface = Value::Map(vec![
                ("blocks".into(), Value::Map(blocks)),
                ("roots".into(), Value::Seq(vec![Value::text(key)])),
                ("geometric_patterns".into(), Value::Seq(vec![])),
            ]);
            let mut signatures = HashMap::new();
            layout_signatures(&interface, &mut signatures).unwrap();
            signatures
        }
        let before = layout(&["1", "2"], "left");
        let extended = layout(&["1", "2", "3"], "left");
        assert_eq!(before["1"], extended["1"]);
        assert_eq!(before["2"], extended["2"]);
        assert_ne!(before["1"], layout(&["1", "2"], "right")["1"]);
    }

    #[test]
    fn logical_record_membership_change_stays_in_the_affected_row() {
        fn layout(second_row_atomic: bool, last_slot: i64) -> HashMap<String, Digest> {
            let build = |key: &str, kind: &str, layout: &str, primary: Value, children: &[&str]| {
                let mut block = json(r#"{"origin":"native","position":null,"label_ref":null,
                    "shared_prefix_ref":null,"columns":[],"column_prefix_refs":[],"region_role":null,
                    "field_target_ref":null,"member_roles":[],"heading_style":"atom","visual_unit":false,
                    "column_slots":[],"column_alignments":[]}"#).as_map().unwrap().to_vec();
                let refs = primary.as_str().into_iter().map(|value| Value::text(value.to_owned())).collect();
                block.extend([
                    ("key".into(), Value::Text(key.into())),
                    ("kind".into(), Value::Text(kind.into())),
                    ("layout".into(), Value::Text(layout.into())),
                    ("primary_ref".into(), primary),
                    ("source_refs".into(), Value::Seq(refs)),
                    ("children".into(), Value::Seq(children.iter().map(|key| Value::Text((*key).into())).collect())),
                ]);
                (key.to_owned(), Value::Map(block))
            };
            let table_children: &[_] = if second_row_atomic { &["records"] } else { &["records", "4"] };
            let record_children: &[_] = if second_row_atomic {
                &["row:0", "row:1", "row:2"]
            } else {
                &["row:0", "row:1"]
            };
            let mut first = build("row:0", "record", "tree", Value::Null, &["1", "2"]);
            let slots = Value::Seq(vec![Value::Int(0), Value::Int(last_slot)]);
            *first.1.get_mut("column_slots").unwrap() = slots.clone();
            let mut blocks = vec![
                build("table", "table", "tree", Value::Text("0".into()), table_children),
                build("records", "collection", "logical-records", Value::Null, record_children),
                first,
                build("row:1", "record", "tree", Value::Null, &["3"]),
            ];
            if second_row_atomic {
                blocks.push(build("row:2", "record", "tree", Value::Null, &["4"]));
            }
            for reference in ["1", "2", "3", "4"] {
                blocks.push(build(reference, "content", "tree", Value::Text(reference.into()), &[]));
            }
            let mut pattern = if second_row_atomic {
                json(r#"{"owner_key":"table","kind":"logical-cells","column_count":3,"remaining_keys":[],
                    "rows":[{"key":"row:0","ref":null,"members":["1","2"],"slots":[0,1]},
                            {"key":"row:1","ref":null,"members":["3"],"slots":[2]},
                            {"key":"row:2","ref":null,"members":["4"],"slots":[1]}]}"#)
            } else {
                json(r#"{"owner_key":"table","kind":"logical-cells","column_count":3,"remaining_keys":["4"],
                    "rows":[{"key":"row:0","ref":null,"members":["1","2"],"slots":[0,1]},
                            {"key":"row:1","ref":null,"members":["3"],"slots":[2]}]}"#)
            };
            if let Some(Value::Seq(rows)) = pattern.get_mut("rows") {
                *rows[0].get_mut("slots").unwrap() = slots;
            }
            let interface = Value::Map(vec![
                ("blocks".into(), Value::Map(blocks)),
                ("roots".into(), Value::Seq(vec![Value::Text("table".into())])),
                ("geometric_patterns".into(), Value::Seq(vec![pattern])),
            ]);
            let mut result = HashMap::new();
            layout_signatures(&interface, &mut result).unwrap();
            result
        }
        let before = layout(true, 1);
        let after = layout(false, 1);
        for reference in ["0", "1", "2", "3"] {
            assert_eq!(before[reference], after[reference], "an unrelated row changed {reference}");
        }
        assert_ne!(before["4"], after["4"], "the cell that left the record must be redelivered");
        let moved_column = layout(true, 2);
        assert_ne!(before["2"], moved_column["2"], "a moved cell's column change must be visible");
        assert_eq!(before["3"], moved_column["3"], "a different row keeps its column placement");
    }

    #[test]
    fn fallback_rows_use_native_records_and_ordered_local_relations() {
        let semantic = json(r#"{"refs":{"1":"native-a","2":"native-b"},"root_contexts":{}}"#);
        let facts = json(r#"{"nodes":[{"node":"native-b","values":{"name":"B"}},
        {"node":"native-a","values":{"name":"A"}}],"relations":[{"source":"native-a","property":"AXRows"},
        {"source":"native-b","property":"AXChildren"},{"source":"native-a","property":"AXParent"}]}"#);
        let members = ["1".to_owned(), "2".to_owned()];
        let outside = HashSet::new();
        let prepared = prepare_comparison_tree(Vec::new(), DisplayOptions::default(), 2, &semantic, &facts, &[PreparedRoot {
            reference: "1", members: &members, projection: None, interface: None, readable: None,
            groups: None, fields: None, atoms: None, outside_window_fields: &outside,
        }], None, &mut DeliveryBudget::default()).unwrap();
        let expected = json(r#"{"node":"native-a","values":{"name":"A"},"_relations":[
        {"source":"native-a","property":"AXRows"},{"source":"native-a","property":"AXParent"}]}"#);
        assert_eq!(prepared.comparison.nodes[0].signature, Signatures::default().capture(expected.as_map().unwrap()).0);
        assert_eq!(prepared.comparison.nodes[1].reference, "2");
        assert_eq!(prepared.comparison.nodes[0].depth, 2);
        assert_eq!(prepared.comparison.nodes[0].parent, None);
    }
}
