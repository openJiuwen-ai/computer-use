// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Source semantics over acquired facts, with structured, rebindable references.

use std::borrow::Cow;
use std::collections::{HashMap, HashSet};
use std::fmt::{self, Write};
use std::sync::OnceLock;

use super::{
    facts::FactSnapshot,
    numbering::{NodeId, Part, PartAliases},
    render::text::{json, JsonFormat, TextError},
    value::Value,
};

pub(crate) mod bindings;
use bindings::{Annotation, Recipe};

type Record = Vec<(String, Value)>;
type Result<T> = std::result::Result<T, ReadError>;

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct ReadError(String);

impl fmt::Display for ReadError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(&self.0)
    }
}

impl std::error::Error for ReadError {}

fn missing(name: &str) -> ReadError {
    ReadError(format!("semantic projection requires {name}"))
}

fn text(value: impl Into<crate::value::TextValue>) -> Value {
    Value::Text(value.into())
}

fn map(items: impl IntoIterator<Item = (impl Into<String>, Value)>) -> Value {
    Value::Map(items.into_iter().map(|(name, value)| (name.into(), value)).collect())
}

fn get<'a>(row: &'a Record, key: &str) -> Option<&'a Value> {
    row.iter().find(|(name, _)| name == key).map(|(_, value)| value)
}

fn put(row: &mut Record, key: &str, value: Value) {
    if let Some((_, current)) = row.iter_mut().find(|(name, _)| name == key) {
        *current = value;
    } else {
        row.push((key.to_owned(), value));
    }
}

fn append(row: &mut Record, key: &str, value: Value) {
    if let Some((_, Value::Seq(items))) = row.iter_mut().find(|(name, _)| name == key) {
        items.push(value);
    } else {
        put(row, key, Value::Seq(vec![value]));
    }
}

fn required<'a>(row: &'a Value, key: &str) -> Result<&'a Value> {
    row.get(key).ok_or_else(|| missing(key))
}

fn string<'a>(row: &'a Value, key: &str) -> Result<&'a str> {
    required(row, key)?.as_str().ok_or_else(|| missing(key))
}

fn seq(row: Option<&Value>) -> &[Value] {
    row.and_then(Value::as_seq).unwrap_or_default()
}

fn entries(row: Option<&Value>) -> &[(String, Value)] {
    row.and_then(Value::as_map).unwrap_or_default()
}

fn flag(value: Option<&Value>) -> bool {
    value.and_then(Value::as_bool) == Some(true)
}

fn truth(value: Option<&Value>) -> bool {
    match value {
        None | Some(Value::Null | Value::Bool(false)) => false,
        Some(Value::Int(value)) => *value != 0,
        Some(Value::BigInt(value)) => value != "0",
        Some(Value::Float(value)) => *value != 0.0,
        Some(Value::Text(value)) => !value.is_empty(),
        Some(Value::Bytes(value)) => !value.is_empty(),
        Some(Value::Seq(value)) => !value.is_empty(),
        Some(Value::Map(value)) => !value.is_empty(),
        Some(Value::Bool(true)) => true,
    }
}

fn finite(value: &Value) -> bool {
    match value {
        Value::Int(_) => true,
        Value::Float(value) => value.is_finite(),
        Value::BigInt(value) => value.parse::<f64>().is_ok_and(f64::is_finite),
        _ => false,
    }
}

fn safe_integer(value: Option<&Value>) -> Option<i64> {
    const MAX: i64 = (1 << 53) - 1;
    match value? {
        Value::Int(value) if (-MAX..=MAX).contains(value) => Some(*value),
        Value::Float(value) if value.fract() == 0.0 && (-(MAX as f64)..=MAX as f64).contains(value) => {
            Some(*value as i64)
        }
        _ => None,
    }
}

fn same_number(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Int(a), Value::Int(b)) => a == b,
        (Value::BigInt(a), Value::BigInt(b)) => a == b,
        (Value::Float(a), Value::Float(b)) => a.to_bits() == b.to_bits() && a.is_finite(),
        _ => false,
    }
}

fn value_kind(name: &str) -> Option<&'static str> {
    Some(match name {
        "control_value.value" => "controlValue",
        "text.content" => "documentText",
        "numeric_value.value" => "rangeValue",
        _ => return None,
    })
}

fn control_field(name: &str) -> Option<(&'static str, &'static str)> {
    Some(match name {
        "states.selected" => ("selected", "selectionReport"),
        "states.enabled" => ("enabled", "enabledReport"),
        "states.checked" => ("toggleState", "toggleReport"),
        "states.focused" => ("focused", "focusReport"),
        "states.busy" => ("busy", "busyReport"),
        _ => return None,
    })
}

fn known_field(name: &str) -> Option<(&'static str, bool)> {
    Some(match name {
        "role_description" => ("roleDescription", false),
        "control_value.description" => ("valueDescription", false),
        "numeric_value.description" => ("rangeDescription", false),
        "text.selected_text" => ("selectedText", false),
        "structure.heading_level" => ("headingLevel", true),
        "structure.landmark" => ("landmarkType", false),
        "structure.landmark_description" => ("localizedLandmarkType", false),
        "structure.level" => ("disclosureLevel", true),
        "structure.row_count" => ("rowCount", true),
        "structure.column_count" => ("columnCount", true),
        "structure.index" => ("index", true),
        "structure.selected_count" => ("selectedChildCount", true),
        _ => return None,
    })
}

fn read_only(name: &str) -> Option<&'static str> {
    Some(match name {
        "control_value.read_only" => "readOnly",
        "text.read_only" => "textReadOnly",
        "numeric_value.read_only" => "rangeReadOnly",
        _ => return None,
    })
}

pub(crate) fn presentation_role(role: Option<&str>) -> String {
    let Some(role) = role else { return "unknown".to_owned() };
    match role {
        "checkbox" => "checkBox",
        "popup_button" => "popUpButton",
        "scrollbar" => "scrollBar",
        "static_text" => "staticText",
        "tree" => "outline",
        "spinner" => "incrementor",
        "list_item" | "tree_item" => "row",
        "dialog" | "alert" => "window",
        _ => {
            // Role is an enumeration of ASCII words in the normalized model.
            let mut parts = role.split('_');
            let mut name = parts.next().unwrap_or_default().to_owned();
            for part in parts {
                let mut chars = part.chars();
                if let Some(first) = chars.next() {
                    name.extend(first.to_uppercase());
                    name.push_str(chars.as_str());
                }
            }
            return name;
        }
    }
    .to_owned()
}

pub(crate) fn literal(value: &Value) -> Result<String> {
    json(value, JsonFormat::Literal).map_err(format_error)
}

fn format_error(error: TextError) -> ReadError {
    let detail = match error {
        TextError::Invalid("nonfinite literal") => "Out of range float values are not JSON compliant",
        TextError::Unsupported("binary JSON value") => "Cannot serialize bytes",
        TextError::Invalid(detail) | TextError::Unsupported(detail) => detail,
        TextError::Interrupted => "delivery interrupted",
    };
    ReadError(detail.to_owned())
}

fn one_field<'a>(value: &'a Value, key: &str) -> Option<&'a Value> {
    let [(field, value)] = value.as_map()? else { return None };
    (field == key).then_some(value)
}

fn value_text(value: &Value, aliases: &Aliases) -> Result<Value> {
    if value.as_str().is_some() {
        return Ok(value.clone());
    }
    if let Some(element) = one_field(value, "element").and_then(Value::as_str) {
        return Ok(text(format!("element {}", alias(aliases, element)?)));
    }
    if let Some(value) = one_field(value, "datetime").or_else(|| one_field(value, "number")) {
        return Ok(value.clone());
    }
    Ok(text(literal(value)?))
}

fn path_key(path: &[Value], paths: &Value) -> Result<String> {
    if let Some((key, _)) = entries(Some(paths))
        .iter()
        .find(|(_, value)| value.as_seq() == Some(path))
    {
        return Ok(key.clone());
    }
    // A selected content field can be unread and absent from the index. In
    // that case the caller merely tests membership in the indexed values.
    Ok(String::new())
}

fn overlapping(left: &[Value], right: &[Value]) -> bool {
    left.starts_with(right) || right.starts_with(left)
}

struct Source<'a> {
    token: &'a str,
    row: &'a Value,
    original: &'a Value,
    values: &'a Value,
    paths: &'a Value,
    statuses: &'a Value,
    status_paths: Vec<&'a [Value]>,
}

impl<'a> Source<'a> {
    fn new(row: &'a Value, original: &'a Value) -> Result<Self> {
        let paths = required(row, "fieldPaths")?;
        let statuses = required(row, "fieldStatus")?;
        let status_paths = entries(Some(statuses))
            .iter()
            .map(|(key, _)| required(paths, key)?.as_seq().ok_or_else(|| missing("status path")))
            .collect::<Result<_>>()?;
        Ok(Self {
            token: string(row, "node")?,
            row,
            original,
            values: required(row, "values")?,
            paths,
            statuses,
            status_paths,
        })
    }

    fn complete(&self, key: &str) -> bool {
        self.paths
            .get(key)
            .and_then(Value::as_seq)
            .is_some_and(|path| self.unrestricted(path))
    }

    fn unrestricted(&self, path: &[Value]) -> bool {
        self.status_paths.iter().all(|status| !overlapping(path, status))
    }

    fn reports<'b>(&'b self, kind: &'b str) -> impl Iterator<Item = (&'a str, &'a Value)> + 'b {
        entries(Some(self.values)).iter().filter_map(move |(key, item)| {
            (key.starts_with("supplements[") && item.get("key").and_then(Value::as_str) == Some(kind))
                .then_some((key.as_str(), item))
        })
    }

    fn agreeing_booleans(&self, kind: &str, only_plain_record: bool) -> Vec<(&'a str, bool)> {
        let mut selected = Vec::new();
        let mut expected = None;
        for (key, item) in self.reports(kind) {
            let Some(value) = item.get("value").and_then(Value::as_bool) else {
                return Vec::new();
            };
            if (only_plain_record && entries(Some(item)).len() != 2)
                || expected.is_some_and(|expected| expected != value)
                || !self.complete(key)
            {
                return Vec::new();
            }
            expected = Some(value);
            selected.push((key, value));
        }
        selected
    }

