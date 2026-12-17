// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Narrow terminal facts needed by the public document composer.

use std::collections::{HashMap, HashSet};

use super::menu::{seq, text};
use crate::{
    capture::{PreparedCapture, ReadCapture},
    compact::{CompactRoot, CompactSnapshot},
    numbering::NodeId,
    content::MemberMode,
    facts::FactSnapshot,
    geometry::Box as Bounds,
    projection::{spatial, ProjectionNode},
    render::{atoms::ClaimKind, RenderedPart, RenderedSnapshot},
    value::Value,
};

pub(crate) struct Coverage<'a> {
    pub(crate) parents: Vec<(&'a str, Option<&'a str>)>,
    pub(crate) complete: Vec<&'a str>,
}

pub(crate) fn delivery_coverage<'a>(
    snapshot: &'a FactSnapshot,
    semantic: &'a Value,
) -> Coverage<'a> {
    let mut parents = Vec::new();
    let mut pending: Vec<_> = seq(semantic, "roots")
        .iter()
        .map(|root| (root, None))
        .collect();
    while let Some((node, parent)) = pending.pop() {
        let Some(reference) = text(node, "ref") else {
            continue;
        };
        parents.push((reference, parent));
        pending.extend(
            seq(node, "children")
                .iter()
                .map(|child| (child, Some(reference))),
        );
    }
    let aliases: HashMap<_, _> = semantic
        .get("refs")
        .and_then(Value::as_map)
        .into_iter()
        .flatten()
        .filter_map(|(reference, token)| Some((token.as_str()?, reference.as_str())))
        .collect();
    let mut children: HashMap<&str, Option<&Value>> = HashMap::new();
    for relation in seq(&snapshot.facts, "relations") {
        if text(relation, "kind") == Some("children")
            && text(relation, "certainty") == Some("confirmed")
        {
            if let Some(source) = text(relation, "source") {
                children
                    .entry(source)
                    .and_modify(|row| *row = None)
                    .or_insert(Some(relation));
            }
        }
    }
    let unread: HashSet<_> = seq(&snapshot.facts, "unread")
        .iter()
        .filter_map(Value::as_str)
        .collect();
    let mut complete: Vec<_> = children
        .into_iter()
        .filter_map(|(source, relation)| {
            let relation = relation?;
            let targets = seq(relation, "targets");
            if text(relation, "state") != Some("complete")
                || relation
                    .get("offset")
                    .is_some_and(|value| value.as_i64() != Some(0))
                || relation
                    .get("total")
                    .is_some_and(|value| value.as_i64() != Some(targets.len() as i64))
                || targets
                    .iter()
                    .filter_map(Value::as_str)
                    .any(|target| unread.contains(target))
            {
                return None;
            }
            aliases.get(source).copied()
        })
        .collect();
    complete.sort_unstable();
    Coverage { parents, complete }
}

/// OCR and controls can use different layout spacing around a separator.
/// Keep word boundaries, punctuation, case and digits intact.
fn visual_key(label: &str) -> String {
    let mut result = String::new();
    let mut word_end = false;
    for part in label.split_whitespace() {
        if word_end && part.starts_with(char::is_alphanumeric) {
            result.push(' ');
        }
        result.push_str(part);
        word_end = part.ends_with(char::is_alphanumeric);
    }
    result
}

/// Source-frame line centers and dimensions in the declared native screen space.
pub(crate) type VisualLayout = (String, Vec<(String, f64, f64, f64, f64)>);

fn visual_bounds<'a>(capture: &'a PreparedCapture, id: NodeId, space: &str) -> Option<&'a Bounds> {
    let area = capture.geometry.get(&id)?;
    matches!((space, area.space.as_str()),
        ("screen-points", "macos:screen") | ("screen-pixels", "windows:screen")).then_some(area)
}

