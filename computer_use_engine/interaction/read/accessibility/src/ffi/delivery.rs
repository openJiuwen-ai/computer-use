// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Opaque terminal renders and detached comparison baselines.

pub(super) mod evidence;

use std::{collections::{HashMap, HashSet}, sync::Arc};

use pyo3::{
    exceptions::PyValueError,
    prelude::*,
    types::{PyDict, PyString, PyTuple},
};

use super::{compact_error, value_from_py, value_to_py};
use crate::{
    compact::{CompactSnapshot, ViewportNote},
    delivery_budget::DeliveryBudget,
    diff::{
        self, Bindings, ComparisonNode, ComparisonTree, ContextNode, Coverage, CurrentTree, DeltaPlan, DisplayOptions,
        visible::SharedRecord, DisplayRoot, Invocation, Mode, ReceiverEnablement,
    },
    geometry::ViewportKind,
    legacy::LegacySnapshot,
    publication::view::title_evidence,
    render::{self, text::{json, JsonFormat}, RenderedPart, RenderedSnapshot, SharedField},
    value::Value,
    wire,
};

#[pyclass(frozen, module = "computer_use.interaction.read.accessibility._ax_read")]
pub(super) struct NativeCurrent(CurrentTree);

#[pyclass(frozen, module = "computer_use.interaction.read.accessibility._ax_read")]
struct NativeBaseline(Arc<ComparisonTree>);

#[pyclass(frozen, module = "computer_use.interaction.read.accessibility._ax_read")]
struct NativeDelta(DeltaPlan);

#[pyclass(frozen, module = "computer_use.interaction.read.accessibility._ax_read")]
#[derive(Clone)]
pub(super) struct NativeRendered {
    body: Arc<RenderedSnapshot>,
    title: Option<(String, String, String)>,
}

pub(super) fn comparison(
    compact: &CompactSnapshot, scope: Vec<Option<String>>, indent: i64, details: bool, budget: &mut DeliveryBudget<'_>,
) -> PyResult<NativeCurrent> {
    let options = DisplayOptions { compact: true, public_api: true, details };
    comparison_result(compact.comparison(scope, options, indent, budget))
}

pub(super) fn public_comparison(compact: &CompactSnapshot, scope: diff::Scope, indent: i64,
    rendered: &NativeRendered, used_note_lines: usize, budget: &mut DeliveryBudget<'_>) -> PyResult<NativeCurrent> {
    comparison_result(compact.delivered_comparison(scope, indent, &rendered.body, used_note_lines, budget))
}

fn comparison_result(result: Result<CurrentTree, diff::InvalidPreparedComparison>) -> PyResult<NativeCurrent> {
    result.map(NativeCurrent).map_err(|error| PyValueError::new_err(format!("Native read comparison: {error:?}")))
}

pub(super) fn legacy_model_comparison(
    snapshot: &LegacySnapshot, scope: diff::Scope, indent: i64, rendered: &NativeRendered,
    used_note_lines: usize, budget: &mut DeliveryBudget<'_>,
) -> PyResult<NativeCurrent> {
    if rendered.body.parts.iter().any(|p| matches!(p, RenderedPart::Section(s) if s.refresh)) {
        let options = DisplayOptions { compact: snapshot.options().compact, public_api: snapshot.options().public_api, details: false };
        return legacy_comparison(snapshot, scope, indent, options, budget);
    }
    comparison_result(diff::visible::prepare(snapshot.prepared_capture(), scope, indent, &rendered.body, used_note_lines, budget))
}

pub(super) fn legacy_comparison(
    snapshot: &LegacySnapshot, scope: Vec<Option<String>>, indent: i64, options: DisplayOptions,
    budget: &mut DeliveryBudget<'_>,
) -> PyResult<NativeCurrent> {
    comparison_result(snapshot.comparison(scope, options, indent, budget))
}

pub(super) fn legacy_render(snapshot: &LegacySnapshot, details: bool, budget: &mut DeliveryBudget<'_>) -> PyResult<NativeRendered> {
    let body = snapshot.render(details, budget).map_err(legacy_error)?;
    Ok(NativeRendered { body: body.into(), title: None })
}

pub(super) fn legacy_inline_child_refs(snapshot: &LegacySnapshot) -> PyResult<Vec<&str>> {
    snapshot.inline_child_refs().map_err(legacy_error)
}

fn legacy_error(error: render::TextError) -> PyErr {
    PyValueError::new_err(format!("Native read presentation: {error:?}"))
}