    fn disclosure(&self, role: Option<&str>) -> Vec<(&'a str, bool)> {
        if matches!(role, Some("row" | "tree_item")) {
            self.agreeing_booleans("disclosing", false)
        } else {
            Vec::new()
        }
    }

    fn primary(&self) -> Result<Option<String>> {
        let text_source = match self
            .original
            .get("text")
            .and_then(|item| item.get("content_field"))
            .and_then(Value::as_seq)
            .filter(|path| !path.is_empty())
        {
            Some(path) => path_key(path, self.paths)?,
            None => "text.content".to_owned(),
        };
        let role = self.original.get("role").and_then(Value::as_str);
        let document = matches!(role, Some("document" | "web_area"));
        let has_text = self.original.get("text").is_some_and(|item| *item != Value::Null);
        if document && (has_text || self.statuses.get("text.content").is_some()) {
            return Ok(self.values.get(&text_source).map(|_| text_source));
        }
        let primary = ["control_value.value", &text_source, "numeric_value.value"]
            .into_iter()
            .find(|key| self.values.get(key).is_some())
            .map(str::to_owned);
        Ok(primary)
    }

    fn numeric_aliases(&self, primary: Option<&str>, selectors: Option<&Value>) -> Vec<Value> {
        let Some(primary) = primary else { return Vec::new() };
        let Some(value) = self.values.get(primary).filter(|value| same_number(value, value)) else {
            return Vec::new();
        };
        if self.statuses.get(primary).is_some() {
            return Vec::new();
        }
        let Some(selectors) = selectors else {
            return Vec::new();
        };
        let Some(selector) = selectors.get(primary).filter(|value| truth(Some(value))) else {
            return Vec::new();
        };
        ["control_value.value", "numeric_value.value"]
            .into_iter()
            .filter_map(|name| {
                let other = self.values.get(name)?;
                (name != primary
                    && self.statuses.get(name).is_none()
                    && same_number(value, other)
                    && selectors.get(name) == Some(selector))
                .then(|| text(value_kind(name).unwrap()))
            })
            .collect()
    }

    fn document(&self) -> Result<Option<Document>> {
        let mut reports = Vec::new();
        let mut complete = true;
        for (key, record) in self.reports("document_uri") {
            let path = seq(self.paths.get(key));
            let index = path
                .get(1)
                .and_then(Value::as_i64)
                .and_then(|index| usize::try_from(index).ok())
                .ok_or_else(|| missing("supplement index"))?;
            let item = seq(self.original.get("supplements"))
                .get(index)
                .ok_or_else(|| missing("supplement"))?;
            // The fact index already holds data()'s public scalar spelling.
            // Only an explicit null can be omitted by dataclass indexing.
            let address = match item.get("value") {
                None | Some(Value::Null) => Value::Null,
                Some(_) => required(record, "value")?.clone(),
            };
            let mut record = entries(Some(record)).to_vec();
            put(&mut record, "value", address);
            complete &= record.len() == 2 && self.complete(key);
            reports.push((key.to_owned(), Value::Map(record)));
        }
        let Some((_, first)) = reports.first() else {
            return Ok(None);
        };
        let value = required(first, "value")?;
        complete &= value.as_str().is_some() && reports.iter().all(|(_, item)| item.get("value") == Some(value));
        let keys = reports.iter().map(|(key, _)| key.clone()).collect();
        Ok(Some(if complete {
            Document {
                field: "documentUrl",
                value: value.clone(),
                keys,
            }
        } else {
            Document {
                field: "documentReports",
                value: Value::Map(reports),
                keys,
            }
        }))
    }

    fn decisions(&self) -> Result<HashMap<&'a str, (&'static str, &'a Value)>> {
        const DECISIONS: &[(&str, &str)] = &[
            ("numeric_value.minimum", "rangeMinimum"),
            ("numeric_value.maximum", "rangeMaximum"),
            ("numeric_value.small_step", "rangeSmallStep"),
            ("numeric_value.large_step", "rangeLargeStep"),
            ("numeric_value.allowed_values", "rangeAllowedValues"),
            ("states.has_popup", "hasPopup"),
            ("states.protected", "protected"),
            ("states.offscreen", "offscreen"),
            ("structure.can_select_multiple", "canSelectMultiple"),
            ("structure.selection_required", "selectionRequired"),
        ];
        let mut selected = HashMap::new();
        for &(key, field) in DECISIONS {
            let Some(value) = self.values.get(key).filter(|_| self.complete(key)) else {
                continue;
            };
            let valid = if key == "numeric_value.allowed_values" {
                value.as_seq().is_some_and(|items| {
                    items.iter().all(|item| {
                        matches!(item, Value::Text(_) | Value::Bool(_))
                            || finite(item)
                            || one_field(item, "element").is_some()
                    })
                })
            } else if key.starts_with("numeric_value.") {
                finite(value)
            } else {
                value.as_bool().is_some()
            };
            if valid {
                selected.insert(key, (field, value));
            }
        }
        if !selected.is_empty() {
            let role = self
                .values
                .get("role")
                .and_then(Value::as_str)
                .filter(|_| self.complete("role"));
            let actions = required(self.row, "actions")?;
            let actions = if string(actions, "state")? == "complete" {
                seq(actions.get("items"))
                    .iter()
                    .enumerate()
                    .filter(|(index, _)| self.unrestricted(&[text("actions"), Value::Int(*index as i64)]))
                    .map(|(_, item)| item)
                    .collect::<Vec<_>>()
            } else {
                Vec::new()
            };
            let range = matches!(
                role,
                Some("slider" | "spinner" | "scrollbar" | "progress_indicator" | "level_indicator")
            );
            let numeric = range || (self.values.get("numeric_value.value").is_some_and(finite)
                && self.complete("numeric_value.value"))
                || ["numeric_value.small_step", "numeric_value.large_step", "numeric_value.allowed_values"]
                    .iter().any(|key| selected.contains_key(key))
                || actions.iter().any(|item| {
                    let target = seq(item.get("target"));
                    matches!(target, [first, second] if first.as_str() == Some("numeric_value") && second.as_str() == Some("value"))
                });
            let actionable = range
                || matches!(
                    role,
                    Some(
                        "button"
                            | "popup_button"
                            | "menu_button"
                            | "checkbox"
                            | "radio_button"
                            | "switch"
                            | "link"
                            | "text_field"
                            | "text_area"
                            | "combo_box"
                            | "menu_item"
                    )
                )
                || actions.iter().any(|item| {
                    item.get("key").is_some_and(|key| *key != Value::Null)
                        && !matches!(
                            item.get("kind").and_then(Value::as_str),
                            Some("focus" | "set_value" | "replace_selection" | "show_menu" | "scroll_into_view")
                        )
                });
            selected.retain(|key, (_, value)| {
                (numeric || !key.starts_with("numeric_value."))
                    && (actionable
                        || **value != Value::Bool(false)
                        || !matches!(*key, "states.has_popup" | "states.protected" | "states.offscreen"))
            });
        }
        let statuses = self.reports("item_status").collect::<Vec<_>>();
        if let Some(value) = statuses
            .first()
            .and_then(|(_, item)| item.get("value"))
            .filter(|value| value.as_str().is_some())
        {
            if statuses
                .iter()
                .all(|(key, report)| report.get("value") == Some(value) && self.complete(key))
            {
                selected.extend(statuses.into_iter().map(|(key, _)| (key, ("itemStatus", value))));
            }
        }
        Ok(selected)
    }
}

struct Document {
    field: &'static str,
    value: Value,
    keys: HashSet<String>,
}

/// Metadata slots and field decisions belong to the native capture. The
/// preview and final presentation still each construct their numbered output.
pub(crate) struct ProjectionSources {
    bounds: OnceLock<crate::geometry::BoundsIndex>,
    pub(crate) work: crate::work::Work,
    field_sources: Vec<Option<usize>>,
    diagnostic_fields: Vec<Option<usize>>,
    disputed_states: Vec<Option<usize>>,
    capabilities: Vec<Option<usize>>,
    fields: Vec<OnceLock<NodeSemantics>>,
}

impl ProjectionSources {
    pub(crate) fn new(snapshot: &FactSnapshot, ordinals: &HashMap<String, NodeId>) -> Self {
        let index = |name| {
            let mut slots = vec![None; ordinals.len()];
            for (slot, (token, _)) in entries(snapshot.metadata.get(name)).iter().enumerate() {
                if let Some(id) = ordinals.get(token) {
                    slots[id.0].get_or_insert(slot);
                }
            }
            slots
        };
        Self {
            bounds: OnceLock::new(),
            work: Default::default(),
            field_sources: index("field_sources"),
            diagnostic_fields: index("diagnostic_fields"),
            disputed_states: snapshot.metadata.get("disputed_states")
                .map(|_| index("disputed_states")).unwrap_or_default(),
            capabilities: index("operation_capabilities"),
            fields: (0..ordinals.len()).map(|_| OnceLock::new()).collect(),
        }
    }

    pub(crate) fn measured_bounds(&self) -> Option<&crate::geometry::BoundsIndex> { self.bounds.get() }

    pub(crate) fn bounds(&self, snapshot: &FactSnapshot) -> &crate::geometry::BoundsIndex {
        self.bounds.get_or_init(|| {
            self.work.capture("geometry_builds");
            crate::geometry::collect_bounds(&snapshot.observation)
        })
    }

