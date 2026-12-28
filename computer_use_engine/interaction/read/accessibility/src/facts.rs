// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

// Own the normalized accessibility graph, its acquisition metadata, and its
// presentation fact index without crossing the Python object boundary.

mod index;
mod macos;
pub(super) mod provider;
pub(super) mod query;
pub(crate) mod reports;
mod text;

// Only the foreground collector folds visible row content into AXChildren.
// A generic query (including recovery from a failed visible capture) still
// needs the ordinary relation and action evidence.
pub(crate) fn foreground_window(actions: &Value) -> bool {
    let missing = |entry: &Value| {
        entry.get("state").and_then(Value::as_str) == Some("not_read")
            && entry.get("detail").and_then(Value::as_str) == Some("foregroundVisibleV1")
    };
    // The acquisition graph stores the detail on the catalogue. The normalized
    // graph attributes it to an issue. Never hide any additional provider issue.
    match actions.get("issues").and_then(Value::as_seq) {
        None => missing(actions),
        Some([issue]) => missing(issue),
        Some(_) => false,
    }
}

pub(crate) use index::field_status_details;
pub(crate) use macos::{empty_action_envelope, hover_action_in_details};

use std::collections::{HashMap, HashSet};

use super::value::Value;
use super::wire::WireError;
use super::wire_value::WireProperty;

pub(super) use macos::binary_flag as macos_enabled_flag;

#[derive(Debug)]
pub(crate) enum FactsError {
    Invalid(&'static str),
    Unsupported(&'static str),
    DriverQuery(&'static str),
    NormalizationOverflow(&'static str),
    NormalizationAttribute(&'static str),
    NormalizationUnhashable(&'static str),
    NormalizationKey(Value),
    NormalizedType { path: String },
    TypedValueDepth(TypedValueDepth),
    Wire(WireError),
}

#[derive(Debug, PartialEq)]
pub(crate) enum FactsFailureKind {
    Value,
    Overflow,
    Memory,
    Attribute,
    Type,
    Key(Value),
}

pub(crate) struct FactsFailure {
    pub(crate) kind: FactsFailureKind,
    pub(crate) message: String,
}

impl FactsError {
    pub(crate) fn failure(&self) -> FactsFailure {
        use FactsFailureKind::{Attribute, Key, Memory, Overflow, Type, Value};
        let (kind, message) = match self {
            Self::Invalid(detail) => (Value, format!("Native read facts: {detail}")),
            Self::Unsupported(detail) => (Value, format!("Native read facts do not support {detail}")),
            Self::DriverQuery(detail) => (Value, format!("driver observation: {detail}")),
            Self::NormalizationOverflow(detail) => (Overflow, (*detail).to_owned()),
            Self::NormalizationAttribute(kind) => (Attribute, format!("'{kind}' object has no attribute 'get'")),
            Self::NormalizationUnhashable(kind) => (Type, format!("unhashable type: '{kind}'")),
            Self::NormalizationKey(key) => (Key(key.clone()), String::new()),
            Self::NormalizedType { path } => (Value, typed_error_message(path)),
            Self::TypedValueDepth(depth) => (Value, depth.message()),
            Self::Wire(WireError::Invalid(detail) | WireError::Frame(crate::dense::Error::Invalid(detail))) => {
                (Value, (*detail).to_owned())
            }
            Self::Wire(WireError::Unsupported(detail)) => (Value, format!("Native read wire does not support {detail}")),
            Self::Wire(WireError::Syntax) => (Value, "Native read wire has invalid observation JSON".to_owned()),
            Self::Wire(WireError::Allocation | WireError::Frame(crate::dense::Error::Allocation)) => {
                (Memory, "cannot allocate native read facts".to_owned())
            }
        };
        FactsFailure { kind, message }
    }
}

fn typed_error_message(path: &str) -> String {
    format!("observation: {path}: value does not match its declared type")
}

fn source_type(value: &Value) -> &'static str {
    match value {
        Value::Null => "NoneType",
        Value::Bool(_) => "bool",
        Value::Int(_) | Value::BigInt(_) => "int",
        Value::Float(_) => "float",
        Value::Text(_) => "str",
        Value::Bytes(_) => "bytes",
        Value::Seq(_) => "list",
        Value::Map(_) => "dict",
    }
}

#[derive(Debug, PartialEq, Eq)]
pub(crate) enum TypedValueDepth {
    Supplement { node: String, index: usize },
    Alternative { issue: usize, index: usize },
}

impl TypedValueDepth {
    pub(crate) fn message(&self) -> String {
        let path = match self {
            Self::Supplement { node, index } => format!("nodes.{node}.supplements.{index}.value"),
            Self::Alternative { issue, index } => format!("issues.{issue}.alternatives.{index}"),
        };
        typed_error_message(&path)
    }
}

impl From<WireError> for FactsError {
    fn from(error: WireError) -> Self { Self::Wire(error) }
}

pub(super) type Result<T> = std::result::Result<T, FactsError>;

pub(crate) struct FactSnapshot {
    pub(crate) observation: Value,
    pub(crate) facts: Value,
    pub(crate) metadata: Value,
    pub(crate) query: Value,
}

fn text(value: impl Into<crate::value::TextValue>) -> Value { Value::Text(value.into()) }

fn map<K: Into<String>>(items: impl IntoIterator<Item = (K, Value)>) -> Value {
    Value::Map(items.into_iter().map(|(key, value)| (key.into(), value)).collect())
}

fn array(value: &Value) -> Result<&[Value]> {
    value.as_seq().ok_or(FactsError::Invalid("expected an array"))
}

fn required<'a>(record: &'a Value, key: &str) -> Result<&'a Value> {
    record.get(key).ok_or(FactsError::Invalid("missing normalized fact field"))
}

fn set(record: &mut Value, key: &str, value: Value) {
    let Value::Map(fields) = record else { unreachable!("fact builder owns an ordered map") };
    if let Some((_, current)) = fields.iter_mut().find(|(name, _)| name == key) {
        *current = value;
    } else {
        fields.push((key.to_owned(), value));
    }
}

// The query already has one builder per token. Keep map insertion order while
// allowing the explicit unread pass to replace a node in its original slot.
fn set_indexed_node(nodes: &mut Vec<(String, Value)>, index: &mut HashMap<String, usize>, key: &str, value: Value) {
    if let Some(&slot) = index.get(key) {
        nodes[slot].1 = value;
    } else {
        index.insert(key.to_owned(), nodes.len());
        nodes.push((key.to_owned(), value));
    }
}

fn take(record: &mut Value, key: &str) -> Option<Value> {
    let Value::Map(fields) = record else { return None };
    let position = fields.iter().position(|(name, _)| name == key)?;
    Some(fields.remove(position).1)
}

fn integer(value: &Value) -> Option<i64> {
    if let Value::Int(value) = value { Some(*value) } else { None }
}

fn number(value: &Value) -> Option<f64> {
    match value {
        Value::Int(value) => Some(*value as f64),
        Value::BigInt(value) => value.parse().ok(),
        Value::Float(value) => Some(*value),
        _ => None,
    }
}

fn truthy(value: &Value) -> bool {
    match value {
        Value::Null => false,
        Value::Bool(value) => *value,
        Value::Int(value) => *value != 0,
        Value::BigInt(value) => !value.is_empty(),
        Value::Text(value) => !value.is_empty(),
        Value::Float(value) => *value != 0.0,
        Value::Bytes(value) => !value.is_empty(),
        Value::Seq(value) => !value.is_empty(),
        Value::Map(value) => !value.is_empty(),
    }
}

fn equal(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Float(a), Value::Float(b)) => a == b || a.is_nan() && b.is_nan(),
        (Value::Map(a), Value::Map(b)) => a.len() == b.len()
            && a.iter().all(|(key, value)| b.iter().any(|(other, item)| key == other && equal(value, item))),
        (Value::Seq(a), Value::Seq(b)) => a.len() == b.len() && a.iter().zip(b).all(|(a, b)| equal(a, b)),
        _ => a == b,
    }
}

type Path = Vec<Value>;

fn path(names: &[&str]) -> Path { names.iter().map(|name| text(*name)).collect() }

fn append(mut path: Path, field: Value) -> Path {
    path.push(field);
    path
}

fn identifiers(value: &str) -> bool {
    let mut chars = value.chars();
    chars.next().is_some_and(|item| item == '_' || item.is_alphabetic())
        && chars.all(|item| item == '_' || item.is_alphanumeric())
}

fn json_string(value: &str, output: &mut String) {
    output.push('"');
    for item in value.chars() {
        match item {
            '"' => output.push_str("\\\""),
            '\\' => output.push_str("\\\\"),
            '\u{8}' => output.push_str("\\b"),
            '\u{c}' => output.push_str("\\f"),
            '\n' => output.push_str("\\n"),
            '\r' => output.push_str("\\r"),
            '\t' => output.push_str("\\t"),
            item if item < '\u{20}' => output.push_str(&format!("\\u{:04x}", item as u32)),
            item => output.push(item),
        }
    }
    output.push('"');
}

pub(super) fn field_name(path: &[Value]) -> String {
    use std::fmt::Write;
    let capacity = path.iter().map(|part| part.as_str().map_or(4, str::len)).sum::<usize>()
        + path.len().saturating_sub(1);
    let mut name = String::with_capacity(capacity);
    for part in path {
        match part {
            Value::Text(part) if identifiers(part) => {
                if !name.is_empty() { name.push('.'); }
                name.push_str(part);
            }
            Value::Text(part) => {
                name.push('[');
                json_string(part, &mut name);
                name.push(']');
            }
            Value::Int(part) => write!(name, "[{part}]").expect("writing to a string"),
            Value::BigInt(part) => write!(name, "[{part}]").expect("writing to a string"),
            _ => unreachable!("fact paths contain names and indices"),
        }
    }
    name
}

const NODE_FIELDS: &[&str] = &[
    "role", "role_detail", "role_description", "name", "description", "help", "identifier", "placeholder", "url",
    "control_value", "numeric_value", "text", "states", "geometry", "actions", "relations", "structure",
    "shortcuts", "supplements",
];

// The builder has finished these unique fields. Transfer their owned
// subtrees in schema order, including nested text runs and supplements.
fn ordered(record: &mut Value, fields: &[&str]) -> Value {
    let Value::Map(items) = record else { return Value::Map(Vec::new()) };
    let mut output = Vec::with_capacity(items.len());
    for &field in fields {
        if let Some(index) = items.iter().position(|(name, _)| name == field) {
            output.push(items.swap_remove(index));
        }
    }
    Value::Map(output)
}

fn group_order(group: &str) -> &'static [&'static str] {
    match group {
        "control_value" => &["value", "description", "read_only"],
        "numeric_value" => &["value", "minimum", "maximum", "small_step", "large_step", "description", "read_only", "allowed_values"],
        "text" => &["source", "unit", "content", "content_field", "character_count", "selected_text", "read_only",
            "runs", "selections", "caret", "caret_active", "visible_ranges", "line_ranges", "embedded", "supported_selection"],
        "states" => &["enabled", "focusable", "focused", "accessibility_focused", "selectable", "selected", "editable", "protected", "busy",
            "modal", "has_popup", "active", "main_window", "visible", "showing", "offscreen", "virtualized",
            "checked", "expanded", "window_state"],
        "structure" => &["heading_level", "landmark", "landmark_description", "level", "index", "set_size",
            "selected_count", "row_count", "column_count", "row_index", "column_index", "row_span", "column_span",
            "can_select_multiple", "selection_required", "orientation", "collection_mode", "scroll_x", "scroll_y"],
        _ => &[],
    }
}