pub(super) fn render(compact: &CompactSnapshot, details: bool, budget: &mut DeliveryBudget<'_>) -> PyResult<NativeRendered> {
    let mut presentation = compact.render(budget).map_err(compact_error)?;
    if details {
        compact.render_details(&mut presentation).map_err(compact_error)?;
    }
    let title = match compact.roots.as_slice() {
        [branch] if !presentation.body.parts.iter().any(|part|
            matches!(part, RenderedPart::Section(section) if section.refresh)
        ) => branch.projected().and_then(|root| title_evidence(compact.prepared_capture(), root, &presentation.body)),
        _ => None,
    }.map(|(reference, token, name)| (reference.to_owned(), token.to_owned(), name.to_owned()));
    Ok(NativeRendered { body: presentation.body.into(), title })
}

pub(super) fn inline_child_refs(compact: &CompactSnapshot) -> PyResult<Vec<&str>> {
    let mut refs = Vec::new();
    for root in compact.projected_roots() {
        let visible = root.projection.visible_order()
            .map_err(|error| PyValueError::new_err(format!("Native read continuation coverage: {error:?}")))?;
        for id in visible {
            let node = root.projection.node(id)
                .ok_or_else(|| PyValueError::new_err("Native read projection omitted a visible node"))?;
            let Some(role) = node.field("role") else { continue };
            let count = node.field("childCount").and_then(Value::as_i64).unwrap_or_default();
            let read = node.field("childrenRead").and_then(Value::as_i64).unwrap_or(node.native_children.len() as i64);
            let start = node.field("childrenStart");
            let empty_menu = role.as_str() == Some("menuBarItem") && node.children.is_empty()
                && start.and_then(Value::as_i64) == Some(0)
                && node.field("childrenEnd").and_then(Value::as_i64) == Some(0) && count > 0;
            let partial = node.field("partialReason").is_some_and(|value| !matches!(value, Value::Null)) || read < count;
            if empty_menu || (partial && start.is_some() && node.field("nextChildOffset").is_some()) {
                refs.push(node.reference.as_str());
            }
        }
    }
    refs.sort_unstable();
    Ok(refs)
}

#[pymethods]
impl NativeCurrent {
    fn note_lines(&self) -> usize {
        if self.0.comparison.visible_lines.is_some() { self.0.comparison.model_notes.len() } else { 0 }
    }

    fn baseline(&self) -> NativeBaseline {
        NativeBaseline(Arc::clone(&self.0.comparison))
    }
}

fn text(value: &str) -> Value { Value::text(value.to_owned()) }
fn optional(value: &Option<String>) -> Value { value.as_deref().map_or(Value::Null, text) }
fn map<const N: usize>(fields: [(&str, Value); N]) -> Value {
    Value::Map(fields.into_iter().map(|(key, value)| (key.to_owned(), value)).collect())
}

fn viewport_note_parts(note: &ViewportNote) -> impl Iterator<Item = &str> {
    let kind = match note.kind {
        ViewportKind::Window => "window",
        ViewportKind::ScrollArea => "scroll_area",
    };
    [note.owner.as_str(), kind, &note.outside, &note.intersecting_edge, &note.unknown].into_iter()
        .chain((!note.page_text.is_empty()).then_some(note.page_text.as_str()))
}