    /// Query one acquired control without numbering or projecting the view.
    /// Preserve diagnostic fields in the original node for detailed inspection.
    pub(crate) fn control_states(&self, snapshot: &FactSnapshot, id: NodeId) -> Option<Value> {
        let (token, node) = entries(snapshot.observation.get("nodes")).get(id.0)?;
        let row = seq(snapshot.facts.get("nodes")).get(id.0)?;
        let source = Source::new(row, node).ok()?;
        if source.token != token || !flag(row.get("observed")) { return None; }
        let metadata = self.node(&snapshot.metadata, id);
        let disclosure = source.disclosure(node.get("role").and_then(Value::as_str));
        let mut states = Vec::new();
        for field in ["checked", "selected", "enabled", "focused", "busy", "expanded"] {
            let key = format!("states.{field}");
            let value = source.values.get(&key);
            if field == "expanded" {
                let open = disclosure.first().map(|(_, open)| *open);
                if metadata.expansion_issue(&source, value, open).is_some() { continue; }
                if let Some(open) = open {
                    states.push((field.to_owned(), text(expansion(open))));
                    continue;
                }
            } else if value.is_some() && metadata.state_issue(&source, &key).is_some() {
                continue;
            }
            if let Some(value) = value {
                states.push((field.to_owned(), value.clone()));
            }
        }
        Some(Value::Map(states))
    }

    fn node<'a>(&'a self, metadata: &'a Value, id: NodeId) -> NodeMetadata<'a> {
        let row = |name, slots: &[Option<usize>]| {
            let slot = slots.get(id.0).copied().flatten()?;
            entries(metadata.get(name)).get(slot).map(|(_, value)| value)
        };
        NodeMetadata {
            field_sources: row("field_sources", &self.field_sources),
            diagnostic_fields: row("diagnostic_fields", &self.diagnostic_fields),
            disputed_states: seq(row("disputed_states", &self.disputed_states)),
            capabilities: row("operation_capabilities", &self.capabilities),
            fields: &self.fields[id.0],
        }
    }
}

struct NodeMetadata<'a> {
    field_sources: Option<&'a Value>,
    diagnostic_fields: Option<&'a Value>,
    disputed_states: &'a [Value],
    capabilities: Option<&'a Value>,
    fields: &'a OnceLock<NodeSemantics>,
}

fn expansion(open: bool) -> &'static str {
    if open { "expanded" } else { "collapsed" }
}

impl NodeMetadata<'_> {
    fn disputed(&self, key: &str) -> bool {
        self.disputed_states.iter().any(|v| v.as_str() == Some(key))
    }

    // The regular state and a row's disclosure report can corroborate one
    // another. A partial supplemental field cannot overrule a complete flag.
    fn expansion_issue<'a>(&self, source: &Source<'a>, direct: Option<&Value>, disclosure: Option<bool>) -> Option<&'a str> {
        if let Some(reason) = direct.and_then(|_| self.state_issue(source, "states.expanded")) {
            return Some(reason);
        }
        let open = disclosure?;
        (self.disputed("disclosing") || direct.is_some_and(|value| value.as_str() != Some(expansion(open))))
            .then_some("disagree")
    }

    // A value can be useful in captured details without establishing the control's current state.
    fn state_issue<'a>(&self, source: &Source<'a>, key: &str) -> Option<&'a str> {
        if self.disputed(key) {
            Some("conflicting")
        } else if source.paths.get(key).is_some_and(|path| seq(self.diagnostic_fields).contains(path)) {
            Some("diagnostic")
        } else if !source.complete(key) {
            Some(source.statuses.get(key).and_then(|status| status.get("state"))
                .and_then(Value::as_str).unwrap_or("unconfirmed"))
        } else {
            None
        }
    }
}

struct NodeSemantics {
    primary: Option<String>,
    numeric_aliases: Vec<Value>,
    disclosure: HashMap<String, bool>,
    document: Option<Document>,
    states: HashMap<String, (&'static str, bool)>,
    decisions: HashMap<String, &'static str>,
}

impl NodeSemantics {
    fn expansion_report(&self, source: &Source, metadata: &NodeMetadata, key: &str, original: &Value) -> Option<Value> {
        if key != "states.expanded" {
            if !key.starts_with("supplements[") || original.get("key").and_then(Value::as_str) != Some("disclosing") {
                return None;
            }
            // An incomplete row disclosure cannot substantiate a state by itself.
            if !self.disclosure.contains_key(key) {
                if !matches!(source.original.get("role").and_then(Value::as_str), Some("row" | "tree_item"))
                    || source.values.get("states.expanded").is_some()
                {
                    return None;
                }
                let open = original.get("value")?.as_bool()?;
                let status = source.statuses.get(&format!("{key}.value"))?.get("state")?.as_str()?;
                return Some(map([("reason", text(status)), ("reported", text(expansion(open)))]));
            }
        }
        let direct = if key == "states.expanded" { Some(original) } else { source.values.get("states.expanded") };
        let open = self.disclosure.values().next().copied();
        let reason = metadata.expansion_issue(source, direct, open)?;
        if reason == "diagnostic" { return None; }
        let disputed = open.is_some() && metadata.disputed("disclosing");
        Some(map([
            ("reason", text(reason)), ("reported", direct.cloned().unwrap_or(Value::Null)),
            ("disclosure", open.filter(|_| !disputed).map_or(Value::Null, |open| text(expansion(open)))),
            ("disputedDisclosure", Value::Bool(disputed)),
        ]))
    }

    fn collect(source: &Source, role: Option<&str>, selectors: Option<&Value>) -> Result<Self> {
        let primary = source.primary()?;
        let numeric_aliases = source.numeric_aliases(primary.as_deref(), selectors);
        let disclosure = source.disclosure(role).into_iter()
            .map(|(key, value)| (key.to_owned(), value))
            .collect();
        let document = source.document()?;
        let states = ["unsaved", "invalid"].into_iter().flat_map(|name| {
            source.agreeing_booleans(name, true).into_iter()
                .map(move |(key, value)| (key.to_owned(), (name, value)))
        }).collect();
        let decisions = source.decisions()?.into_iter()
            .map(|(key, (field, _))| (key.to_owned(), field))
            .collect();
        Ok(Self { primary, numeric_aliases, disclosure, document, states, decisions })
    }
}

#[derive(Default)]
struct Ledger<'a> {
    // The index lives only during projection. Its source keys and numbered
    // aliases outlive it, while the final rows still own their evidence.
    slots: HashMap<(&'a str, &'a str), usize>,
    rows: Vec<Value>,
}

impl<'a> Ledger<'a> {
    fn put(&mut self, reference: &'a str, key: &'a str, value: Value) {
        let row = map([("ref", text(reference)), ("key", text(key)), ("value", value)]);
        match self.slots.entry((reference, key)) {
            std::collections::hash_map::Entry::Occupied(slot) => self.rows[*slot.get()] = row,
            std::collections::hash_map::Entry::Vacant(slot) => {
                slot.insert(self.rows.len());
                self.rows.push(row);
            }
        }
    }
}

#[derive(Default)]
struct Groups<'a> {
    active: HashMap<&'a str, HashMap<String, usize>>,
    groups: Vec<(&'a str, String, Vec<&'a str>)>,
}

impl<'a> Groups<'a> {
    fn append(&mut self, key: &'a str, label: &str, reference: &'a str) {
        let labels = self.active.entry(key).or_default();
        let index = match labels.get(label) {
            Some(index) => *index,
            None => {
                let index = self.groups.len();
                self.groups.push((key, label.to_owned(), Vec::new()));
                labels.insert(label.to_owned(), index);
                index
            }
        };
        self.groups[index].2.push(reference);
    }

    fn remove(&mut self, key: &str, label: &str, reference: &str) -> Result<()> {
        let labels = self.active.get_mut(key).ok_or_else(|| missing("grouped annotation"))?;
        let index = *labels.get(label).ok_or_else(|| missing("grouped annotation"))?;
        let references = &mut self.groups[index].2;
        let at = references
            .iter()
            .position(|value| *value == reference)
            .ok_or_else(|| missing("annotation reference"))?;
        references.remove(at);
        if references.is_empty() {
            labels.remove(label);
        }
        Ok(())
    }

    fn grouped(&self, mut emit: impl FnMut(Vec<u128>, String) -> Result<()>) -> Result<()> {
        let mut indices = HashMap::new();
        let mut shared = Vec::<(Vec<u128>, &str, Vec<Value>)>::new();
        for (name, label, refs) in self.groups.iter().filter(|(_, _, refs)| !refs.is_empty()) {
            let mut refs = refs
                .iter()
                .map(|value| value.parse::<u128>().map_err(|_| missing("numeric display alias")))
                .collect::<Result<Vec<_>>>()?;
            refs.sort_unstable();
            refs.dedup();
            let index = *indices.entry((refs.clone(), label)).or_insert_with(|| {
                let index = shared.len();
                shared.push((refs, label, Vec::new()));
                index
            });
            shared[index].2.push(text(*name));
        }
        for (refs, label, mut fields) in shared {
            let name = if fields.len() == 1 {
                let Value::Text(name) = fields.pop().unwrap() else {
                    unreachable!()
                };
                let mut bytes = name.bytes();
                if bytes
                    .next()
                    .is_some_and(|byte| byte.is_ascii_alphabetic() || byte == b'_')
                    && bytes.all(|byte| byte.is_ascii_alphanumeric() || matches!(byte, b'_' | b'.'))
                {
                    name.into()
                } else {
                    json(&text(name), JsonFormat::Plain).map_err(format_error)?
                }
            } else {
                "Properties ".to_owned() + &json(&Value::Seq(fields), JsonFormat::Plain).map_err(format_error)?
            };
            emit(refs, format!("{name}: {label}"))?;
        }
        Ok(())
    }
}

fn reference_set(refs: &[u128]) -> String {
    let mut parts = Vec::new();
    let mut start = 0;
    while start < refs.len() {
        let mut end = start;
        while end + 1 < refs.len() && refs[end].checked_add(1) == Some(refs[end + 1]) {
            end += 1;
        }
        if end - start >= 2 {
            parts.push(format!("{}–{}", refs[start], refs[end]));
        } else {
            parts.extend(refs[start..=end].iter().map(u128::to_string));
        }
        start = end + 1;
    }
    parts.join(", ")
}

