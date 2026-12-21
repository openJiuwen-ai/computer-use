// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Positive native evidence that a selected window has yet to expose content.

use std::collections::{HashMap, HashSet};

use super::{FactSnapshot, Value};
use crate::capture::ReadCapture;

fn number(value: &Value) -> Option<f64> {
    match value {
        Value::Int(value) => Some(*value as f64),
        Value::BigInt(value) => value.parse::<f64>().ok(),
        Value::Float(value) => Some(*value),
        _ => None,
    }
    .filter(|value| value.is_finite())
}

fn rect(geometry: &Value) -> Option<[f64; 4]> {
    if geometry.get("valid").and_then(Value::as_bool) == Some(false) {
        return None;
    }
    let values = [
        number(geometry.get("x")?)?,
        number(geometry.get("y")?)?,
        number(geometry.get("width")?)?,
        number(geometry.get("height")?)?,
    ];
    (values[2] > 0.0 && values[3] > 0.0).then_some(values)
}

fn nonempty(value: Option<&Value>) -> bool {
    value.is_some_and(|value| *value != Value::Null && value.as_str() != Some(""))
}

fn inner<'a>(node: &'a Value, group: &str, field: &str) -> Option<&'a Value> {
    node.get(group).and_then(|value| value.get(field))
}

fn items<'a>(value: &'a Value, field: &str) -> &'a [Value] {
    value.get(field).and_then(Value::as_seq).unwrap_or_default()
}

fn entries<'a>(value: &'a Value, field: &str) -> &'a [(String, Value)] {
    value.get(field).and_then(Value::as_map).unwrap_or_default()
}

fn named_content(node: &Value) -> bool {
    ["name", "description", "help", "placeholder", "url"]
        .iter()
        .any(|field| nonempty(node.get(field)))
        || nonempty(inner(node, "control_value", "value"))
        || inner(node, "numeric_value", "value").is_some_and(|value| *value != Value::Null)
        || nonempty(inner(node, "text", "content"))
}

fn content(node: &Value) -> bool {
    !matches!(
        node.get("role").and_then(Value::as_str),
        Some("group" | "split_group" | "scroll_area" | "unknown")
    ) || named_content(node)
        || !items(node, "actions").is_empty()
}