fn tree_data(tree: &ComparisonTree) -> Value {
    // One byte per report per node in the detached baseline, in display
    // order. This evidence is never part of the displayed observation.
    let mut enablement = String::with_capacity(tree.nodes.len());
    let mut invocations = String::with_capacity(tree.nodes.len());
    let nodes = tree.nodes.iter().map(|node| {
        invocations.push(node.implicit_invocation.map_or('.', Invocation::encode));
        enablement.push(match node.receiver_enablement {
            Some(ReceiverEnablement::Enabled) => '1',
            Some(ReceiverEnablement::Unreported) => '?',
            Some(ReceiverEnablement::Explicit) => '*',
            None => '.',
        });
        let mut fields = vec![
            ("ref".to_owned(), text(&node.reference)),
            ("parent".to_owned(), optional(&node.parent)),
            ("depth".to_owned(), Value::Int(node.depth)),
            ("signature".to_owned(), text(&node.signature)),
            ("content".to_owned(), text(&node.content)),
        ];
        if let Some(coverage) = &node.coverage {
            fields.push(("coverage".to_owned(), text(coverage)));
        }
        if let Some(complete) = node.action_catalogue_complete {
            fields.push(("action_catalogue_complete".to_owned(), Value::Bool(complete)));
        }
        Value::Map(fields)
    }).collect();
    let mut contexts: Vec<_> = tree.root_contexts.iter().collect();
    contexts.sort_unstable_by_key(|(key, _)| *key);
    let contexts = contexts.into_iter().map(|(key, rows)| Value::Seq(vec![
        text(key), Value::Seq(rows.iter().map(|(owner, kind)| Value::Seq(vec![text(owner), text(kind)])).collect()),
    ])).collect();
    let mut versions: Vec<_> = tree.versions.iter().collect();
    versions.sort_unstable_by_key(|(key, _)| *key);
    let versions = versions.into_iter().map(|(key, version)| Value::Seq(vec![text(key), optional(version)])).collect();
    let mut reading_predecessors: Vec<_> = tree.reading_predecessors.iter().collect();
    reading_predecessors.sort_unstable_by_key(|(key, _)| *key);
    let reading_predecessors = reading_predecessors.into_iter().map(|(key, version)| Value::Seq(vec![text(key), optional(version)])).collect();
    let mut orders: Vec<_> = tree.layout_orders.iter().collect();
    orders.sort_unstable_by_key(|(owner, _)| *owner);
    let orders = orders.into_iter().map(|(owner, refs)| Value::Seq(vec![
        text(owner), Value::Seq(refs.iter().map(|reference| text(reference)).collect()),
    ])).collect();
    let mut columns: Vec<_> = tree.viewport_columns.iter().collect();
    columns.sort_unstable_by_key(|(owner, _)| *owner);
    let columns = columns.into_iter().map(|(owner, detail)| Value::Seq(vec![text(owner), text(detail)])).collect();
    let mut notes: Vec<_> = tree.viewport_notes.iter().collect();
    notes.sort_unstable_by_key(|(root, _)| *root);
    let notes = notes.into_iter().map(|(root, notes)| Value::Seq(vec![
        text(root), Value::Seq(notes.iter().map(|note| {
            Value::Seq(viewport_note_parts(note).map(text).collect())
        }).collect()),
    ])).collect();
    map([
        ("scope", Value::Seq(tree.scope.iter().map(optional).collect())),
        ("nodes", Value::Seq(nodes)),
        ("receiver_enablement", Value::text(enablement)),
        ("implicit_invocation", Value::text(invocations)),
        ("details", Value::Bool(tree.options.details)),
        ("compact", Value::Bool(tree.options.compact)),
        ("public_api", Value::Bool(tree.options.public_api)),
        ("root_contexts", Value::Seq(contexts)),
        ("versions", Value::Seq(versions)),
        ("layout_orders", Value::Seq(orders)),
        ("reading_predecessors", Value::Seq(reading_predecessors)),
        ("viewport_columns", Value::Seq(columns)),
        ("viewport_notes", Value::Seq(notes)),
        ("model_notes", Value::Seq(tree.model_notes.iter().map(|(key, line)| Value::Seq(vec![text(key), text(line)])).collect())),
        ("visible_lines", tree.visible_lines.as_ref().map_or(Value::Null, |lines| Value::Seq(lines.iter().map(|s| text(s)).collect()))),
        ("local_status", Value::Seq(tree.local_status.iter().map(|id| text(id)).collect())),
        ("shared", Value::Seq(tree.shared.iter().map(|record| Value::Seq(vec![
            Value::Int(record.line as i64), text(&record.field.label),
            Value::Seq(record.field.members.iter().map(|id| text(id)).collect()), text(&record.signature),
        ])).collect())),
        ("failed", Value::Bool(tree.failed)),
    ])
}

fn string_size(text: &str) -> usize {
    2 + text.bytes().map(|byte| match byte {
        b'\\' | b'"' | b'\x08' | b'\x0c' | b'\n' | b'\r' | b'\t' => 2,
        0..=31 => 6,
        _ => 1,
    }).sum::<usize>()
}

fn optional_size(text: &Option<String>) -> usize { text.as_deref().map_or(4, string_size) }

fn sequence_size(count: usize, items: impl Iterator<Item = usize>) -> usize {
    2 + count.saturating_sub(1) + items.sum::<usize>()
}