fn field_evidence<const N: usize>(
    source: &Source,
    key: &str,
    field: Option<&str>,
    representation: &str,
    extra: [(&str, Value); N],
) -> Result<Value> {
    Ok(map([
        ("node", text(source.token)),
        ("path", required(source.paths, key)?.clone()),
        ("field", field.map(text).unwrap_or(Value::Null)),
        ("representation", text(representation)),
    ].into_iter().chain(extra)))
}

fn status_label(status: &Value) -> Result<String> {
    let state = string(status, "state")?;
    Ok(
        match status
            .get("detail")
            .and_then(Value::as_str)
            .filter(|detail| !detail.is_empty())
        {
            Some(detail) => format!("{state}: {detail}"),
            None => state.to_owned(),
        },
    )
}

type Aliases<'a> = HashMap<&'a str, String>;

fn alias<'a>(aliases: &'a Aliases<'_>, token: &str) -> Result<&'a str> {
    aliases
        .get(token)
        .map(String::as_str)
        .ok_or_else(|| missing("display alias"))
}

// A capability and a report about an attribute are independent of current
// readiness. Preserve their sources when deferring the positive operation
// claims. Scope restrictions and other prohibitions remain intact.
fn defer_enabled_operations(
    node: &mut Record, report: &mut Record, source: &Source<'_>, metadata: &NodeMetadata<'_>,
) {
    if let Some((_, Value::Map(caps))) = node.iter_mut().find(|(key, _)| key == "capabilities") {
        for (operation, support) in caps {
            if support.as_str() != Some("available") {
                continue;
            }
            *support = text("unknown");
            // Prefer a direct report. An ambiguous field cannot reappear as
            // a positive hint through a capability derived from that field.
            let field = match operation.as_str() {
                "focus" => Some("states.focusable"),
                "typeText" | "replaceText" => Some("states.editable"),
                _ => None,
            };
            if field.is_some_and(|key| source.values.get(key).is_some() && metadata.state_issue(source, key).is_some()) {
                continue;
            }
            report.push((operation.clone(), Value::Bool(true)));
        }
    }
    for field in ["editable", "selectable", "focusable"] {
        let key = format!("states.{field}");
        if flag(source.values.get(&key)) && metadata.state_issue(source, &key).is_none() {
            report.push((field.to_owned(), Value::Bool(true)));
        }
    }
}