fn separate_region(
    capture: &PreparedCapture, id: NodeId, labels: &[String], layout: Option<&VisualLayout>,
) -> bool {
    let ([label], Some((space, lines))) = (labels, layout) else { return false; };
    let Some(area) = visual_bounds(capture, id, space) else { return false; };
    // Only a unique, comparable OCR region can contradict the textual match.
    lines.iter().find(|line| &line.0 == label).is_some_and(|(_, x, y, w, h)| {
        *x - w / 2.0 >= area.right() || *x + w / 2.0 <= area.x
            || *y - h / 2.0 >= area.bottom() || *y + h / 2.0 <= area.y
    })
}

fn wrapped_static_value<'a>(
    node: &ProjectionNode, layout: Option<(&CompactSnapshot, &'a VisualLayout)>,
) -> Option<Vec<&'a str>> {
    let (compact, (space, lines)) = layout?;
    let text = node.field("value")?.as_str()?;
    if text.split_whitespace().nth(1).is_none() || !node.native_children.is_empty()
        || node.field("actions").and_then(Value::as_seq).unwrap_or_default().iter().any(|action| {
            !matches!(action.get("kind").and_then(Value::as_str), Some("show_menu" | "scroll_into_view"))
        })
    {
        return None;
    }
    let id = node.id;
    let area = visual_bounds(compact.prepared_capture(), id, space)?;
    let mut parts = Vec::new();
    let mut previous: Option<(f64, f64)> = None;
    for (label, x, y, _, height) in lines {
        if *x < area.x || *x > area.right() || *y < area.y || *y > area.bottom() {
            continue;
        }
        // Side-by-side labels or an ambiguous repeated label do not prove
        // separate lines of a wrapped value.
        if label.is_empty() || previous.is_some_and(|(prior, h)| *y - prior <= h.max(*height) / 2.0) {
            return None;
        }
        previous = Some((*y, *height));
        parts.push(label.as_str());
    }
    if parts.len() < 2 || !text.split_whitespace().eq(parts.iter().flat_map(|line| line.split_whitespace())) {
        return None;
    }
    // Consult the prepared disclosure and reference plan, without forcing a
    // full render. A preview, hidden group, or clipped source is insufficient.
    compact.projected_roots().any(|root| {
        root.fully_visible_target(id) && displayed_field(root, id, "value", text)
    }).then_some(parts)
}

/// Limit the response to the supplied OCR labels. Match at most one instance
/// of a repeated label per visible node. A text area's document, help and
/// window titles cannot establish a separately addressable control.
pub(crate) fn visual_names(
    capture: &PreparedCapture, labels: Vec<String>, compact: Option<&CompactSnapshot>, layout: Option<&VisualLayout>,
) -> Vec<String> {
    let mut wrapped = Vec::new();
    let mut remaining: HashMap<String, Vec<String>> = HashMap::new();
    for label in labels {
        remaining.entry(visual_key(&label)).or_default().push(label);
    }
    let mut matches = Vec::new();
    for projection in capture.projections() {
        let Ok(visible) = projection.visible_order() else { continue };
        // A row can be published in the tree while scrolled out of its
        // viewport. The same visibility evidence used by spatial grouping
        // excludes that branch from OCR deduplication only.
        let mut hidden = HashSet::new();
        for id in visible {
            if remaining.is_empty() {
                return matches;
            }
            let Some(node) = projection.node(id) else { continue };
            if hidden.contains(&id) || spatial::hidden(&node.fields) {
                hidden.extend(node.children.iter().copied());
                continue;
            }
            let role = node.field("role").and_then(Value::as_str);
            if matches!(role, Some("window" | "sheet" | "application")) {
                continue;
            }
            let name = node.field("name").and_then(Value::as_str).map(visual_key);
            let short_value = matches!(role, Some("staticText" | "textField" | "comboBox" | "heading"))
                && node.field("valueKind").and_then(Value::as_str) != Some("document");
            let value = short_value.then(|| node.field("value").and_then(Value::as_str))
                .flatten().map(visual_key).filter(|value| Some(value) != name.as_ref());
            if role == Some("staticText") && short_value && remaining.len() > 1 {
                if let Some(group) = wrapped_static_value(node, compact.zip(layout)) {
                    wrapped.push(group);
                }
            }
            for key in [name, value].into_iter().flatten() {
                if let Some(labels) = remaining.get_mut(&key) {
                    // A scrolled-out control cannot explain visible pixels. The same
                    // applies to a leaf at a separate location. A container's name
                    // can refer to a heading drawn outside its content rectangle.
                    if compact.is_some_and(|view| view.projected_roots().any(|root| root.outside_visible_bounds(id)))
                        || (node.native_children.is_empty() && separate_region(capture, id, labels, layout))
                    {
                        continue;
                    }
                    if let Some(label) = labels.pop() {
                        matches.push(label);
                    }
                    if labels.is_empty() {
                        remaining.remove(&key);
                    }
                }
            }
        }
    }
    // A match to an independent exact name takes precedence over grouping.
    for group in wrapped {
        if group.iter().all(|&line| matches!(
            remaining.get(&visual_key(line)).map(Vec::as_slice), Some([only]) if only == line
        )) {
            for line in group {
                remaining.remove(&visual_key(line));
                matches.push(line.to_owned());
            }
        }
    }
    matches
}