fn tree_size(tree: &ComparisonTree) -> usize {
    let scope = sequence_size(tree.scope.len(), tree.scope.iter().map(optional_size));
    let nodes = sequence_size(tree.nodes.len(), tree.nodes.iter().map(|node| {
        r#"{"ref":,"parent":,"depth":,"signature":,"content":}"#.len()
            + string_size(&node.reference) + optional_size(&node.parent) + node.depth.to_string().len()
            + string_size(&node.signature) + string_size(&node.content)
            + node.coverage.as_deref().map_or(0, |coverage| r#","coverage":"#.len() + string_size(coverage))
            + node.action_catalogue_complete.map_or(0, |complete| {
                r#","action_catalogue_complete":"#.len() + if complete { 4 } else { 5 }
            })
    }));
    let contexts = sequence_size(tree.root_contexts.len(), tree.root_contexts.iter().map(|(key, rows)| {
        3 + string_size(key) + sequence_size(rows.len(), rows.iter().map(|(owner, kind)| {
            3 + string_size(owner) + string_size(kind)
        }))
    }));
    let versions = sequence_size(tree.versions.len(), tree.versions.iter().map(|(key, version)| {
        3 + string_size(key) + optional_size(version)
    }));
    let reading_predecessors = sequence_size(tree.reading_predecessors.len(), tree.reading_predecessors.iter().map(|(key, version)| {
        3 + string_size(key) + optional_size(version)
    }));
    let orders = sequence_size(tree.layout_orders.len(), tree.layout_orders.iter().map(|(owner, refs)| {
        3 + string_size(owner) + sequence_size(refs.len(), refs.iter().map(|reference| string_size(reference)))
    }));
    let columns = sequence_size(tree.viewport_columns.len(), tree.viewport_columns.iter().map(|(owner, detail)| {
        3 + string_size(owner) + string_size(detail)
    }));
    let notes = sequence_size(tree.viewport_notes.len(), tree.viewport_notes.iter().map(|(root, notes)| {
        3 + string_size(root) + sequence_size(notes.len(), notes.iter().map(|note| {
            sequence_size(5 + usize::from(!note.page_text.is_empty()), viewport_note_parts(note).map(string_size))
        }))
    }));
    r#"{"scope":,"nodes":,"details":,"compact":,"public_api":,"root_contexts":,"versions":,"layout_orders":,"reading_predecessors":,"viewport_columns":,"viewport_notes":,"model_notes":,"visible_lines":,"local_status":,"shared":,"failed":}"#.len()
        + tree.visible_lines.as_ref().map_or(4, |lines| sequence_size(lines.len(), lines.iter().map(|s| string_size(s))))
        + sequence_size(tree.local_status.len(), tree.local_status.iter().map(|id| string_size(id)))
        + sequence_size(tree.shared.len(), tree.shared.iter().map(|record| {
            let field = &record.field;
            5 + record.line.to_string().len() + string_size(&field.label) + string_size(&record.signature)
                + sequence_size(field.members.len(), field.members.iter().map(|id| string_size(id)))
        }))
        + r#","receiver_enablement":"""#.len() + tree.nodes.len()
        + r#","implicit_invocation":"""#.len() + tree.nodes.len()
        + scope + nodes + contexts + versions + orders + reading_predecessors + columns + notes
        + sequence_size(tree.model_notes.len(), tree.model_notes.iter().map(|(key, line)| 3 + string_size(key) + string_size(line)))
        + [tree.options.details, tree.options.compact, tree.options.public_api, tree.failed].iter()
            .map(|flag| if *flag { 4 } else { 5 }).sum::<usize>()
}

#[pymethods]
impl NativeBaseline {
    fn to_data(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        value_to_py(py, &tree_data(&self.0))
    }

    fn estimated_bytes(&self) -> usize {
        tree_size(&self.0)
    }

    fn to_spill(&self, py: Python<'_>) -> PyResult<String> {
        py.detach(|| json(&tree_data(&self.0), JsonFormat::Plain))
            .map_err(|error| PyValueError::new_err(format!("Native read baseline serialization: {error:?}")))
    }

    fn scope(&self) -> &[Option<String>] { &self.0.scope }
}

fn required<'py>(record: &Bound<'py, PyDict>, key: &'static str) -> PyResult<Bound<'py, PyAny>> {
    record.get_item(key)?.ok_or_else(|| PyValueError::new_err(format!("Missing native read comparison field {key}")))
}

type BaselineResult<T> = Result<T, &'static str>;

fn field<'a>(value: &'a Value, name: &'static str) -> BaselineResult<&'a Value> {
    value.get(name).ok_or(name)
}

fn sequence(value: &Value) -> BaselineResult<&[Value]> {
    value.as_seq().ok_or("expected a sequence")
}

fn string(value: &Value) -> BaselineResult<String> {
    value.as_str().map(str::to_owned).ok_or("expected text")
}

fn optional_string(value: &Value) -> BaselineResult<Option<String>> {
    match value {
        Value::Null => Ok(None),
        value => string(value).map(Some),
    }
}

fn pair(value: &Value) -> BaselineResult<(&Value, &Value)> {
    match sequence(value)? {
        [first, second] => Ok((first, second)),
        _ => Err("expected a pair"),
    }
}

fn viewport_note(value: &Value) -> BaselineResult<ViewportNote> {
    let [owner, kind, outside, intersecting_edge, unknown, tail @ ..] = sequence(value)? else {
        return Err("viewport note");
    };
    let page_text = match tail {
        [] => String::new(),
        [entry] => string(entry)?,
        _ => return Err("viewport note"),
    };
    let kind = match kind.as_str() {
        Some("window") => ViewportKind::Window,
        Some("scroll_area") => ViewportKind::ScrollArea,
        _ => return Err("viewport kind"),
    };
    Ok(ViewportNote {
        owner: string(owner)?, kind, outside: string(outside)?,
        intersecting_edge: string(intersecting_edge)?, unknown: string(unknown)?, page_text,
    })
}

fn tree_from_value(record: &Value) -> BaselineResult<ComparisonTree> {
    let rows = sequence(field(record, "nodes")?)?;
    let enablement = match record.get("receiver_enablement") {
        None => None,
        Some(raw) => Some(raw.as_str().filter(|s| s.len() == rows.len()).ok_or("receiver_enablement")?.as_bytes()),
    };
    let invocations = match record.get("implicit_invocation") {
        None => None,
        Some(raw) => Some(raw.as_str().filter(|s| s.len() == rows.len()).ok_or("implicit_invocation")?.as_bytes()),
    };
    let nodes = rows.iter().enumerate().map(|(index, row)| {
        Ok(ComparisonNode {
            reference: string(field(row, "ref")?)?,
            parent: optional_string(field(row, "parent")?)?,
            depth: field(row, "depth")?.as_i64().ok_or("depth")?,
            signature: string(field(row, "signature")?)?,
            content: string(field(row, "content")?)?,
            coverage: row.get("coverage").map(optional_string).transpose()?.flatten(),
            implicit_invocation: match invocations.map(|reports| reports[index]) {
                None | Some(b'.') => None,
                Some(code) => Some(Invocation::decode(code).ok_or("implicit_invocation")?),
            },
            receiver_enablement: match enablement.map(|reports| reports[index]) {
                Some(b'1') => Some(ReceiverEnablement::Enabled),
                Some(b'?') => Some(ReceiverEnablement::Unreported),
                Some(b'*') => Some(ReceiverEnablement::Explicit),
                Some(b'.') | None => None,
                _ => return Err("receiver_enablement"),
            },
            action_catalogue_complete: row.get("action_catalogue_complete")
                .map(|value| value.as_bool().ok_or("action_catalogue_complete")).transpose()?,
        })
    }).collect::<BaselineResult<_>>()?;
    let root_contexts = sequence(field(record, "root_contexts")?)?.iter().map(|row| {
        let (reference, contexts) = pair(row)?;
        let contexts = sequence(contexts)?.iter().map(|entry| {
            let (owner, kind) = pair(entry)?;
            Ok((string(owner)?, string(kind)?))
        }).collect::<BaselineResult<_>>()?;
        Ok((string(reference)?, contexts))
    }).collect::<BaselineResult<_>>()?;
    let versions = sequence(field(record, "versions")?)?.iter().map(|row| {
        let (reference, version) = pair(row)?;
        Ok((string(reference)?, optional_string(version)?))
    }).collect::<BaselineResult<_>>()?;
    let layout_orders = record.get("layout_orders").map(sequence).transpose()?.unwrap_or_default()
        .iter().map(|row| {
            let (owner, refs) = pair(row)?;
            let refs = sequence(refs)?.iter().map(string).collect::<BaselineResult<_>>()?;
            Ok((string(owner)?, refs))
        }).collect::<BaselineResult<_>>()?;
    let viewport_columns = record.get("viewport_columns").map(sequence).transpose()?.unwrap_or_default()
        .iter().map(|row| {
            let (owner, detail) = pair(row)?;
            Ok((string(owner)?, string(detail)?))
        }).collect::<BaselineResult<_>>()?;
    let viewport_notes = record.get("viewport_notes").map(sequence).transpose()?.unwrap_or_default()
        .iter().map(|row| {
            let (root, notes) = pair(row)?;
            let notes = sequence(notes)?.iter().map(viewport_note).collect::<BaselineResult<_>>()?;
            Ok((string(root)?, notes))
        }).collect::<BaselineResult<_>>()?;
    let flag = |name| field(record, name)?.as_bool().ok_or(name);
    Ok(ComparisonTree {
        scope: sequence(field(record, "scope")?)?.iter().map(optional_string).collect::<BaselineResult<_>>()?,
        nodes,
        options: DisplayOptions {
            compact: flag("compact")?,
            public_api: flag("public_api")?,
            details: flag("details")?,
        },
        root_contexts,
        reading_predecessors: record.get("reading_predecessors").map(sequence).transpose()?.unwrap_or_default()
            .iter().map(|row| {
                let (reference, previous) = pair(row)?;
                Ok((string(reference)?, optional_string(previous)?))
            }).collect::<BaselineResult<_>>()?,
        versions,
        layout_orders,
        viewport_columns,
        viewport_notes,
        model_notes: Arc::new(record.get("model_notes").map(sequence).transpose()?.unwrap_or_default().iter().map(|row| {
            let (key, line) = pair(row)?;
            Ok((string(key)?, string(line)?))
        }).collect::<BaselineResult<_>>()?),
        visible_lines: match record.get("visible_lines") { None | Some(Value::Null) => None, Some(lines) => Some(sequence(lines)?.iter().map(string).collect::<BaselineResult<_>>()?) },
        local_status: record.get("local_status").map(sequence).transpose()?.unwrap_or_default()
            .iter().map(string).collect::<BaselineResult<_>>()?,
        shared: record.get("shared").map(sequence).transpose()?.unwrap_or_default().iter().map(|row| {
            let [line, label, members, signature] = sequence(row)? else { return Err("shared field"); };
            Ok(SharedRecord {
                line: line.as_i64().and_then(|n| n.try_into().ok()).ok_or("shared field index")?,
                field: SharedField {
                    label: string(label)?,
                    members: sequence(members)?.iter().map(string).collect::<BaselineResult<_>>()?,
                },
                signature: string(signature)?,
            })
        }).collect::<BaselineResult<_>>()?,
        failed: flag("failed")?,
    })
}

fn baseline_error(error: &'static str) -> PyErr {
    PyValueError::new_err(format!("Invalid native read baseline: {error}"))
}

#[pyfunction]
fn restore_read_baseline(py: Python<'_>, serialized: &str) -> PyResult<NativeBaseline> {
    py.detach(|| {
        let record = wire::decode_json(serialized.as_bytes())
            .map_err(|error| PyValueError::new_err(format!("Native read baseline decoding: {error:?}")))?;
        tree_from_value(&record).map(|tree| NativeBaseline(Arc::new(tree))).map_err(baseline_error)
    })
}

fn read_tree(record: &Bound<'_, PyDict>) -> PyResult<ComparisonTree> {
    tree_from_value(&value_from_py(record.as_any())?).map_err(baseline_error)
}

fn read_current(record: &Bound<'_, PyDict>) -> PyResult<CurrentTree> {
    let comparison = read_tree(required(record, "comparison")?.cast::<PyDict>()?)?;
    let context = required(record, "context")?.try_iter()?.map(|row| {
        let (_partial, anonymous_group_or_cell, static_text_or_heading, label_targets, context_refs, related) =
            row?.extract::<(bool, bool, bool, Vec<String>, Vec<String>, Vec<String>)>()?;
        Ok(ContextNode { anonymous_group_or_cell, static_text_or_heading, label_targets, context_refs, related })
    }).collect::<PyResult<_>>()?;
    let roots = required(record, "roots")?.try_iter()?.map(|row| {
        let (reference, members) = row?.extract()?;
        Ok(DisplayRoot { reference, members })
    }).collect::<PyResult<_>>()?;
    Ok(CurrentTree { comparison: comparison.into(), context, roots, ..Default::default() })
}

enum ComparisonInput<'py> {
    Native(PyRef<'py, NativeBaseline>),
    Serialized(ComparisonTree),
}

impl ComparisonInput<'_> {
    fn tree(&self) -> &ComparisonTree {
        match self {
            Self::Native(handle) => &handle.0,
            Self::Serialized(tree) => tree,
        }
    }
}