fn shell(observation: &Value) -> bool {
    let nodes: HashMap<_, _> = entries(observation, "nodes")
        .iter()
        .map(|(key, node)| (key.as_str(), node))
        .collect();
    let [root] = items(observation, "roots") else {
        return false;
    };
    let Some(root) = root.as_str() else {
        return false;
    };
    let mut limited_relations = HashSet::new();
    let mut unavailable_labels = HashSet::new();
    for issue in items(observation, "issues") {
        let path = items(issue, "path");
        if path.is_empty() || (path.len() == 1 && path[0].as_str() == Some("nodes")) {
            return false;
        }
        let [namespace, token, field, suffix @ ..] = path else {
            continue;
        };
        if namespace.as_str() != Some("nodes") {
            continue;
        }
        let (Some(token), Some(field)) = (token.as_str(), field.as_str()) else {
            continue;
        };
        let state = issue.get("state").and_then(Value::as_str);
        if field == "relations" && state != Some("absent") {
            if let Some(relation) = suffix.first().and_then(Value::as_str) {
                limited_relations.insert((token, relation));
            }
        }
        if matches!(
            field,
            "name" | "description" | "help" | "placeholder" | "url" | "control_value" | "text"
        ) && !matches!(state, Some("absent" | "unsupported"))
        {
            unavailable_labels.insert(token);
        }
    }

    let mut children = HashMap::new();
    let mut titles = HashSet::new();
    let mut external = HashSet::new();
    for (&key, node) in &nodes {
        for (record_key, relation) in entries(node, "relations") {
            let limited = limited_relations.contains(&(key, record_key.as_str()));
            let confirmed = relation.get("evidence").and_then(Value::as_str) != Some("candidate");
            let targets = items(relation, "targets");
            match relation.get("kind").and_then(Value::as_str) {
                Some("parent" | "window") => {
                    external.extend(targets.iter().filter_map(Value::as_str))
                }
                Some("labelled_by") if key == root && !limited && confirmed => {
                    titles.extend(targets.iter().filter_map(Value::as_str))
                }
                Some("children") => {
                    if children.contains_key(key)
                        || limited
                        || !confirmed
                        || relation
                            .get("enumeration")
                            .and_then(Value::as_str)
                            .unwrap_or("enumerated")
                            != "enumerated"
                        || relation
                            .get("positions")
                            .and_then(Value::as_seq)
                            .is_some_and(|positions| {
                                positions.len() != targets.len()
                                    || positions
                                        .iter()
                                        .enumerate()
                                        .any(|(i, value)| value.as_i64() != i64::try_from(i).ok())
                            })
                        || relation
                            .get("total")
                            .and_then(Value::as_i64)
                            .is_some_and(|total| Some(total) != i64::try_from(targets.len()).ok())
                    {
                        return false;
                    }
                    children.insert(key, targets);
                }
                _ => {}
            }
        }
    }
    if !children.contains_key(root)
        || nodes
            .keys()
            .any(|key| !children.contains_key(key) && !external.contains(key))
        || children
            .values()
            .flat_map(|targets| targets.iter())
            .any(|child| {
                child
                    .as_str()
                    .is_none_or(|child| !children.contains_key(child))
            })
    {
        return false;
    }

    let mut pending = vec![root];
    let mut visited = HashSet::new();
    while let Some(current) = pending.pop() {
        if !visited.insert(current) {
            return false;
        }
        pending.extend(children[current].iter().filter_map(Value::as_str));
    }
    if visited.union(&titles).count() != children.len()
        || titles.iter().any(|title| !children.contains_key(title))
    {
        return false;
    }

    for (&key, targets) in &children {
        if key == root {
            continue;
        }
        let node = nodes[key];
        let role = node.get("role").and_then(Value::as_str);
        if role == Some("button")
            && matches!(
                node.get("role_detail").and_then(Value::as_str),
                Some("close" | "minimize" | "zoom" | "fullscreen")
            )
            && children[root]
                .iter()
                .any(|value| value.as_str() == Some(key))
        {
            continue;
        }
        let title = titles.contains(key) && role == Some("static_text") && targets.is_empty();
        if !title
            && (!matches!(role, Some("group" | "split_group" | "scroll_area"))
                || named_content(node))
        {
            return false;
        }
        let actions = node.get("actions").and_then(Value::as_seq);
        if inner(node, "states", "editable").and_then(Value::as_bool) == Some(true)
            || actions.is_none_or(|actions| {
                actions.iter().any(|action| {
                    !matches!(
                        action.get("kind").and_then(Value::as_str),
                        Some("show_menu" | "scroll" | "scroll_into_view")
                    )
                })
            })
            || unavailable_labels.contains(key)
        {
            return false;
        }
    }
    true
}

/// The enclosing window and its immediate content group identify the same
/// web document, but this capture shows only its host. A complete toolbar
/// enumeration does not establish that the page is visible to accessibility.
/// Never use this evidence to wait for loading or to reject a target.
pub(crate) fn web_body_unobserved(snapshot: &FactSnapshot) -> bool {
    let observation = &snapshot.observation;
    let [root] = items(observation, "roots") else { return false };
    let Some(nodes) = observation.get("nodes") else { return false };
    let Some(window) = root.as_str().and_then(|token| nodes.get(token)) else { return false };
    if window.get("role").and_then(Value::as_str) != Some("window") {
        return false;
    }
    let Some(uri) = items(window, "supplements")
        .iter()
        .find(|item| item.get("key").and_then(Value::as_str) == Some("document_uri"))
        .and_then(|item| item.get("value"))
        .and_then(Value::as_str)
        .filter(|s| s.starts_with("https://") || s.starts_with("http://"))
    else { return false };
    let Some(children) = inner(window, "relations", "children") else { return false };
    if !items(children, "targets").iter().any(|target| {
        target.as_str().and_then(|id| nodes.get(id)).is_some_and(|node| {
            node.get("role").and_then(Value::as_str) == Some("group")
                && node.get("url").and_then(Value::as_str) == Some(uri)
        })
    }) {
        return false;
    }
    let mut toolbar = false;
    for (_, node) in entries(observation, "nodes") {
        match node.get("role").and_then(Value::as_str) {
            Some("toolbar") => toolbar = true,
            Some("web_area" | "document") => return false,
            Some("text_area" | "window" | "sheet") if nonempty(inner(node, "text", "content")) => return false,
            _ => {}
        }
    }
    toolbar
}