enum Extra {
    Scalar(Value),
    Element(String),
    Date(String),
    Sequence(Vec<Extra>),
    Record(Vec<(String, Extra)>),
}

enum ExtraInput<'a> {
    Ready(Option<Extra>),
    Children(ExtraFrame<'a>),
}

enum ExtraFrame<'a> {
    Sequence { items: &'a [Value], next: usize, output: Vec<Extra> },
    Record {
        items: std::slice::Iter<'a, (String, Value)>, key: &'a str, output: Vec<(String, Extra)>,
    },
}

impl<'a> ExtraFrame<'a> {
    fn next(&mut self) -> Option<(Value, &'a Value)> {
        match self {
            Self::Sequence { items, next, .. } => {
                let item = items.get(*next)?;
                let index = *next;
                *next += 1;
                Some((Value::Int(index as i64), item))
            }
            Self::Record { items, key, .. } => {
                let (name, item) = items.find(|(name, _)| name != "nativeType")?;
                *key = name;
                Some((text(name), item))
            }
        }
    }

    fn push(&mut self, item: Option<Extra>) {
        match self {
            Self::Sequence { output, .. } => output.push(item.unwrap_or_else(|| {
                Extra::Record(vec![("unavailable".into(), Extra::Scalar(Value::Bool(true)))])
            })),
            Self::Record { key, output, .. } => {
                if let Some(item) = item { output.push(((*key).to_owned(), item)); }
            }
        }
    }

    fn finish(self) -> Extra {
        match self {
            Self::Sequence { output, .. } => Extra::Sequence(output),
            Self::Record { output, .. } => Extra::Record(output),
        }
    }
}

const TYPED_OBSERVATION_DEPTH: usize = 96;
const SUPPLEMENT_VALUE_DEPTH: usize = 5;
const ISSUE_ALTERNATIVE_DEPTH: usize = 4;

struct TypedIssueValue {
    diagnostic: Value,
    exceeds_depth: bool,
}

impl Extra {
    fn scalar(&self) -> bool {
        matches!(self, Self::Scalar(_) | Self::Element(_) | Self::Date(_))
    }

    fn allowed_values(&self) -> bool {
        matches!(self, Self::Sequence(items) if items.iter().all(Self::scalar))
    }

    fn has_typed_origin(&self) -> bool {
        match self {
            Self::Element(_) | Self::Date(_) => true,
            Self::Sequence(items) => items.iter().any(Self::has_typed_origin),
            Self::Record(items) => items.iter().any(|(_, item)| item.has_typed_origin()),
            Self::Scalar(_) => false,
        }
    }

    fn diagnostic_value(&self) -> Value {
        use super::value::diagnostic;
        match self {
            Self::Scalar(value) => diagnostic::encode(value),
            Self::Element(value) => diagnostic::tagged("element", "node", value.clone()),
            Self::Date(value) => diagnostic::tagged("datetime", "value", value.clone()),
            Self::Sequence(items) => Value::Seq(items.iter().map(Self::diagnostic_value).collect()),
            Self::Record(items) => diagnostic::record(items.iter()
                .map(|(key, item)| (key.clone(), item.diagnostic_value())).collect()),
        }
    }

    fn typed_diagnostic_value(&self) -> Option<TypedIssueValue> {
        if !self.within_type_depth(ISSUE_ALTERNATIVE_DEPTH) {
            // A rejected alternative has no public diagnostic payload.
            return Some(TypedIssueValue { diagnostic: Value::Null, exceeds_depth: true });
        }
        self.has_typed_origin().then(|| TypedIssueValue {
            diagnostic: self.diagnostic_value(),
            exceeds_depth: false,
        })
    }

    /// ExtraValue is a union in the public type validator. A container uses
    /// one level for its selected branch and another for each item.
    fn within_type_depth(&self, depth: usize) -> bool {
        if depth >= TYPED_OBSERVATION_DEPTH { return false; }
        match self {
            Self::Scalar(_) | Self::Date(_) => true,
            Self::Element(_) => depth + 2 <= TYPED_OBSERVATION_DEPTH,
            Self::Sequence(items) => items.iter().all(|item| item.within_type_depth(depth + 2)),
            Self::Record(items) => items.iter().all(|(_, item)| item.within_type_depth(depth + 2)),
        }
    }

    fn into_value(self) -> Value {
        match self {
            Self::Scalar(value) => value,
            Self::Element(value) => map([("element", text(value))]),
            Self::Date(value) => map([("datetime", text(value))]),
            tree => Self::materialize(tree),
        }
    }

    fn materialize(root: Self) -> Value {
        enum Step {
            Visit(Extra),
            FinishSequence(usize),
            FinishRecord(Vec<String>),
        }

        let mut pending = vec![Step::Visit(root)];
        let mut values = Vec::new();
        while let Some(step) = pending.pop() {
            match step {
                Step::Visit(Self::Sequence(items)) => {
                    pending.push(Step::FinishSequence(items.len()));
                    pending.extend(items.into_iter().rev().map(Step::Visit));
                }
                Step::Visit(Self::Record(items)) => {
                    let finish = pending.len();
                    pending.push(Step::FinishRecord(Vec::new()));
                    let mut keys = Vec::with_capacity(items.len());
                    for (key, item) in items.into_iter().rev() {
                        keys.push(key);
                        pending.push(Step::Visit(item));
                    }
                    pending[finish] = Step::FinishRecord(keys);
                }
                Step::Visit(leaf) => values.push(leaf.into_value()),
                Step::FinishSequence(count) => {
                    let items = values.split_off(values.len() - count);
                    values.push(Value::Seq(items));
                }
                Step::FinishRecord(keys) => {
                    let items = values.split_off(values.len() - keys.len());
                    values.push(Value::Map(keys.into_iter().rev().zip(items).collect()));
                }
            }
        }
        values.pop().expect("materialized extra value")
    }
}

struct Builder<'a> {
    identity: &'a str,
    row: &'a Value,
    values: &'a Value,
    kinds: &'a HashMap<String, String>,
    capture: &'a str,
    backend: &'a str,
    mobile: Option<&'a provider::mobile::Coordinates>,
    properties: &'a [(usize, WireProperty<'static>)],
    catalogues: HashSet<String>,
    data: Value,
    groups: Value,
    supplements: Vec<Value>,
    actions: Vec<Value>,
    relations: Value,
    geometry: Value,
    trace_inputs: bool,
    paths: HashMap<String, Path>,
    conflicts: Vec<Path>,
    issues: Vec<Value>,
    typed_issue_values: Vec<(Path, TypedIssueValue)>,
    deep_supplement: Option<usize>,
    normalization_error: Option<FactsError>,
    field_sources: Value,
    relation_fields: Value,
    diagnostic_fields: Vec<Value>,
    text_read: bool,
    role: Option<String>,
    screen_space: bool,
}