fn make_node<'a>(
    source: &Source<'a>,
    reference: &'a str,
    aliases: &Aliases,
    metadata: NodeMetadata<'_>,
    captured_pages: bool,
    projection: &mut Projection<'a>,
) -> Result<Record> {
    let role = source.original.get("role").and_then(Value::as_str);
    let capabilities = metadata.capabilities
        .cloned()
        .unwrap_or_else(|| map(["click", "typeText", "replaceText", "focus"].map(|key| (key, text("unknown")))));
    let mut node = vec![
        ("ref".into(), text(reference)),
        ("role".into(), text(presentation_role(role))),
        ("children".into(), Value::Seq(Vec::new())),
        ("capabilities".into(), capabilities),
    ];
    let distinct_subrole = matches!(role, Some("dialog" | "alert" | "list_item" | "tree_item"));
    if distinct_subrole {
        put(&mut node, "subrole", text(role.unwrap()));
    }
    let fields = match metadata.fields.get() {
        Some(fields) => fields,
        None => {
            let fields = NodeSemantics::collect(source, role, metadata.field_sources)?;
            metadata.fields.get_or_init(|| fields)
        }
    };
    let primary = fields.primary.as_deref();
    if let Some(primary) = primary {
        projection.value_fields.push((reference.into(), text(primary)));
    }
    if !fields.numeric_aliases.is_empty() {
        put(&mut node, "_numericValueAliases", Value::Seq(fields.numeric_aliases.clone()));
    }
    let diagnostics = seq(metadata.diagnostic_fields);

    for (key, original) in entries(Some(source.values)) {
        let key = key.as_str();
        let mut value = Cow::Borrowed(original);
        let field = if matches!(
            key,
            "role" | "name" | "description" | "help" | "identifier" | "placeholder" | "url"
        ) {
            Some(key)
        } else if key == "role_detail" && !distinct_subrole {
            Some("subrole")
        } else if matches!(key, "states.accessibility_focused" | "states.virtualized") {
            // A snapshot-only item can be recycled without a live resolver.
            // A false flag adds no visible state. Keep both polarities in the
            // original facts, including desktop collection metadata.
            let snapshot = metadata.capabilities.and_then(|caps| caps.get("observationOnly")) == Some(&Value::Bool(true));
            let reader_focus = key == "states.accessibility_focused";
            (flag(Some(original)) && source.complete(key) && (reader_focus || snapshot))
                .then_some(if reader_focus { "accessibilityFocused" } else { "virtualized" })
        } else if let Some((name, integer)) = known_field(key) {
            (!integer || safe_integer(Some(original)).is_some()).then_some(name)
        } else if (matches!(key, "states.selectable" | "states.focusable" | "states.editable") || read_only(key).is_some())
            && metadata.state_issue(source, key).is_some()
        {
            // Keep source accounting and the reference without treating
            // an uncertain capability as either an offer or a refusal.
            put(&mut node, "preserveGroup", Value::Bool(true));
            None
        } else if let Some(field) = read_only(key) {
            Some(field)
        } else if let Some(&field) = fields.decisions.get(key)
            .filter(|_| !source.paths.get(key).is_some_and(|p| diagnostics.contains(p)))
        {
            let item = if field == "itemStatus" { required(original, "value")? } else { required(source.values, key)? };
            value = if field == "rangeAllowedValues" {
                Cow::Owned(Value::Seq(
                    seq(Some(item))
                        .iter()
                        .map(|item| {
                            if let Some(token) = one_field(item, "element").and_then(Value::as_str) {
                                Ok(map([("element", text(alias(aliases, token)?))]))
                            } else {
                                Ok(item.clone())
                            }
                        })
                        .collect::<Result<_>>()?,
                ))
            } else {
                Cow::Borrowed(item)
            };
            put(&mut node, "preserveGroup", Value::Bool(true));
            Some(field)
        } else if let Some((field, state)) = fields.states.get(key) {
            value = Cow::Owned(Value::Bool(*state));
            Some(*field)
        } else if let Some((state, report)) = control_field(key) {
            if let Some(issue) = metadata.state_issue(source, key) {
                let mut detail = vec![("reason".to_owned(), text(issue)), ("reported".to_owned(), original.clone())];
                if key == "states.enabled" {
                    defer_enabled_operations(&mut node, &mut detail, source, &metadata);
                } else {
                    let collection = metadata.field_sources.and_then(|sources| sources.get(key))
                        .and_then(Value::as_str) == Some("AXSelectedRows");
                    detail.push(("collection".to_owned(), Value::Bool(collection)));
                }
                value = Cow::Owned(Value::Map(detail));
                put(&mut node, "preserveGroup", Value::Bool(true));
                Some(report)
            } else {
                Some(state)
            }
        } else if let Some(
            state @ ("focusable" | "selectable" | "editable" | "modal" | "visible" | "showing"),
        ) = key.strip_prefix("states.")
        {
            Some(state)
        } else if let Some(report) = fields.expansion_report(source, &metadata, key, original) {
            value = Cow::Owned(report);
            put(&mut node, "preserveGroup", Value::Bool(true));
            Some("expansionReport")
        } else if key == "states.expanded"
            && metadata.field_sources.and_then(|sources| sources.get(key)).and_then(Value::as_str)
                == Some("ExpandCollapse.ExpandCollapseState")
            && matches!(original.as_str(), Some("expanded" | "collapsed" | "partial" | "leaf"))
        {
            // Keep the binary geometry/outline hint only for the two definite binary states.
            if matches!(original.as_str(), Some("expanded" | "collapsed")) {
                put(&mut node, "expanded", Value::Bool(original.as_str() == Some("expanded")));
            }
            Some("expandCollapseState")
        } else if key == "states.expanded" && matches!(original.as_str(), Some("expanded" | "collapsed")) {
            value = Cow::Owned(Value::Bool(original.as_str() == Some("expanded")));
            (!diagnostics.contains(required(source.paths, key)?)).then_some("expanded")
        } else if let Some(disclosing) = fields.disclosure.get(key) {
            value = Cow::Owned(Value::Bool(*disclosing));
            Some("disclosing")
        } else if let Some(document) = fields.document.as_ref().filter(|report| report.keys.contains(key)) {
            value = Cow::Borrowed(&document.value);
            Some(document.field)
        } else if let Some(kind) = value_kind(key) {
            let field = if primary == Some(key) { "value" } else { kind };
            if let Some(token) = one_field(original, "element").and_then(Value::as_str) {
                projection.element_fields.push((source.token, field, token));
            }
            value = Cow::Owned(value_text(original, aliases)?);
            if field == "value" {
                if matches!(original, Value::Int(_) | Value::BigInt(_) | Value::Float(_)) {
                    put(&mut node, "valueIsNumber", Value::Bool(true));
                }
                // Only a state and a typed primary value from the same native field can
                // share a mark. An independent value such as UIA Value.Value stays literal.
                if matches!(original, Value::Bool(_) | Value::Int(_))
                    && metadata.field_sources.is_some_and(|sources| {
                        sources.get("states.checked").is_some_and(|origin| sources.get(key) == Some(origin))
                    })
                {
                    put(&mut node, "_toggleValue", Value::Bool(true));
                }
                if key == "text.content" && matches!(role, Some("document" | "web_area")) {
                    put(&mut node, "valueKind", text("document"));
                }
            }
            if original.as_str().is_some() && source.statuses.get(key).is_none() {
                append(&mut node, "_completeTextValues", text(field));
            }
            Some(field)
        } else {
            None
        };
        if let Some(field) = field {
            let preserve = matches!(
                field,
                "readOnly" | "textReadOnly" | "rangeReadOnly" | "unsaved" | "invalid"
            ) && *value != Value::Bool(false);
            if key != "role" {
                put(&mut node, field, value.into_owned());
            }
            let normalized = get(&node, field).ok_or_else(|| missing(field))?.clone();
            projection.fields.put(
                reference,
                key,
                field_evidence(
                    source,
                    key,
                    Some(field),
                    "field",
                    [("normalized", normalized)],
                )?,
            );
            if preserve {
                put(&mut node, "preserveGroup", Value::Bool(true));
            }
        } else {
            let structural = matches!(key, "text.source" | "text.unit" | "text.content_field");
            projection.fields.put(
                reference,
                key,
                field_evidence(
                    source,
                    key,
                    None,
                    if structural { "raw" } else { "annotation" },
                    [],
                )?,
            );
            if !structural {
                projection.grouped.append(key, &literal(original)?, reference);
            }
            let supplement = key
                .starts_with("supplements[")
                .then(|| original.get("key").and_then(Value::as_str))
                .flatten();
            let provider_fact = supplement.is_some_and(|name| name.starts_with("provider."))
                && !diagnostics.contains(required(source.paths, key)?);
            let meaningful = matches!(supplement, Some("item_status" | "item_type")) && truth(original.get("value"));
            let invalid_geometry = key.starts_with("geometry.") && original.get("valid") == Some(&Value::Bool(false));
            if provider_fact
                || meaningful
                || invalid_geometry
                || matches!(key, "states.editable" | "text.read_only") && original == &Value::Bool(true)
            {
                put(&mut node, "preserveGroup", Value::Bool(true));
            }
        }
    }

    for (field, keys) in [
        ("rowRange", ["structure.row_index", "structure.row_span"]),
        ("columnRange", ["structure.column_index", "structure.column_span"]),
    ] {
        let originals = keys.map(|key| source.values.get(key));
        if let [Some(index), Some(span)] = originals.map(safe_integer) {
            if index >= 0
                && span >= 0
                && safe_integer(Some(&Value::Int(index + span))).is_some()
                && keys.iter().all(|key| source.statuses.get(key).is_none())
            {
                let range = map([
                    ("location", originals[0].unwrap().clone()),
                    ("length", originals[1].unwrap().clone()),
                ]);
                put(&mut node, field, range.clone());
                for key in keys {
                    let shown = map([("field", text(field)), ("normalized", range.clone())]);
                    projection.fields.put(
                        reference,
                        key,
                        field_evidence(
                            source,
                            key,
                            None,
                            "projection",
                            [("projections", Value::Seq(vec![shown]))],
                        )?,
                    );
                    projection
                        .grouped
                        .remove(key, &literal(required(source.values, key)?)?, reference)?;
                }
            }
        }
    }

    let text_info = source.original.get("text");
    if matches!(
        text_info.and_then(|item| item.get("unit")).and_then(Value::as_str),
        Some("unicode_codepoint" | "utf16_code_unit")
    ) {
        if let [span] = seq(text_info.and_then(|item| item.get("selections"))) {
            let range = span.get("start").and_then(Value::as_i128)
                .zip(span.get("end").and_then(Value::as_i128))
                .and_then(|(start, end)| end.checked_sub(start).map(|length| (start, length)));
            if let Some((start, length)) = range {
                put(
                    &mut node,
                    "selectionRange",
                    map([("location", Value::from_i128(start)), ("length", Value::from_i128(length))]),
                );
            }
        }
    }

    let shortcuts = seq(source.original.get("shortcuts"));
    if !shortcuts.is_empty() {
        let strings = shortcuts
            .iter()
            .map(|item| string(item, "text"))
            .collect::<Result<Vec<_>>>()?;
        put(&mut node, "shortcut", text(strings.join("; ")));
    }
    let mut actions = Vec::new();
    for action in seq(source.original.get("actions")) {
        let Some(key) = action.get("key").or_else(|| action.get("reported_key")).filter(|item| *item != &Value::Null) else {
            continue;
        };
        let mut record = vec![
            ("name".into(), key.clone()),
            ("kind".into(), required(action, "kind")?.clone()),
        ];
        let description = action
            .get("description")
            .filter(|value| truth(Some(value)))
            .or_else(|| action.get("label").filter(|value| truth(Some(value))));
        if let Some(description) = description {
            put(&mut record, "description", description.clone());
        }
        // A field action and an unavailable action cannot stand in for
        // the object's ordinary click, even when their names match.
        for (field, value) in action.as_map().into_iter().flatten() {
            if (field == "available" && value.as_bool() == Some(false))
                || (field == "target" && value.as_seq().is_some_and(|path| !path.is_empty()))
            {
                put(&mut record, field, value.clone());
            }
        }
        actions.push(Value::Map(record));
    }
    put(&mut node, "actions", Value::Seq(actions));
    let catalogue = required(source.row, "actions")?;
    if string(catalogue, "state")? != "complete" {
        put(&mut node, "actionsUnavailable", Value::Bool(true));
        if (metadata.capabilities.and_then(|caps| caps.get("observationOnly")) == Some(&Value::Bool(true))
            || crate::facts::foreground_window(catalogue))
            && catalogue.get("state").and_then(Value::as_str) == Some("not_read")
            && seq(catalogue.get("items")).is_empty()
        {
            put(&mut node, "_catalogueNotRequested", Value::Bool(true));
        }
    }
    let mut partial_values = Vec::new();
    for (key, status) in entries(Some(source.statuses)) {
        let label = status_label(status)?;
        projection.grouped.append(key, &label, reference);
        if matches!(role, Some("checkbox" | "switch" | "radio_button"))
            && primary.is_none() && value_kind(key).is_some()
            && status.get("state").and_then(Value::as_str) != Some("unsupported")
        {
            // An unsupported pattern is not a failed second read. Other
            // statuses remain visible, including a requested but unread value.
            put(&mut node, "valueExpected", Value::Bool(true));
        }
        if key == "states.selected" && source.values.get(key).is_none() && flag(get(&node, "selectable")) {
            put(&mut node, "selectionReport", map([("reason", required(status, "state")?.clone())]));
        }
        let mut caption = String::new();
        if status.get("textRef").is_some() {
            projection.text_refs.put(reference, key, status.clone());
            caption.push_str("; captured text available");
            if captured_pages && primary == Some(key) && !flag(source.values.get("states.protected")) {
                // A new read captures current text. Cursors only continue that new capture.
                caption.push_str("; read_text() reads current text");
            } else {
                caption.push_str("; no public continuation for this field");
            }
            if let Some(total) = status.get("totalUnits").filter(|value| *value != &Value::Null) {
                let unit = match status.get("unit").and_then(Value::as_str) {
                    Some("utf16_code_unit") => "UTF-16 units",
                    Some("unicode_codepoint") => "Unicode code points",
                    Some(unit) if !unit.is_empty() => unit,
                    _ => "units",
                };
                write!(caption, "; {} {unit}", literal(total)?).unwrap();
            }
            projection.grouped.remove(key, &label, reference)?;
            projection.grouped.append(key, &(label + &caption), reference);
        }
        // Coverage belongs to the reported value, even for a short or empty prefix.
        // It must travel with the field through rendering and visible diffs.
        let state = string(status, "state")?;
        if matches!(key.as_str(), "control_value.value" | "text.content") && matches!(state, "partial" | "error") {
            let field = if primary == Some(key) { "value" } else { value_kind(key).unwrap() };
            if source.values.get(key).is_some_and(|raw| raw.as_str().is_some() && get(&node, field) == Some(raw)) {
                if caption.is_empty() { caption.push_str("; no continuation"); }
                let report = if state == "error" { "capture error" } else { "partial capture" };
                partial_values.push((field.to_owned(), text(format!("[{report}{caption}]"))));
            }
        }
        let incidental = key.starts_with("text.selections")
            && !matches!(
                role,
                Some("text_field" | "text_area" | "combo_box" | "document" | "web_area")
            )
            && !truth(source.original.get("states").and_then(|states| states.get("focused")))
            && !truth(text_info.and_then(|item| item.get("selected_text")));
        if !incidental
            && matches!(
                state,
                "partial" | "error" | "timeout" | "unavailable" | "redacted" | "stale" | "conflict"
            )
        {
            put(&mut node, "preserveGroup", Value::Bool(true));
        }
    }
    if !partial_values.is_empty() {
        put(&mut node, "_partialTextValues", Value::Map(partial_values));
    }
    Ok(node)
}

#[derive(Default)]
struct Projection<'a> {
    fields: Ledger<'a>,
    text_refs: Ledger<'a>,
    value_fields: Record,
    grouped: Groups<'a>,
    element_fields: Vec<(&'a str, &'static str, &'a str)>,
}

struct Node {
    record: Option<Record>,
    children: Vec<usize>,
    token: String,
}

/// Place a window's separately witnessed content in the display tree. The
/// source AXChildren relation, including a confirmed zero count, stays intact.
fn place_window_content(
    snapshot: &FactSnapshot, root: &str, nodes: &mut [Node], indices: &HashMap<&str, usize>,
    ordinals: &HashMap<String, NodeId>, sources: &ProjectionSources,
) {
    let Some(native) = snapshot.observation.get("nodes").and_then(Value::as_map) else { return };
    let mut witnessed = HashMap::new();
    for (source, node) in native {
        let Some(branches) = node.get("relations").and_then(|relations| relations.get("window_content_branches"))
            .filter(|edge| edge.get("evidence").and_then(Value::as_str) == Some("reported"))
            .and_then(|edge| edge.get("targets")).and_then(Value::as_seq) else { continue };
        if let Some(owner) = indices.get(source.as_str()) {
            witnessed.insert(*owner, branches);
        }
    }
    let Some(&window) = indices.get(root) else { return };
    if witnessed.is_empty() { return; }
    let mut visit = vec![window];
    let mut visited = HashSet::new();
    let mut pending = Vec::new();
    while let Some(owner) = visit.pop() {
        if !visited.insert(owner) { continue; }
        if let Some(branches) = witnessed.remove(&owner) {
            for child in branches.iter().filter_map(|item| indices.get(item.as_str()?).copied()) {
                if child != owner && nodes[child].record.is_some() && !nodes[owner].children.contains(&child) {
                    nodes[owner].children.push(child);
                    pending.push(child);
                }
            }
        }
        if witnessed.is_empty() { break; }
        visit.extend_from_slice(&nodes[owner].children);
    }
    if pending.is_empty() { return; }

    // Unlabelled icons can have identical roles and entirely different screen
    // positions. Give their real element numbers with window-relative AX
    // geometry, independent of screenshot scaling or a composite's origin.
    let geometry = &sources.bounds(snapshot).layout;
    let Some(origin) = ordinals.get(root).and_then(|id| geometry.get(id)) else { return };
    let mut seen = HashSet::new();
    while let Some(index) = pending.pop() {
        if !seen.insert(index) { continue; }
        let node = &mut nodes[index];
        if !node.children.is_empty() {
            pending.extend_from_slice(&node.children);
            continue;
        }
        let Some(record) = node.record.as_mut() else { continue };
        if ["name", "description", "help"].iter().any(|key| truth(get(record, key))) { continue; }
        if let Some(bounds) = ordinals.get(&node.token).and_then(|id| geometry.get(id)).filter(|b| origin.comparable(b)) {
            put(record, "windowRelativeBounds", text(format!("({}, {}, {}, {})",
                bounds.x - origin.x, bounds.y - origin.y, bounds.width, bounds.height)));
        }
    }
}