// UIA exposes the small images of buttons, tabs and non-content chrome
// even in a complete, readable interface. Only a passive, unlabelled leaf
// with provider evidence of decoration can stand down. This affects OCR
// demand alone: the image and its relations remain in the observation.
fn uia_icon(node: &Value, capture: &ReadCapture) -> bool {
    if named_content(node)
        || inner(node, "states", "focusable").and_then(Value::as_bool) != Some(false)
        || items(node, "actions").iter().any(|action| {
            action.get("available").and_then(Value::as_bool) != Some(false)
                && action.get("kind").and_then(Value::as_str) != Some("scroll_into_view")
        })
    {
        return false;
    }
    let Some(children) = inner(node, "relations", "children") else { return false };
    if children.get("total").and_then(Value::as_i64) != Some(0) || !items(children, "targets").is_empty() {
        return false;
    }
    let Some(parent) = inner(node, "relations", "parent") else { return false };
    let [id] = items(parent, "targets") else { return false };
    let Some(owner) = id.as_str().and_then(|key| capture.observed_node(key)) else { return false };
    let Some(bounds) = inner(node, "geometry", "bounds") else { return false };
    let Some(space) = bounds.get("space").and_then(Value::as_str) else { return false };
    let same_space = |item: &Value| inner(item, "geometry", "bounds")
        .filter(|value| value.get("space").and_then(Value::as_str) == Some(space))
        .and_then(rect);
    let Some([x, y, w, h]) = rect(bounds) else { return false };
    let Some([px, py, pw, ph]) = same_space(owner) else { return false };
    if parent.get("evidence").and_then(Value::as_str) != Some("reported")
        || x < px || y < py || x + w > px + pw || y + h > py + ph
    {
        return false;
    }
    match owner.get("role").and_then(Value::as_str) {
        Some("button" | "tab") => return true,
        Some("window") => {}
        _ => return false,
    }

    // A non-content image can still be a whole painted page. The window
    // icon sits beside its own title, within the measured title row.
    if !["windows.is_control_element", "windows.is_content_element"].iter().all(|key| {
        items(node, "supplements").iter().any(|item| {
            item.get("key").and_then(Value::as_str) == Some(*key)
                && item.get("value").and_then(Value::as_bool) == Some(false)
        })
    }) {
        return false;
    }
    let Some(title) = owner.get("name").and_then(Value::as_str).filter(|s| !s.trim().is_empty()) else {
        return false;
    };
    let Some(siblings) = inner(owner, "relations", "children") else { return false };
    items(siblings, "targets").iter().filter_map(|id| id.as_str().and_then(|key| capture.observed_node(key))).any(|label| {
        if label.get("role").and_then(Value::as_str) != Some("static_text")
            || label.get("name").and_then(Value::as_str) != Some(title)
        {
            return false;
        }
        let Some([tx, ty, _, th]) = same_space(label) else { return false };
        let center = ty + th / 2.0;
        let row = ty + th - py;
        (0.0..=th).contains(&(ty - py)) && (0.0..=th).contains(&(tx - x - w))
            && (y..=y + h).contains(&center) && w <= row && h <= row
    })
}