enum CurrentInput<'py> {
    Native(PyRef<'py, NativeCurrent>),
    Host(CurrentTree),
}

impl CurrentInput<'_> {
    fn tree(&self) -> &CurrentTree {
        match self {
            Self::Native(handle) => &handle.0,
            Self::Host(tree) => tree,
        }
    }
}

type CoverageInput = (HashMap<String, Option<String>>, Vec<String>);

fn read_coverage((parents, complete): CoverageInput) -> Coverage {
    Coverage { parents, complete: complete.into_iter().collect() }
}

#[pyfunction]
#[pyo3(signature = (before, after, previous_refs, current_refs, not_observed, *, coverage=None))]
fn plan_read_document_diff(
    py: Python<'_>, before: &Bound<'_, PyTuple>, after: &Bound<'_, PyTuple>,
    previous_refs: Bindings, current_refs: Bindings,
    not_observed: Vec<String>,
    coverage: Option<(Option<CoverageInput>, Option<CoverageInput>)>,
) -> PyResult<NativeDelta> {
    let before = before.iter().map(|item| {
        if let Ok(handle) = item.extract::<PyRef<'_, NativeBaseline>>() {
            Ok(ComparisonInput::Native(handle))
        } else {
            read_tree(item.cast::<PyDict>()?).map(ComparisonInput::Serialized)
        }
    }).collect::<PyResult<Vec<_>>>()?;
    let after = after.iter().map(|item| {
        if let Ok(handle) = item.extract::<PyRef<'_, NativeCurrent>>() {
            Ok(CurrentInput::Native(handle))
        } else {
            read_current(item.cast::<PyDict>()?).map(CurrentInput::Host)
        }
    }).collect::<PyResult<Vec<_>>>()?;
    let before = before.iter().map(ComparisonInput::tree).collect::<Vec<_>>();
    let after = after.iter().map(CurrentInput::tree).collect::<Vec<_>>();
    py.detach(|| {
        let mut not_observed = not_observed.into_iter().collect::<HashSet<_>>();
        if let Some((previous, current)) = coverage {
            let previous = previous.map(read_coverage);
            let current = current.map(read_coverage);
            not_observed.extend(diff::unconfirmed_missing(
                &previous_refs, &current_refs, previous.as_ref(), current.as_ref(),
            ));
        }
        diff::plan_document_diff_trees(&before, &after, &previous_refs, &current_refs, &not_observed)
    }).map(NativeDelta).map_err(|error| PyValueError::new_err(format!("Native read diff context: {error:?}")))
}