impl<'a> Builder<'a> {
    fn new(identity: &'a str, row: &'a Value, query: &'a query::Query, capture: &'a str) -> Result<Self> {
        let values = required(row, "values")?;
        let properties = query.properties.get(identity).map_or(&[][..], Vec::as_slice);
        let mut catalogues = HashSet::new();
        for (ordinal, prop) in properties {
            let Some(key @ ("attribute_names" | "action_names" | "parameterized_attribute_names")) = prop.key.as_str()
                else { continue };
            let name = format!("toolkit::{key}#{ordinal}");
            let items = values.get(&name).and_then(Value::as_seq);
            if prop.key_namespace == "toolkit" && prop.arguments.is_empty()
                && row.get("fieldStatus").and_then(|status| status.get(&name)).is_none()
                && prop.read.get("issues").and_then(Value::as_seq).is_some_and(<[Value]>::is_empty)
                && items.is_some_and(|items| items.iter().all(|value| value.as_str().is_some_and(|text| !text.is_empty())))
            {
                catalogues.insert(name);
            }
        }
        let backend = required(&query.facts, "platform")?.as_str()
            .ok_or(FactsError::Invalid("expected platform"))?;
        Ok(Self {
            identity, row, values, capture, backend, properties, kinds: &query.kinds, catalogues, mobile: None,
            data: Value::Map(Vec::new()), groups: Value::Map(Vec::new()), supplements: Vec::new(),
            actions: Vec::new(), relations: Value::Map(Vec::new()), geometry: Value::Map(Vec::new()),
            trace_inputs: query.provider_ordinals.is_some(),
            paths: HashMap::new(), conflicts: Vec::new(), issues: Vec::new(), typed_issue_values: Vec::new(),
            deep_supplement: None,
            normalization_error: None,
            field_sources: Value::Map(Vec::new()),
            relation_fields: Value::Map(Vec::new()), diagnostic_fields: Vec::new(),
            text_read: false, role: None, screen_space: false,
        })
    }

    fn issue(&mut self, relative: &[Value], state: &str, detail: Option<Value>, continuation: Option<Value>,
             alternatives: Vec<Value>) {
        let state = match state { "truncated" | "complete" => "partial", "notProbed" => "not_read", state => state };
        let (state, detail) = if matches!(state,
            "not_read" | "absent" | "unsupported" | "partial" | "error" | "timeout" | "unavailable" |
            "redacted" | "stale" | "conflict")
        {
            (state, detail)
        } else {
            ("error", detail.filter(truthy).or_else(|| Some(text(state))))
        };
        let absolute = [text("nodes"), text(self.identity)].into_iter().chain(relative.iter().cloned()).collect();
        let detail = detail.filter(|value| !matches!(value, Value::Null));
        let mut issue = Vec::with_capacity(3 + usize::from(detail.is_some()) + usize::from(continuation.is_some()));
        issue.push(("path".into(), Value::Seq(absolute)));
        issue.push(("state".into(), text(state)));
        if let Some(detail) = detail { issue.push(("detail".into(), detail)); }
        if let Some(continuation) = continuation { issue.push(("continuation".into(), continuation)); }
        issue.push(("alternatives".into(), Value::Seq(alternatives)));
        self.issues.push(Value::Map(issue));
    }

    fn gap(&mut self, relative: &[Value], state: &str, detail: Option<&str>) {
        self.issue(relative, state, detail.map(text), None, Vec::new());
    }

