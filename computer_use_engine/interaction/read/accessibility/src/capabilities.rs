// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Operation capability evidence retained alongside the observed facts.

mod portable;

use super::value::Value;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum Support {
    Unknown,
    Unavailable,
    Available,
}

impl Support {
    fn name(self) -> &'static str {
        match self {
            Self::Unknown => "unknown",
            Self::Unavailable => "unavailable",
            Self::Available => "available",
        }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
struct Capabilities {
    click: Support,
    type_text: Support,
    replace_text: Support,
    focus: Support,
}

impl Capabilities {
    fn all(state: Support) -> Self {
        Self { click: state, type_text: state, replace_text: state, focus: state }
    }

    fn record(self) -> Value {
        Value::Map([
            ("click", self.click), ("typeText", self.type_text),
            ("replaceText", self.replace_text), ("focus", self.focus),
        ].into_iter().map(|(name, state)| (name.to_owned(), Value::Text(state.name().into()))).collect())
    }
}

enum Field<'a> {
    Unknown,
    Absent,
    Value(&'a Value),
}

impl Field<'_> {
    fn flag(&self) -> Option<bool> {
        if let Self::Value(value) = self { value.as_bool() } else { None }
    }
}

fn field<'a>(values: &'a Value, statuses: &Value, key: &str) -> Field<'a> {
    match statuses.get(key).and_then(|status| status.get("state")).and_then(Value::as_str) {
        Some("absent" | "unsupported") => Field::Absent,
        Some(_) => Field::Unknown,
        None => values.get(key).map_or(Field::Unknown, Field::Value),
    }
}

fn role_name(raw: &str) -> String {
    let mut source = raw.strip_prefix("AX").unwrap_or(raw).chars();
    let Some(first) = source.next() else { return "unknown".into() };
    let name: String = first.to_lowercase().chain(source).collect();
    if name.as_bytes()[0].is_ascii_lowercase() && name.bytes().all(|c| c.is_ascii_alphanumeric()) {
        name
    } else {
        "unknown".into()
    }
}

fn disputed(fields: &[Value], key: &str) -> bool {
    fields.iter().any(|field| field.as_str() == Some(key))
}