#[pyfunction]
#[pyo3(signature = (previous, current, ignored, previous_coverage, current_coverage))]
fn has_unconfirmed_read_missing(
    py: Python<'_>, previous: Vec<String>, current: Vec<String>, ignored: Vec<String>,
    previous_coverage: Option<CoverageInput>, current_coverage: Option<CoverageInput>,
) -> bool {
    py.detach(|| {
        let current = current.into_iter().collect::<HashSet<_>>();
        let ignored = ignored.into_iter().collect::<HashSet<_>>();
        let previous_coverage = previous_coverage.map(read_coverage);
        let current_coverage = current_coverage.map(read_coverage);
        previous.iter().any(|reference| {
            !current.contains(reference) && !ignored.contains(reference)
                && !diff::confirms_removal(previous_coverage.as_ref(), current_coverage.as_ref(), reference)
        })
    })
}

type TreeData<'a> = (Vec<(&'a str, char)>, &'a [String], Vec<&'a str>, Vec<&'a str>);

#[pymethods]
impl NativeDelta {
    #[getter]
    fn mode(&self) -> &'static str {
        match self.0.mode {
            Mode::Full => "full",
            Mode::Diff => "diff",
            Mode::Unchanged => "unchanged",
        }
    }

    #[getter]
    fn reason(&self) -> &'static str { self.0.reason.as_str() }

    fn not_observed(&self) -> Vec<&str> {
        self.0.not_observed.iter().map(String::as_str).collect()
    }

    fn retained(&self) -> Vec<&str> {
        self.0.retained.iter().map(String::as_str).collect()
    }

    fn summaries(&self) -> Vec<Option<(usize, usize, usize)>> {
        self.0.trees.iter().map(|tree| tree.as_ref().map(|tree| {
            let changed = if let Some(hunks) = &tree.hunks {
                hunks.iter().map(|h| h.current.len().max(h.previous.len())).sum::<usize>()
                    + tree.renumbered.len() + tree.note_changes.len() + tree.changes().len()
            } else { tree.changes().len() };
            (changed, tree.missing.len(), tree.context.len())
        })).collect()
    }

    fn tree(&self, index: usize) -> Option<TreeData<'_>> {
        let tree = self.0.trees.get(index)?.as_ref()?;
        Some((
            tree.changes().iter().map(|(reference, change)| (reference.as_str(), change.marker())).collect(),
            &tree.missing,
            tree.context.iter().map(String::as_str).collect(),
            tree.expanded.iter().map(String::as_str).collect(),
        ))
    }
}