fn integer_sum(left: i64, right: i64) -> Value {
    left.checked_add(right)
        .map(Value::Int)
        .unwrap_or_else(|| Value::BigInt((i128::from(left) + i128::from(right)).to_string()))
}

fn is_child_view(edge: &Value) -> Result<bool> {
    Ok(string(edge, "kind")? == "children"
        && string(edge, "certainty")? == "confirmed"
        && !matches!(string(edge, "state")?, "absent" | "unsupported"))
}

fn project_edges<'a>(
    nodes: &mut [Node],
    indices: &HashMap<&str, usize>,
    relations: &'a [Value],
    native: &[(String, Value)],
    ordinals: &HashMap<String, NodeId>,
    unread: &HashSet<&str>,
    aliases: &Aliases,
) -> Result<Vec<&'a Value>> {
    let mut child_views = HashMap::<&str, usize>::new();
    for edge in relations {
        if is_child_view(edge)? {
            *child_views.entry(string(edge, "source")?).or_default() += 1;
        }
    }

    let mut extra = Vec::new();
    for edge in relations {
        let token = string(edge, "source")?;
        let kind = string(edge, "kind")?;
        let state = string(edge, "state")?;
        let complete = state == "complete";
        let confirmed = string(edge, "certainty")? == "confirmed";
        let targets = seq(edge.get("targets"))
            .iter()
            .map(|item| item.as_str().ok_or_else(|| missing("relation target")))
            .collect::<Result<Vec<_>>>()?;
        let node = &mut nodes[*indices.get(token).ok_or_else(|| missing("relation source"))?];
        let source = node.record.as_mut().ok_or_else(|| missing("relation record"))?;
        let has_unread = targets.iter().any(|target| unread.contains(target));
        if matches!(state, "absent" | "unsupported") {
            let role = ordinals.get(token)
                .and_then(|id| native.get(id.0))
                .and_then(|(_, node)| node.get("role"))
                .and_then(Value::as_str);
            let region = matches!(
                role,
                Some(
                    "window"
                        | "dialog"
                        | "alert"
                        | "sheet"
                        | "popover"
                        | "browser"
                        | "scroll_area"
                        | "web_area"
                        | "document"
                        | "list"
                        | "table"
                        | "tree"
                )
            );
            if kind == "children" && state == "unsupported" && region && !child_views.contains_key(token) {
                put(
                    source,
                    "partialReason",
                    text("child enumeration unsupported; contents unknown"),
                );
                put(source, "childEnumerationUnsupported", Value::Bool(true));
                put(source, "preserveGroup", Value::Bool(true));
            }
            extra.push(edge);
            continue;
        }
        if kind == "children" && confirmed {
            if child_views.get(token).copied().ok_or_else(|| missing("child view"))? > 1 {
                put(source, "preserveGroup", Value::Bool(true));
                put(
                    source,
                    "partialReason",
                    text("multiple observed child views; inspect relationship details"),
                );
                extra.push(edge);
                continue;
            }
            // Preserve unobserved children as the same ordered links, leaving
            // their display disposition to the forest walk.
            node.children.reserve(targets.len());
            for target in &targets {
                let index = indices.get(target).ok_or_else(|| missing("child node"))?;
                node.children.push(*index);
            }
            if !complete {
                if let Some(total) = edge.get("total") {
                    put(source, "childCount", total.clone());
                }
                if let Some(offset) = edge.get("offset") {
                    let start = offset.as_i64().ok_or_else(|| missing("child offset"))?;
                    let checked = edge
                        .get("inspectedCount")
                        .map(|count| count.as_i64().ok_or_else(|| missing("child count")))
                        .transpose()?
                        .unwrap_or(targets.len() as i64);
                    let end = integer_sum(start, checked);
                    put(source, "childrenStart", offset.clone());
                    put(source, "childrenEnd", end.clone());
                    if edge.get("cursor").is_some() {
                        put(source, "nextChildOffset", end);
                    }
                }
                if edge.get("unavailablePositions").is_some() {
                    put(source, "childrenRead", Value::Int(targets.len() as i64));
                }
                put(
                    source,
                    "partialReason",
                    text("observed children partly collected; see Relation details"),
                );
            }
            if has_unread {
                put(source, "partialReason", text("child facts have not been collected"));
            }
        } else {
            if kind == "error" {
                let mut error = Vec::new();
                for (key, value) in entries(Some(edge)) {
                    if matches!(key.as_str(), "source" | "recordKey") {
                        continue;
                    }
                    let value = if key == "targets" {
                        Value::Seq(target_aliases(&targets, aliases)?)
                    } else {
                        value.clone()
                    };
                    error.push((key.clone(), value));
                }
                append(source, "errorRelations", Value::Map(error));
                put(source, "preserveGroup", Value::Bool(true));
            } else if kind == "labelled_by" && confirmed && complete && targets.len() == 1 && !has_unread {
                put(source, "titleRef", text(alias(aliases, targets[0])?));
            } else if kind == "labels" && confirmed {
                put(source, "labelTargets", Value::Seq(target_aliases(&targets, aliases)?));
                put(source, "incompleteLabelRelation", Value::Bool(!complete || has_unread));
            } else if kind == "disclosed_by" && confirmed && complete && targets.len() == 1 {
                put(source, "disclosedBy", text(alias(aliases, targets[0])?));
            }
            extra.push(edge);
        }
        if !complete || !confirmed {
            put(source, "preserveGroup", Value::Bool(true));
        }
    }
    Ok(extra)
}

fn target_aliases(targets: &[&str], aliases: &Aliases) -> Result<Vec<Value>> {
    targets.iter().map(|token| Ok(text(alias(aliases, token)?))).collect()
}

fn related_contexts<'a>(edges: &[&'a Value], aliases: &Aliases) -> Result<HashMap<&'a str, Vec<Value>>> {
    let mut contexts = HashMap::<&str, Vec<Value>>::new();
    for edge in edges {
        let kind = string(edge, "kind")?;
        if string(edge, "certainty")? != "confirmed" || matches!(kind, "parent" | "window") {
            continue;
        }
        let source = string(edge, "source")?;
        let item = Value::Seq(vec![text(alias(aliases, source)?), text(kind)]);
        for target in seq(edge.get("targets")) {
            let target = target.as_str().ok_or_else(|| missing("relation target"))?;
            if target != source {
                let context = contexts.entry(target).or_default();
                if !context.contains(&item) {
                    context.push(item.clone());
                }
            }
        }
    }
    Ok(contexts)
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Visit {
    Unread,
    Unplaced,
    Active,
    Placed,
}

fn forest_root(
    root: usize,
    nodes: &mut [Node],
    visited: &mut [Visit],
    ordinals: &HashMap<String, NodeId>,
    annotations: &mut Vec<Annotation>,
) -> Result<Value> {
    visited[root] = Visit::Active;
    let mut stack = vec![(root, 0)];
    while let Some((index, next)) = stack.last_mut() {
        if let Some(&child) = nodes[*index].children.get(*next) {
            *next += 1;
            let reason = match visited[child] {
                Visit::Unplaced => {
                    visited[child] = Visit::Active;
                    stack.push((child, 0));
                    continue;
                }
                Visit::Unread => "unread",
                Visit::Active => "cycle",
                Visit::Placed => "shared",
            };
            let id = |index: usize| ordinals.get(&nodes[index].token).copied().ok_or_else(|| missing("edge member"));
            annotations.push(Annotation::Edge(id(*index)?, id(child)?, reason));
            if reason != "unread" {
                put(
                    nodes[*index].record.as_mut().ok_or_else(|| missing("active node"))?,
                    "preserveGroup",
                    Value::Bool(true),
                );
            }
            continue;
        }
        let (index, _) = stack.pop().unwrap();
        visited[index] = Visit::Placed;
        let record = Value::Map(nodes[index].record.take().ok_or_else(|| missing("display node"))?);
        if let Some((parent, _)) = stack.last() {
            append(
                nodes[*parent].record.as_mut().ok_or_else(|| missing("active parent"))?,
                "children",
                record,
            );
        } else {
            return Ok(record);
        }
    }
    Err(missing("projected root"))
}

pub(crate) fn source_order(snapshot: &FactSnapshot) -> Result<Vec<&str>> {
    let observed = seq(snapshot.facts.get("nodes"))
        .iter()
        .filter(|row| flag(row.get("observed")))
        .map(|row| string(row, "node"))
        .collect::<Result<Vec<_>>>()?;
    let observed_set: HashSet<_> = observed.iter().copied().collect();
    let mut order = observed;
    for (token, _) in entries(snapshot.observation.get("nodes")) {
        if !observed_set.contains(token.as_str()) {
            order.push(token.as_str());
        }
    }
    Ok(order)
}