pub(crate) fn title_evidence<'a>(
    capture: &'a PreparedCapture,
    root: &'a CompactRoot,
    rendered: &RenderedSnapshot,
) -> Option<(&'a str, &'a str, &'a str)> {
    let native = &capture.capture.snapshot.observation;
    let id = root.projection.root;
    let node = root.projection.node(id)?;
    let reference = node.reference.as_str();
    let token = capture.capture.tokens().get(id.0)?.as_str();
    let [native_root] = seq(native, "roots") else {
        return None;
    };
    let original = native.get("nodes")?.get(token)?;
    let name = text(original, "name")?;
    if native_root.as_str() != Some(token)
        || !matches!(text(original, "role"), Some("window" | "dialog" | "sheet"))
        || node.parent.is_some()
        || node.field("name").and_then(Value::as_str) != Some(name)
    {
        return None;
    }
    for issue in seq(native, "issues") {
        let path = seq(issue, "path");
        if path.len() < 2 || path[0].as_str() != Some("nodes") {
            if !(path.len() == 1
                && path[0].as_str() == Some("nodes")
                && text(issue, "state") == Some("partial"))
            {
                return None;
            }
        } else if path[1].as_str() == Some(token)
            && (path.len() == 2 || matches!(path[2].as_str(), Some("role" | "name")))
        {
            return None;
        }
    }
    let source = seq(&capture.semantic, "fields")
        .iter()
        .find(|row| text(row, "ref") == Some(reference) && text(row, "key") == Some("name"))?
        .get("value")?;
    let [path] = seq(source, "path") else {
        return None;
    };
    if path.as_str() != Some("name")
        || text(source, "node") != Some(token)
        || text(source, "representation") != Some("field")
        || text(source, "normalized") != Some(name)
    {
        return None;
    }
    if !displayed_field(root, id, "name", name) {
        return None;
    }
    rendered
        .parts
        .iter()
        .filter_map(|part| match part {
            RenderedPart::Section(section) => Some(section),
            _ => None,
        })
        .flat_map(|section| &section.nodes)
        .any(|node| node.reference == reference && node.parent.is_none())
        .then_some((reference, token, name))
}