#[pymethods]
impl NativeRendered {
    fn text(&self) -> String { self.body.text() }

    /// In a multi-root capture only the first section is the requested subtree.
    /// A lone root keeps the same visible notes and budget as the document.
    fn contains_subtree_text(&self, literal: &Bound<'_, PyString>) -> bool {
        let Ok(literal) = literal.to_str() else { return false };
        match self.body.parts.as_slice() {
            [RenderedPart::Section(root), rest @ ..] if !rest.is_empty()
                || self.body.model_notes.is_empty() && root.viewport_notes.is_empty() => root.text.contains(literal),
            _ => self.body.text().contains(literal),
        }
    }

    fn details(&self) -> &str { &self.body.details }

    fn detail_supplement(&self) -> Option<&str> { self.body.detail_supplement.as_deref() }

    fn content_directory(&self) -> Option<(&str, &str)> {
        self.body.content_directory.as_ref().map(|(directory, payload)| (directory.as_str(), payload.as_str()))
    }

    fn title_evidence(&self) -> Option<(&str, &str, &str)> {
        self.title.as_ref().map(|(reference, token, name)| (reference.as_str(), token.as_str(), name.as_str()))
    }

    #[pyo3(signature = (indent, details, plan, tree_index, used_note_lines))]
    fn part(
        &self, py: Python<'_>, indent: usize, details: bool, plan: Option<&NativeDelta>, tree_index: usize, used_note_lines: usize,
    ) -> (String, bool, usize) {
        py.detach(|| {
            let mut budget = render::NoteBudget(used_note_lines);
            let (text, refreshed) = render::tree_part_with_budget(&self.body, indent, details, plan.map(|plan| &plan.0), tree_index, &mut budget);
            (text, refreshed, budget.0)
        })
    }
}

