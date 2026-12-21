// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Interpret only what the controlled provider returned. A merged view is
//! one object. No child, action or screen conversion is inferred from a role.

use std::hash::{DefaultHasher, Hash, Hasher};

use super::{any, is_text, map, path, set, text, Builder, Provider, Value};

pub(super) const ANDROID: Provider = Provider {
    role: "className",
    roles: &[
        ("android.app.Dialog", "dialog"), ("android.app.AlertDialog", "alert"),
        ("android.inputmethodservice.KeyboardView", "keyboard"),
        ("android.view.View", "group"), ("android.view.ViewGroup", "group"),
        ("android.widget.FrameLayout", "group"), ("android.widget.LinearLayout", "group"),
        ("android.widget.RelativeLayout", "group"), ("android.widget.TextView", "static_text"),
        ("android.widget.Button", "button"), ("android.widget.ImageButton", "button"),
        ("android.widget.ToggleButton", "toggle_button"), ("android.widget.Switch", "switch"),
        ("android.widget.ImageView", "image"), ("android.widget.EditText", "text_field"),
        ("android.widget.CheckBox", "checkbox"), ("android.widget.RadioButton", "radio_button"),
        ("android.widget.SeekBar", "slider"), ("android.widget.ProgressBar", "progress_indicator"),
        ("android.widget.GridView", "grid"), ("android.widget.ListView", "list"),
        ("androidx.recyclerview.widget.RecyclerView", "list"), ("android.widget.ScrollView", "scroll_area"),
        ("android.widget.Spinner", "combo_box"), ("android.webkit.WebView", "web_area"),
    ],
    text: &[("contentDescription", "name"), ("hintText", "placeholder"), ("viewIdResourceName", "identifier"),
        ("error", "description"), ("roleDescription", "role_description")],
    states: &[("isEnabled", "enabled"), ("isFocused", "focused"), ("isAccessibilityFocused", "accessibility_focused"),
        ("isFocusable", "focusable"), ("isEditable", "editable"), ("isPassword", "protected"),
        ("isSelected", "selected"), ("isVisibleToUser", "visible"), ("isVirtualized", "virtualized")],
    structure: &[("rowCount", "row_count"), ("columnCount", "column_count"), ("rowIndex", "row_index"),
        ("columnIndex", "column_index"), ("rowSpan", "row_span"), ("columnSpan", "column_span"),
        ("indexInParent", "index"), ("itemCount", "set_size")],
    numbers: &[("rangeCurrent", "value"), ("rangeMin", "minimum"), ("rangeMax", "maximum")],
    supplements: &[("stateDescription", "item_status")],
    discarded: &[],
    relations: &[("children", "children"), ("parent", "parent"), ("labeledBy", "labelled_by"),
        ("labelFor", "labels"), ("traversalBefore", "flows_to"), ("traversalAfter", "flows_from")],
    actions: &[("ACTION_CLICK", "invoke"), ("ACTION_LONG_CLICK", "long_click"), ("ACTION_SET_TEXT", "set_value"),
        ("ACTION_SCROLL_FORWARD", "scroll_forward"), ("ACTION_SCROLL_BACKWARD", "scroll_backward"),
        ("ACTION_SCROLL_UP", "scroll_up"), ("ACTION_SCROLL_DOWN", "scroll_down"),
        ("ACTION_SCROLL_LEFT", "scroll_left"), ("ACTION_SCROLL_RIGHT", "scroll_right"),
        ("ACTION_EXPAND", "expand"), ("ACTION_COLLAPSE", "collapse"), ("ACTION_SELECT", "select"),
        ("ACTION_FOCUS", "focus"), ("ACTION_ACCESSIBILITY_FOCUS", "accessibility_focus")],
};

pub(super) const IOS: Provider = Provider {
    role: "elementType",
    roles: &[
        ("application", "application"), ("window", "window"), ("button", "button"), ("switch", "switch"),
        ("textField", "text_field"), ("secureTextField", "text_field"), ("textView", "text_area"),
        ("searchField", "text_field"), ("staticText", "static_text"), ("link", "link"), ("image", "image"),
        ("scrollView", "scroll_area"), ("webView", "web_area"), ("table", "table"), ("cell", "list_item"),
        ("collectionView", "list"), ("alert", "alert"), ("sheet", "dialog"), ("toolbar", "toolbar"),
        ("tabBar", "tab_group"), ("tab", "tab"), ("navigationBar", "group"), ("other", "group"),
        ("slider", "slider"), ("keyboard", "keyboard"), ("key", "button"), ("menu", "menu"),
        ("menuItem", "menu_item"), ("picker", "combo_box"), ("progressIndicator", "progress_indicator"),
    ],
    text: &[("label", "name"), ("placeholderValue", "placeholder"), ("identifier", "identifier")],
    states: &[("isEnabled", "enabled"), ("isSelected", "selected")],
    structure: &[], numbers: &[], supplements: &[], discarded: &[],
    relations: &[("children", "children")],
    actions: &[],
};

pub(in crate::facts) struct Coordinates {
    pub(in crate::facts) property: &'static str,
    pub(in crate::facts) name: String,
    pub(in crate::facts) spaces: Value,
}