fn observed_capabilities(
    node: &Value, features: &[String], scope_kind: Option<&str>, conflicts: &[Value],
) -> Option<Capabilities> {
    use Support::{Available, Unavailable, Unknown};

    let values = node.get("values")?;
    let statuses = node.get("fieldStatus")?;
    let enabled = match field(values, statuses, "AXEnabled") {
        Field::Value(value) => super::facts::macos_enabled_flag(value),
        _ => None,
    };
    if enabled == Some(false) && !disputed(conflicts, "states.enabled") {
        let mut result = Capabilities::all(Unavailable);
        // This observation does not establish an editing surface. A
        // declared press on a display field can still open one, subject to
        // the native action's live owning-row checks.
        if scope_kind != Some("applicationContent")
            && matches!(field(values, statuses, "AXRole"), Field::Value(Value::Text(role)) if role == "AXTextField")
            && node.get("actions").and_then(|actions| actions.get("items")).and_then(Value::as_seq)
                .is_some_and(|items| items.iter().any(|item| item.get("name").and_then(Value::as_str) == Some("AXPress")))
        {
            result.click = Unknown;
        }
        return Some(result);
    }

    let editable = field(values, statuses, "AXEditable").flag();
    let settable = |key| !disputed(conflicts, key) && field(values, statuses, key).flag() == Some(true);
    let focusable = settable("settable.AXFocused");
    let role = field(values, statuses, "AXRole");
    let raw_role = match role {
        Field::Value(value) => value.as_str(),
        _ => None,
    };
    let role = match role {
        Field::Absent | Field::Value(Value::Null) => Some("unknown".to_owned()),
        Field::Value(value) => value.as_str().map(role_name),
        Field::Unknown => None,
    };
    let role = role.as_deref();
    let actions = node.get("actions")?;
    let names = actions.get("items")?.as_seq()?;
    let action_count = |name: &str| names.iter().filter(|action| {
        action.get("name").and_then(Value::as_str) == Some(name)
    }).count();
    let complete = actions.get("state").and_then(Value::as_str) == Some("complete");
    let has = |feature: &str| features.iter().any(|known| known == feature);
    let menu = matches!(raw_role, Some("AXMenuBar" | "AXMenuBarItem" | "AXMenuItem" | "AXMenu"));
    let press = action_count("AXPress") != 0;
    let can_click = has("nativeActionIntents")
        && (!menu || scope_kind == Some("applicationMenu") && has("nativeMenuActions") && press)
        && !matches!(raw_role, Some("AXTextField" | "AXCell"))
        && (press
            || complete && raw_role == Some("AXMenuItem") && action_count("AXPick") == 1
            || complete && matches!(raw_role, Some("AXPopUpButton" | "AXMenuButton" | "AXComboBox"))
                && action_count("AXShowMenu") != 0);

    if scope_kind == Some("applicationContent") {
        let mut caps = Capabilities::all(Unavailable);
        caps.click = if can_click { Available } else if complete { Unavailable } else { Unknown };
        return Some(caps);
    }

    let text_field = matches!(role, Some("textField" | "textArea"));
    let document = matches!(role, Some("textArea" | "webArea" | "document"));
    let editor = document || text_field || matches!(role, Some("comboBox" | "incrementor" | "unknown"));
    let writable = editable == Some(true) || settable("settable.AXValue") || settable("settable.AXSelectedText");
    let type_text = if disputed(conflicts, "states.editable") || editable.is_none() && values.get("AXEditable").is_some() {
        Unknown
    } else if editable == Some(false) {
        Unavailable
    } else if has("nativeTextInput") && has("nativeActuators")
        && (editor && writable && (document || focusable) || text_field && focusable)
    {
        Available
    } else {
        Unknown
    };
    Some(Capabilities {
        click: if can_click { Available } else { Unknown },
        type_text,
        replace_text: Unknown,
        focus: if has("nativeKeyboardIntents") && focusable { Available } else { Unknown },
    })
}

pub(crate) fn operation_capabilities(
    platform: &str, rows: &[Value], features: &[String], scope_kind: Option<&str>, disputed: Option<&Value>,
) -> Option<Value> {
    // Check each witness separately. An ambiguous focus route must not
    // erase an independent replacement route, or prove a refusal.
    let conflicts: std::collections::HashMap<_, _> = disputed.and_then(Value::as_map).into_iter().flatten()
        .filter_map(|(token, fields)| Some((token.as_str(), fields.as_seq()?))).collect();
    let mut output = Vec::with_capacity(rows.len());
    for row in rows {
        let node = row.get("node")?.as_str()?;
        let conflict = conflicts.get(node).copied().unwrap_or_default();
        let capabilities = if platform == "macos" {
            observed_capabilities(row, features, scope_kind, conflict)?
        } else if matches!(platform, "android" | "ios") {
            // The v1 profile only accepts offline observations. A declared
            // action belongs to the source and grants no live SDK binding.
            Capabilities::all(Support::Unavailable)
        } else {
            portable::capabilities(platform, row, features, scope_kind, conflict)?
        };
        let mut record = capabilities.record();
        if matches!(platform, "android" | "ios") {
            if let Value::Map(fields) = &mut record { fields.push(("observationOnly".into(), Value::Bool(true))); }
        }
        output.push((node.to_owned(), record));
    }
    Some(Value::Map(output))
}

pub(crate) fn input_containers(platform: &str, rows: &[Value]) -> Option<Value> {
    if platform == "macos" {
        return macos_input_containers(rows);
    }
    let mut output = Vec::with_capacity(rows.len());
    for row in rows {
        let node = row.get("node")?.as_str()?;
        let container = !matches!(platform, "android" | "ios") && portable::input_container(platform, row)?;
        output.push((node.to_owned(), Value::Bool(container)));
    }
    Some(Value::Map(output))
}