pub(super) fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<NativeCurrent>()?;
    module.add_class::<NativeBaseline>()?;
    module.add_class::<NativeDelta>()?;
    module.add_class::<NativeRendered>()?;
    module.add_function(wrap_pyfunction!(plan_read_document_diff, module)?)?;
    module.add_function(wrap_pyfunction!(restore_read_baseline, module)?)?;
    module.add_function(wrap_pyfunction!(has_unconfirmed_read_missing, module)?)
}


#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn clipping_only_baselines_preserve_their_five_fields() {
        let legacy = Value::Seq(["3", "scroll_area", "4", "", ""].into_iter().map(text).collect());
        let note = viewport_note(&legacy).unwrap();
        let parts: Vec<_> = viewport_note_parts(&note).map(text).collect();
        assert_eq!(Value::Seq(parts), legacy);
    }

    #[test]
    fn detached_baseline_keeps_preparation_failure_and_its_exact_encoded_size() {
        for failed in [false, true] {
            let tree = ComparisonTree {
                scope: vec![Some("标题\u{2028}\n".to_owned()), None],
                nodes: vec![ComparisonNode {
                    reference: "0".to_owned(), parent: None, depth: 2,
                    signature: "signature".to_owned(), content: "content".to_owned(),
                    coverage: Some("child coverage".to_owned()),
                    action_catalogue_complete: Some(!failed),
                    implicit_invocation: Invocation::decode(b'1'),
                    receiver_enablement: Some(if failed {
                        ReceiverEnablement::Unreported
                    } else {
                        ReceiverEnablement::Enabled
                    }),
                }],
                root_contexts: HashMap::from([("0".to_owned(), vec![("1".to_owned(), "related".to_owned())])]),
                versions: HashMap::from([("0".to_owned(), Some("4".to_owned()))]),
                layout_orders: HashMap::from([("0".to_owned(), vec!["8".to_owned(), "4".to_owned()])]),
                viewport_columns: HashMap::from([("0".to_owned(), "Name [element 8] | Size [element 4]".to_owned())]),
                viewport_notes: HashMap::from([("0".to_owned(), vec![ViewportNote {
                    owner: "4".to_owned(), kind: ViewportKind::ScrollArea,
                    outside: "8–12".to_owned(), intersecting_edge: "13".to_owned(), unknown: String::new(), page_text: "page element 2".to_owned(),
                }]), ("9".to_owned(), Vec::new())]),
                reading_predecessors: HashMap::from([("8".to_owned(), Some("4".to_owned()))]),
                model_notes: Arc::new(vec![("Selection [1]".into(), "Selection [1]: 文".into())]),
                local_status: vec!["6".into(), "17".into()],
                shared: vec![SharedRecord {
                    line: 12, field: SharedField { label: "Help".into(), members: vec!["1".into(), "2".into()] },
                    signature: "digest".into(),
                }],
                failed,
                ..Default::default()
            };
            let data = tree_data(&tree);
            assert_eq!(data.get("failed"), Some(&Value::Bool(failed)));
            let serialized = json(&data, JsonFormat::Plain).unwrap();
            assert_eq!(tree_size(&tree), serialized.len());
            assert_eq!(tree_from_value(&wire::decode_json(serialized.as_bytes()).unwrap()), Ok(tree));
        }
    }
}