impl Coordinates {
    pub(in crate::facts) fn from_query(query: &Value) -> Option<Self> {
        let profile = query.get("mobileSnapshot")?;
        let backend = query.get("platform")?.as_str()?;
        let window = profile.get("space")?.as_str()? == "window";
        let property = match (backend, window) {
            ("android", true) => "boundsInWindow",
            ("android", false) => "boundsInScreen",
            ("ios", false) => "frame",
            _ => return None,
        };
        // Use a bounded, capture-local namespace. A mobile box is never
        // comparable to a desktop point, even on the same physical display.
        let mut id = DefaultHasher::new();
        for part in [
            query.get("session"), query.get("surface"), query.get("observed")?.get("id"),
            profile.get("device"), profile.get("display"), profile.get("scene"),
        ] {
            part.and_then(Value::as_str).hash(&mut id);
        }
        let scope = format!("{backend}:{:016x}:{}", id.finish(), profile.get("orientation")?.as_i64()?);
        let definition = |origin: &str| map([
            ("unit", text(if backend == "android" { "physical_pixel" } else { "point" })),
            ("origin", text(origin)), ("y_direction", text("down")),
        ]);
        let screen = format!("{scope}:screen");
        let mut spaces = Value::Map(Vec::new());
        let name = if window {
            let mut child = definition("window_top_left");
            if let Some(matrix) = profile.get("windowToScreen").filter(|m| crate::geometry::axis_transform(m).is_some()) {
                set(&mut child, "parent", text(&screen));
                set(&mut child, "to_parent", matrix.clone());
                set(&mut spaces, &screen, definition("screen_top_left"));
            }
            let name = format!("{scope}:window");
            set(&mut spaces, &name, child);
            name
        } else {
            set(&mut spaces, &screen, definition("screen_top_left"));
            screen
        };
        Some(Self { property, name, spaces })
    }
}

/// A repeated declaration need not win the role decision to require protection.
/// The original pair is still retained for diagnostics.
pub(super) fn additional_protection(node: &Builder<'_>) -> bool {
    node.properties.iter().any(|(_, property)| match (node.backend, property.key.as_str()) {
        ("ios", Some("elementType")) => property.value.as_str() == Some("secureTextField"),
        ("android", Some("isPassword")) => property.value.as_bool() == Some(true),
        _ => false,
    })
}

pub(in crate::facts) fn report_action(
    node: &mut Builder<'_>, raw: &Value, index: usize, action: &mut Value,
) {
    for (source, field) in [("id", "provider_id"), ("arguments", "arguments")] {
        let Some(value) = raw.get(source) else { continue };
        if (source == "id" && value.as_i64().is_some())
            || (source == "arguments" && value.as_seq().is_some_and(|items| items.iter().all(is_text)))
        {
            set(action, field, value.clone());
        } else {
            node.gap(&[text("actions"), Value::Int(index as i64), text(field)], "error",
                Some("Malformed provider action metadata."));
            node.supplement(&format!("action.{index}.{source}"), value, None, false);
        }
    }
}

pub(super) fn field(node: &mut Builder<'_>, name: &str, value: &Value) -> bool {
    match (node.backend, name) {
        ("android", "text") => {
            let has_label = node.values.get("contentDescription").and_then(Value::as_str).is_some_and(|s| !s.is_empty());
            let editor = node.role.as_deref() == Some("text_field")
                || node.values.get("isEditable") == Some(&Value::Bool(true));
            if editor {
                node.text_info();
                node.text_read = true;
                node.put(name, &["text", "content"], value.clone(), is_text);
            } else if has_label {
                node.put(name, &["control_value", "value"], value.clone(), is_text);
            } else {
                node.put(name, &["name"], value.clone(), is_text);
            }
        }
        ("android", "textSelection") if value.as_map().is_some() => {
            node.text_info();
            let at = path(&["text", "selections"]);
            let span = crate::facts::text::span(node, value, &at);
            node.put(name, &["text", "selections"], Value::Seq(vec![span]), any);
        }
        ("android", "isChecked") if value.as_bool().is_some() => {
            // Android also exposes a default false bit on ordinary non-checkable views.
            if value == &Value::Bool(false) && node.values.get("isCheckable") != Some(&Value::Bool(true))
                && !matches!(node.role.as_deref(), Some("checkbox" | "radio_button" | "switch" | "toggle_button"))
            {
                return false;
            }
            node.put(name, &["states", "checked"], text(if value == &Value::Bool(true) { "on" } else { "off" }), any);
        }
        ("ios", "value") if matches!(value, Value::Text(_) | Value::Int(_) | Value::Float(_) | Value::Bool(_)) => {
            node.put(name, &["control_value", "value"], value.clone(), any);
        }
        _ if node.mobile.is_some_and(|coordinates| coordinates.property == name) && value.as_map().is_some() => {
            let at = path(&["geometry", "bounds"]);
            let bounds = node.bounds(value, &at);
            set(&mut node.geometry, "bounds", bounds);
            node.paths.insert(name.to_owned(), at);
        }
        _ => return false,
    }
    true
}