pub(crate) fn macos_input_containers(query_rows: &[Value]) -> Option<Value> {
    let mut rows = Vec::with_capacity(query_rows.len());
    for node in query_rows {
        let token = node.get("node")?.as_str()?;
        let values = node.get("values")?;
        let statuses = node.get("fieldStatus")?;
        let raw_role = field(values, statuses, "AXRole");
        let input_container = if let Field::Value(Value::Text(role)) = raw_role {
            matches!(role_name(role).as_str(), "group" | "unknown" | "window")
                && !["AXEditable", "settable.AXValue", "settable.AXSelectedText"]
                    .into_iter().any(|name| field(values, statuses, name).flag() == Some(true))
        } else {
            false
        };
        rows.push((token.to_owned(), Value::Bool(input_container)));
    }
    Some(Value::Map(rows))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::wire::decode_json;

    fn row(raw: &str) -> Value {
        decode_json(raw.as_bytes()).unwrap()
    }

    #[test]
    fn windows_observation_preserves_directed_candidates() {
        let features = ["nativeActionIntents"].map(str::to_owned);
        let button = |enabled| row(&format!(r#"{{
            "node":"f","values":{{"ControlType":"ControlType.Button","IsEnabled":{enabled}}},
            "fieldStatus":{{}},"actions":{{"state":"partial","items":[{{"name":"Invoke.Invoke"}},{{"name":"Invoke.Invoke"}}]}}
        }}"#));
        let disabled = button(false);
        let status = portable::capabilities("windows", &disabled, &features, None, &[]).unwrap();
        assert_eq!(status.record(), Capabilities::all(Support::Unknown).record());
        let outside = portable::capabilities("windows", &disabled, &features, Some("applicationContent"), &[]).unwrap();
        assert_eq!(outside.click, Support::Unavailable);
        let enabled = portable::capabilities("windows", &button(true), &features, None, &[]).unwrap();
        assert_eq!(enabled.click, Support::Available);
        for field in ["Value.IsReadOnly", "Text.IsReadOnly"] {
            let editor = row(&format!(r#"{{
                "node":"e","values":{{"ControlType":"ControlType.Edit","{field}":true}},
                "fieldStatus":{{}},"actions":{{"state":"complete","items":[]}}
            }}"#));
            let no_text = portable::capabilities("windows", &editor, &[], None, &[]).unwrap();
            assert_eq!(no_text.type_text, Support::Unavailable);
            let features = ["nativeTextInput"].map(str::to_owned);
            let caps = portable::capabilities("windows", &editor, &features, None, &[]).unwrap();
            assert_eq!(caps.type_text, Support::Unknown);
            assert_eq!(caps.replace_text, Support::Unknown);
        }
    }

    #[test]
    fn windows_group_requires_its_own_writable_range_to_keep_keyboard_input() {
        let features = ["nativeTextInput"].map(str::to_owned);
        for (kind, focus, writable, extra, status, direct) in [
            ("ControlType.Group", true, "false", "", "", true),
            ("Group", true, "false", "", "", true),
            ("Group", true, "false", r#","Value.IsReadOnly":true"#, "", false),
            ("Group", true, "false", "", r#""Text.IsReadOnly":{"state":"error"}"#, false),
            ("Group", true, "true", "", "", false),
            ("Group", true, r#""mixed""#, "", "", false),
            ("Group", false, "false", "", "", false),
            ("Pane", true, "false", "", "", false),
        ] {
            let group = |selection: &str| row(&format!(r#"{{
                "node":"e","values":{{"ControlType":"{kind}","IsKeyboardFocusable":{focus},
                    "SupportedPatterns":["TextPatternIdentifiers.Pattern"],
                    "Text.IsReadOnly":{writable},"Text.SupportedTextSelection":"{selection}"{extra}}},
                "fieldStatus":{{{status}}}
            }}"#));
            let node = group("Single");
            assert_eq!(portable::input_container("windows", &node), Some(!direct));
            let caps = portable::capabilities("windows", &node, &features, None, &[]).unwrap();
            assert_eq!(caps.type_text == Support::Available, direct);
            assert_ne!(caps.replace_text, Support::Available);
            let editing = ["nativeTextInput", "nativeTextReplacement"].map(str::to_owned);
            let caps = portable::capabilities("windows", &node, &editing, None, &[]).unwrap();
            assert_eq!(caps.replace_text == Support::Available, direct);
            let unavailable = group("None");
            let caps = portable::capabilities("windows", &unavailable, &editing, None, &[]).unwrap();
            assert_eq!(caps.type_text == Support::Available, direct);
            assert_ne!(caps.replace_text, Support::Available);
        }
    }

    #[test]
    fn capability_status_restricts_display_without_guessing_an_input_route() {
        let features = ["nativeActionIntents", "nativeActuators", "nativeTextInput", "nativeKeyboardIntents"];
        let features = features.map(str::to_owned);
        let field = row(r#"{
            "node":"f", "values":{"AXRole":"AXTextField","settable.AXFocused":true},
            "fieldStatus":{}, "actions":{"state":"complete","items":[{"name":"AXPress"}]}
        }"#);
        let caps = operation_capabilities("macos", &[field.clone()], &features, Some("window"), None).unwrap();
        assert_eq!(caps.get("f"), Some(&row(r#"{"click":"unknown","typeText":"available","replaceText":"unknown","focus":"available"}"#)));
        let caps = operation_capabilities("macos", &[field], &features, Some("applicationContent"), None).unwrap();
        assert_eq!(caps.get("f"), Some(&Capabilities::all(Support::Unavailable).record()));
    }

    #[test]
    fn windowless_content_advertises_only_its_declared_object_click() {
        let features = ["nativeActionIntents", "nativeKeyboardIntents"].map(str::to_owned);
        let button = row(r#"{
            "node":"b","values":{"AXRole":"AXButton","AXEnabled":true,"settable.AXFocused":true},
            "fieldStatus":{},"actions":{"state":"complete","items":[{"name":"AXPress"}]}
        }"#);
        let caps = observed_capabilities(&button, &features, Some("applicationContent"), &[]).unwrap();
        assert_eq!(caps.click, Support::Available);
        assert_eq!(caps.focus, Support::Unavailable);
        assert_eq!(caps.type_text, Support::Unavailable);
        assert_eq!(caps.replace_text, Support::Unavailable);
    }

    #[test]
    fn a_display_field_press_is_deferred_while_its_editing_remains_disabled() {
        let features = ["nativeActionIntents"].map(str::to_owned);
        for extra in ["", r#","AXFocused":false,"AXPlaceholderValue":"Start""#, r#","AXFocused":true,"AXPlaceholderValue":"""#] {
            let field = row(&format!(r#"{{
                "node":"f", "values":{{"AXRole":"AXTextField","AXEnabled":0{extra}}},
                "fieldStatus":{{}}, "actions":{{"state":"complete","items":[{{"name":"AXPress"}}]}}
            }}"#));
            let caps = observed_capabilities(&field, &features, Some("window"), &[]).unwrap();
            assert_eq!(caps.click, Support::Unknown);
            assert_eq!(caps.type_text, Support::Unavailable);
        }
        let button = row(r#"{
            "node":"b", "values":{"AXRole":"AXButton","AXEnabled":false},
            "fieldStatus":{}, "actions":{"state":"complete","items":[{"name":"AXPress"}]}
        }"#);
        assert_eq!(observed_capabilities(&button, &features, Some("window"), &[]).unwrap().click, Support::Unavailable);
    }

    #[test]
    fn a_partial_menu_catalogue_and_a_known_menu_action_remain_distinct() {
        let features = ["nativeActionIntents", "nativeMenuActions"].map(str::to_owned);
        let item = row(r#"{
            "node":"item", "values":{"AXRole":"AXMenuItem"}, "fieldStatus":{},
            "actions":{"state":"partial","items":[{"name":"AXPress"}]}
        }"#);
        assert_eq!(observed_capabilities(&item, &features, Some("window"), &[]).unwrap().click, Support::Unknown);
        assert_eq!(observed_capabilities(&item, &features, Some("applicationMenu"), &[]).unwrap().click, Support::Available);
    }
}
