// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

mod provider;
pub(super) use provider::field as provider_field;

use super::{any, append, integer, is_text, map, nonnegative, number, path, set, take, text, Builder, Value};

// A native start and length must each fit a signed offset. Their sum can
// exceed i64::MAX, so keep the endpoint wide without wrapping either operand.
fn span_endpoints(start: Option<&Value>, end: Option<&Value>, length: Option<&Value>) -> Option<(i64, i128)> {
    let start = start.and_then(integer).filter(|start| *start >= 0)?;
    let end = match end {
        Some(value) if !matches!(value, Value::Null) => value.as_i128()?,
        _ => i128::from(start) + i128::from(length.and_then(integer)?),
    };
    let origin = i128::from(start);
    (end >= origin && end - origin <= i128::from(i64::MAX)).then_some((start, end))
}

fn reported_offsets(positions: &Value) -> Vec<Value> {
    let fields: Vec<_> = positions.as_map().into_iter().flatten().filter(|(key, value)| {
        matches!(key.as_str(), "start" | "startOffset" | "location" | "end" | "endOffset" | "length")
            && matches!(value, Value::Int(_) | Value::BigInt(_))
    }).cloned().collect();
    if fields.is_empty() { Vec::new() } else { vec![Value::Map(fields)] }
}

pub(super) fn span(node: &mut Builder<'_>, raw: &Value, at: &[Value]) -> Value {
    let mut result = Value::Map(Vec::new());
    if raw.as_map().is_none() {
        node.gap(at, "error", Some("Text range is not a record."));
        set(&mut result, "attributes", Value::Map(Vec::new()));
        return result;
    }
    let values = raw.get("values").unwrap_or(raw);
    if values.as_map().is_none() {
        node.gap(at, "error", Some("Text range values are unavailable."));
        set(&mut result, "attributes", Value::Map(Vec::new()));
        return result;
    }
    let positions = values.get("range").unwrap_or(values);
    if positions.as_map().is_some() {
        let start = positions.get("start").or_else(|| positions.get("startOffset")).or_else(|| positions.get("location"));
        let end = positions.get("end").or_else(|| positions.get("endOffset"));
        let length = positions.get("length");
        if let Some((start, end)) = span_endpoints(start, end, length) {
            set(&mut result, "start", Value::Int(start));
            set(&mut result, "end", Value::from_i128(end));
        } else if [start, end, length].into_iter().flatten().any(|value| !matches!(value, Value::Null)) {
            if let Some(start) = start.and_then(integer).filter(|start| *start >= 0) {
                set(&mut result, "start", Value::Int(start));
            }
            node.issue(at, "error", Some(text("Text range endpoints are invalid or incomplete.")),
                None, reported_offsets(positions));
        }
    }
    for (key, field) in [("text", "text"), ("degenerate", "collapsed"), ("collapsed", "collapsed")] {
        if let Some(item) = values.get(key).filter(|item| if key == "text" { is_text(item) } else { matches!(item, Value::Bool(_)) }) {
            set(&mut result, field, item.clone());
        }
    }
    if result.get("collapsed").is_none() && result.get("start").is_some() && result.get("end").is_some() {
        let collapsed = result.get("start") == result.get("end");
        set(&mut result, "collapsed", Value::Bool(collapsed));
    }
    if let Some(bounds) = values.get("bounds").or_else(|| values.get("rectangles")).and_then(Value::as_seq) {
        let geometry = bounds.iter().enumerate().filter(|(_, item)| item.as_map().is_some()).map(|(ordinal, item)| {
            let at = append(append(at.to_vec(), text("geometry")), Value::Int(ordinal as i64));
            node.bounds(item, &at)
        }).collect();
        set(&mut result, "geometry", Value::Seq(geometry));
    }
    let mut attributes = Value::Map(Vec::new());
    if let Some(value) = values.get("readOnly").filter(|value| matches!(value, Value::Bool(_)) || value.as_str() == Some("mixed")) {
        set(&mut attributes, "read_only", value.clone());
    }
    set(&mut result, "attributes", attributes);
    if let Some(statuses) = raw.get("fieldStatus") {
        if let Some(statuses) = statuses.as_map() {
            for (key, status) in statuses {
                if status.as_map().is_none() {
                    node.gap(&append(at.to_vec(), text(key)), "error", Some("Text range field status is not a record."));
                    node.supplement(&format!("text_range.failed_status.{key}"), status, None, false);
                    continue;
                }
                let field = match key.as_str() { "degenerate" => "collapsed", "readOnly" => "attributes", key => key };
                node.issue(&append(at.to_vec(), text(field)), status.get("state").and_then(Value::as_str).unwrap_or("error"),
                    status.get("detail").cloned(), None, Vec::new());
                if key == "position" {
                    take(&mut result, "start");
                    take(&mut result, "end");
                }
            }
        } else {
            node.gap(at, "error", Some("Text range status is not a record."));
            node.supplement("text_range.failed_status", statuses, None, false);
        }
    }
    result
}

