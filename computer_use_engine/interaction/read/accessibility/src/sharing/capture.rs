// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Capture exact native evidence for field and action declarations.

use super::*;
use crate::facts::FactSnapshot;
use crate::render::atoms::{actions, AtomOptions};

fn items(value: Option<&Value>) -> &[Value] {
    value.and_then(Value::as_seq).unwrap_or_default()
}

fn protected_value(node: &Value) -> bool {
    let states = node.get("states");
    let text = node.get("text");
    let selection = items(text.and_then(|text| text.get("selections")));
    let selection_context = !selection.is_empty() && (
        selection.len() != 1 || selection.iter().any(|span| {
            span.get("start").and_then(Value::as_i64) != Some(0)
                || span.get("end").and_then(Value::as_i64) != Some(0)
                || span.get("collapsed").and_then(Value::as_bool) != Some(true)
        })
    );
    ["focused", "selected", "editable", "protected"].iter().any(|field| {
        states.and_then(|states| states.get(field)).and_then(Value::as_bool) == Some(true)
    }) || selection_context
        || text.and_then(|text| text.get("selected_text")).is_some_and(truthy)
        || text.and_then(|text| text.get("caret_active")).and_then(Value::as_bool) == Some(true)
        || text.and_then(|text| text.get("read_only")).and_then(Value::as_bool) == Some(false)
        || ["control_value", "numeric_value"].iter().any(|field| {
            node.get(field).and_then(|value| value.get("read_only")).and_then(Value::as_bool) == Some(false)
        })
}

fn complete_help(native: &Value, fact: &Value, source: &ProjectionNode) -> bool {
    let Some(help) = native.get("help").and_then(Value::as_str) else { return false };
    field(&source.native_fields, "help").and_then(Value::as_str) == Some(help)
        && fact.get("observed").and_then(Value::as_bool) != Some(false)
        && fact.get("values").and_then(|values| values.get("help")).and_then(Value::as_str) == Some(help)
        && fact.get("fieldPaths").and_then(|fields| fields.get("help")).and_then(Value::as_seq)
            .is_some_and(|path| matches!(path, [name] if name.as_str() == Some("help")))
        && !fact.get("fieldStatus").and_then(Value::as_map).is_some_and(|status| {
            status.iter().any(|(field, _)| field == "help" || field.starts_with("help."))
        })
}

fn none(value: Option<&Value>) -> bool {
    matches!(value, None | Some(Value::Null))
}

fn complete_actions(native: &Value, fact: Option<&Value>, issues: &[&Value]) -> bool {
    let Some(actions) = native.get("actions").and_then(Value::as_seq) else { return false };
    if fact.and_then(|fact| fact.get("actions")).and_then(|actions| actions.get("state"))
        .and_then(Value::as_str) != Some("complete")
    {
        return false;
    }
    issues.iter().all(|issue| {
        let path = items(issue.get("path"));
        let [_, _, _, position, description] = path else { return false };
        let action = position.as_i64().and_then(|index| usize::try_from(index).ok()).and_then(|index| actions.get(index));
        issue.get("state").and_then(Value::as_str) == Some("unsupported")
            && description.as_str() == Some("description")
            && action.is_some_and(|action| none(action.get("description")))
            && none(issue.get("continuation"))
            && !issue.get("alternatives").is_some_and(truthy)
    })
}

fn field_record(raw: &Value, fields: &[&str], arrays: &[&str]) -> Value {
    Value::Map(fields.iter().map(|&name| {
        let value = raw.get(name).cloned().unwrap_or_else(|| {
            if arrays.contains(&name) { Value::Seq(Vec::new()) } else { Value::Null }
        });
        (name.to_owned(), value)
    }).collect())
}

fn action_record(action: &Value) -> Value {
    field_record(action, &["kind", "key", "label", "description", "target", "available", "shortcuts"], &["shortcuts"])
}

fn issue_record(issue: &Value, path: Vec<Value>) -> Value {
    let Value::Map(mut record) = field_record(issue, &["state", "detail", "continuation", "alternatives"], &["alternatives"])
        else { unreachable!("issue record is a map") };
    record.insert(0, ("path".to_owned(), Value::Seq(path)));
    Value::Map(record)
}

/// Derive an independent key where a displayed operation maps uniquely to
/// one native occurrence. The caller already partitions by snapshot and scope.
fn action_keys(native: &[Value], display: &[Action], issues: &[&Value]) -> Vec<Value> {
    let mut by_name = HashMap::new();
    for (index, action) in native.iter().enumerate() {
        if let Some(name) = action.get("key").and_then(Value::as_str) {
            by_name.entry(name).and_modify(|entry| *entry = None).or_insert(Some(index));
        }
    }
    let positions: Option<Vec<_>> = display.iter().map(|action| by_name.get(action.name.as_str()).copied().flatten()).collect();
    if let Some(positions) = positions {
        let mut notes: HashMap<usize, Vec<Value>> = HashMap::new();
        for issue in issues {
            // complete_actions accepted only indexed description issues.
            let path = items(issue.get("path"));
            let index = path[3].as_i64().expect("validated native action issue") as usize;
            notes.entry(index).or_default().push(issue_record(issue, path[4..].to_vec()));
        }
        return positions.into_iter().map(|index| {
            Value::Seq(vec![action_record(&native[index]), Value::Seq(notes.remove(&index).unwrap_or_default())])
        }).collect();
    }
    // A normalized action without a unique native occurrence can still be
    // shared when the entire ordered source catalogue and presentation match.
    let full = Value::Seq(vec![
        Value::Seq(native.iter().map(action_record).collect()),
        Value::Seq(display.iter().map(|action| Value::Seq(vec![
            Value::Text(action.name.clone()), Value::Text(action.label.clone()), action.record.clone(),
        ])).collect()),
        Value::Seq(issues.iter().map(|issue| issue_record(issue, items(issue.get("path"))[2..].to_vec())).collect()),
    ]);
    vec![full; display.len()]
}