/// Decide only whether to supplement these facts with OCR on the associated
/// pixels. This does not declare that a window lacks AX content or is loading.
/// Flags and localized help in the rendered tree can be as long as body labels.
pub(crate) fn visual_text_needed(capture: &ReadCapture) -> bool {
    let snapshot = &capture.snapshot;
    let mut labels = 0;
    let mut body = 0;
    let mut drawable = false;
    let nodes = entries(&snapshot.observation, "nodes");
    let uia = snapshot.observation.get("backend").and_then(Value::as_str) == Some("windows");
    // A legacy UIA host can expose a document fragment before its pane.
    // Inspect the actual provider role and name: normal text, captions and
    // Group nodes can contain the same words without indicating a bridge.
    if uia && items(&snapshot.query, "nodes").iter().any(|row| {
        matches!(inner(row, "values", "ControlType").and_then(Value::as_str), Some("ControlType.Pane" | "Pane"))
            && inner(row, "values", "Name").and_then(Value::as_str) == Some("Chrome Legacy Window")
    }) {
        return true;
    }
    for (_, node) in nodes {
        let role = node.get("role").and_then(Value::as_str).unwrap_or_default();
        let content = inner(node, "text", "content").and_then(Value::as_str);
        if matches!(role, "document" | "web_area" | "text_area" | "window" | "sheet")
            && content.is_some_and(|text| !text.trim().is_empty())
        {
            return false;
        }
        if matches!(role, "window" | "sheet" | "application" | "toolbar" | "menu_bar")
            || (role == "button"
                && matches!(
                    node.get("role_detail").and_then(Value::as_str),
                    Some("close" | "minimize" | "zoom" | "fullscreen")
                ))
        {
            continue;
        }
        drawable |= matches!(role, "canvas" | "document");
        if role == "image" && !drawable {
            drawable = !uia || !uia_icon(node, capture);
        }
        let label = [
            node.get("name"),
            node.get("description"),
            inner(node, "text", "content"),
            inner(node, "control_value", "value"),
            node.get("placeholder"),
        ]
        .into_iter()
        .flatten()
        .filter_map(Value::as_str)
        .map(str::trim)
        .find(|label| !label.is_empty());
        if let Some(label) = label {
            labels += 1;
            if matches!(role, "static_text" | "heading" | "text_field" | "text_area")
                || label.chars().take(8).count() >= 8
                || label.contains(char::is_whitespace)
            {
                body += 1;
            }
        }
    }
    // Match the existing auto threshold without counting window decorations.
    drawable || (body < 3 && (labels < 8 || body == 0)) || web_body_unobserved(snapshot)
}

/// Would a fresh picture add the missing body of a previously visual window?
/// This describes what we can show, even when AX enumeration was incomplete.
/// Unlike loading evidence it never authorizes waiting, hiding nodes or retrying.
pub(crate) fn needs_visual_feedback(snapshot: &FactSnapshot) -> bool {
    let observation = &snapshot.observation;
    let [root] = items(observation, "roots") else { return false };
    let Some(root) = root.as_str() else { return false };
    let Some(window) = observation.get("nodes").and_then(|nodes| nodes.get(root)) else { return false };
    if !matches!(window.get("role").and_then(Value::as_str), Some("window" | "sheet")) {
        return false;
    }
    if web_body_unobserved(snapshot) {
        return true;
    }
    let titles = entries(window, "relations")
        .iter()
        .filter(|(_, relation)| relation.get("kind").and_then(Value::as_str) == Some("labelled_by"))
        .flat_map(|(_, relation)| items(relation, "targets").iter().filter_map(Value::as_str))
        .collect::<HashSet<_>>();
    entries(observation, "nodes").iter().all(|(key, node)| {
        let role = node.get("role").and_then(Value::as_str);
        if role == Some("static_text") && titles.contains(key.as_str()) {
            return true;
        }
        if nonempty(inner(node, "text", "content"))
            || nonempty(inner(node, "control_value", "value"))
            || inner(node, "states", "editable").and_then(Value::as_bool) == Some(true)
        {
            return false;
        }
        key == root || match role {
            Some("button") => matches!(
                node.get("role_detail").and_then(Value::as_str),
                Some("close" | "minimize" | "zoom" | "fullscreen")
            ),
            Some("canvas" | "image") => true,
            Some("group" | "split_group" | "scroll_area" | "unknown") | None => !named_content(node),
            _ => false,
        }
    })
}

