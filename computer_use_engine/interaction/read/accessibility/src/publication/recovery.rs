// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Capture-local evidence for reading a newly attached branch.

use std::collections::HashSet;

use super::{
    menu::{seq, text},
    FactSnapshot, Value,
};

const MAX_CHILDREN: usize = 16;
const MAX_ANCESTORS: usize = 32;

fn node<'a>(snapshot: &'a FactSnapshot, token: &str) -> Option<&'a Value> {
    snapshot.observation.get("nodes")?.get(token)
}

fn complete_relation<'a>(
    snapshot: &'a FactSnapshot,
    source: &str,
    kind: &str,
) -> Option<Vec<&'a str>> {
    let mut rows = seq(&snapshot.facts, "relations")
        .iter()
        .filter(|row| text(row, "source") == Some(source) && text(row, "kind") == Some(kind));
    let edge = rows.next()?;
    let targets = edge.get("targets")?.as_seq()?;
    if rows.next().is_some()
        || targets.len() > MAX_CHILDREN
        || text(edge, "state") != Some("complete")
        || text(edge, "certainty") != Some("confirmed")
        || edge.get("offset").and_then(Value::as_i64) != Some(0)
        || edge.get("total").and_then(Value::as_i64) != Some(targets.len() as i64)
        || !seq(edge, "unavailablePositions").is_empty()
    {
        return None;
    }
    if let Some(positions) = edge.get("positions") {
        let positions = positions.as_seq()?;
        if positions.len() != targets.len()
            || positions
                .iter()
                .enumerate()
                .any(|(index, item)| item.as_i64() != Some(index as i64))
        {
            return None;
        }
    }
    let targets: Vec<_> = targets.iter().map(Value::as_str).collect::<Option<_>>()?;
    let unique: HashSet<_> = targets.iter().copied().collect();
    (unique.len() == targets.len() && !unique.contains(source)).then_some(targets)
}

fn direct_parent<'a>(snapshot: &'a FactSnapshot, child: &str) -> Option<&'a str> {
    let parents = complete_relation(snapshot, child, "parent")?;
    let [parent] = parents.as_slice() else {
        return None;
    };
    Some(*parent)
}

pub(crate) fn has_recovery_parent(snapshot: &FactSnapshot, child: &str, parent: &str) -> bool {
    node(snapshot, child)
        .and_then(|row| text(row, "role"))
        .is_some_and(|role| role != "unknown")
        && direct_parent(snapshot, child) == Some(parent)
}

pub(crate) fn recovery_parent<'a>(snapshot: &'a FactSnapshot, clicked: &str) -> Option<&'a str> {
    let mut token = clicked;
    let mut visited = HashSet::new();
    for _ in 0..MAX_ANCESTORS {
        if !visited.insert(token) || text(node(snapshot, token)?, "role")? == "unknown" {
            return None;
        }
        let parent = direct_parent(snapshot, token)?;
        if !complete_relation(snapshot, parent, "children")?.contains(&token) {
            return None;
        }
        if text(node(snapshot, parent)?, "role") == Some("web_area") {
            return Some(parent);
        }
        token = parent;
    }
    None
}

pub(crate) fn added_recovery_child<'a>(
    before: &FactSnapshot,
    after: &'a FactSnapshot,
    parent: &str,
) -> Option<&'a str> {
    for snapshot in [before, after] {
        if text(node(snapshot, parent)?, "role") != Some("web_area") {
            return None;
        }
    }
    let old = complete_relation(before, parent, "children")?;
    let new = complete_relation(after, parent, "children")?;
    if new.len() != old.len() + 1 {
        return None;
    }
    let insertion = old
        .iter()
        .zip(&new)
        .position(|(old, new)| old != new)
        .unwrap_or(old.len());
    let child = new[insertion];
    (old[insertion..] == new[insertion + 1..]
        && node(before, child).is_none()
        && has_recovery_parent(after, child, parent))
    .then_some(child)
}

#[cfg(test)]
mod tests {
    use super::super::FactSnapshot;
    use super::{added_recovery_child, has_recovery_parent, recovery_parent};
    use crate::wire::decode_json;

    fn capture(children: &str, state: &str, other_old_node: bool, parent: &str) -> FactSnapshot {
        let old_node = if other_old_node {
            r#", "new": {"role":"group"}"#
        } else {
            ""
        };
        let total = children.split(',').count();
        let observation = format!(
            r#"{{
            "nodes": {{
                "web": {{"role":"web_area"}},
                "click": {{"role":"link"}},
                "peer": {{"role":"group"}}{old_node}
            }}
        }}"#
        );
        let facts = format!(
            r#"{{"relations":[
            {{"source":"web","kind":"children","state":"{state}","certainty":"confirmed",
              "total":{total},"offset":0,"targets":[{children}]}},
            {{"source":"click","kind":"parent","state":"complete","certainty":"confirmed",
              "total":1,"offset":0,"targets":["web"]}},
            {{"source":"new","kind":"parent","state":"complete","certainty":"confirmed",
              "total":1,"offset":0,"targets":["{parent}"]}}
        ]}}"#
        );
        FactSnapshot {
            observation: decode_json(observation.as_bytes()).unwrap(),
            facts: decode_json(facts.as_bytes()).unwrap(),
            metadata: crate::value::Value::Null,
            query: crate::value::Value::Null,
        }
    }

    #[test]
    fn recovery_requires_proved_web_area_and_one_new_ordered_child() {
        let old = capture(r#""click","peer""#, "complete", false, "web");
        let after = capture(r#""click","new","peer""#, "complete", true, "web");
        assert_eq!(recovery_parent(&old, "click"), Some("web"));
        assert_eq!(added_recovery_child(&old, &after, "web"), Some("new"));
        assert!(has_recovery_parent(&after, "new", "web"));
        assert!(!has_recovery_parent(&after, "new", "peer"));
        assert!(!has_recovery_parent(&old, "new", "web"));

        for (targets, state, parent) in [
            (r#""peer","new","click""#, "complete", "web"),
            (r#""click","peer","new""#, "partial", "web"),
            (r#""click","peer","new""#, "complete", "peer"),
            (r#""click","peer","new","other""#, "complete", "web"),
            (r#""click","click","new""#, "complete", "web"),
        ] {
            let after = capture(targets, state, true, parent);
            assert_eq!(added_recovery_child(&old, &after, "web"), None);
        }
        let prior_elsewhere = capture(r#""click","peer""#, "complete", true, "web");
        assert_eq!(added_recovery_child(&prior_elsewhere, &after, "web"), None);
        let incomplete = capture(r#""click","peer""#, "partial", false, "web");
        assert_eq!(recovery_parent(&incomplete, "click"), None);
    }
}