    fn extra(&mut self, value: &Value, at: &[Value]) -> Option<Extra> {
        // Native dictionaries can retain a deep key as several semantic maps
        // per wire level. Walk them in provider order without using the worker
        // stack so conversion and issue order precede typed-depth validation.
        let mut pending = match self.extra_input(value, at) {
            ExtraInput::Ready(item) => return item,
            children => children,
        };
        let mut frames = Vec::new();
        let mut at = at.to_vec();
        'visit: loop {
            let mut converted = match pending {
                ExtraInput::Ready(item) => item,
                ExtraInput::Children(mut frame) => {
                    if let Some((key, child)) = frame.next() {
                        at.push(key);
                        frames.push(frame);
                        pending = self.extra_input(child, &at);
                        continue 'visit;
                    }
                    Some(frame.finish())
                }
            };
            while let Some(frame) = frames.last_mut() {
                at.pop();
                frame.push(converted);
                if let Some((key, child)) = frame.next() {
                    at.push(key);
                    pending = self.extra_input(child, &at);
                    continue 'visit;
                }
                converted = frames.pop().map(ExtraFrame::finish);
            }
            return converted;
        }
    }

    fn extra_input<'v>(&mut self, value: &'v Value, at: &[Value]) -> ExtraInput<'v> {
        use ExtraInput::{Children, Ready};
        let converted = match value {
            Value::Null => {
                self.gap(at, "absent", None);
                None
            }
            Value::Text(_) | Value::Bool(_) | Value::Int(_) | Value::BigInt(_) | Value::Float(_) => Some(Extra::Scalar(value.clone())),
            Value::Seq(items) => return Children(ExtraFrame::Sequence {
                items, next: 0, output: Vec::with_capacity(items.len()),
            }),
            Value::Map(fields) => {
                let native = value.get("nativeType");
                if let Some(reference) = value.get("node").filter(|_| fields.len() == 2 && native.is_some()) {
                    return Ready(self.extra_reference(reference, at));
                }
                if native.and_then(Value::as_str) == Some("CFDate") {
                    if let Some((time, seconds)) = value.get("absoluteTime").and_then(|time| number(time).map(|seconds| (time, seconds))) {
                        if let Some(date) = macos::cf_date(seconds) {
                            return Ready(Some(Extra::Date(date)));
                        }
                        self.gap(at, "error", Some("Date cannot be represented by a timezone-aware datetime."));
                        return Ready(Some(Extra::Record(vec![(
                            "date_seconds_since_2001".into(), Extra::Scalar(time.clone())
                        )])));
                    }
                }
                if native.is_some() {
                    let special = match value.get("value").and_then(Value::as_str) {
                        Some("NaN") => Some(f64::NAN),
                        Some("+Infinity") => Some(f64::INFINITY),
                        Some("-Infinity") => Some(f64::NEG_INFINITY),
                        _ => None,
                    };
                    if let Some(special) = special { return Ready(Some(Extra::Scalar(Value::Float(special)))); }
                    if value.get("base64").is_some() {
                        self.gap(at, "unavailable", Some("Binary provider content has no registered semantic decoder."));
                        return Ready(None);
                    }
                }
                if fields.len() == 1 {
                    if let Some(issue) = value.get("issue") {
                        self.extra_issue(issue, at);
                        return Ready(None);
                    }
                }
                return Children(ExtraFrame::Record { items: fields.iter(), key: "", output: Vec::new() });
            }
            _ => {
                self.gap(at, "error", Some("Unrecognized provider value."));
                None
            }
        };
        Ready(converted)
    }

    fn extra_reference(&mut self, reference: &Value, at: &[Value]) -> Option<Extra> {
        match reference.as_str().and_then(|token| self.kinds.get(token).map(|kind| (token, kind.as_str()))) {
            Some((token, "element")) => return Some(Extra::Element(token.to_owned())),
            Some(_) => self.gap(at, "unavailable", Some("Native resource has no supported public observation query.")),
            None => {
                let error = if matches!(reference, Value::Seq(_) | Value::Map(_)) {
                    FactsError::NormalizationUnhashable(source_type(reference))
                } else {
                    FactsError::NormalizationKey(reference.clone())
                };
                self.normalization_error.get_or_insert(error);
            }
        }
        None
    }

    fn extra_issue(&mut self, issue: &Value, at: &[Value]) {
        if issue.as_map().is_none() {
            self.normalization_error.get_or_insert(FactsError::NormalizationAttribute(source_type(issue)));
            return;
        }
        let detail = issue.get("detail").cloned();
        match issue.get("reason") {
            None => self.issue(at, "unavailable", detail, None, Vec::new()),
            Some(Value::Text(state)) => self.issue(at, state, detail, None, Vec::new()),
            Some(state @ (Value::Seq(_) | Value::Map(_))) => {
                self.normalization_error.get_or_insert(FactsError::NormalizationUnhashable(source_type(state)));
            }
            Some(state) => self.issue(at, "error", detail.filter(truthy).or_else(|| Some(state.clone())), None, Vec::new()),
        }
    }

    fn supplement(&mut self, provider: &str, value: &Value, semantic: Option<&str>, diagnostic: bool) {
        let key = semantic.map_or_else(|| format!("provider.{}.{provider}", self.backend), str::to_owned);
        let mut at = vec![text("supplements"), Value::Int(self.supplements.len() as i64), text("value")];
        if let Some(converted) = self.extra(value, &at) {
            if self.deep_supplement.is_none() && !converted.within_type_depth(SUPPLEMENT_VALUE_DEPTH) {
                self.deep_supplement = Some(self.supplements.len());
            }
            if diagnostic || self.catalogues.contains(provider) { self.diagnostic_fields.push(Value::Seq(at[..2].to_vec())); }
            self.supplements.push(map([("key", text(key)), ("value", converted.into_value())]));
        } else {
            // No slot was written. Keep this attempt's conversion and declaration
            // issues on the named provider, not on the next successful value.
            let missing = path(&["supplements", provider]);
            for issue in self.issues.iter_mut().rev() {
                let Some(Value::Seq(absolute)) = issue.get_mut("path") else { break };
                if absolute.get(2..) != Some(at.as_slice()) { break; }
                absolute.truncate(2);
                absolute.extend_from_slice(&missing);
            }
            at = missing;
        }
        self.paths.insert(provider.to_owned(), at);
    }

    fn source(&mut self, provider: &str, at: &[Value]) {
        // A successful conversion already records the reverse mapping. Only
        // a pending status or an explicit trace needs provider -> field too.
        if self.trace_inputs || self.row.get("fieldStatus").and_then(|fields| fields.get(provider)).is_some() {
            self.paths.insert(provider.to_owned(), at.to_vec());
        }
        set(&mut self.field_sources, &field_name(at), text(provider));
    }

    fn group(&mut self, name: &str) -> &mut Value {
        if self.groups.get(name).is_none() { set(&mut self.groups, name, Value::Map(Vec::new())); }
        let Value::Map(groups) = &mut self.groups else { unreachable!() };
        &mut groups.iter_mut().find(|(key, _)| key == name).expect("new group was stored").1
    }

    fn put(&mut self, provider: &str, keys: &[&str], value: Value, expected: fn(&Value) -> bool) {
        self.put_with_typed_origin(provider, keys, value, expected, None);
    }

    fn put_with_typed_origin(
        &mut self, provider: &str, keys: &[&str], value: Value, expected: fn(&Value) -> bool,
        typed: Option<TypedIssueValue>,
    ) {
        let at = path(keys);
        self.source(provider, &at);
        if matches!(value, Value::Null) {
            self.gap(&at, "absent", None);
            return;
        }
        if !expected(&value) {
            self.gap(&at, "error", Some("Provider value does not satisfy the public field type."));
            self.supplement(provider, &value, None, false);
            return;
        }
        let Some(key) = keys.last() else { return };
        let conflicted = self.conflicts.contains(&at);
        let target = if keys.len() == 1 { &mut self.data } else { self.group(keys[0]) };
        if target.get(key).is_some_and(|old| !equal(old, &value)) {
            let old = take(target, key).expect("conflicting field exists");
            self.conflicts.push(at.clone());
            let old = self.extra(&old, &at);
            let new = self.extra(&value, &at);
            let old_typed = self.typed_issue_values.iter().position(|(path, _)| path == &at)
                .map(|index| self.typed_issue_values.swap_remove(index).1);
            let deep_alternative = [(old.as_ref(), old_typed.as_ref()), (new.as_ref(), typed.as_ref())]
                .into_iter().position(|(extra, typed)| typed.map_or_else(
                    || extra.is_some_and(|extra| !extra.within_type_depth(ISSUE_ALTERNATIVE_DEPTH)),
                    |typed| typed.exceeds_depth,
                ));
            let typed_alternatives = (deep_alternative.is_none() && (old_typed.is_some() || typed.is_some())).then(|| Value::Seq(vec![
                old_typed.map(|typed| typed.diagnostic)
                    .unwrap_or_else(|| old.as_ref().map_or(Value::Null, Extra::diagnostic_value)),
                typed.map(|typed| typed.diagnostic)
                    .unwrap_or_else(|| new.as_ref().map_or(Value::Null, Extra::diagnostic_value)),
            ]));
            self.issue(&at, "conflict", Some(text("Provider declarations disagree.")), None, vec![
                old.map_or(Value::Null, Extra::into_value), new.map_or(Value::Null, Extra::into_value),
            ]);
            if let Some(typed_alternatives) = typed_alternatives {
                set(self.issues.last_mut().expect("recorded conflict"), "diagnostic_alternatives", typed_alternatives);
            }
            if let Some(index) = deep_alternative {
                set(self.issues.last_mut().expect("recorded conflict"), "deep_alternative", Value::Int(index as i64));
            }
            return;
        }
        if !conflicted {
            set(target, key, value);
            if let Some(typed) = typed {
                if let Some((_, existing)) = self.typed_issue_values.iter_mut().find(|(path, _)| path == &at) {
                    *existing = typed;
                } else {
                    self.typed_issue_values.push((at, typed));
                }
            }
        }
    }

    fn drain_issues(
        &mut self, issues: &mut Vec<Value>, alternatives: &mut Vec<(String, Value)>,
        first_deep_alternative: &mut Option<(usize, usize)>,
    ) {
        for mut issue in self.issues.drain(..) {
            if let Some(tagged) = take(&mut issue, "diagnostic_alternatives") {
                alternatives.push((issues.len().to_string(), tagged));
            }
            if let Some(Value::Int(index)) = take(&mut issue, "deep_alternative") {
                first_deep_alternative.get_or_insert((issues.len(), index as usize));
            }
            issues.push(issue);
        }
    }

    fn has_method(&self, name: &str) -> bool {
        // Retained properties keep their original ordinal order, including
        // after callback edits. Only a matching ordinal can be this method.
        let Some(ordinal) = name.rsplit_once('#').and_then(|(_, suffix)| suffix.parse::<usize>().ok())
            else { return false };
        let Ok(index) = self.properties.binary_search_by_key(&ordinal, |(position, _)| *position)
            else { return false };
        let property = &self.properties[index].1;
        !property.arguments.is_empty()
            && property.key.as_str().is_some_and(|key| format!("{}::{key}#{ordinal}", property.key_namespace) == name)
    }

    fn text_info(&mut self) -> &mut Value {
        if self.groups.get("text").is_none() {
            set(&mut self.groups, "text", map([
                ("source", text(format!("{}:{}:text", self.capture, self.identity))), ("unit", text(if self.backend == "linux" { "provider" } else { "utf16_code_unit" })),
            ]));
        }
        self.group("text")
    }

    fn bounds(&mut self, raw: &Value, at: &[Value]) -> Value {
        self.screen_space = true;
        let space = self.mobile.map_or_else(|| format!("{}:screen", self.backend), |m| m.name.clone());
        let mut result = map([("space", text(space))]);
        for key in ["x", "y", "width", "height"] {
            if let Some(value) = raw.get(key).filter(|value| !matches!(value, Value::Null)) {
                let numeric = number(value);
                if matches!(value, Value::BigInt(_)) && numeric.is_some_and(f64::is_infinite) {
                    self.normalization_error.get_or_insert(FactsError::NormalizationOverflow(
                        "int too large to convert to float",
                    ));
                }
                if numeric.is_some_and(f64::is_finite) { set(&mut result, key, value.clone()); }
                else { self.gap(&append(at.to_vec(), text(key)), "error", Some("Geometry component is not finite.")); }
            }
        }
        if let Some(value @ Value::Bool(_)) = raw.get("valid") {
            set(&mut result, "valid", value.clone());
        } else if ["x", "y", "width", "height"].iter().all(|key| result.get(key).is_some()) {
            let valid = ["width", "height"].iter().all(|key| result.get(key).and_then(number).is_some_and(|num| num >= 0.0));
            set(&mut result, "valid", Value::Bool(valid));
        }
        let residual: Vec<_> = raw.as_map().into_iter().flatten()
            .filter(|(key, _)| key == "space" || result.get(key).is_none()).cloned().collect();
        if !residual.is_empty() {
            let name = at.iter().map(|item| item.as_str().map(str::to_owned)
                .or_else(|| integer(item).map(|value| value.to_string())).unwrap_or_default()).collect::<Vec<_>>().join(".");
            self.supplement(&format!("{name}.components"), &Value::Map(residual), Some("geometry.provider_components"), false);
        }
        result
    }

    /// Keep the raw first value and each subsequent report for inspection.
    /// A control query may rely only on a field whose direct reports agree.
    fn disputed_states(&self) -> Vec<Value> {
        let mut disputed = Vec::new();
        let mut first_catalogue = None;
        for (_, property) in self.properties {
            if property.key_namespace == "toolkit" && property.key.as_str() == Some("actions")
                && property.arguments.is_empty()
            {
                if let Some(first) = first_catalogue {
                    if first != (&property.value, &property.read) { disputed.push(text("actions")); }
                } else {
                    first_catalogue = Some((&property.value, &property.read));
                }
            }
            if !property.arguments.is_empty() || property.key_namespace == "toolkit" || property.state != "value" {
                continue;
            }
            let Some(name) = property.key.as_str() else { continue };
            let Some(first) = self.values.get(name) else { continue };
            let later = &property.value;
            if first == later { continue; }
            let key = match (self.backend, name) {
                ("macos", "AXDisclosing") => "disclosing",
                ("windows", "IsControlElement" | "IsContentElement") if property.key_namespace == "windows.uia" => {
                    if first.as_bool().is_none() || later.as_bool().is_none()
                        || self.row.get("fieldStatus").and_then(|s| s.get(name)).is_some()
                        || query::field_status(property.state, &property.read, "windows.uia", name).is_some()
                    { continue; }
                    if name == "IsControlElement" { "windows.is_control_element" } else { "windows.is_content_element" }
                }
                ("macos", "settable.AXFocused" | "settable.AXValue" | "settable.AXSelectedText") => name,
                ("windows", "SupportedPatterns") | ("linux", "interfaces") => {
                    provider::interface_disputes(self.backend, first, later, &mut disputed);
                    continue;
                }
                ("linux", "indeterminate") => "states.checked",
                _ => {
                    let Some((field, _)) = self.field_sources.as_map().into_iter().flatten()
                        .find(|(field, provider)| (field.starts_with("states.") || field.ends_with(".read_only"))
                            && provider.as_str() == Some(name))
                        else { continue };
                    field
                }
            };
            if self.backend == "macos" && matches!(name, "AXEnabled" | "AXSelected" | "AXValue")
                && macos::binary_flag(first).is_some_and(|flag| macos::binary_flag(later) == Some(flag))
            {
                continue;
            }
            disputed.push(text(key));
        }
        disputed
    }

    fn build(&mut self) -> Value {
        for group in ["control_value", "numeric_value", "text", "states", "structure"] {
            if let Some(value) = self.groups.get_mut(group) {
                set(&mut self.data, group, ordered(value, group_order(group)));
            }
        }
        if self.data.get("states").is_none() { set(&mut self.data, "states", Value::Map(Vec::new())); }
        if !self.actions.is_empty() || self.row.get("actions").and_then(|actions| actions.get("state"))
            .and_then(Value::as_str) == Some("complete")
        {
            set(&mut self.data, "actions", Value::Seq(std::mem::take(&mut self.actions)));
        }
        set(&mut self.data, "geometry", std::mem::replace(&mut self.geometry, Value::Map(Vec::new())));
        set(&mut self.data, "relations", std::mem::replace(&mut self.relations, Value::Map(Vec::new())));
        set(&mut self.data, "supplements", Value::Seq(std::mem::take(&mut self.supplements)));
        ordered(&mut self.data, NODE_FIELDS)
    }
}