fn displayed_field(root: &CompactRoot, id: NodeId, attribute: &str, content: &str) -> bool {
    let Some(atom) = root.atoms.atoms.get(&id) else { return false };
    let mut claims = atom.claims.as_slice();
    if root.fields.fields.iter().any(|plan| {
        plan.members
            .iter()
            .any(|member| member.source == id && member.mode != MemberMode::Complete)
    }) {
        claims = &[];
    }
    let emitted = claims
        .iter()
        .chain(root.fields.fields.iter().flat_map(|plan| &plan.claims))
        .any(|claim| {
            claim.fact.source == id
                && claim.fact.attribute == attribute
                && claim.target == id
                && claim.value.as_str() == Some(content)
                && matches!(claim.kind, ClaimKind::Display | ClaimKind::Equivalent)
        });
    emitted
        && root.disclosure.get(id, attribute).is_none()
        && root.slices.get(id, attribute).is_none()
        && !root
            .sharing
            .omitted_slots
            .get(&id)
            .is_some_and(|slots| slots.contains(attribute))
        && !root.groups.groups.iter().any(|group| {
            group.projected_refs.contains(&id)
                && !group
                    .background
                    .as_ref()
                    .is_some_and(|background| background.important_refs.contains(&id))
        })
        && !root
            .collections
            .tables
            .values()
            .flat_map(|table| &table.detail_fields)
            .any(|field| field.reference == id && field.slot.key == attribute)
}

fn selection(capture: &ReadCapture, token: &str) -> Option<bool> {
    capture.control_states(token)?.get("selected")?.as_bool()
}

pub(crate) fn selected_click_target<'a>(
    capture: &'a ReadCapture,
    target: &str,
) -> Option<&'a str> {
    let nodes = capture.snapshot.observation.get("nodes")?;
    let (token, source) = nodes.as_map()?.iter().find(|(token, _)| token == target)?;
    let states = source.get("states");
    if states.and_then(|states| states.get("has_popup")) == Some(&Value::Bool(true)) {
        return None;
    }
    if matches!(text(source, "role"), Some("text_field" | "text" | "image")) {
        let mut parents = nodes.as_map()?.iter().filter(|(_, node)| {
            if !matches!(text(node, "role"), Some("cell" | "row")) {
                return false;
            }
            node.get("relations")
                .and_then(|relations| relations.get("children"))
                .is_some_and(|children| {
                    text(children, "evidence") != Some("candidate")
                        && seq(children, "targets")
                            .iter()
                            .any(|item| item.as_str() == Some(target))
                })
        });
        if let Some((parent, node)) = parents.next() {
            if parents.next().is_none() && node.get("states").and_then(|states| states.get("selected")).is_some() {
                // An uncertain row report cannot authorize a narrow read of its caption either.
                return (selection(capture, parent) == Some(false)).then_some(parent.as_str());
            }
        }
    }
    (selection(capture, token) == Some(false)).then_some(token.as_str())
}

fn disputed<'a>(snapshot: &'a FactSnapshot, token: &str) -> &'a [Value] {
    snapshot.metadata.get("disputed_states").map_or(&[], |rows| seq(rows, token))
}

/// The narrow post-Return read needs a focused text receiver with at
/// least one independently established editing affordance.
pub(crate) fn focused_editor(capture: &ReadCapture, token: &str) -> bool {
    if !capture.control_states(token).is_some_and(|states| states.get("focused") == Some(&Value::Bool(true))) {
        return false;
    }
    let snapshot = &capture.snapshot;
    let Some(row) = seq(&snapshot.query, "nodes").iter().find(|node| text(node, "node") == Some(token))
        else { return false };
    let (Some(values), Some(status)) = (row.get("values"), row.get("fieldStatus")) else { return false };
    let conflicts = disputed(snapshot, token);
    let confirmed = |provider: &str, key: &str| status.get(provider).is_none()
        && !conflicts.iter().any(|field| field.as_str() == Some(key));
    // As in the native editor handoff, a setter can supplement a missing
    // editable flag but cannot make a confirmed read-only field an editor.
    if confirmed("AXEditable", "states.editable") {
        if let Some(editable) = values.get("AXEditable").and_then(Value::as_bool) {
            return editable;
        }
    }
    ["settable.AXValue", "settable.AXSelectedText"].into_iter().any(|key| {
        values.get(key) == Some(&Value::Bool(true)) && confirmed(key, key)
    })
}