pub(crate) fn capture_sharing_evidence(
    projection: &Projection,
    atoms: &AtomPlan,
    snapshot: &FactSnapshot,
    compression: Option<&CompressionEvidence>,
    suppressed_actions: Option<&HashSet<(NodeId, usize)>>,
) -> Result<SharingEvidence> {
    let observation = &snapshot.observation;
    let native = observation.get("nodes").and_then(Value::as_map).ok_or(SharingError("missing native sharing sources"))?;
    let facts: HashMap<_, _> = items(snapshot.facts.get("nodes")).iter().filter_map(|fact| {
        Some((fact.get("node")?.as_str()?, fact))
    }).collect();
    let mut issues: HashMap<_, Vec<_>> = HashMap::new();
    for issue in items(observation.get("issues")) {
        if let [Value::Text(root), Value::Text(token), Value::Text(group), ..] = items(issue.get("path")) {
            if root == "nodes" && group == "actions" {
                issues.entry(token.as_str()).or_default().push(issue);
            }
        }
    }
    let empty = Vec::new();
    let mut complete = HashSet::new();
    let mut result = SharingEvidence::default();
    if let Some(compression) = compression {
        result.complete_fields = compression.complete_text.clone();
        result.contested_sources = compression.contested_sources.union(&compression.splice_conflicts).copied().collect();
    }
    for (index, (token, node)) in native.iter().enumerate() {
        let id = NodeId(index);
        let Some(source) = projection.node(id) else { continue };
        let fact = facts.get(token.as_str()).copied();
        if fact.is_some_and(|fact| complete_help(node, fact, source)) {
            result.complete_fields.insert(FactKey { source: id, attribute: "help".to_owned() });
        }
        // Semantic decisions emit these fields only for complete reports.
        // Nonempty status and the current selection always stay on the item.
        for (attribute, value) in &source.native_fields {
            let known = match attribute.as_str() {
                "itemStatus" => value.as_str() == Some(""),
                "rangeMinimum" | "rangeMaximum" => matches!(value, Value::Int(_) | Value::BigInt(_) | Value::Float(_)),
                "canSelectMultiple" | "selectionRequired" => value.as_bool().is_some(),
                _ => false,
            };
            if known {
                result.complete_fields.insert(FactKey { source: id, attribute: attribute.clone() });
            }
        }
        if protected_value(node) || compression.is_some_and(|evidence| evidence.needs_local_value(id, node)) {
            result.protected_values.insert(id);
        }
        if complete_actions(node, fact, issues.get(token.as_str()).unwrap_or(&empty)) {
            complete.insert(id);
        }
    }
    let options = AtomOptions { compact: true, suppressed_actions, ..AtomOptions::default() };
    let mut composed = HashSet::new();
    for &(source, owner) in &projection.folded_into {
        let node = projection.node(source).ok_or(SharingError("unknown folded sharing source"))?;
        let native_actions = native.get(source.0).map(|(_, node)| items(node.get("actions"))).unwrap_or_default();
        if !complete.contains(&source) || field(&node.native_fields, "actionsUnavailable").is_some_and(truthy)
            || !actions(projection, node, &options, &[]).map_err(|_| SharingError("invalid folded sharing actions"))?.is_empty()
            || native_actions.iter().any(|action| action.get("available").and_then(Value::as_bool) != Some(false))
        {
            composed.insert(owner);
        }
    }
    for &id in &atoms.order {
        if !complete.contains(&id) || composed.contains(&id) {
            continue;
        }
        let atom = &atoms.atoms[&id];
        let node = projection.node(id).ok_or(SharingError("missing visible sharing source"))?;
        if atom.actions_unavailable || node.field("actions") != field(&node.native_fields, "actions")
            || atom.actions.iter().any(|action| action.source != id)
        {
            continue;
        }
        let display = actions(projection, node, &options, &[]).map_err(|_| SharingError("invalid native sharing actions"))?;
        if display.is_empty() || display.iter().map(|action| &action.name).ne(atom.actions.iter().map(|action| &action.name))
            || display.iter().map(|action| &action.name).collect::<HashSet<_>>().len() != display.len()
        {
            continue;
        }
        let (token, native) = &native[id.0];
        let keys = action_keys(items(native.get("actions")), &display, issues.get(token.as_str()).unwrap_or(&empty));
        let names = display.into_iter().map(|action| action.name).collect();
        result.actions.insert(id, ActionCatalogue { names, keys });
    }
    Ok(result)
}
