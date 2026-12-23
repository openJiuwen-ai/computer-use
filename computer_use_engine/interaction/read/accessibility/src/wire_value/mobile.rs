// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! The mobile v1 envelope describes one already captured surface. It does
//! not advertise a live driver, a screenshot mapping or an input route.

use super::{array, record, text, Value, WireError, WireResult};

const PROFILE: WireError = WireError::Invalid("driver observation: invalid mobile snapshot profile");
const OBJECT: WireError = WireError::Invalid("driver observation: invalid mobile object");
const PROPERTY: WireError = WireError::Invalid("driver observation: invalid mobile property");
const PROTECTED: WireError = WireError::Invalid("driver observation: protected fields require redaction");

fn finite(value: &Value) -> bool {
    match value {
        Value::Int(_) => true,
        Value::BigInt(n) => n.parse::<f64>().is_ok_and(f64::is_finite),
        Value::Float(n) => n.is_finite(),
        _ => false,
    }
}

fn profile(platform: &str, data: &Value) -> WireResult<()> {
    let android = platform == "android";
    record(data, &["version", "mode", "authorization", "device", "osVersion", "display", "orientation", "space"],
        if android { &["windowToScreen"] } else { &["scene"] })?;
    let string = |key: &str| data.get(key).and_then(Value::as_str);
    if data.get("version") != Some(&Value::Int(1)) || string("mode") != Some("observationOnly")
        || !matches!((android, string("authorization")), (true, Some("test" | "service")) | (false, Some("ownedAppTest")))
        || !matches!((android, string("space")), (_, Some("screen")) | (true, Some("window")))
        || !matches!(data.get("orientation"), Some(Value::Int(0 | 90 | 180 | 270)))
    {
        return Err(PROFILE);
    }
    for key in ["device", "osVersion", "display"] {
        text(data.get(key).ok_or(PROFILE)?)?;
    }
    if !android { text(data.get("scene").ok_or(PROFILE)?)?; }
    if let Some(matrix) = data.get("windowToScreen") {
        let numbers = array(matrix)?;
        if string("space") != Some("window") || numbers.len() != 6 || !numbers.iter().all(finite) {
            return Err(WireError::Invalid("driver observation: invalid mobile coordinate transform"));
        }
    }
    Ok(())
}

fn plain(value: &Value) -> Option<&Value> {
    record(value, &["nativeType", "data"], &[]).ok()?.get("data")
}

fn structural(name: &str, value: &Value) -> bool {
    let Some(data) = plain(value) else { return false };
    match name {
        "className" | "elementType" => data.as_str().is_some(),
        "isPassword" | "isEnabled" | "isFocused" | "isAccessibilityFocused" | "isEditable"
        | "isVisibleToUser" | "isSelected" | "isFocusable" => data.as_bool().is_some(),
        "boundsInWindow" | "boundsInScreen" | "frame" => {
            record(data, &["fields"], &[]).is_ok()
                && data.get("fields").and_then(Value::as_seq).is_some_and(|fields| fields.iter().all(|pair| {
                    let Some([key, item]) = pair.as_seq() else { return false };
                    matches!(key.as_str(), Some("x" | "y" | "width" | "height"))
                        && plain(item).is_some_and(finite)
                }))
        }
        _ if edge(name) => {
            record(data, &["items"], &[]).is_ok()
                && data.get("items").and_then(Value::as_seq).is_some_and(|items| items.iter().all(|item| {
                    plain(item).is_some_and(|r| record(r, &["ref"], &[]).is_ok()
                        && r.get("ref").and_then(Value::as_str).is_some())
                }))
        }
        _ => false,
    }
}

fn edge(name: &str) -> bool {
    matches!(name, "children" | "parent" | "labeledBy" | "labelFor" | "traversalBefore" | "traversalAfter")
}

fn edge_read(read: &Value) -> bool {
    if record(read, &[], &["complete", "details"]).is_err()
        || read.get("complete").is_some_and(|item| item.as_bool().is_none())
    {
        return false;
    }
    let Some(details) = read.get("details") else { return true };
    details.as_seq().is_some_and(|items| !items.is_empty() && items.iter().all(|item| {
        let Some([key, value]) = item.as_seq() else { return false };
        let Some(data) = plain(value) else { return false };
        match key.as_str() {
            Some("relation") => data.as_bool().is_some(),
            Some("offset" | "total" | "inspectedCount") => matches!(data, Value::Int(_) | Value::BigInt(_)),
            Some("state") => matches!(data.as_str(), Some("complete" | "partial" | "not_read" | "error" | "unavailable")),
            Some("certainty") => matches!(data.as_str(), Some("confirmed" | "candidate" | "unknown")),
            _ => false,
        }
    }))
}

fn safe(property: &Value) -> bool {
    let Some([_, key]) = property.get("key").and_then(Value::as_seq) else { return false };
    let Some(name) = key.as_str() else { return false };
    if property.get("state").and_then(Value::as_str) == Some("redacted") && property.get("value") == Some(&Value::Null) {
        return record(property, &["key", "state", "value"], &[]).is_ok();
    }
    record(property, &["key", "value"], &["state", "read"]).is_ok()
        && property.get("value").is_some_and(|value| structural(name, value))
        && property.get("read").is_none_or(|read| edge(name) && edge_read(read))
}

pub(super) fn validate(platform: &str, details: &Value, rows: &[Value]) -> WireResult<()> {
    let data = details.get("mobile_snapshot");
    let (source, native) = match platform {
        "android" => ("android.accessibility", "AccessibilityNodeInfo"),
        "ios" => ("ios.xcui", "XCUIElementSnapshot"),
        _ => return if data.is_some() { Err(PROFILE) } else { Ok(()) },
    };
    profile(platform, data.ok_or(PROFILE)?)?;
    for row in rows {
        if row.get("kind").and_then(Value::as_str) != Some("element")
            || row.get("source").and_then(Value::as_str) != Some(source)
            || row.get("nativeType").and_then(Value::as_str) != Some(native)
        {
            return Err(OBJECT);
        }
        let mut protected = false;
        let properties = row.get("properties").ok_or(OBJECT)?;
        if properties == &Value::Null { continue; }
        let fields = array(properties)?;
        for property in fields {
            let [namespace, key] = array(property.get("key").ok_or(PROPERTY)?)? else { return Err(PROPERTY) };
            let name = key.as_str().ok_or(PROPERTY)?;
            if namespace.as_str() != Some(source) && !(namespace.as_str() == Some("toolkit") && name == "actions") {
                return Err(PROPERTY);
            }
            let data = property.get("value").and_then(|value| value.get("data"));
            protected |= name == "isPassword" && data == Some(&Value::Bool(true))
                || name == "elementType" && data.and_then(Value::as_str) == Some("secureTextField");
        }
        if protected && (row.get("identity").is_some() || row.get("read").is_some() || !fields.iter().all(safe)) {
            return Err(PROTECTED);
        }
    }
    Ok(())
}