pub(crate) fn window_content_unexposed(snapshot: &FactSnapshot) -> bool {
    let observation = &snapshot.observation;
    let [key] = items(observation, "roots") else { return false };
    let Some(root) = key.as_str() else { return false };
    let nodes = entries(observation, "nodes");
    let Some((_, window)) = nodes.iter().find(|(key, _)| key == root) else { return false };
    if !matches!(window.get("role").and_then(Value::as_str), Some("window" | "sheet"))
        || nonempty(inner(window, "control_value", "value"))
        || nonempty(inner(window, "text", "content"))
    {
        return false;
    }
    let client = inner(window, "geometry", "client").and_then(|value| Some((value, rect(value)?)));
    let Some((client, [x, y, w, h])) = client else {
        return shell(observation);
    };
    if !items(&snapshot.facts, "stopReasons").is_empty()
        || !items(&snapshot.facts, "unread").is_empty()
    {
        return false;
    }
    for (key, node) in nodes {
        if key == root
            || node.get("role").and_then(Value::as_str) == Some("window")
            || node.get("role_detail").and_then(Value::as_str) == Some("title_bar")
            || !content(node)
        {
            continue;
        }
        let Some(bounds) = inner(node, "geometry", "bounds") else {
            return false;
        };
        let Some([bx, by, bw, bh]) = rect(bounds) else {
            return false;
        };
        if bounds.get("space") != client.get("space")
            || (x + w).min(bx + bw) > x.max(bx) && (y + h).min(by + bh) > y.max(by)
        {
            return false;
        }
    }
    true
}

fn busy_reports(snapshot: &FactSnapshot) -> impl Iterator<Item = &str> {
    entries(&snapshot.observation, "nodes").iter().filter_map(|(key, node)| {
        (inner(node, "states", "busy").and_then(Value::as_bool) == Some(true)).then_some(key.as_str())
    })
}

pub(crate) fn busy_nodes(capture: &ReadCapture) -> Vec<&str> {
    // Only positive reports need validation before an optional recollection or a busy-content gap.
    busy_reports(&capture.snapshot).filter(|token| {
        capture.control_states(token).is_some_and(|states| states.get("busy") == Some(&Value::Bool(true)))
    }).collect()
}