/// A selected item alone cannot describe a potentially opened branch.
/// Missing expansion evidence on a normal leaf is not a reason to reread.
pub(crate) fn selected_item_only(capture: &ReadCapture, token: &str) -> bool {
    let Some(states) = capture.control_states(token) else { return false };
    if states.get("selected") != Some(&Value::Bool(true)) { return false; }
    if let Some(state) = text(&states, "expanded") {
        return matches!(state, "collapsed" | "leaf");
    }
    // An incomplete affirmative or a conflict does not establish an open
    // state, but warrants collecting the surrounding window in this call.
    let snapshot = &capture.snapshot;
    let Some(node) = snapshot.observation.get("nodes").and_then(|nodes| nodes.get(token)) else { return false };
    let conflicts = disputed(snapshot, token);
    let conflict = |key: &str| conflicts.iter().any(|item| item.as_str() == Some(key));
    if conflict("states.expanded")
        || matches!(node.get("states").and_then(|v| text(v, "expanded")), Some("expanded" | "partial"))
    {
        return false;
    }
    if !matches!(text(node, "role"), Some("row" | "tree_item")) { return true; }
    !conflict("disclosing") && !seq(node, "supplements").iter().any(|report| {
        text(report, "key") == Some("disclosing") && report.get("value") == Some(&Value::Bool(true))
    })
}

pub(crate) fn selected_copy_target(capture: &ReadCapture) -> Option<&str> {
    let [root] = seq(&capture.snapshot.observation, "roots") else {
        return None;
    };
    let token = root.as_str()?;
    (selection(capture, token) == Some(true)).then_some(token)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn word(value: &str) -> Value {
        Value::Text(value.to_owned())
    }

    fn map<const N: usize>(items: [(&str, Value); N]) -> Value {
        Value::Map(
            items
                .into_iter()
                .map(|(key, value)| (key.to_owned(), value))
                .collect(),
        )
    }

    fn click_capture(selected: bool, evidence: &str) -> std::sync::Arc<ReadCapture> {
        let source = map([("role", word("text"))]);
        let cell = map([
            ("role", word("cell")),
            ("states", map([("selected", Value::Bool(selected))])),
            (
                "relations",
                map([(
                    "children",
                    map([
                        ("evidence", word(evidence)),
                        ("targets", Value::Seq(vec![word("label")])),
                    ]),
                )]),
            ),
        ]);
        let facts = map([("nodes", Value::Seq(vec![
            map([("node", word("label"))]),
            map([
                ("node", word("cell")),
                ("observed", Value::Bool(true)),
                ("values", map([("states.selected", Value::Bool(selected))])),
                ("fieldPaths", map([("states.selected", Value::Seq(vec![word("states"), word("selected")]))])),
                ("fieldStatus", map([])),
            ]),
        ]))]);
        let snapshot = FactSnapshot {
            observation: map([
                ("session", word("session")),
                ("nodes", map([("label", source), ("cell", cell)])),
                ("roots", Value::Seq(vec![word("cell")])),
            ]),
            facts,
            metadata: Value::Null,
            query: Value::Null,
        };
        ReadCapture::new(snapshot, None, Vec::new()).unwrap()
    }

    #[test]
    fn selection_targets_follow_the_original_row_evidence() {
        let before = click_capture(false, "reported");
        assert_eq!(selected_click_target(&before, "label"), Some("cell"));
        assert_eq!(selected_click_target(&before, "cell"), Some("cell"));
        assert_eq!(selected_copy_target(&before), None);
        let after = click_capture(true, "reported");
        assert_eq!(selected_click_target(&after, "label"), None);
        assert_eq!(selected_copy_target(&after), Some("cell"));
        assert_eq!(
            selected_click_target(&click_capture(false, "candidate"), "label"),
            None
        );
    }
}
