// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Prepare inline caption evidence and bind a displayed record to a reported action.
use crate::geometric::{GeometricContext, GeometricPlan};
use crate::{numbering::NodeId, value::Value};

fn action_entry(context: &GeometricContext<'_>, source: NodeId) -> bool {
    let Some(node) = context.projection.node(source) else {
        return false;
    };
    if node.field("enabled") == Some(&Value::Bool(false)) {
        return false;
    }
    let actions = if let Some(facts) = context.facts {
        facts
            .observation
            .get("nodes")
            .and_then(Value::as_map)
            .and_then(|nodes| nodes.get(source.0))
            .and_then(|(_, node)| node.get("actions"))
    } else {
        node.native_fields
            .iter()
            .find_map(|(key, value)| (key == "actions").then_some(value))
    };
    actions
        .and_then(Value::as_seq)
        .unwrap_or_default()
        .iter()
        .any(|action| {
            let self_target = match action.get("target") {
                None | Some(Value::Null) => true,
                Some(Value::Seq(target)) => target.is_empty(),
                _ => false,
            };
            self_target
                && action.get("available").and_then(Value::as_bool) != Some(false)
                && (matches!(action.get("kind").and_then(Value::as_str), Some("invoke" | "select"))
                    || action.get("key").or_else(|| action.get("name")).and_then(Value::as_str) == Some("AXPress"))
        })
}

pub(crate) fn inline_caption(context: &GeometricContext<'_>, source: NodeId) -> bool {
    let Some(projection) = context.projection.node(source) else {
        return false;
    };
    let Some(atom) = context.atoms.and_then(|atoms| atoms.get(&source)) else {
        return false;
    };
    let interactive = ["pressable", "selectable", "editable", "selected"]
        .iter()
        .any(|name| projection.field(name) == Some(&Value::Bool(true)))
        || ["click", "typeText", "replaceText"].iter().any(|name| {
            projection
                .field("capabilities")
                .and_then(|capabilities| capabilities.get(name))
                .and_then(Value::as_str)
                == Some("available")
        });
    if interactive || action_entry(context, source) || atom.focused || atom.declarations || atom.has_actions {
        return false;
    }
    let mut words = false;
    for slot in &atom.slots {
        if let Some(text) = slot.value.as_str().filter(|text| !text.trim().is_empty()) {
            if slot.block || slot.preview || text.contains(['\r', '\n', '\t', '|']) {
                return false;
            }
            words = true;
        }
    }
    words
}

pub(crate) fn unique_entry(context: &GeometricContext<'_>, owners: &[NodeId]) -> Option<NodeId> {
    let mut entries = owners.iter().copied().filter(|&id| action_entry(context, id));
    let first = entries.next()?;
    entries.next().is_none().then_some(first)
}

pub(crate) fn bind_entries(plan: &mut GeometricPlan, context: &GeometricContext<'_>) {
    let entries: Vec<_> = plan
        .active_ids()
        .filter_map(|id| {
            let block = plan.block(id)?;
            if block.record_owners.is_empty() {
                return None;
            }
            Some((id, unique_entry(context, &block.record_owners)))
        })
        .collect();
    for (id, entry) in entries {
        plan.block_mut(id).unwrap().record_entry_ref = entry;
    }
}