pub(super) fn attributed_run(node: &mut Builder<'_>, value: &Value, index: usize) -> Value {
    let at = append(path(&["text", "runs"]), Value::Int(index as i64));
    let mut attributes = Value::Map(Vec::new());
    if value.as_map().is_none() {
        node.gap(&at, "error", Some("Attributed run is unavailable."));
        return map([("attributes", attributes)]);
    }
    let empty = Value::Map(Vec::new());
    let mut result = span(node, value.get("range").unwrap_or(&empty), &at);
    if let Some(raw) = value.get("attributes") {
        if let Some(raw) = raw.as_map() {
            for (key, item) in raw {
                let target = match key.as_str() {
                    "AXLanguage" => Some("language"),
                    "AXHeadingLevel" => Some("heading_level"),
                    "AXLink" => Some("link"),
                    "AXMisspelled" | "AXMarkedMisspelled" => Some("misspelled"),
                    _ => None,
                };
                if let Some(target) = target.filter(|_| is_text(item) || matches!(item, Value::Bool(_)) || number(item).is_some()) {
                    set(&mut attributes, target, item.clone());
                } else if !matches!(key.as_str(), "AXFont" | "AXForegroundColor" | "AXBackgroundColor" | "AXUnderline" | "AXStrikethrough") {
                    node.supplement(&format!("attributed_run.{index}.{key}"), item, None, false);
                }
            }
        } else {
            node.supplement(&format!("attributed_run.{index}.attributes"), raw, None, false);
            node.gap(&append(at, text("attributes")), "error", Some("Attributed text attributes are not a record."));
        }
    }
    set(&mut result, "attributes", attributes);
    result
}

pub(super) fn field(node: &mut Builder<'_>, name: &str, value: &Value) -> bool {
    match name {
        "AXSelectedText" | "AXNumberOfCharacters" => {
            node.text_info();
            let (field, expected): (&str, fn(&Value) -> bool) = if name == "AXSelectedText" {
                ("selected_text", is_text)
            } else {
                ("character_count", nonnegative)
            };
            node.put(name, &["text", field], value.clone(), expected);
        }
        "AXSelectedTextRange" | "AXSelectedTextRanges" | "AXVisibleCharacterRange" => {
            let field = if name == "AXVisibleCharacterRange" { "visible_ranges" } else { "selections" };
            let items = value.as_seq().unwrap_or(std::slice::from_ref(value));
            let (unlocated, items): (Vec<_>, Vec<_>) = items.iter().partition(|item|
                item.get("location").and_then(integer) == Some(i64::MAX));
            if !unlocated.is_empty() {
                node.supplement(name, value, Some("text.unlocated_range"), false);
                let state = if items.is_empty() {
                    if unlocated.iter().all(|item| item.get("length").and_then(integer) == Some(0)) { "absent" } else { "error" }
                } else { "partial" };
                node.gap(&path(&["text", field]), state, Some("AX reports NSNotFound; no character position is available."));
                if items.is_empty() { return true; }
            }
            node.text_info();
            let spans = items.iter().enumerate().map(|(index, item)| {
                let at = append(path(&["text", field]), Value::Int(index as i64));
                span(node, item, &at)
            }).collect();
            node.put(name, &["text", field], Value::Seq(spans), any);
        }
        _ => return false,
    }
    true
}

