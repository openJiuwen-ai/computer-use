// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// Both inputs have already passed native admission. Only a scalar value on
// one existing leaf may change. Never splice rendered text or reuse aliases.
use super::{Query, Value};

fn complete(facts: &Value) -> bool {
    ["unread", "stopReasons"].iter().all(|k| {
        facts
            .get(k)
            .and_then(Value::as_seq)
            .is_some_and(<[Value]>::is_empty)
    }) && facts
        .get("relations")
        .and_then(Value::as_seq)
        .is_some_and(|edges| {
            edges.iter().all(|e| {
                matches!(
                    e.get("state").and_then(Value::as_str),
                    Some("complete" | "absent" | "unsupported")
                )
            })
        })
}

fn leaf_edges<'a>(facts: &'a Value, node: &str) -> Option<Vec<&'a Value>> {
    let edges: Vec<_> = facts
        .get("relations")?
        .as_seq()?
        .iter()
        .filter(|e| e.get("source").and_then(Value::as_str) == Some(node))
        .collect();
    for edge in &edges {
        if !edge.get("targets")?.as_seq()?.is_empty() {
            return None;
        }
    }
    Some(edges)
}

fn value_change(row: &Value, local: &Value, field: &str) -> Option<Value> {
    let mut updated = row.clone();
    let slot = updated.get_mut("values")?.get_mut(field)?;
    let value = local.get("values")?.get(field)?;
    if slot == value
        || !matches!(
            value,
            Value::Text(_) | Value::Bool(_) | Value::Int(_) | Value::Float(_)
        )
    {
        return None;
    }
    *slot = value.clone();
    // Includes identity, geometry, focus, actions, read coverage and other properties.
    (updated == *local).then_some(updated)
}

impl Query {
    pub(crate) fn refresh_leaf(
        &self,
        base: &Value,
        source: &Self,
        local: &Value,
        node: &str,
        fields: &[String],
    ) -> Option<Self> {
        for key in ["session", "platform", "surface", "requestedRelations"] {
            if base.get(key)? != local.get(key)? {
                return None;
            }
        }
        if !complete(base)
            || !complete(local)
            || local.get("focusedElement").is_some()
            || self.provider_ordinals.is_some()
            || source.provider_ordinals.is_some()
            || self.has_semantic_urls
            || source.has_semantic_urls
            || leaf_edges(base, node)? != leaf_edges(local, node)?
        {
            return None;
        }
        let [root] = local.get("roots")?.as_seq()? else {
            return None;
        };
        let [before_root] = base.get("roots")?.as_seq()? else {
            return None;
        };
        if root.as_str()? != node || root == before_root {
            return None;
        }
        let [sample] = local.get("nodes")?.as_seq()? else {
            return None;
        };
        let rows = base.get("nodes")?.as_seq()?;
        let index = rows.iter().position(|r| r.get("node") == Some(root))?;
        let updated = fields
            .iter()
            .find_map(|field| value_change(&rows[index], sample, field))?;
        let mut query = self.clone();
        if self.kinds.get(node)? != source.kinds.get(node)? {
            return None;
        }
        query
            .properties
            .insert(node.to_owned(), source.properties.get(node)?.clone());
        query.facts = base.clone();
        let Value::Seq(nodes) = query.facts.get_mut("nodes")? else {
            return None;
        };
        nodes[index] = updated;
        if let Some(token) = query.facts.get_mut("changeToken") {
            *token = local.get("changeToken")?.clone();
        }
        // The new observation spans both samples. Do not date the whole
        // retained graph as if it had been collected at the end of the probe.
        let observed = query.facts.get_mut("observed")?;
        for key in ["id", "completedAt"] {
            *observed.get_mut(key)? = local.get("observed")?.get(key)?.clone();
        }
        let [start, end] = self.interval.as_seq()? else {
            return None;
        };
        let [next, finish] = source.interval.as_seq()? else {
            return None;
        };
        if next.as_i64()? < end.as_i64()? {
            return None;
        }
        query.interval = Value::Seq(vec![start.clone(), finish.clone()]);
        Some(query)
    }
}