fn any(_: &Value) -> bool { true }
fn is_text(value: &Value) -> bool { value.as_str().is_some() }
fn is_bool(value: &Value) -> bool { matches!(value, Value::Bool(_)) }
fn nonnegative(value: &Value) -> bool {
    match value {
        Value::Int(value) => *value >= 0,
        Value::BigInt(value) => !value.starts_with('-'),
        _ => false,
    }
}

fn validate_issue_types(issues: &[Value], first_deep_alternative: Option<(usize, usize)>) -> Result<()> {
    // NativeObservation validates its completed nodes first, then each
    // ReadIssue's detail and ordered alternatives. Keep that precedence.
    for (issue, row) in issues.iter().enumerate() {
        if row.get("detail").is_some_and(|value| !matches!(value, Value::Null | Value::Text(_))) {
            return Err(FactsError::NormalizedType { path: format!("issues.{issue}.detail") });
        }
        for (index, value) in row.get("alternatives").and_then(Value::as_seq).unwrap_or_default().iter().enumerate() {
            if *value == Value::Null {
                return Err(FactsError::NormalizedType { path: format!("issues.{issue}.alternatives.{index}") });
            }
            if first_deep_alternative == Some((issue, index)) {
                return Err(FactsError::TypedValueDepth(TypedValueDepth::Alternative { issue, index }));
            }
        }
    }
    Ok(())
}

pub(crate) fn normalize(raw: &Value) -> Result<FactSnapshot> {
    normalize_admitted(raw, |_| Ok(()), |error| error)
}

/// Run query admission before semantic normalization, while the query facts
/// still carry the original scope and continuation rows.
pub(crate) fn normalize_admitted<E>(
    raw: &Value, admit: impl FnOnce(&Value) -> std::result::Result<(), E>, map_error: impl Fn(FactsError) -> E,
) -> std::result::Result<FactSnapshot, E> {
    let query = query::collect(raw).map_err(&map_error)?;
    admit(&query.facts)?;
    normalize_query(query).map_err(map_error)
}

pub(super) fn normalize_query(mut query: query::Query) -> Result<FactSnapshot> {
    normalize_retaining(&mut query)
}