fn capture(node: &mut Builder<'_>, provider: &str, arguments: &[Value], value: Option<&Value>, read: &Value) -> bool {
    let Some(details) = read.get("details") else { return false };
    let statuses = node.row.get("fieldStatus");
    let subrole = node.values.get("AXSubrole").and_then(Value::as_str);
    let subrole_status = statuses.and_then(|statuses| statuses.get("AXSubrole"))
        .and_then(|status| status.get("state")).and_then(Value::as_str);
    let protected = node.groups.get("states").and_then(|states| states.get("protected")) == Some(&Value::Bool(true));
    let scalar_missing_or_empty = match (node.values.get("AXValue"), statuses.and_then(|statuses| statuses.get("AXValue"))) {
        (Some(Value::Text(value)), None) => value.is_empty(),
        (None, Some(status)) => matches!(status.get("state").and_then(Value::as_str), Some("absent" | "unsupported")),
        _ => false,
    };
    if !scalar_missing_or_empty || protected
        || subrole == Some("AXSecureTextField") || subrole.is_none() && !matches!(subrole_status, Some("absent" | "unsupported"))
        || ["AXNumberOfCharacters", provider].iter().any(|field| statuses.and_then(|statuses| statuses.get(field)).is_some())
        || read.get("complete") != Some(&Value::Bool(true))
        || read.get("issues").and_then(Value::as_seq).is_some_and(|issues| !issues.is_empty())
        || read.get("api").and_then(Value::as_str) != Some("AXUIElementCopyParameterizedAttributeValue")
    {
        return false;
    }
    let Some(count) = details.get("character_count_before").and_then(integer).filter(|count| (1..=4096).contains(count))
        else { return false };
    let [requested] = arguments else { return false };
    let Some(content) = value.and_then(Value::as_str) else { return false };
    if requested.as_map().is_none_or(|fields| fields.len() != 2)
        || requested.get("location").and_then(integer) != Some(0)
        || requested.get("length").and_then(integer) != Some(count)
        || content.encode_utf16().count() != count as usize
        || details.get("character_count_after").and_then(integer) != Some(count)
        || ["character_count_before_status", "character_count_after_status", "native_status"].iter().any(|field|
            details.get(field).and_then(integer) != Some(0))
    {
        return false;
    }
    let info = node.text_info();
    take(info, "content_field");
    set(info, "character_count", Value::Int(count));
    node.put(provider, &["text", "content"], text(content), any);
    true
}

pub(super) fn methods(node: &mut Builder<'_>) {
    for (ordinal, property) in node.properties {
        let args = &property.arguments;
        if args.is_empty() { continue; }
        let key = match &property.key {
            Value::Text(value) => value.as_str().to_owned(),
            Value::BigInt(value) => value.clone(),
            Value::Int(value) => value.to_string(),
            _ => continue,
        };
        let namespace = property.key_namespace.as_ref();
        let name = format!("{namespace}::{key}#{ordinal}");
        let value = node.values.get(&name);
        let mut evidence = map([("arguments", Value::Seq(args.clone()))]);
        if matches!((namespace, key.as_str()), ("toolkit", "text_character_count") | ("macos.ax", "AXStringForRange")) {
            set(&mut evidence, "read", property.read.clone());
        }
        if let Some(value) = value { set(&mut evidence, "result", value.clone()); }
        if namespace == "toolkit" && key == "text_character_count" && args.as_slice() == [text("AXNumberOfCharacters")] {
            node.supplement(&name, &evidence, Some("provider.macos.text_capture_count"), true);
            continue;
        }
        if namespace == "macos.ax" && key == "AXStringForRange" {
            let complete = capture(node, &name, args, value, &property.read);
            if complete { node.text_read = true; }
            let name = if complete { format!("{name}.evidence") } else { name };
            node.supplement(&name, &evidence, Some("provider.macos.parameterized_text"), complete);
            continue;
        }
        if namespace == "toolkit" && key == "action_description" {
            if let ([Value::Text(target)], Some(Value::Text(description))) = (args.as_slice(), value) {
                if let Some((index, action)) = node.actions.iter_mut().enumerate()
                    .find(|(_, action)| action.get("key").and_then(Value::as_str) == Some(target))
                {
                    let previous = action.get("description").and_then(Value::as_str);
                    if previous.is_none_or(|previous| description.starts_with(previous)) {
                        let shortcuts = take(action, "shortcuts");
                        set(action, "description", Value::Text(description.clone()));
                        if let Some(shortcuts) = shortcuts { set(action, "shortcuts", shortcuts); }
                        let at = vec![text("actions"), Value::Int(index as i64), text("description")];
                        node.source(&name, &at);
                        if node.row.get("fieldStatus").and_then(|status| status.get(&name)).is_none() {
                            let mut absolute = path(&["nodes", node.identity]);
                            absolute.extend(at);
                            node.issues.retain(|issue| issue.get("path").and_then(Value::as_seq) != Some(&absolute)
                                || issue.get("state").and_then(Value::as_str) != Some("partial"));
                        }
                        continue;
                    }
                }
            }
        }
        node.supplement(&name, &evidence, Some(&format!("provider.macos.{namespace}.{key}")), false);
    }
    if node.backend == "macos" { reconcile_ax_ranges(node); }
}