pub(crate) fn refreshable(snapshot: &FactSnapshot) -> bool {
    if snapshot.observation.get("backend").and_then(Value::as_str) != Some("windows") {
        return true;
    }
    items(&snapshot.facts, "unread").is_empty()
        && !items(&snapshot.observation, "issues").iter().any(|issue| {
            match issue.get("state").and_then(Value::as_str) {
                Some("timeout") => true,
                Some("error") => items(issue, "path").iter().any(|item| item.as_str() == Some("relations")),
                _ => false,
            }
        })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::wire::decode_json;

    fn snapshot(nodes: &str, issues: &str) -> FactSnapshot {
        FactSnapshot {
            observation: decode_json(
                format!(r#"{{"session":"test","roots":["root"],"nodes":{nodes},"issues":{issues}}}"#).as_bytes(),
            )
            .unwrap(),
            facts: Value::Null,
            metadata: Value::Null,
            query: Value::Null,
        }
    }

    fn wants_ocr(nodes: &str) -> bool {
        let capture = ReadCapture::new(snapshot(nodes, "[]"), None, Vec::new()).unwrap();
        visual_text_needed(&capture)
    }

    #[test]
    fn auto_text_uses_exposed_body_instead_of_frame_chrome_or_rendered_hints() {
        let chrome = r#"
            "root":{"role":"window","name":"Document text: a title"},
            "close":{"role":"button","role_detail":"close","name":"Close this window"},
            "zoom":{"role":"button","role_detail":"zoom","name":"Zoom this window"},
            "min":{"role":"button","role_detail":"minimize","name":"Minimize this window"}
        "#;
        let ask = |extra: &str| wants_ocr(&format!("{{{chrome}{extra}}}"));
        assert!(ask(""));
        assert!(!ask(r#","body":{"role":"text_area","text":{"content":"订单明细"}}"#));
        let labels = r#",
            "a":{"role":"static_text","name":"Owner name"},
            "b":{"role":"text_field","name":"Recipient name"},
            "c":{"role":"button","name":"Export as PDF"}
        "#;
        assert!(!ask(labels));
        assert!(ask(&format!(r#"{labels},"image":{{"role":"image","name":"Board"}}"#)));
    }

    #[test]
    fn toolbar_entries_do_not_prove_the_addressed_page_is_present() {
        let shell = r#"
            "root":{"role":"window","supplements":[{"key":"document_uri","value":"https://example.test/doc"}],
                "relations":{"children":{"targets":["frame"]}}},
            "frame":{"role":"group","url":"https://example.test/doc"},
            "toolbar":{"role":"toolbar"},
            "back":{"role":"button","name":"Return to previous page"},
            "forward":{"role":"button","name":"Continue forward"},
            "address":{"role":"text_field","name":"Address or search"}
        "#;
        let needs = |base: &str, extra: &str| wants_ocr(&format!("{{{base}{extra}}}"));
        assert!(needs(shell, ""));
        assert!(!needs(shell, r#","page":{"role":"web_area","name":"Current page"}"#));
        assert!(!needs(shell, r#","body":{"role":"text_area","text":{"content":"Notes"}}"#));
        assert!(!needs(&shell.replace("https:", "file:"), ""));
        assert!(!needs(&shell.replace(r#""url":"https:"#, r#""url":"http:"#), ""));
        assert!(!needs(&shell.replace(r#""group""#, r#""link""#), ""));
    }

    #[test]
    fn a_client_rectangle_does_not_erase_the_root_interaction_or_document() {
        let client = r#""geometry":{"client":{"x":0,"y":0,"width":300,"height":100,"space":"screen"}}"#;
        for body in [
            r#""role":"window","text":{"content":"Ready"}"#,
            r#""role":"sheet","control_value":{"value":"Editing"}"#,
            r#""role":"text_area","states":{"editable":true}"#,
        ] {
            let nodes = format!(r#"{{"root":{{{body},{client}}}}}"#);
            assert!(!window_content_unexposed(&snapshot(&nodes, "[]")), "{body}");
        }
        let shell = format!(r#"{{"root":{{"role":"window",{client}}}}}"#);
        assert!(window_content_unexposed(&snapshot(&shell, "[]")));
    }

    #[test]
    fn shell_requires_complete_chrome_only_content() {
        let nodes = r#"{
            "root":{"role":"window","relations":{"children":{"kind":"children","targets":["chrome"]}}},
            "chrome":{"role":"button","role_detail":"close","states":{"busy":true},
                      "relations":{"children":{"kind":"children","targets":[]}}}
        }"#;
        let mut complete = snapshot(nodes, "[]");
        assert!(window_content_unexposed(&complete));
        complete.facts = decode_json(br#"{"nodes":[{"node":"root"},{"node":"chrome","observed":true,
            "values":{"states.busy":true},"fieldPaths":{"states.busy":["states","busy"]},"fieldStatus":{}}]}"#).unwrap();
        let capture = ReadCapture::new(complete, None, Vec::new()).unwrap();
        assert_eq!(busy_nodes(&capture), ["chrome"]);
        let incomplete = snapshot(nodes, r#"[{"path":["nodes"],"state":"partial"}]"#);
        assert!(!window_content_unexposed(&incomplete));
        let content = snapshot(
            &nodes.replace("\"window\"", "\"window\",\"text\":{\"content\":\"Body\"}"),
            "[]",
        );
        assert!(!window_content_unexposed(&content));
    }
}
