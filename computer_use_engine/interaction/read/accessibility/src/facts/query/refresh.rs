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

fn compatible_window(base: &Value, local: &Value) -> bool {
    base.get("focusedElement").is_none()
        && local.get("focusedElement").is_none()
        && base.get("mobileSnapshot") == local.get("mobileSnapshot")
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
            || !compatible_window(base, local)
            || self.provider_ordinals.is_some()
            || source.provider_ordinals.is_some()
            || self.has_semantic_urls
            || source.has_semantic_urls
            || leaf_edges(base, node)? != leaf_edges(local, node)?
        {
            return None;
        }
        // Only a single-source event and a subsequent quiet probe can
        // authorize retaining the rest of the window. Reject extra sources.
        if local.get("relations")?.as_seq()?.len() != leaf_edges(local, node)?.len() {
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
        if next.as_i64()? < end.as_i64()? || finish.as_i64()? < next.as_i64()? {
            return None;
        }
        query.interval = Value::Seq(vec![start.clone(), finish.clone()]);
        Some(query)
    }
}

#[cfg(test)]
mod tests {
    use super::super::{map, text};
    use super::*;

    fn row(value: Value) -> Value {
        map([
            ("values", map([("field", value)])),
            ("node", text("editor")),
        ])
    }

    #[test]
    fn only_one_scalar_can_change() {
        let before = row(text("a"));
        let after = row(text("b"));
        assert!(value_change(&before, &after, "field").is_some());
        assert!(value_change(&before, &before, "field").is_none());
        assert!(value_change(&before, &row(Value::Seq(vec![])), "field").is_none());
        let mut moved = after;
        *moved.get_mut("node").unwrap() = text("other");
        assert!(value_change(&before, &moved, "field").is_none());
    }

    fn graph(state: &'static str, targets: Vec<Value>) -> Value {
        let edge = map([
            ("source", text("editor")),
            ("state", text(state)),
            ("targets", Value::Seq(targets)),
        ]);
        map([
            ("relations", Value::Seq(vec![edge])),
            ("unread", Value::Seq(vec![])),
            ("stopReasons", Value::Seq(vec![])),
        ])
    }

    #[test]
    fn incomplete_or_non_leaf_relations_block_refresh() {
        for state in ["absent", "unsupported", "complete"] {
            assert!(complete(&graph(state, vec![])));
        }
        assert!(!complete(&graph("partial", vec![])));
        assert!(leaf_edges(&graph("complete", vec![text("child")]), "editor").is_none());
        assert!(leaf_edges(&graph("complete", vec![]), "editor").is_some());
    }

    #[test]
    fn reject_unverified_window_metadata() {
        let base = graph("complete", vec![]);
        let mut local = base.clone();
        assert!(compatible_window(&base, &local));
        local = map([("focusedElement", text("editor"))]);
        assert!(!compatible_window(&local, &base));
        assert!(!compatible_window(&base, &local));
        let mobile = map([("mobileSnapshot", text("rotated"))]);
        assert!(!compatible_window(&base, &mobile));
    }
}