// The string may be batched and the range queried later. Compare reports
// only after parameterized text has supplied any independently verified
// character count. A displayed AXValue or a page is not a document bound.
fn reconcile_ax_ranges(node: &mut Builder<'_>) {
    let Some(info) = node.groups.get_mut("text") else { return };
    if info.get("selections").is_none() && info.get("visible_ranges").is_none() { return; }
    let complete = |key: &str| {
        node.row.get("fieldStatus").and_then(|statuses| statuses.get(key)).is_none()
            && !node.properties.iter().any(|(_, property)| property.key_namespace == "macos.ax"
                && property.arguments.is_empty() && property.key.as_str() == Some(key))
    };
    let count = info.get("character_count").and_then(integer).filter(|count| {
        *count >= 0 && complete("AXNumberOfCharacters")
            && node.values.get("AXNumberOfCharacters").is_none_or(|value| integer(value) == Some(*count))
    });
    let selected = node.values.get("AXSelectedText").and_then(Value::as_str).filter(|_| {
        matches!(node.role.as_deref(), Some("text_area" | "text_field" | "combo_box"))
            && node.values.get("AXSubrole").and_then(Value::as_str) != Some("AXSecureTextField")
            && complete("AXSelectedText")
    });
    if count.is_none() && selected.is_none() { return; }

    let mut issues = Vec::new();
    for (field, source) in [("selections", "text.selections"), ("visible_ranges", "text.visible_ranges")] {
        let Some(Value::Seq(spans)) = info.get_mut(field) else { continue };
        let Some(name) = node.field_sources.get(source).and_then(Value::as_str).filter(|key| complete(key))
            else { continue };
        let Some(raw) = node.values.get(name) else { continue };
        let items = raw.as_seq().unwrap_or(std::slice::from_ref(raw));
        let single = items.len() == 1 && field == "selections";
        let located = items.iter().filter(|item| item.get("location").and_then(integer) != Some(i64::MAX));
        for (index, (range, item)) in spans.iter_mut().zip(located).enumerate() {
            let Some(start) = range.get("start").and_then(integer) else { continue };
            let end = range.get("end").and_then(Value::as_i128);
            let outside = count.filter(|total| start > *total || end.is_some_and(|end| end > i128::from(*total)));
            let (reason, keep_start) = if let Some(total) = outside {
                ("AX range exceeds AXNumberOfCharacters.", start <= total)
            } else if let (Some(content), Some(end)) = (selected.filter(|_| single), end) {
                let length = end - i128::from(start);
                if content.is_empty() == (length == 0) {
                    if !content.is_empty() && content.encode_utf16().count() as i128 != length {
                        issues.push((path(&["text", field]), "partial",
                            "AX selection and selected text have different UTF-16 lengths.", Vec::new()));
                    }
                    continue;
                }
                ("AXSelectedText and the AX range disagree about whether the selection is empty.", false)
            } else { continue };
            if !keep_start { take(range, "start"); }
            take(range, "end");
            take(range, "collapsed");
            let mut at = path(&["text", field]);
            if items.len() != 1 { at.push(Value::Int(index as i64)); }
            issues.push((at, "conflict", reason, reported_offsets(item)));
        }
    }
    for (at, state, reason, reports) in issues {
        node.issue(&at, state, Some(text(reason)), None, reports);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use super::super::query::Query;
    use crate::wire::decode_json;

    #[test]
    fn complete_range_publishes_text_when_scalar_is_absent_or_unsupported() {
        let query = Query {
            facts: map([("platform", text("macos"))]), has_semantic_urls: false, interval: Value::Null,
            kinds: Default::default(), properties: Default::default(), provider_ordinals: None,
        };
        let read = decode_json(br#"{"api":"AXUIElementCopyParameterizedAttributeValue","complete":true,
            "details":{"character_count_before":3,"character_count_after":3,
            "character_count_before_status":0,"character_count_after_status":0,"native_status":0}}"#).unwrap();
        let args = [map([("location", Value::Int(0)), ("length", Value::Int(3))])];
        let content = text("汉🙂");
        for (status, role, expected) in [
            ("absent", "AXSearchField", true), ("unsupported", "AXSearchField", true),
            ("timeout", "AXSearchField", false), ("unsupported", "AXSecureTextField", false),
        ] {
            let row = map([
                ("values", map([("AXSubrole", text(role))])),
                ("fieldStatus", map([("AXValue", map([("state", text(status))]))])),
            ]);
            let mut node = Builder::new("field", &row, &query, "capture").unwrap();
            assert_eq!(capture(&mut node, "AXStringForRange", &args, Some(&content), &read), expected,
                "{status} {role}");
            assert_eq!(node.groups.get("text").and_then(|group| group.get("content")), expected.then_some(&content));
        }
    }
}