pub(crate) fn project_numbered(
    snapshot: &FactSnapshot,
    part: &Part<'_>,
    ordinals: &HashMap<String, NodeId>,
    sources: &ProjectionSources,
    numbers: &PartAliases,
    scope_kind: &Value,
    driver_features: &Value,
) -> Result<(Value, Recipe)> {
    if *scope_kind != Value::Null
        && !matches!(
            scope_kind.as_str(),
            Some("window" | "applicationMenu" | "applicationContent")
        )
    {
        return Err(ReadError("Unknown observation scope kind".to_owned()));
    }
    let aliases = numbers
        .ordered()
        .iter()
        .map(|(node, number)| {
            let token = part.tokens.get(node.0).ok_or_else(|| missing("numbered node"))?;
            Ok((token.as_str(), number.to_string()))
        })
        .collect::<Result<Aliases>>()?;
    let refs = part.source_order.iter()
        .map(|id| {
            let token = part.tokens.get(id.0).ok_or_else(|| missing("numbered node"))?;
            Ok((alias(&aliases, token)?.to_owned(), text(token.clone())))
        })
        .collect::<Result<Record>>()?;
    let native = entries(snapshot.observation.get("nodes"));
    let requested_roots = seq(snapshot.observation.get("roots"))
        .iter()
        .map(|item| item.as_str().ok_or_else(|| missing("requested root")))
        .collect::<Result<Vec<_>>>()?;
    let requested_set: HashSet<_> = requested_roots.iter().copied().collect();
    let unread = seq(snapshot.facts.get("unread"))
        .iter()
        .map(|item| item.as_str().ok_or_else(|| missing("unread token")))
        .collect::<Result<Vec<_>>>()?;
    let unread_set: HashSet<_> = unread.iter().copied().collect();
    let rows = seq(snapshot.facts.get("nodes"));
    let captured_pages = seq(Some(driver_features)).iter().any(|item| item.as_str() == Some("nativeCapturedText"));
    let explicit_text: HashSet<_> = entries(snapshot.metadata.get("text_read_fields")).iter()
        .map(|(token, _)| token.as_str()).collect();
    let mut projection = Projection::default();
    let mut recipe = Recipe::default();
    let mut nodes = Vec::with_capacity(native.len());
    let mut indices = HashMap::<&str, usize>::with_capacity(native.len());
    let mut display = Vec::new();
    for row in rows {
        let token = string(row, "node")?;
        let reference = alias(&aliases, token)?;
        let &id = ordinals.get(token).ok_or_else(|| missing("original node"))?;
        let (_, original) = native.get(id.0).ok_or_else(|| missing("original node"))?;
        let index = nodes.len();
        indices.insert(token, index);
        let record = if flag(row.get("observed")) || requested_set.contains(token) {
            let source = Source::new(row, original)?;
            display.push(index);
            Some(make_node(
                &source,
                reference,
                &aliases,
                sources.node(&snapshot.metadata, id),
                captured_pages && !explicit_text.contains(token),
                &mut projection,
            )?)
        } else {
            for (key, status) in entries(row.get("fieldStatus")) {
                projection.grouped.append(key, &status_label(status)?, reference);
            }
            None
        };
        nodes.push(Node {
            record,
            children: Vec::new(),
            token: token.to_owned(),
        });
    }
    // Native targets can be known and retained without a fact row.
    for (token, _) in native {
        let token = token.as_str();
        if !indices.contains_key(token) {
            indices.insert(token, nodes.len());
            nodes.push(Node {
                record: None,
                children: Vec::new(),
                token: token.to_owned(),
            });
        }
    }

    let extra = project_edges(
        &mut nodes,
        &indices,
        seq(snapshot.facts.get("relations")),
        native,
        ordinals,
        &unread_set,
        &aliases,
    )?;
    for root in &requested_roots {
        place_window_content(snapshot, root, &mut nodes, &indices, ordinals, sources);
    }
    let contexts = related_contexts(&extra, &aliases)?;
    let mut visited = nodes
        .iter()
        .map(|node| {
            if node.record.is_some() {
                Visit::Unplaced
            } else {
                Visit::Unread
            }
        })
        .collect::<Vec<_>>();
    let mut root_contexts = Vec::new();
    let mut roots = Vec::new();
    let root_order = requested_roots
        .iter()
        .map(|token| {
            indices
                .get(token)
                .copied()
                .ok_or_else(|| missing("requested root node"))
        })
        .collect::<Result<Vec<_>>>()?;
    for index in root_order.into_iter().chain(display) {
        if visited[index] == Visit::Placed {
            continue;
        }
        let token = nodes[index].token.as_str();
        let reference = alias(&aliases, token)?;
        if !requested_set.contains(token) {
            if let Some(context) = contexts.get(token) {
                root_contexts.push((reference.to_owned(), Value::Seq(context.clone())));
            } else if !unread_set.contains(token) {
                recipe.notes.push(Annotation::Detached(*ordinals.get(token).ok_or_else(|| missing("root"))?));
            }
        }
        roots.push(forest_root(
            index,
            &mut nodes,
            &mut visited,
            ordinals,
            &mut recipe.notes,
        )?);
    }
    for (owner, field, target) in projection.element_fields {
        recipe.element_fields.entry(*ordinals.get(owner).ok_or_else(|| missing("value owner"))?)
            .or_default().push((field, *ordinals.get(target).ok_or_else(|| missing("value target"))?));
    }
    if !projection.grouped.groups.is_empty() {
        let ids: HashMap<_, _> = numbers.ordered().iter().map(|&(id, number)| (number as u128, id)).collect();
        projection.grouped.grouped(|references, label| {
            let members = references.into_iter().map(|number| ids.get(&number).copied()
                .ok_or_else(|| missing("annotation source"))).collect::<Result<_>>()?;
            recipe.notes.push(Annotation::Group(members, label));
            Ok(())
        })?;
    }
    if !unread.is_empty() {
        let values = unread.iter().map(|token| ordinals.get(*token).copied()
            .ok_or_else(|| missing("unread source"))).collect::<Result<_>>()?;
        recipe.notes.push(Annotation::Unread(values));
    }
    let mut annotations = recipe.annotations(numbers)?;
    for reason in seq(snapshot.facts.get("stopReasons")) {
        annotations.push(text(format!("Collection: {}", literal(reason)?)));
    }
    if let Some(spaces) = snapshot
        .observation
        .get("coordinate_spaces")
        .filter(|value| truth(Some(value)))
    {
        annotations.push(text(format!("Coordinate spaces: {}", literal(spaces)?)));
    }
    let mut seen_features = HashSet::new();
    let features = seq(Some(driver_features))
        .iter()
        .filter(|item| item.as_str().is_some_and(|feature| seen_features.insert(feature)))
        .cloned()
        .collect();

    Ok((map([
        ("roots", Value::Seq(roots)),
        ("refs", Value::Map(refs)),
        ("annotations", Value::Seq(annotations)),
        ("fields", Value::Seq(projection.fields.rows)),
        ("text_refs", Value::Seq(projection.text_refs.rows)),
        ("scope_kind", scope_kind.clone()),
        ("root_contexts", Value::Map(root_contexts)),
        ("value_fields", Value::Map(projection.value_fields)),
        ("driver_features", Value::Seq(features)),
    ]), recipe))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::numbering::{acquisition_aliases, SessionAliases};

    #[test]
    fn only_the_explicit_foreground_catalogue_can_skip_the_action_notice() {
        let issue = map([("state", text("not_read")), ("detail", text("foregroundVisibleV1"))]);
        assert!(crate::facts::foreground_window(&issue));
        let normalized = |issues| map([("state", text("not_read")), ("issues", Value::Seq(issues))]);
        assert!(crate::facts::foreground_window(&normalized(vec![issue.clone()])));
        let failure = map([("state", text("timeout")), ("detail", text("unavailable"))]);
        assert!(!crate::facts::foreground_window(&normalized(vec![issue, failure])));
        assert!(!crate::facts::foreground_window(&map([("state", text("not_read"))])));
    }

    fn words(items: &[&str]) -> Value {
        Value::Seq(items.iter().map(|item| text(*item)).collect())
    }

    fn row(token: &str, observed: bool, values: Value, paths: Value, statuses: Value) -> Value {
        map([
            ("node", text(token)),
            ("observed", Value::Bool(observed)),
            ("values", values),
            ("fieldPaths", paths),
            ("fieldStatus", statuses),
            (
                "actions",
                map([("state", text("complete")), ("items", Value::Seq(Vec::new()))]),
            ),
        ])
    }

    fn empty() -> Value {
        Value::Map(Vec::new())
    }

    fn edge(source: &str, kind: &str, targets: &[&str]) -> Value {
        map([
            ("source", text(source)),
            ("kind", text(kind)),
            ("targets", words(targets)),
            ("state", text("complete")),
            ("certainty", text("confirmed")),
        ])
    }

    fn snapshot(nodes: Value, rows: Vec<Value>, relations: Vec<Value>, unread: Value, metadata: Value) -> FactSnapshot {
        FactSnapshot {
            observation: map([("nodes", nodes), ("roots", words(&["root"]))]),
            facts: map([
                ("nodes", Value::Seq(rows)),
                ("relations", Value::Seq(relations)),
                ("unread", unread),
                ("stopReasons", words(&[])),
            ]),
            metadata,
            query: empty(),
        }
    }

    fn run(snapshot: &FactSnapshot) -> Value {
        let tokens = entries(snapshot.observation.get("nodes"))
            .iter()
            .map(|(token, _)| token.clone())
            .collect::<Vec<_>>();
        let source_order = source_order(snapshot)
            .unwrap()
            .into_iter()
            .map(|token| NodeId(tokens.iter().position(|other| other == token).unwrap()))
            .collect::<Vec<_>>();
        let mut session = SessionAliases::new("driver".into());
        let part = Part {
            session: "driver", surface: None, scope_kind: Some("window"), tokens: &tokens, source_order: &source_order,
        };
        let ordinals = tokens.iter().enumerate().map(|(index, token)| (token.clone(), NodeId(index))).collect();
        let aliases = acquisition_aliases(&mut session, &part).unwrap();
        let sources = ProjectionSources::new(snapshot, &ordinals);
        project_numbered(snapshot, &part, &ordinals, &sources, &aliases, &text("window"), &words(&[])).unwrap().0
    }

    #[test]
    fn projection_indexes_borrow_names_but_keep_owned_evidence_and_first_position() {
        let reference = String::from("12");
        let key = String::from("structure.row_index");
        let mut ledger = Ledger::default();
        ledger.put(&reference, &key, text("raw"));
        ledger.put("13", &key, text("neighbor"));
        ledger.put(&reference, &key, text("projected"));
        assert_eq!(ledger.rows.len(), 2);
        assert_eq!(ledger.rows[0].get("value"), Some(&text("projected")));
        assert_eq!(ledger.rows[1].get("value"), Some(&text("neighbor")));
        let names = ledger.slots.keys().find(|(r, _)| *r == reference).unwrap();
        assert_eq!(names.0.as_ptr(), reference.as_ptr());
        assert_eq!(names.1.as_ptr(), key.as_ptr());
    }

    #[test]
    fn annotation_groups_share_borrowed_members_and_reopen_in_source_order() {
        let reference = String::from("12");
        let mut groups = Groups::default();
        groups.append("first", "same", &reference);
        groups.remove("first", "same", &reference).unwrap();
        for (key, ids) in [("other", ["0", "0", "0"]), ("first", ["11", "10", "10"]), ("second", ["10", "11", "10"])] {
            for id in ids { groups.append(key, "same", id); }
            if key != "other" { groups.append(key, "same", &reference); }
        }
        let mut output = Vec::new();
        groups.grouped(|members, label| {
            output.push(text(format!("{} {label}", reference_set(&members))));
            Ok(())
        }).unwrap();
        assert_eq!(output, [text("0 other: same"), text(r#"10–12 Properties ["first","second"]: same"#)]);
        assert_eq!(groups.groups.last().unwrap().2.last().unwrap().as_ptr(), reference.as_ptr());
    }

    #[test]
    fn topology_preserves_unread_cycles_shared_targets_and_related_roots() {
        let node = |role| map([("role", text(role))]);
        let input = snapshot(
            map([
                ("u", empty()),
                ("root", node("window")),
                ("a", node("group")),
                ("b", node("button")),
                ("x", node("static_text")),
            ]),
            ["root", "a", "b", "u", "x"]
                .into_iter()
                .map(|token| row(token, token != "u", empty(), empty(), empty()))
                .collect(),
            vec![
                edge("root", "children", &["a", "b", "u"]),
                edge("a", "children", &["root", "b"]),
                edge("root", "labels", &["x"]),
            ],
            words(&["u"]),
            empty(),
        );
        let projected = run(&input);
        assert_eq!(
            projected.get("refs"),
            Some(&map([
                ("0", text("root")),
                ("1", text("a")),
                ("2", text("b")),
                ("3", text("x")),
                ("4", text("u")),
            ]))
        );
        assert_eq!(
            projected.get("annotations"),
            Some(&words(&[
                "1 contains 0 (cycle)",
                "0 contains 2 (shared)",
                "0 contains 4 (unread)",
                "Uncollected: 4",
            ]))
        );
        assert_eq!(
            projected.get("root_contexts"),
            Some(&map([("3", Value::Seq(vec![words(&["0", "labels"])]))]))
        );
        let roots = seq(projected.get("roots"));
        assert_eq!(roots.len(), 2);
        let first = &roots[0];
        assert_eq!(
            first.get("partialReason"),
            Some(&text("child facts have not been collected"))
        );
        let group = &seq(first.get("children"))[0];
        assert_eq!(group.get("preserveGroup"), Some(&Value::Bool(true)));
        assert_eq!(seq(group.get("children"))[0].get("ref"), Some(&text("2")));
    }

    #[test]
    fn provenance_preserves_original_paths_numeric_sources_ranges_and_text_continuations() {
        let paths = map([
            ("role", words(&["role"])),
            ("control_value.value", words(&["control_value", "value"])),
            ("numeric_value.value", words(&["numeric_value", "value"])),
            ("structure.row_index", words(&["structure", "row_index"])),
            ("structure.row_span", words(&["structure", "row_span"])),
            ("text.selected_text", words(&["text", "selected_text"])),
        ]);
        let statuses = map([(
            "text.selected_text",
            map([
                ("state", text("partial")),
                ("textRef", text("selector")),
                ("unit", text("utf16_code_unit")),
                ("totalUnits", Value::Int(9)),
            ]),
        )]);
        let values = map([
            ("role", text("row")),
            ("control_value.value", Value::Float(-0.0)),
            ("numeric_value.value", Value::Float(-0.0)),
            ("structure.row_index", Value::Int(4)),
            ("structure.row_span", Value::Int(2)),
            ("text.selected_text", text("preview")),
        ]);
        let input = snapshot(
            map([("root", map([("role", text("row"))]))]),
            vec![row("root", true, values, paths, statuses)],
            Vec::new(),
            words(&[]),
            map([(
                "field_sources",
                map([(
                    "root",
                    map([
                        ("control_value.value", text("AXValue")),
                        ("numeric_value.value", text("AXValue")),
                    ]),
                )]),
            )]),
        );
        let result = run(&input);
        let node = &seq(result.get("roots"))[0];
        assert_eq!(node.get("value"), Some(&text("-0.0")));
        assert_eq!(node.get("_numericValueAliases"), Some(&words(&["rangeValue"])));
        let range = map([("location", Value::Int(4)), ("length", Value::Int(2))]);
        assert_eq!(node.get("rowRange"), Some(&range));
        let fields = seq(result.get("fields"));
        assert_eq!(fields[3].get("key"), Some(&text("structure.row_index")));
        let evidence = fields[3].get("value").unwrap();
        assert_eq!(evidence.get("path"), Some(&words(&["structure", "row_index"])));
        assert_eq!(seq(evidence.get("projections"))[0].get("normalized"), Some(&range));
        assert_eq!(result.get("annotations"), Some(&words(&[
            "0 text.selected_text: partial; captured text available; no public continuation for this field; 9 UTF-16 units",
        ])));
        let continuation = &seq(result.get("text_refs"))[0];
        assert_eq!(continuation.get("key"), Some(&text("text.selected_text")));
    }

    #[test]
    fn document_null_and_conflicting_state_supplements_remain_explicit() {
        let supplements = Value::Seq(vec![
            map([("key", text("document_uri")), ("value", Value::Null)]),
            map([("key", text("document_uri")), ("value", text("file:///report"))]),
            map([("key", text("invalid")), ("value", Value::Bool(true))]),
            map([("key", text("invalid")), ("value", Value::Bool(false))]),
            map([("key", text("document_uri")), ("value", Value::Float(f64::INFINITY))]),
        ]);
        let values = map([
            ("supplements[0]", map([("key", text("document_uri"))])),
            ("supplements[1]", seq(Some(&supplements))[1].clone()),
            ("supplements[2]", seq(Some(&supplements))[2].clone()),
            ("supplements[3]", seq(Some(&supplements))[3].clone()),
            (
                "supplements[4]",
                map([
                    ("key", text("document_uri")),
                    ("value", map([("number", text("Infinity"))])),
                ]),
            ),
        ]);
        let paths = map((0..5).map(|index| {
            (
                format!("supplements[{index}]"),
                Value::Seq(vec![text("supplements"), Value::Int(index)]),
            )
        }));
        let input = snapshot(
            map([("root", map([("role", text("document")), ("supplements", supplements)]))]),
            vec![row("root", true, values, paths, empty())],
            Vec::new(),
            words(&[]),
            empty(),
        );
        let projected = run(&input);
        let root = &seq(projected.get("roots"))[0];
        assert!(root.get("invalid").is_none());
        assert!(root.get("documentUrl").is_none());
        assert_eq!(
            root.get("documentReports")
                .unwrap()
                .get("supplements[0]")
                .unwrap()
                .get("value"),
            Some(&Value::Null)
        );
        assert_eq!(
            root.get("documentReports")
                .unwrap()
                .get("supplements[4]")
                .unwrap()
                .get("value"),
            Some(&map([("number", text("Infinity"))]))
        );
        assert_eq!(
            projected.get("annotations"),
            Some(&words(&[
                "0 \"supplements[2]\": {\"key\":\"invalid\",\"value\":true}",
                "0 \"supplements[3]\": {\"key\":\"invalid\",\"value\":false}",
            ]))
        );
    }

    #[test]
    fn invalid_scope_kind_is_rejected_before_reference_projection() {
        let input = snapshot(empty(), Vec::new(), Vec::new(), words(&[]), empty());
        let part = Part { session: "driver", surface: None, scope_kind: None, tokens: &[], source_order: &[] };
        let ordinals = HashMap::new();
        let sources = ProjectionSources::new(&input, &ordinals);
        let invalid = project_numbered(&input, &part, &ordinals, &sources, &PartAliases::default(), &text("desktop"), &words(&[]));
        assert_eq!(invalid.unwrap_err().to_string(), "Unknown observation scope kind");
    }

    #[test]
    fn json_literals_keep_python_number_and_line_spelling() {
        let cases = [
            (Value::Float(1.0e-5), "1e-05"),
            (Value::Float(1.0e16), "1e+16"),
            (Value::Float(-0.0), "-0.0"),
            (Value::Float(0.0001), "0.0001"),
            (Value::Float(f64::from_bits(0x428cce430a7bc840)), "3959026700153.0312"),
            (Value::Float(f64::from_bits(0xc2dce54a634bb4a8)), "-127084484439762.62"),
            (text("a\n\u{7f}\u{2028}😀/"), "\"a\\n\\u007f\\u2028😀/\""),
        ];
        for (input, expected) in cases {
            assert_eq!(literal(&input).unwrap(), expected);
        }
    }
}