// Move the admitted rows into the snapshot. The window cache can keep the
// remaining provider evidence without copying the graph on every full read.
pub(super) fn normalize_retaining(query: &mut query::Query) -> Result<FactSnapshot> {
    let rows = array(required(&query.facts, "nodes")?)?;
    let backend = required(&query.facts, "platform")?.as_str()
        .ok_or(FactsError::Invalid("expected platform"))?;
    let mobile = provider::mobile::Coordinates::from_query(&query.facts);
    let mut builders = Vec::with_capacity(rows.len());
    let mut ordinals = HashMap::new();
    let observed = required(&query.facts, "observed")?;
    let capture = required(observed, "id")?.as_str().ok_or(FactsError::Invalid("expected capture identity"))?;
    let mut issues = Vec::new();
    let mut issue_alternatives = Vec::new();
    let mut first_deep_alternative = None;
    let mut paths = HashMap::new();
    for row in rows {
        let token = required(row, "node")?.as_str().ok_or(FactsError::Invalid("expected node identity"))?;
        let mut builder = Builder::new(token, row, query, capture)?;
        builder.mobile = mobile.as_ref();
        builder.paths = std::mem::take(&mut paths);
        if backend == "macos" {
            macos::fields(&mut builder);
            macos::actions(&mut builder);
        } else {
            provider::fields(&mut builder);
            provider::actions(&mut builder);
        }
        text::methods(&mut builder);
        for (name, status) in required(row, "fieldStatus")?.as_map().into_iter().flatten() {
            if !provider::discarded(backend, name) { macos::status(&mut builder, name, status); }
        }
        if let Some(error) = builder.normalization_error.take() { return Err(error); }
        builder.drain_issues(&mut issues, &mut issue_alternatives, &mut first_deep_alternative);
        // All field statuses have now been resolved. Reuse one scratch map
        // across nodes unless the trace will still need these paths.
        if !builder.trace_inputs {
            paths = std::mem::take(&mut builder.paths);
            paths.clear();
        }
        ordinals.insert(token, builders.len());
        builders.push(builder);
    }
    let relations = array(required(&query.facts, "relations")?)?;
    for edge in relations {
        let token = required(edge, "source")?.as_str().ok_or(FactsError::Invalid("expected relation source"))?;
        let builder = ordinals.get(token).and_then(|index| builders.get_mut(*index))
            .ok_or(FactsError::Invalid("undeclared relation source"))?;
        macos::relation(builder, edge);
        if let Some(error) = builder.normalization_error.take() { return Err(error); }
        builder.drain_issues(&mut issues, &mut issue_alternatives, &mut first_deep_alternative);
    }
    if backend == "macos" {
        macos::collection_selection(&mut builders, &ordinals, relations);
    }
    let mut nodes = Vec::with_capacity(builders.len());
    let mut node_index = HashMap::with_capacity(builders.len());
    let mut spaces = mobile.as_ref().map_or_else(|| Value::Map(Vec::new()), |m| m.spaces.clone());
    let mut relation_fields = Vec::new();
    let mut field_sources = Vec::new();
    let mut diagnostic_fields = Vec::new();
    let mut disputed_states = Vec::new();
    let mut text_read_fields = Vec::new();
    let mut provider_inputs = query.provider_ordinals.as_ref().map(|_| Vec::new());
    for (row_index, mut builder) in builders.into_iter().enumerate() {
        let token = builder.identity;
        // Type validation visits completed nodes in order before any issue.
        // A relation can append an earlier node's first invalid supplement.
        if let Some(index) = builder.deep_supplement {
            return Err(FactsError::TypedValueDepth(TypedValueDepth::Supplement { node: token.to_owned(), index }));
        }
        if let (Some(inputs), Some(ordinals)) = (&mut provider_inputs, &query.provider_ordinals) {
            // Capture the inputs of the real conversion before discarding
            // its path map. Paths include failed attempts and diagnostics.
            // They do not assert that a value was rendered.
            let names = array(required(builder.row, "requestedFields")?)?;
            let fields = names.iter().zip(&ordinals[row_index]).map(|(provider, &index)| {
                let path = provider.as_str().and_then(|name| builder.paths.get(name));
                map([
                    ("index", Value::Int(index as i64)),
                    ("provider", provider.clone()),
                    ("path", path.cloned().map_or(Value::Null, Value::Seq)),
                ])
            }).collect();
            inputs.push((token.to_owned(), Value::Seq(fields)));
        }
        let disputed = builder.disputed_states();
        if !disputed.is_empty() {
            disputed_states.push((token.to_owned(), Value::Seq(disputed)));
        }
        let node = builder.build();
        set_indexed_node(&mut nodes, &mut node_index, token, node);
        if builder.screen_space && spaces.as_map().is_some_and(|entries| entries.is_empty()) {
            let (unit, origin) = match backend {
                "windows" => ("physical_pixel", "primary_screen_top_left"),
                "linux" => ("provider", "desktop_top_left"),
                _ => ("point", "primary_screen_top_left"),
            };
            set(&mut spaces, &format!("{backend}:screen"), map([
                ("unit", text(unit)), ("origin", text(origin)), ("y_direction", text("down")),
            ]));
        }
        if builder.relation_fields.as_map().is_some_and(|value| !value.is_empty()) {
            relation_fields.push((token.to_owned(), builder.relation_fields));
        }
        if builder.field_sources.as_map().is_some_and(|value| !value.is_empty()) {
            field_sources.push((token.to_owned(), builder.field_sources));
        }
        if !builder.diagnostic_fields.is_empty() {
            diagnostic_fields.push((token.to_owned(), Value::Seq(builder.diagnostic_fields)));
        }
        if builder.text_read { text_read_fields.push((token.to_owned(), Value::Seq(path(&["text", "content"])))); }
    }
    for token in array(required(&query.facts, "unread")?)? {
        let token = token.as_str().ok_or(FactsError::Invalid("expected unread node identity"))?;
        let node = map([
            ("states", Value::Map(Vec::new())), ("geometry", Value::Map(Vec::new())),
            ("relations", Value::Map(Vec::new())), ("supplements", Value::Seq(Vec::new())),
        ]);
        set_indexed_node(&mut nodes, &mut node_index, token, node);
        issues.push(map([
            ("path", Value::Seq(path(&["nodes", token]))), ("state", text("not_read")),
            ("detail", text(if query.facts.get("outsideWindowNodes").and_then(Value::as_seq)
                .is_some_and(|items| items.iter().any(|item| item.as_str() == Some(token))) {
                "Referenced element belongs to another window."
            } else {
                "Referenced element was not expanded."
            })), ("alternatives", Value::Seq(Vec::new())),
        ]));
    }
    for reason in array(required(&query.facts, "stopReasons")?)? {
        issues.push(map([
            ("path", Value::Seq(path(&["nodes"]))), ("state", text("partial")),
            ("detail", reason.clone()), ("alternatives", Value::Seq(Vec::new())),
        ]));
    }
    validate_issue_types(&issues, first_deep_alternative)?;
    let observation = map([
        ("backend", text(backend)), ("session", required(&query.facts, "session")?.clone()),
        ("id", text(capture)), ("interval_ns", query.interval.clone()),
        ("roots", required(&query.facts, "roots")?.clone()), ("nodes", Value::Map(nodes)), ("coordinate_spaces", spaces),
        ("issues", Value::Seq(issues)),
    ]);
    let mut metadata = map([
        ("surface", required(&query.facts, "surface")?.clone()),
        ("change_token", query.facts.get("changeToken").cloned().unwrap_or(Value::Null)),
        ("relation_fields", Value::Map(relation_fields)),
        ("field_sources", Value::Map(field_sources)), ("diagnostic_fields", Value::Map(diagnostic_fields)),
        ("text_read_fields", Value::Map(text_read_fields)),
        ("focused_element", query.facts.get("focusedElement").cloned().unwrap_or(Value::Null)),
    ]);
    if !disputed_states.is_empty() {
        set(&mut metadata, "disputed_states", Value::Map(disputed_states));
    }
    if let Some(inputs) = provider_inputs {
        set(&mut metadata, "provider_inputs", Value::Map(inputs));
    }
    if !issue_alternatives.is_empty() {
        set(&mut metadata, "issue_alternatives", Value::Map(issue_alternatives));
    }
    let facts = index::build(&observation, observed)?;
    Ok(FactSnapshot { observation, facts, metadata, query: std::mem::replace(&mut query.facts, Value::Null) })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::wire::decode_json;

    fn fixture() -> Value {
        decode_json(br#"{
            "kind":"observation","platform":"macos","session":"session","roots":["window"],
            "read":{"intervalNs":[1000000,2000000],"details":[
                ["observation_id",{"nativeType":"CFString","data":"capture"}],
                ["surface",{"nativeType":"CFString","data":"window"}]
            ]},
            "nodes":[
                {"id":"window","source":"macos.ax","kind":"element","nativeType":"AXUIElement","properties":[
                    {"key":["macos.ax","AXRole"],"value":{"nativeType":"CFString","data":"AXCheckBox"}},
                    {"key":["macos.ax","AXTitle"],"value":{"nativeType":"CFString","data":"Allow"}},
                    {"key":["macos.ax","AXValue"],"value":{"nativeType":"CFNumber","data":1}},
                    {"key":["macos.ax","AXDescription"],"state":"unsupported","value":null},
                    {"key":["macos.ax","AXChildren"],"value":{"nativeType":"CFArray","data":{"items":[
                        {"nativeType":"AXUIElement","data":{"ref":"child"}}
                    ]}},"read":{"complete":false,"details":[
                        ["relation",{"nativeType":"CFBoolean","data":true}],
                        ["certainty",{"nativeType":"CFString","data":"confirmed"}],
                        ["state",{"nativeType":"CFString","data":"partial"}]
                    ]}}
                ]},
                {"id":"child","source":"macos.ax","kind":"element","nativeType":"AXUIElement","properties":null}
            ]
        }"#).unwrap()
    }

    #[test]
    fn method_lookup_requires_a_complete_qualified_name_and_original_ordinal() {
        let mut query = query::collect(&fixture()).unwrap();
        let property = |key, arguments| WireProperty {
            key_namespace: "toolkit".into(), key, value: Value::Null, state: "value", arguments, read: Value::Null,
        };
        query.properties.insert("window".to_owned(), vec![
            (2, property(text("attribute_names"), Vec::new())),
            (12, property(text("name#with::separator"), vec![Value::Int(1)])),
            (15, property(Value::Int(42), vec![Value::Int(2)])),
        ]);
        let row = &query.facts.get("nodes").and_then(Value::as_seq).unwrap()[0];
        let builder = Builder::new("window", row, &query, "capture").unwrap();
        assert!(builder.has_method("toolkit::name#with::separator#12"));
        for name in [
            "AXTitle", "toolkit::attribute_names#2", "other::name#with::separator#12", "toolkit::name#12",
            "toolkit::name#with::separator#+12", "toolkit::name#with::separator#012",
            "toolkit::name#with::separator#13", "toolkit::42#15",
        ] {
            assert!(!builder.has_method(name), "{name}");
        }
    }

    #[test]
    fn complete_issue_records_keep_source_order_and_optional_diagnostics() {
        let query = query::collect(&fixture()).unwrap();
        let row = &query.facts.get("nodes").and_then(Value::as_seq).unwrap()[0];
        let mut node = Builder::new("window", row, &query, "capture").unwrap();
        let at = path(&["description"]);
        let continuation = map([("token", text("more"))]);
        node.issue(&at, "truncated", Some(text("limited")), Some(continuation), Vec::new());
        node.issue(&at, "notProbed", Some(Value::Null), None, Vec::new());
        assert_eq!(node.issues, [
            decode_json(br#"{"path":["nodes","window","description"],"state":"partial","detail":"limited",
                "continuation":{"token":"more"},"alternatives":[]}"#).unwrap(),
            decode_json(br#"{"path":["nodes","window","description"],"state":"not_read","alternatives":[]}"#).unwrap(),
        ]);
    }

    #[test]
    fn finishing_a_node_moves_nested_payloads_into_schema_order() {
        let query = query::collect(&fixture()).unwrap();
        let row = &query.facts.get("nodes").and_then(Value::as_seq).unwrap()[0];
        let mut builder = Builder::new("window", row, &query, "capture").unwrap();
        let content = "sample".repeat(512);
        let allocation = content.as_ptr();
        builder.put("AXValue", &["text", "content"], text(content), is_text);
        builder.put("AXBacking", &["text", "source"], text("provider"), is_text);
        builder.put("AXTitle", &["name"], text("Doc"), is_text);
        builder.put("AXRole", &["role"], text("document"), is_text);
        let node = builder.build();
        let keys = |record: &Value| record.as_map().unwrap().iter()
            .map(|(key, _)| key.clone()).collect::<Vec<_>>();
        assert_eq!(keys(&node), ["role", "name", "text", "states", "geometry", "relations", "supplements"]);
        let group = node.get("text").unwrap();
        assert_eq!(keys(group), ["source", "content"]);
        assert_eq!(group.get("content").and_then(Value::as_str).unwrap().as_ptr(), allocation);
    }

    #[test]
    fn successful_fields_need_a_provider_path_only_for_a_trace() {
        for trace in [false, true] {
            let query = query::collect_values(&fixture(), false, trace).unwrap();
            let row = &query.facts.get("nodes").unwrap().as_seq().unwrap()[0];
            let mut builder = Builder::new("window", row, &query, "capture").unwrap();
            macos::fields(&mut builder);
            // Failed attempts still need an exact path for pending issues.
            assert_eq!(builder.paths.get("AXDescription"), Some(&path(&["description"])));
            assert_eq!(builder.field_sources.get("name"), Some(&text("AXTitle")));
            assert_eq!(builder.paths.contains_key("AXTitle"), trace);
        }
    }

    #[test]
    fn field_index_requests_ordered_values_then_status_only_paths_once() {
        let mut snapshot = normalize(&fixture()).unwrap();
        *snapshot.observation.get_mut("issues").unwrap() = decode_json(br#"[
            {"path":["nodes","window","help"],"state":"error"},
            {"path":["nodes","window","states"],"state":"partial"},
            {"path":["nodes","window","help"],"state":"unsupported"},
            {"path":["nodes","window","relations","children"],"state":"partial"},
            {"path":["nodes","window","name"],"state":"unsupported"}
        ]"#).unwrap();
        let facts = index::build(&snapshot.observation, snapshot.facts.get("observed").unwrap()).unwrap();
        let row = &facts.get("nodes").unwrap().as_seq().unwrap()[0];
        let paths = row.get("fieldPaths").unwrap().as_map().unwrap();
        let names = paths.iter().map(|(name, _)| name.as_str()).collect::<Vec<_>>();
        let mut expected = row.get("values").unwrap().as_map().unwrap().iter()
            .map(|(name, _)| name.as_str()).collect::<Vec<_>>();
        assert!(expected.contains(&"name"));
        expected.extend(["help", "states"]);
        assert_eq!(names, expected);
        assert!(row.get("requestedFields").is_none(), "do not copy the ordered field names into the index");
        let providers = snapshot.query.get("nodes").unwrap().as_seq().unwrap()[0]
            .get("requestedFields").unwrap().as_seq().unwrap();
        assert_eq!(providers, path(&["AXRole", "AXTitle", "AXValue", "AXDescription"]));
    }

    #[test]
    fn field_index_keeps_ordered_issue_references_and_releases_original_details() {
        let mut snapshot = normalize(&fixture()).unwrap();
        let issues = decode_json(br#"[
            {"path":["nodes","window","description"],"state":"unsupported","alternatives":[]},
            {"path":["nodes","child","description"],"state":"error","detail":"unrelated","alternatives":[]},
            {"path":["nodes","window","description"],"state":"error","detail":"denied","alternatives":[]}
        ]"#).unwrap();
        *snapshot.observation.get_mut("issues").unwrap() = issues;
        let facts = index::build(&snapshot.observation, snapshot.facts.get("observed").unwrap()).unwrap();
        let rows = facts.get("nodes").unwrap().as_seq().unwrap();
        let status = rows[0].get("fieldStatus").unwrap().get("description").unwrap();
        let details = crate::render::details::DetailSource::new(
            "macos", "session", "capture", &[], &facts, snapshot.observation.get("issues").unwrap().as_seq().unwrap(),
            [("0", "window"), ("1", "child")],
        ).unwrap().element_source("0").unwrap();
        assert!(details.contains(concat!(
            r#""description" status: {"state":"error","issues":["#,
            r#"{"path":["nodes","window","description"],"state":"unsupported","alternatives":[]},"#,
            r#"{"path":["nodes","window","description"],"state":"error","detail":"denied","alternatives":[]}],"detail":"denied"}"#,
        )), "{details}");
        assert!(!details.contains("issueIndices") && !details.contains("unrelated"));
        assert_eq!(status.get("issueIndices"), Some(&Value::Seq(vec![Value::Int(0), Value::Int(2)])));
        assert!(status.get("issues").is_none());
    }

    #[test]
    fn requested_fields_and_relations_have_one_captured_owner() {
        let snapshot = normalize(&fixture()).unwrap();
        let nodes = snapshot.query.get("nodes").unwrap().as_seq().unwrap();
        assert!(nodes[0].get("requestedFields").unwrap().as_seq().unwrap().contains(&text("AXTitle")));
        assert!(snapshot.query.get("requestedRelations").is_some());
        assert!(snapshot.metadata.get("requested_fields").is_none());
        assert!(snapshot.metadata.get("requested_relations").is_none());
    }

    #[test]
    fn preserves_source_order_and_coverage_from_raw_macos_facts() {
        let snapshot = normalize(&fixture()).unwrap();
        let observation = &snapshot.observation;
        let window = observation.get("nodes").unwrap().get("window").unwrap();
        assert_eq!(window.get("role").and_then(Value::as_str), Some("checkbox"));
        assert_eq!(window.get("states").unwrap().get("checked").and_then(Value::as_str), Some("on"));
        let rows = snapshot.facts.get("nodes").and_then(Value::as_seq).unwrap();
        assert_eq!(rows[0].get("node").and_then(Value::as_str), Some("window"));
        assert_eq!(rows[1].get("observed"), Some(&Value::Bool(false)));
        let statuses = rows[0].get("fieldStatus").unwrap();
        assert_eq!(statuses.get("description").unwrap().get("state").and_then(Value::as_str), Some("unsupported"));
        assert!(snapshot.facts.get("issues").is_none());
        let issues = observation.get("issues").and_then(Value::as_seq).unwrap();
        let expanded = field_status_details(statuses.get("description").unwrap(), issues).unwrap();
        let issue = &expanded.get("issues").and_then(Value::as_seq).unwrap()[0];
        assert!(issues.contains(issue));
        let relations = snapshot.facts.get("relations").and_then(Value::as_seq).unwrap();
        assert_eq!(relations[0].get("targets"), Some(&Value::Seq(vec![text("child")])));
        assert_eq!(relations[0].get("state").and_then(Value::as_str), Some("partial"));
        let raw = snapshot.query.get("nodes").and_then(Value::as_seq).unwrap();
        assert_eq!(raw[0].get("values").unwrap().get("AXTitle").and_then(Value::as_str), Some("Allow"));
        let fields = snapshot.metadata.get("field_sources").unwrap().get("window").unwrap();
        assert_eq!(fields.get("control_value.value").and_then(Value::as_str), Some("AXValue"));
        assert_eq!(fields.get("states.checked").and_then(Value::as_str), Some("AXValue"));
    }

    #[test]
    fn menu_shortcuts_keep_invisible_provider_values_as_diagnostic_evidence() {
        let observation = br#"{
            "kind":"observation","platform":"macos","session":"session","roots":["menu"],
            "read":{"intervalNs":[1000000,2000000],"details":[
                ["observation_id",{"nativeType":"CFString","data":"capture"}],
                ["surface",{"nativeType":"CFString","data":"window"}]
            ]},
            "nodes":[{"id":"menu","source":"macos.ax","kind":"element","nativeType":"AXUIElement","properties":[
                {"key":["macos.ax","AXRole"],"value":{"nativeType":"CFString","data":"AXMenuItem"}},
                {"key":["macos.ax","AXMenuItemCmdChar"],"value":{"nativeType":"CFString","data":"\u200d"}},
                {"key":["macos.ax","AXMenuItemCmdModifiers"],"value":{"nativeType":"CFNumber","data":0}},
                {"key":["macos.ax","AXMenuItemCmdVirtualKey"],"value":{"nativeType":"CFNumber","data":0.0}}
            ]}]
        }"#;
        let snapshot = normalize(&decode_json(observation).unwrap()).unwrap();
        let menu = snapshot.observation.get("nodes").unwrap().get("menu").unwrap();
        assert!(menu.get("shortcuts").is_none());
        let supplements = array(menu.get("supplements").unwrap()).unwrap();
        assert_eq!(supplements.len(), 1);
        assert_eq!(supplements[0].get("key").and_then(Value::as_str),
            Some("provider.macos.shortcut.AXMenuItemCmdChar"));
        assert_eq!(supplements[0].get("value").and_then(Value::as_str), Some("\u{200d}"));
    }

    fn wire_value(native_type: &str, data: Value) -> Value {
        map([("nativeType", text(native_type)), ("data", data)])
    }

    fn nested_keys(count: usize) -> Value {
        (0..count).fold(wire_value("CFString", text("leaf")), |key, _| {
            wire_value("CFDictionary", map([("entries", Value::Seq(vec![Value::Seq(vec![
                key, wire_value("CFNull", Value::Null),
            ])]))]))
        })
    }

    fn wire_property(name: &str, value: Value) -> Value {
        map([("key", Value::Seq(path(&["macos.ax", name]))), ("value", value)])
    }

    fn append_window_properties(raw: &mut Value, more: impl IntoIterator<Item = Value>) {
        let Some(Value::Seq(nodes)) = raw.get_mut("nodes") else { unreachable!() };
        let Some(Value::Seq(properties)) = nodes[0].get_mut("properties") else { unreachable!() };
        properties.extend(more);
    }

    #[test]
    fn numeric_ax_enabled_has_the_same_state_as_a_boolean_and_keeps_raw_origin() {
        for (native, enabled) in [
            (Value::Int(0), Some(false)), (Value::Float(1.0), Some(true)),
            (Value::Int(2), None), (Value::Float(0.5), None),
        ] {
            let mut raw = fixture();
            append_window_properties(&mut raw, [
                wire_property("AXEnabled", wire_value("CFNumber", native.clone())),
                wire_property("AXFocused", wire_value("CFNumber", Value::Int(1))),
            ]);
            let snapshot = normalize(&raw).unwrap();
            let row = snapshot.observation.get("nodes").unwrap().get("window").unwrap();
            let states = row.get("states").unwrap();
            assert_eq!(states.get("enabled").and_then(Value::as_bool), enabled);
            assert!(states.get("focused").is_none());
            let rows = snapshot.query.get("nodes").and_then(Value::as_seq).unwrap();
            assert_eq!(rows[0].get("values").unwrap().get("AXEnabled"), Some(&native));
        }
    }

    #[test]
    fn macos_numeric_ax_selected_keeps_observed_selection_and_raw_origin() {
        for (native, expected) in [(0, Some(false)), (1, Some(true)), (2, None)] {
            let mut raw = fixture();
            append_window_properties(&mut raw, [
                wire_property("AXSelected", wire_value("CFNumber", Value::Int(native))),
            ]);
            let snapshot = normalize(&raw).unwrap();
            let row = snapshot.observation.get("nodes").unwrap().get("window").unwrap();
            let selected = row.get("states").and_then(|states| states.get("selected"));
            assert_eq!(selected.and_then(Value::as_bool), expected);
            let rows = snapshot.query.get("nodes").and_then(Value::as_seq).unwrap();
            assert_eq!(rows[0].get("values").unwrap().get("AXSelected"), Some(&Value::Int(native)));
        }
    }

    #[test]
    fn inline_native_dictionary_keys_normalize_on_small_sdk_worker() {
        std::thread::Builder::new().stack_size(512 * 1024).spawn(|| {
            for (depth, field) in [(66, "AXHelp"), (95, "AXHelp"), (95, "AXValue")] {
                let mut raw = fixture();
                if field == "AXValue" {
                    let Some(Value::Seq(nodes)) = raw.get_mut("nodes") else { unreachable!() };
                    let Some(Value::Seq(properties)) = nodes[0].get_mut("properties") else { unreachable!() };
                    properties.retain(|property| property.get("key") != Some(&Value::Seq(path(&["macos.ax", "AXValue"]))));
                }
                append_window_properties(&mut raw, [wire_property(field, nested_keys(depth))]);
                let Err(FactsError::TypedValueDepth(error)) = normalize(&raw) else {
                    panic!("expected typed normalization to reject the retained value")
                };
                assert_eq!(error.message(), "observation: nodes.window.supplements.0.value: value does not match its declared type");
            }
        }).unwrap().join().unwrap();
    }

    #[test]
    fn typed_value_depth_is_checked_only_where_the_graph_retains_the_value() {
        fn property(name: &str, value: Value) -> Value {
            let mut raw = fixture();
            append_window_properties(&mut raw, [wire_property(name, value)]);
            raw
        }

        let within = property("AXHelp", nested_keys(15));
        let within = normalize(&within).unwrap();
        let window = within.observation.get("nodes").unwrap().get("window").unwrap();
        assert!(array(window.get("supplements").unwrap()).unwrap().iter()
            .any(|supplement| supplement.get("key").and_then(Value::as_str) == Some("provider.macos.AXHelp")));

        let beyond = property("AXHelp", nested_keys(16));
        let mut admitted = false;
        let result = normalize_admitted(&beyond, |_| { admitted = true; Ok(()) }, |error| error);
        let Err(FactsError::TypedValueDepth(error)) = result else { panic!("expected a typed depth error") };
        assert_eq!(error.message(), "observation: nodes.window.supplements.0.value: value does not match its declared type");
        assert!(admitted);

        let mut discarded = property("AXPID", nested_keys(16));
        set(&mut discarded, "metadataValues", Value::Seq(vec![nested_keys(16)]));
        let discarded = normalize(&discarded).unwrap();
        let window = discarded.observation.get("nodes").unwrap().get("window").unwrap();
        assert!(array(window.get("supplements").unwrap()).unwrap().is_empty());
    }

    #[test]
    fn native_failure_matches_geometry_conversion_before_typed_validation() {
        let mut raw = fixture();
        let huge = format!("1{}", "0".repeat(400));
        let point = wire_value("AXValue.CGPoint", map([("fields", Value::Seq(vec![
            Value::Seq(vec![text("x"), wire_value("CFNumber", map([("integer", text(huge))]))]),
            Value::Seq(vec![text("y"), wire_value("CFNumber", Value::Int(0))]),
        ]))]));
        append_window_properties(&mut raw, [
            wire_property("AXHelp", nested_keys(16)),
            wire_property("AXPosition", point),
        ]);
        let Err(error) = normalize(&raw) else { panic!("expected geometry conversion to fail") };
        let failure = error.failure();
        assert_eq!(failure.kind, FactsFailureKind::Overflow);
        assert_eq!(failure.message, "int too large to convert to float");
    }

    #[test]
    fn invalid_issue_detail_precedes_that_issues_alternative_depth() {
        let issue = map([
            ("detail", Value::Bool(false)),
            ("alternatives", Value::Seq(vec![text("deep")])),
        ]);
        let error = validate_issue_types(&[issue], Some((0, 0))).unwrap_err();
        let failure = error.failure();
        assert_eq!(failure.kind, FactsFailureKind::Value);
        assert_eq!(failure.message, "observation: issues.0.detail: value does not match its declared type");
    }

    #[test]
    fn native_selection_range_preserves_the_sum_of_two_cfindex_integers() {
        let mut raw = fixture();
        let start = i64::MAX - 9;
        let length = 20;
        let fields = [("location", start), ("length", length)].into_iter().map(|(name, value)| {
            Value::Seq(vec![text(name), wire_value("CFIndex", map([("integer", text(value.to_string()))]))])
        });
        let range = wire_value("AXValue.CFRange", map([("fields", Value::Seq(fields.collect()))]));
        append_window_properties(&mut raw, [wire_property("AXSelectedTextRange", range)]);
        let snapshot = normalize(&raw).unwrap();
        let node = snapshot.observation.get("nodes").unwrap().get("window").unwrap();
        let spans = array(node.get("text").unwrap().get("selections").unwrap()).unwrap();
        assert_eq!(spans[0].get("start"), Some(&Value::Int(start)));
        assert_eq!(spans[0].get("end"), Some(&Value::BigInt("9223372036854775818".to_owned())));
        assert_eq!(spans[0].get("collapsed"), Some(&Value::Bool(false)));
    }

    #[test]
    fn typed_depth_error_visits_earlier_nodes_after_relation_supplements_are_complete() {
        let mut raw = fixture();
        let Some(Value::Seq(nodes)) = raw.get_mut("nodes") else { unreachable!() };
        let Some(Value::Seq(properties)) = nodes[0].get_mut("properties") else { unreachable!() };
        properties.push(wire_property("AXPlain", wire_value("CFString", text("prior"))));
        let mut relation = wire_property("AXVisibleRows", wire_value("CFArray", map([
            ("items", Value::Seq(Vec::new())),
        ])));
        let details = [
            ("relation", wire_value("CFBoolean", Value::Bool(true))),
            ("state", wire_value("CFString", text("complete"))),
            ("certainty", wire_value("CFString", text("confirmed"))),
            ("detail", nested_keys(16)),
        ];
        set(&mut relation, "read", map([
            ("complete", Value::Bool(true)),
            ("details", Value::Seq(details.into_iter()
                .map(|(key, value)| Value::Seq(vec![text(key), value])).collect())),
        ]));
        properties.push(relation);
        set(&mut nodes[1], "properties", Value::Seq(vec![
            wire_property("AXRole", wire_value("CFString", text("AXButton"))),
            wire_property("AXHelp", nested_keys(16)),
        ]));
        let Err(FactsError::TypedValueDepth(error)) = normalize(&raw) else { panic!("expected a typed depth error") };
        assert_eq!(error.message(), "observation: nodes.window.supplements.1.value: value does not match its declared type");
    }

    #[test]
    fn typed_depth_alternative_uses_the_normalized_issue_and_value_ordinals() {
        let raw = fixture();
        let query = query::collect(&raw).unwrap();
        let row = &array(query.facts.get("nodes").unwrap()).unwrap()[0];
        let mut builder = Builder::new("window", row, &query, "capture").unwrap();
        let deep = (0..46).fold(text("leaf"), |item, _| Value::Seq(vec![item]));
        builder.put("AXBefore", &["control_value", "value"], text("safe"), any);
        builder.put("AXAfter", &["control_value", "value"], deep, any);
        let mut issues = vec![map([("path", Value::Seq(Vec::new())), ("state", text("partial"))])];
        let mut first = None;
        builder.drain_issues(&mut issues, &mut Vec::new(), &mut first);
        let (issue, index) = first.unwrap();
        let error = TypedValueDepth::Alternative { issue, index };
        assert_eq!(error.message(), "observation: issues.1.alternatives.1: value does not match its declared type");
    }

    #[test]
    fn issue_diagnostics_preserve_typed_origin_and_original_issue_ordinal() {
        use crate::render::details::DetailSource;

        let raw = fixture();
        let query = query::collect(&raw).unwrap();
        let row = &array(query.facts.get("nodes").unwrap()).unwrap()[0];
        let mut builder = Builder::new("window", row, &query, "capture").unwrap();
        let value = Extra::Sequence(vec![
            Extra::Element("child".to_owned()),
            Extra::Date("2001-01-01T00:00:00+00:00".to_owned()),
            Extra::Scalar(Value::Float(-0.0)),
            Extra::Scalar(Value::Float(f64::INFINITY)),
            Extra::Record(vec![("$type".to_owned(), Extra::Scalar(text("ordinary provider key")))]),
        ]);
        let typed = value.typed_diagnostic_value();
        builder.issue(&path(&["text", "content"]), "partial", None, Some(map([
            ("token", text("text-reference")), ("kind", text("text")), ("consistency", text("captured")),
            ("unit", text("utf16_code_unit")), ("total", Value::BigInt("18446744073709551616".to_owned())),
            ("delivered", Value::Seq(vec![Value::Int(0), Value::Int(2)])),
        ])), Vec::new());
        builder.put_with_typed_origin("AXAllowedValues", &["numeric_value", "allowed_values"], value.into_value(), any, typed);
        builder.put("AXOther", &["numeric_value", "allowed_values"], Value::Int(9_007_199_254_740_992), any);
        let mut issues = vec![map([("path", Value::Seq(Vec::new())), ("state", text("partial"))])];
        let mut alternatives = Vec::new();
        builder.drain_issues(&mut issues, &mut alternatives, &mut None);
        let alternatives = Value::Map(alternatives);
        assert!(alternatives.get("1").is_none());
        assert_eq!(issues[2].get("diagnostic_alternatives"), None);
        let captured = normalize(&raw).unwrap();
        let detail = DetailSource::new("macos", "session", "capture", &[], &captured.facts, &issues,
            [("0", "window"), ("1", "child")]).unwrap().with_typed_alternatives(Some(&alternatives));
        let (all, records) = detail.read_issues(None).unwrap();
        let (_, scoped) = detail.read_issues(Some("window")).unwrap();
        assert_eq!(scoped, records);
        assert!(all.contains(r#""total":{"$type":"integer","value":"18446744073709551616"}"#));
        assert!(all.contains(concat!(
            r#""alternatives":[[{"$type":"element","node":"child"},{"$type":"datetime","value":"2001-01-01T00:00:00+00:00"},"#,
            r#"{"$type":"float","value":"-0"},{"$type":"float","value":"inf"},{"$type":"map","entries":[["$type","ordinary provider key"]]}],"#,
            r#"{"$type":"integer","value":"9007199254740992"}]"#,
        )));
    }
}
