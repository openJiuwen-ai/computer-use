// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Opaque read values crossing into the SDK host. A frame transfers ownership
//! to a capture after scope admission. Numbered views share the original capture.

use std::{collections::{HashMap, HashSet}, sync::Arc};

use pyo3::{
    exceptions::{PyAttributeError, PyKeyError, PyMemoryError, PyOverflowError, PyTypeError, PyValueError},
    prelude::*,
    types::{PyBool, PyBytes, PyDict, PyFloat, PyInt, PyList, PyString, PyTuple},
    IntoPyObjectExt,
};

use super::{
    capture::{CaptureError, ReadCapture},
    compact::{CompactBranch, CompactError, CompactSnapshot},
    delivery_budget::{DeliveryBudget, DeliveryInterrupted},
    diff::DisplayOptions,
    disclosure::groups::WindowContext,
    facts::{query::{self, Query}, FactsError, FactsFailureKind},
    legacy::LegacySnapshot,
    numbering::{NodeId, PartAliases, SessionAliases},
    projection::ProjectionOptions,
    publication::{self, loading, lookup, menu, progress, recovery, view, Binding, CapturedText, Continuation, ExpectedPage, PublicationError},
    render::details::DetailSource,
    value::{SemanticTree, Value},
    wire,
};

mod delivery;
#[path = "wire/diagnostic.rs"]
mod diagnostic;

pub(super) type Target = (String, Option<String>, Option<String>, Option<String>, Option<String>);
type PreviousPage = (String, i64, i64);
type Page = (String, i64, Option<PreviousPage>);
type Cursor = (String, String, Option<String>, String, String, i64, i64);
type Window = (u64, bool, Option<bool>, Vec<u64>, bool, bool);

fn target(binding: &Target) -> Binding<'_> {
    Binding {
        session: &binding.0,
        instance: binding.1.as_deref(),
        root_window: binding.2.as_deref(),
        surface: binding.3.as_deref(),
        node: binding.4.as_deref(),
    }
}

fn publication_error(error: PublicationError) -> PyErr {
    let message = match error {
        PublicationError::MissingRelationshipCoverage => "Native collection omitted requested relationship coverage",
        PublicationError::ChangedScopeOrBudget => "Native fact batch changed its requested scope or budget",
        PublicationError::MissingPage => "Native page omitted its requested relation",
        PublicationError::ChangedPageRangeOrBudget => "Native page changed its continuation range or budget",
        PublicationError::Invalid(message) => message,
    };
    PyValueError::new_err(message)
}

struct BoundaryError(PyErr);

impl From<CaptureError> for BoundaryError {
    fn from(error: CaptureError) -> Self {
        Self(match error {
            CaptureError::Facts(error) => facts_error(error),
            CaptureError::Wire(error) => facts_error(error.into()),
            error => PyValueError::new_err(format!("Native read capture: {error:?}")),
        })
    }
}

fn facts_error(error: FactsError) -> PyErr {
    let failure = error.failure();
    match failure.kind {
        FactsFailureKind::Value => PyValueError::new_err(failure.message),
        FactsFailureKind::Overflow => PyOverflowError::new_err(failure.message),
        FactsFailureKind::Memory => PyMemoryError::new_err(failure.message),
        FactsFailureKind::Attribute => PyAttributeError::new_err(failure.message),
        FactsFailureKind::Type => PyTypeError::new_err(failure.message),
        FactsFailureKind::Key(key) => Python::attach(|py| match value_to_py(py, &key) {
            Ok(key) => PyKeyError::new_err((key,)),
            Err(error) => error,
        }),
    }
}

fn capture_error(error: CaptureError) -> PyErr {
    BoundaryError::from(error).0
}

fn compact_error(error: CompactError) -> PyErr {
    PyValueError::new_err(format!("Native read presentation: {error:?}"))
}

pub(super) fn value_to_py(py: Python<'_>, value: &Value) -> PyResult<Py<PyAny>> {
    match value {
        Value::Null => Ok(py.None()),
        Value::Bool(value) => value.into_py_any(py),
        Value::Int(value) => value.into_py_any(py),
        Value::BigInt(value) => Ok(py.get_type::<PyInt>().call1((value,))?.unbind().into_any()),
        Value::Float(value) => value.into_py_any(py),
        Value::Text(value) => value.as_str().into_py_any(py),
        Value::Bytes(value) => Ok(PyBytes::new(py, value).unbind().into_any()),
        Value::Seq(values) => {
            let values = values.iter().map(|value| value_to_py(py, value)).collect::<PyResult<Vec<_>>>()?;
            Ok(PyList::new(py, values)?.unbind().into_any())
        }
        Value::Map(fields) => {
            let result = PyDict::new(py);
            for (key, value) in fields {
                result.set_item(key, value_to_py(py, value)?)?;
            }
            Ok(result.unbind().into_any())
        }
    }
}

pub(super) fn value_from_py(value: &Bound<'_, PyAny>) -> PyResult<Value> {
    if value.is_none() {
        return Ok(Value::Null);
    }
    if value.is_exact_instance_of::<PyBool>() {
        return value.extract().map(Value::Bool);
    }
    if value.is_exact_instance_of::<PyInt>() {
        return value.extract().map(Value::Int).or_else(|_| value.str()?.extract().map(Value::BigInt));
    }
    if value.is_exact_instance_of::<PyFloat>() {
        return value.extract().map(Value::Float);
    }
    if let Ok(text) = value.cast::<PyString>() {
        return text.extract().map(Value::text);
    }
    if let Ok(bytes) = value.cast::<PyBytes>() {
        return Ok(Value::Bytes(bytes.as_bytes().to_vec()));
    }
    if let Ok(items) = value.cast::<PyList>() {
        return items.iter().map(|item| value_from_py(&item)).collect::<PyResult<Vec<_>>>().map(Value::Seq);
    }
    if let Ok(items) = value.cast::<PyTuple>() {
        return items.iter().map(|item| value_from_py(&item)).collect::<PyResult<Vec<_>>>().map(Value::Seq);
    }
    if let Ok(fields) = value.cast::<PyDict>() {
        return fields.iter().map(|(key, value)| Ok((key.extract()?, value_from_py(&value)?)))
            .collect::<PyResult<Vec<_>>>().map(Value::Map);
    }
    Err(PyTypeError::new_err("Unsupported host value in native read evidence"))
}

fn records<'a>(row: &'a Value, field: &str) -> &'a [Value] {
    row.get(field).and_then(Value::as_seq).unwrap_or_default()
}

fn text<'a>(row: &'a Value, field: &str) -> Option<&'a str> {
    row.get(field).and_then(Value::as_str)
}

fn checkpoint(callback: Option<&Py<PyAny>>) -> Result<(), BoundaryError> {
    if let Some(callback) = callback {
        Python::attach(|py| callback.call0(py)).map_err(BoundaryError)?;
    }
    Ok(())
}

fn run_delivery<T>(
    callback: Option<&Py<PyAny>>, deliver: impl FnOnce(&mut DeliveryBudget<'_>) -> PyResult<T>,
) -> PyResult<T> {
    let Some(callback) = callback else { return deliver(&mut DeliveryBudget::default()) };
    // A cached rendering and a short branch may not reach a single batch.
    // Inspect the original caller's budget before consuming either view.
    checkpoint(Some(callback)).map_err(|error| error.0)?;
    let mut error = None;
    let mut poll = || {
        checkpoint(Some(callback)).map_err(|BoundaryError(cause)| {
            error = Some(cause);
            DeliveryInterrupted
        })
    };
    let result = deliver(&mut DeliveryBudget::new(Some(&mut poll)));
    match error {
        Some(error) => Err(error),
        None => result,
    }
}

#[derive(FromPyObject)]
enum AliasKey {
    Native(String),
    Scoped((Option<String>, Option<String>, String)),
}

#[pyclass(module = "computer_use.interaction.read.accessibility._ax_read")]
struct NativeReadReferences(SessionAliases);

#[pymethods]
impl NativeReadReferences {
    #[new]
    #[pyo3(signature = (session, first=0))]
    fn new(session: String, first: u32) -> Self {
        Self(SessionAliases::new(session).starting_at(first))
    }

    #[getter]
    fn session(&self) -> &str {
        self.0.session()
    }

    fn reference(&mut self, key: AliasKey) -> String {
        match key {
            AliasKey::Native(token) => self.0.native(token),
            AliasKey::Scoped((surface, kind, token)) => self.0.scoped(surface, kind, token),
        }.to_string()
    }

    fn reference_batch(&mut self, keys: Vec<AliasKey>) -> Vec<String> {
        keys.into_iter().map(|key| self.reference(key)).collect()
    }

    #[pyo3(signature = (surface, kind, tokens))]
    fn scoped_batch(&mut self, surface: Option<String>, kind: Option<String>, tokens: Vec<String>) -> Vec<String> {
        tokens.into_iter().map(|token| self.0.scoped(surface.clone(), kind.clone(), token).to_string()).collect()
    }

    #[pyo3(signature = (surface, kind, tokens))]
    fn existing_batch(&self, surface: Option<String>, kind: Option<String>, tokens: Vec<String>) -> Option<Vec<String>> {
        tokens.into_iter().map(|token| {
            self.0.existing(surface.clone(), kind.clone(), token).map(|reference| reference.to_string())
        }).collect()
    }
}

#[pyclass(module = "computer_use.interaction.read.accessibility._ax_read")]
pub(super) struct NativeReadFrame {
    query: Option<Query>,
    semantic: Option<Query>,
    diagnostic: Vec<u8>,
    jsonl_result: Option<Value>,
    jsonl_edits: Option<Vec<wire::JsonlEdit>>,
}

#[pymethods]
impl NativeReadFrame {
    fn initialize(&mut self, py: Python<'_>) -> PyResult<()> {
        if self.query.is_none() {
            let value = self.jsonl_result.as_ref()
                .ok_or_else(|| PyValueError::new_err("Native read frame has already been captured"))?;
            let (query, semantic) = py.detach(|| collect_read_queries(value, false)).map_err(facts_error)?;
            self.query = Some(query);
            self.semantic = semantic;
        }
        Ok(())
    }

    #[getter]
    fn has_semantic_urls(&self) -> bool {
        self.query.as_ref().is_some_and(|query| query.has_semantic_urls)
    }

    fn diagnostic_bytes<'py>(&self, py: Python<'py>) -> Bound<'py, PyBytes> {
        PyBytes::new(py, &self.diagnostic)
    }

    fn jsonl_diagnostic_bytes<'py>(&mut self, py: Python<'py>) -> PyResult<Bound<'py, PyBytes>> {
        if self.query.is_none() && self.jsonl_result.is_some() {
            self.initialize(py)?;
        }
        let result = self.jsonl_result.take();
        let raw = &self.diagnostic;
        let edits = self.jsonl_edits.as_deref();
        let encoded = py.detach(|| {
            if let Some(edits) = edits {
                drop(result);
                return diagnostic::from_wire(raw, edits);
            }
            let result = match result {
                Some(result) => result,
                // The normal encoded callback consumes the admitted graph once.
                // An additional request can still use the original wire body.
                None => wire::decode_json(raw).map_err(|error| match error {
                    wire::WireError::Allocation => diagnostic::Error::Allocation,
                    _ => diagnostic::Error::UnsupportedValue,
                })?,
            };
            diagnostic::compact(&result, raw.len()).map(|text| std::borrow::Cow::Owned(text.into_bytes()))
        })
            .map_err(|error| match error {
                diagnostic::Error::Allocation => PyMemoryError::new_err("cannot allocate JSONL observation diagnostic"),
                diagnostic::Error::Nonfinite => PyValueError::new_err("Out of range float values are not JSON compliant"),
                diagnostic::Error::UnsupportedValue => PyTypeError::new_err("Unsupported JSONL observation diagnostic value"),
            })?;
        PyBytes::new_with(py, encoded.len(), |bytes| {
            bytes.copy_from_slice(&encoded);
            Ok(())
        })
    }

    fn raw_result(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        // An ordinary host diagnostic callback explicitly expects the complete wire
        // record. The default encoded callback consumes the original bytes.
        let json = py.import("json")?;
        Ok(json.call_method1("loads", (PyBytes::new(py, &self.diagnostic),))?.unbind())
    }

    #[pyo3(signature = (session, instance, root_window, surface, node, platform, max_nodes, follow_relations, page))]
    #[allow(clippy::too_many_arguments)]
    fn admit_nodes(
        &mut self, py: Python<'_>, session: String, instance: Option<String>, root_window: Option<String>,
        surface: Option<String>, node: Option<String>, platform: &str, max_nodes: usize,
        follow_relations: Vec<String>, page: Option<Page>,
    ) -> PyResult<Vec<Cursor>> {
        self.initialize(py)?;
        let query = self.query.as_ref().expect("initialized read query");
        let binding = (session, instance, root_window, surface, node);
        let follow: Vec<_> = follow_relations.iter().map(String::as_str).collect();
        let page = page.as_ref().map(|(property, limit, previous)| ExpectedPage {
            property,
            limit: *limit,
            previous: previous.as_ref().map(|(cursor, offset, total)| Continuation {
                cursor,
                offset: *offset,
                total: *total,
            }),
        });
        let cursors = publication::admit_nodes(&query.facts, target(&binding), platform, max_nodes, &follow, page)
            .map_err(publication_error)?;
        Ok(cursors.into_iter().map(|cursor| (
            cursor.continuation.cursor.to_owned(), cursor.session.to_owned(), cursor.surface.map(str::to_owned),
            cursor.node.to_owned(), cursor.property.to_owned(), cursor.continuation.offset, cursor.continuation.total,
        )).collect())
    }

    fn capture_window(&mut self, py: Python<'_>, features: Vec<String>) -> PyResult<NativeReadCapture> {
        self.capture(py, Some("window".to_owned()), features, None, true)
    }

    #[pyo3(signature = (scope_kind, features, semantic_body=None, retain=false))]
    fn capture(
        &mut self, py: Python<'_>, scope_kind: Option<String>, features: Vec<String>,
        semantic_body: Option<&Bound<'_, PyBytes>>, retain: bool,
    ) -> PyResult<NativeReadCapture> {
        self.initialize(py)?;
        let mut query = self.query.take().expect("initialized read query");
        let mut semantic = self.semantic.take();
        let original = self.jsonl_result.take();
        let body = semantic_body.map(|body| body.as_bytes());
        let diagnostic = &self.diagnostic;
        py.detach(|| -> PyResult<NativeReadCapture> {
            if let Some(body) = body {
                let modified = wire::decode_json(body).map_err(|error| facts_error(error.into()))?;
                // Ordinary callbacks can inspect the wire data without editing
                // it. The same graph has already passed native admission.
                if !callback_unchanged(original.as_ref(), &modified, query.has_semantic_urls) {
                    if query.has_semantic_urls {
                        semantic = Some(query::collect(&modified).map_err(facts_error)?);
                    } else {
                        let original = match original {
                            Some(original) => original,
                            None => wire::decode_json(diagnostic).map_err(|error| facts_error(error.into()))?,
                        };
                        let modified = replace_callback_nodes(original, modified)
                            .ok_or_else(|| PyValueError::new_err("Native read diagnostic changed indexed node identities"))?;
                        query.replace_properties(query::collect(&modified).map_err(facts_error)?);
                    }
                }
            }
            let keep = retain && semantic.is_none() && body.is_none() && !query.has_semantic_urls;
            let capture = ReadCapture::from_query(&mut query, semantic, scope_kind, features).map_err(capture_error)?;
            let evidence = keep.then(|| Arc::new(query));
            Ok(NativeReadCapture { capture, evidence, last: Default::default() })
        })
    }
}

#[pyfunction(signature = (format, body, max_bytes, *, trace=false))]
fn open_read_frame(
    py: Python<'_>, format: &str, body: &Bound<'_, PyBytes>, max_bytes: usize, trace: bool,
) -> PyResult<Option<NativeReadFrame>> {
    let body = body.as_bytes();
    py.detach(|| {
        let wire = match format {
            "cud2" => wire::decode_cud2(body, max_bytes),
            "cud1" => wire::decode_cud1(body, max_bytes),
            "cus2" => wire::decode_cus2(body, max_bytes),
            "json" if body.len() <= max_bytes => wire::decode_json(body)
                .map(|value| wire::WireFrame { value, diagnostic: body.to_vec(), jsonl_edits: None }),
            _ => return Ok(None),
        };
        let wire = wire.map_err(|error| facts_error(error.into()))?;
        if text(&wire.value, "kind") != Some("observation") {
            return Err(PyValueError::new_err("protocol: expected an observation frame result"));
        }
        let (query, semantic) = collect_read_queries(&wire.value, trace).map_err(facts_error)?;
        Ok(Some(NativeReadFrame {
            query: Some(query), semantic, diagnostic: wire.diagnostic, jsonl_result: None, jsonl_edits: None,
        }))
    })
}

fn collect_read_queries(value: &Value, trace: bool) -> Result<(Query, Option<Query>), FactsError> {
    let query = if trace { query::collect_values(value, false, true) } else { query::collect_wire(value) }?;
    let semantic = query.has_semantic_urls.then(|| query::collect_values(value, true, trace)).transpose()?;
    Ok((query, semantic))
}

fn callback_unchanged(original: Option<&Value>, modified: &Value, full: bool) -> bool {
    let Some(before) = original.and_then(|value| if full { Some(value) } else { value.get("nodes") }) else {
        return false;
    };
    // Ordered maps and typed numbers are significant to native evidence.
    // Keep the walk off the call stack for deeply nested native values.
    let mut pending = vec![(before, modified)];
    while let Some((left, right)) = pending.pop() {
        match (left, right) {
            (Value::Float(left), Value::Float(right)) => {
                if left.to_bits() != right.to_bits() { return false; }
            }
            (Value::Seq(left), Value::Seq(right)) => {
                if left.len() != right.len() { return false; }
                pending.extend(left.iter().zip(right));
            }
            (Value::Map(left), Value::Map(right)) => {
                if left.len() != right.len() { return false; }
                for ((left_key, left_value), (right_key, right_value)) in left.iter().zip(right) {
                    if left_key != right_key { return false; }
                    pending.push((left_value, right_value));
                }
            }
            _ if left != right => return false,
            _ => (),
        }
    }
    true
}

fn replace_callback_nodes(mut original: Value, modified: Value) -> Option<Value> {
    let nodes = original.get_mut("nodes")?;
    let before = nodes.as_seq()?;
    let after = modified.as_seq()?;
    if before.len() != after.len() || before.iter().zip(after).any(|(left, right)| text(left, "id") != text(right, "id")) {
        return None;
    }
    *nodes = modified;
    Some(original)
}

#[pyfunction]
fn open_read_envelope(
    py: Python<'_>, body: &Bound<'_, PyBytes>, max_bytes: usize,
) -> PyResult<Option<Py<PyDict>>> {
    let body = body.as_bytes();
    if body.len() > max_bytes {
        return Ok(None);
    }
    let Some(envelope) = py.detach(|| wire::decode_envelope(body)).map_err(|error| facts_error(error.into()))? else {
        return Ok(None);
    };
    let result = PyDict::new(py);
    result.set_item("version", value_to_py(py, &envelope.version)?)?;
    result.set_item("session", value_to_py(py, &envelope.session)?)?;
    result.set_item("id", value_to_py(py, &envelope.id)?)?;
    match envelope.body {
        wire::EnvelopeBody::Observation(frame) => result.set_item("result", Py::new(py, NativeReadFrame {
            query: None, semantic: None, diagnostic: frame.diagnostic,
            jsonl_result: Some(frame.value), jsonl_edits: frame.jsonl_edits,
        })?)?,
        wire::EnvelopeBody::Failure(error) => result.set_item("error", value_to_py(py, &error)?)?,
    }
    Ok(Some(result.unbind()))
}

#[pyclass(frozen, module = "computer_use.interaction.read.accessibility._ax_read")]
#[derive(Clone)]
pub(super) struct NativeReadCapture {
    pub(super) capture: Arc<ReadCapture>,
    evidence: Option<Arc<Query>>,
    // Keep only one completed presentation. Neither NumberedReadCapture
    // nor delivery history is reachable from the pure Rust result.
    last: Arc<std::sync::Mutex<Option<CompletedView>>>,
}

#[derive(Eq, PartialEq)]
struct ViewInputs {
    options: ProjectionOptions,
    window: Option<Window>,
    recovery_prefix: usize,
    until_text: Option<String>,
}

struct CompletedView {
    aliases: PartAliases,
    inputs: ViewInputs,
    result: NativePrepared,
}

impl CompletedView {
    /// Explain the first differing dependency for traces. Equality of all
    /// inputs, including any future options, is the authority for reuse.
    fn miss(&self, inputs: &ViewInputs) -> &'static str {
        let previous = &self.inputs;
        if previous.options.compact != inputs.options.compact { "preparation_miss_compact" }
        else if previous.options.public_api != inputs.options.public_api { "preparation_miss_public_api" }
        else if previous.options.share_descriptions != inputs.options.share_descriptions { "preparation_miss_descriptions" }
        else if previous.options.trace != inputs.options.trace { "preparation_miss_trace" }
        else if previous.options != inputs.options { "preparation_miss_projection" }
        else if previous.window != inputs.window { "preparation_miss_window" }
        else if previous.recovery_prefix != inputs.recovery_prefix { "preparation_miss_recovery" }
        else if previous.until_text != inputs.until_text { "preparation_miss_literal" }
        else { "preparation_miss_aliases" }
    }
}

#[pymethods]
impl NativeReadCapture {
    fn refresh_leaf(&self, py: Python<'_>, sample: &Self, node: &str, fields: Vec<String>) -> Option<Self> {
        let before = self.evidence.as_ref()?;
        let after = sample.evidence.as_ref()?;
        py.detach(|| {
            let mut query = before.refresh_leaf(
                &self.capture.snapshot.query, after, &sample.capture.snapshot.query, node, &fields,
            )?;
            let capture = self.capture.refresh(&mut query).ok()?;
            Some(Self { capture, evidence: Some(Arc::new(query)), last: Default::default() })
        })
    }

    #[getter]
    fn session(&self) -> &str { self.capture.part().session }

    #[getter]
    fn backend(&self) -> &str { text(&self.capture.snapshot.observation, "backend").expect("admitted provider") }

    #[getter]
    fn id(&self) -> &str { text(&self.capture.snapshot.observation, "id").unwrap_or_default() }

    #[getter]
    fn surface(&self) -> Option<&str> { self.capture.part().surface }

    #[getter]
    fn scope_kind(&self) -> Option<&str> { self.capture.part().scope_kind }

    #[getter]
    fn change_token(&self) -> Option<&str> { text(&self.capture.snapshot.metadata, "change_token") }

    #[getter]
    fn focused_element(&self) -> Option<&str> { text(&self.capture.snapshot.metadata, "focused_element") }

    #[getter]
    fn roots(&self) -> Vec<&str> {
        records(&self.capture.snapshot.observation, "roots").iter().filter_map(Value::as_str).collect()
    }

    #[getter]
    fn interval_ns(&self) -> (i64, i64) {
        let interval = records(&self.capture.snapshot.observation, "interval_ns");
        (interval[0].as_i64().expect("admitted capture start"), interval[1].as_i64().expect("admitted capture end"))
    }

    #[getter]
    fn node_count(&self) -> usize { self.capture.tokens().len() }

    #[pyo3(signature = (details=false))]
    fn read_work(&self, py: Python<'_>, details: bool) -> PyResult<Py<PyAny>> {
        value_to_py(py, &self.capture.work.report(self.capture.tokens(), details))
    }

    fn read_evidence(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        value_to_py(py, &self.capture.source_evidence())
    }

    fn contains_observed(&self, token: &str) -> bool {
        self.capture.report(token).is_some_and(|report| report.observed)
    }

    #[getter]
    fn observed(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        value_to_py(py, self.capture.snapshot.facts.get("observed").unwrap_or(&Value::Null))
    }

    #[getter]
    fn stop_reasons(&self) -> Vec<&str> {
        records(&self.capture.snapshot.query, "stopReasons").iter().filter_map(Value::as_str).collect()
    }

    #[getter]
    fn source_tokens(&self) -> Vec<&str> {
        let part = self.capture.part();
        part.source_order.iter().map(|node| part.tokens[node.0].as_str()).collect()
    }

    fn busy_nodes(&self) -> Vec<&str> {
        loading::busy_nodes(&self.capture)
    }

    fn refreshable(&self) -> bool {
        loading::refreshable(&self.capture.snapshot)
    }

    fn visual_text_needed(&self) -> bool {
        loading::visual_text_needed(&self.capture)
    }

    fn web_body_unobserved(&self) -> bool {
        loading::web_body_unobserved(&self.capture.snapshot)
    }

    fn window_content_unexposed(&self) -> bool {
        loading::window_content_unexposed(&self.capture.snapshot)
    }

    fn needs_visual_feedback(&self) -> bool {
        loading::needs_visual_feedback(&self.capture.snapshot)
    }

    fn control_states(&self, py: Python<'_>, node: &str) -> PyResult<Py<PyAny>> {
        value_to_py(py, &self.capture.control_states(node).unwrap_or(Value::Null))
    }

    #[pyo3(signature = (node, fields=None))]
    fn node_view(&self, py: Python<'_>, node: &str, fields: Option<Vec<String>>) -> PyResult<Py<PyAny>> {
        let value = self.capture.observed_node(node);
        match (value, fields) {
            (Some(value), Some(fields)) => {
                let result = PyDict::new(py);
                for field in fields {
                    if let Some(item) = value.get(&field) {
                        result.set_item(field, value_to_py(py, item)?)?;
                    }
                }
                Ok(result.into_any().unbind())
            }
            (value, _) => value_to_py(py, value.unwrap_or(&Value::Null)),
        }
    }

    fn lookup_evidence(&self, py: Python<'_>, fields: Vec<String>) -> PyResult<Py<PyAny>> {
        let query = &self.capture.snapshot.query;
        let selected: std::collections::HashSet<&str> = fields.iter().map(String::as_str).collect();
        let nodes = records(query, "nodes").iter().map(|row| {
            let keep = |key| Value::Map(row.get(key).and_then(Value::as_map).unwrap_or_default()
                .iter().filter(|(key, _)| selected.contains(key.as_str())).cloned().collect());
            let requested = records(row, "requestedFields").iter()
                .filter(|key| key.as_str().is_some_and(|key| selected.contains(key))).cloned().collect();
            Value::Map(vec![
                ("node".into(), row.get("node").cloned().unwrap_or(Value::Null)),
                ("values".into(), keep("values")), ("fieldStatus".into(), keep("fieldStatus")),
                ("requestedFields".into(), Value::Seq(requested)),
                ("actions".into(), row.get("actions").cloned().unwrap_or(Value::Null)),
            ])
        }).collect();
        let mut evidence: Vec<_> = ["session", "platform", "surface", "observed", "roots", "relations", "mobileSnapshot"]
            .into_iter().filter_map(|key| query.get(key).cloned().map(|value| (key.into(), value))).collect();
        evidence.push(("nodes".into(), Value::Seq(nodes)));
        value_to_py(py, &Value::Map(evidence))
    }

    fn sharing_control_signature(&self, root: &str) -> Option<(&str, &str)> {
        menu::sharing_control_signature(&self.capture.snapshot, root)
    }

    fn collection_issues(&self) -> Vec<(&str, Option<&str>)> {
        menu::collection_issues(&self.capture.snapshot)
    }

    fn complete_content(&self, node: &str) -> bool {
        menu::complete_content(&self.capture.snapshot, node)
    }

    fn recovery_parent(&self, clicked_node: &str) -> Option<&str> {
        if self.backend() != "macos" { return None; }
        recovery::recovery_parent(&self.capture.snapshot, clicked_node)
    }

    fn added_recovery_child<'a>(&self, after: &'a Self, parent: &str) -> Option<&'a str> {
        if self.backend() != "macos" || after.backend() != self.backend()
            || after.session() != self.session() || self.surface().is_none()
            || after.surface() != self.surface()
        {
            return None;
        }
        recovery::added_recovery_child(&self.capture.snapshot, &after.capture.snapshot, parent)
    }

    fn has_recovery_parent(&self, child: &str, parent: &str) -> bool {
        self.backend() == "macos" && recovery::has_recovery_parent(&self.capture.snapshot, child, parent)
    }

    fn selected_click_target(&self, node: &str) -> Option<&str> {
        view::selected_click_target(&self.capture, node)
    }

    fn focused_editor(&self, node: &str) -> bool {
        view::focused_editor(&self.capture, node)
    }

    fn selected_item_only(&self, node: &str) -> bool {
        view::selected_item_only(&self.capture, node)
    }

    fn selected_copy_target(&self) -> Option<&str> {
        view::selected_copy_target(&self.capture)
    }

    fn menu_presentations(&self) -> Vec<(&str, &str)> {
        menu::presentations(&self.capture.snapshot)
    }

    fn menu_removed(&self, opener: &str, content: &str) -> bool {
        menu::removed(&self.capture.snapshot, opener, content)
    }

    fn new_local_menu(&self, after: &Self, target: &str, root: &str, published: Vec<String>) -> bool {
        let published: HashSet<_> = published.iter().map(String::as_str).collect();
        menu::new_local_menu(&self.capture.snapshot, &after.capture.snapshot, target, root, &published).is_some()
    }

    fn resolve_observed(
        &self, binding: Target, path: Vec<HashMap<String, String>>, capabilities: Vec<String>, remaining: &Bound<'_, PyAny>,
    ) -> PyResult<(&'static str, Option<String>, Option<String>)> {
        let path: Vec<_> = path.iter().map(|selector| lookup::Condition {
            role: selector.get("role").map(String::as_str),
            identifier: selector.get("identifier").map(String::as_str),
            name: selector.get("name").map(String::as_str),
        }).collect();
        match lookup::resolve(&self.capture.snapshot, target(&binding), &path, &capabilities, || remaining.call0().map(|_| ())) {
            Ok(node) => Ok(("matched", Some(node.to_owned()), None)),
            Err(lookup::Error::Checkpoint(error)) => Err(error),
            Err(lookup::Error::Invalid(error)) => Err(publication_error(error)),
            Err(lookup::Error::Unavailable) => Ok(("unavailable", None, None)),
            Err(lookup::Error::RootUnavailable) => Ok(("root_unavailable", None, None)),
            Err(lookup::Error::Failed { code, detail }) => Ok(("failed", Some(code.to_owned()), Some(detail))),
        }
    }

    fn same_content_scope(&self, after: &Self) -> bool {
        progress::same_content_scope(Some(&self.capture.snapshot), Some(&after.capture.snapshot))
    }

    fn has_content_progress(&self, after: &Self) -> bool {
        progress::has_content_progress(Some(&self.capture.snapshot), Some(&after.capture.snapshot))
    }

    fn prefer_earlier_budget_capture(&self, after: &Self) -> bool {
        progress::prefer_earlier_budget_capture(Some(&self.capture.snapshot), Some(&after.capture.snapshot))
    }

    fn with_aliases(&self, py: Python<'_>, aliases: HashMap<String, String>) -> PyResult<NumberedReadCapture> {
        if !matches!(self.capture.part().scope_kind, None | Some("window" | "applicationMenu" | "applicationContent")) {
            return Err(PyValueError::new_err("Unknown observation scope kind"));
        }
        let aliases = PartAliases::from_native(&self.capture.part(), &aliases)
            .ok_or_else(|| PyValueError::new_err("Invalid native read alias inventory"))?;
        py.detach(|| self.capture.bound(&aliases)).map_err(capture_error)?;
        Ok(NumberedReadCapture {
            capture: self.clone(), aliases, publication: Default::default(), detail_aliases: Default::default(),
        })
    }
}

#[pyclass(frozen, module = "computer_use.interaction.read.accessibility._ax_read")]
pub(super) struct NumberedReadCapture {
    pub(super) capture: NativeReadCapture,
    aliases: PartAliases,
    publication: std::sync::OnceLock<Arc<SemanticTree>>,
    detail_aliases: std::sync::OnceLock<HashMap<String, NodeId>>,
}

impl NumberedReadCapture {
    fn semantic(&self) -> PyResult<&Arc<SemanticTree>> {
        if self.publication.get().is_none() {
            let bound = self.capture.capture.bound(&self.aliases).map_err(capture_error)?;
            let _ = self.publication.set(bound);
        }
        Ok(self.publication.get().expect("bound publication"))
    }
}

#[pymethods]
impl NumberedReadCapture {
    #[getter]
    fn capture(&self) -> NativeReadCapture { self.capture.clone() }

    #[getter]
    fn refs(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let result = PyDict::new(py);
        for &(id, number) in self.aliases.ordered() {
            result.set_item(number.to_string(), &self.capture.capture.tokens()[id.0])?;
        }
        Ok(result.into_any().unbind())
    }

    fn delivery_coverage(&self) -> PyResult<(Vec<(&str, Option<&str>)>, Vec<&str>)> {
        let coverage = view::delivery_coverage(&self.capture.capture.snapshot, self.semantic()?);
        Ok((coverage.parents, coverage.complete))
    }

    fn retained_bindings(
        &self, py: Python<'_>, binding: Target, include_public_pages: bool,
    ) -> PyResult<(Vec<Py<PyDict>>, Vec<Py<PyDict>>)> {
        let source = &self.capture.capture.snapshot;
        let binding = target(&binding);
        let retained = publication::retain_bindings(source, self.semantic()?, binding, include_public_pages)
            .map_err(publication_error)?;
        let observed = retained.elements.first().map(|item| value_to_py(py, item.observed)).transpose()?;
        let mut elements = Vec::with_capacity(retained.elements.len());
        for item in retained.elements {
            let result = PyDict::new(py);
            result.set_item("reference", item.reference)?;
            result.set_item("node", item.target.node)?;
            result.set_item("container", item.container)?;
            if !item.action_aliases.is_empty() { result.set_item("action_aliases", item.action_aliases)?; }
            if item.outside_window { result.set_item("native_window_outside", true)?; }
            result.set_item("scope_kind", item.scope_kind)?;
            result.set_item("observed", observed.as_ref().expect("element capture metadata"))?;
            if let Some(source) = item.text {
                let text = PyDict::new(py);
                match source {
                    CapturedText::Value(value) => text.set_item("value", value)?,
                    CapturedText::Reference { token, total_units } => {
                        text.set_item("text_ref", token)?;
                        text.set_item("total_units", value_to_py(py, total_units.unwrap_or(&Value::Null))?)?;
                    }
                }
                result.set_item("text", text)?;
            } else {
                result.set_item("text", py.None())?;
            }
            if let Some(source) = item.children {
                let children = PyDict::new(py);
                children.set_item("cursor", source.cursor)?;
                children.set_item("offset", source.offset)?;
                children.set_item("total", source.total)?;
                result.set_item("children", children)?;
            } else {
                result.set_item("children", py.None())?;
            }
            elements.push(result.unbind());
        }
        let mut pages = Vec::with_capacity(retained.pages.len());
        for item in retained.pages {
            let page = PyDict::new(py);
            page.set_item("reference", item.reference)?;
            page.set_item("kind", item.kind)?;
            page.set_item("node", item.target.node)?;
            page.set_item("property", item.property)?;
            page.set_item("cursor", item.continuation.cursor)?;
            page.set_item("offset", item.continuation.offset)?;
            page.set_item("total", item.continuation.total)?;
            pages.push(page.unbind());
        }
        Ok((elements, pages))
    }

    fn element_details(&self, reference: &str, scope: &Bound<'_, PyAny>) -> PyResult<String> {
        let scope = value_from_py(scope)?;
        let scope = scope.as_seq().ok_or_else(|| PyTypeError::new_err("Native element scope must be a sequence"))?;
        let capture = &self.capture.capture;
        let ids = self.detail_aliases.get_or_init(|| {
            capture.work.capture("detail_alias_builds");
            capture.display_index(&self.aliases)
        });
        let id = ids.get(reference).ok_or_else(|| PyValueError::new_err(
            r#"Native captured element detail: Invalid("element was not recorded")"#,
        ))?;
        let source = DetailSource::for_element(capture, &self.aliases, *id, reference, scope)
            .map_err(|error| PyValueError::new_err(format!("Native captured detail source: {error:?}")))?;
        source.element_source(reference).map_err(|error| PyValueError::new_err(format!("Native captured element detail: {error:?}")))
    }

    #[pyo3(signature = (checkpoint=None, observer=None))]
    fn preview_tokens(
        &self, py: Python<'_>, checkpoint: Option<Py<PyAny>>, observer: Option<Py<PyAny>>,
    ) -> PyResult<Vec<&str>> {
        let mut events = Vec::new();
        let visible = py.detach(|| self.capture.capture.preview_checked(
            &self.aliases, observer.as_ref().map(|_| &mut events),
            || self::checkpoint(checkpoint.as_ref()),
        ));
        if let Some(observer) = observer {
            let events: Vec<_> = events.into_iter()
                .map(|event| (event.name, event.phase, event.error, event.timestamp_ms)).collect();
            let _ = observer.call1(py, (events,));
        }
        let visible = visible.map_err(|error| error.0)?;
        Ok(visible.into_iter().map(|node| self.capture.capture.tokens()[node.0].as_str()).collect())
    }

    #[pyo3(signature = (window=None, recovery_prefix=0, checkpoint=None, compact=true, public_api=true, share_descriptions=true, trace=false, until_text=None))]
    #[allow(clippy::too_many_arguments)]
    fn prepare(
        &self, py: Python<'_>, window: Option<Window>, recovery_prefix: usize, checkpoint: Option<Py<PyAny>>,
        compact: bool, public_api: bool, share_descriptions: bool, trace: bool,
        until_text: Option<&Bound<'_, PyString>>,
    ) -> PyResult<NativePrepared> {
        let geometric = compact && public_api;
        let inputs = ViewInputs {
            options: ProjectionOptions {
                compact, public_api, share_descriptions, trace, defer_visual_composition: geometric,
                ..ProjectionOptions::default()
            },
            window, recovery_prefix,
            // A lone Python surrogate cannot occur in a captured Rust string.
            until_text: until_text.and_then(|text| text.to_str().ok()).map(str::to_owned),
        };
        self::checkpoint(checkpoint.as_ref()).map_err(|error| error.0)?;
        let existing = {
            let slot = self.capture.last.lock().unwrap_or_else(|error| error.into_inner());
            let work = &self.capture.capture.work;
            match slot.as_ref() {
                Some(view) if view.inputs == inputs && view.aliases == self.aliases => Some(view.result.clone()),
                missed => {
                    if work.enabled() {
                        work.capture(missed.map_or("preparation_miss_cold", |view| view.miss(&inputs)));
                    }
                    None
                }
            }
        };
        if let Some(result) = existing {
            self::checkpoint(checkpoint.as_ref()).map_err(|error| error.0)?;
            self.capture.capture.work.capture("preparation_hits");
            return Ok(result);
        }
        let window = inputs.window.as_ref().map(|(reference, current, modal, blockers, directory, confirmed)| {
            WindowContext {
                window_ref: *reference, current: *current, modal: *modal, confirmed_blockers: blockers.clone(),
                directory_complete: *directory, scope_confirmed: *confirmed,
            }
        });
        let semantic = self.semantic()?;
        let prepared = py.detach(|| {
            let prepared = self.capture.capture.prepare_bound_checked(
                &self.aliases, Arc::clone(semantic), inputs.options.clone(),
                || self::checkpoint(checkpoint.as_ref()),
            ).map_err(|error| error.0)?;
            if geometric {
                run_delivery(checkpoint.as_ref(), |budget| {
                    CompactSnapshot::prepare_checked(
                        prepared, window.as_ref(), recovery_prefix, inputs.until_text.as_deref(), budget,
                    ).map(PreparedRead::Compact).map_err(compact_error)
                })
            } else {
                Ok(PreparedRead::Legacy(LegacySnapshot::new(prepared)))
            }
        })?;
        self::checkpoint(checkpoint.as_ref()).map_err(|error| error.0)?;
        let completed = match &prepared {
            PreparedRead::Compact(view) => view.roots.iter().all(|root| matches!(root, CompactBranch::Projected(_))),
            PreparedRead::Legacy(view) => !view.has_uncompressed_preparation(),
        };
        let result = NativePrepared {
            prepared: Arc::new(prepared), recovery_prefix, compact, public_api, public_render: Default::default(),
        };
        if completed {
            let entry = CompletedView { aliases: self.aliases.clone(), inputs, result: result.clone() };
            *self.capture.last.lock().unwrap_or_else(|error| error.into_inner()) = Some(entry);
        }
        Ok(result)
    }
}

#[pyclass(frozen, module = "computer_use.interaction.read.accessibility._ax_read")]
#[derive(Clone)]
pub(super) struct NativePrepared {
    prepared: Arc<PreparedRead>,
    public_render: Arc<std::sync::OnceLock<delivery::NativeRendered>>,
    recovery_prefix: usize,
    compact: bool,
    public_api: bool,
}

enum PreparedRead {
    Compact(CompactSnapshot),
    Legacy(LegacySnapshot),
}

impl NativePrepared {
    fn model_render(&self, budget: &mut crate::delivery_budget::DeliveryBudget<'_>) -> PyResult<&delivery::NativeRendered> {
        if self.public_render.get().is_none() {
            let rendered = match self.prepared.as_ref() {
                PreparedRead::Compact(compact) => delivery::render(compact, false, budget)?,
                PreparedRead::Legacy(legacy) => delivery::legacy_render(legacy, false, budget)?,
            };
            let _ = self.public_render.set(rendered);
        }
        Ok(self.public_render.get().expect("completed compact render"))
    }
}

#[pymethods]
impl NativePrepared {
    /// Debug only. Normal publication and comparison never export this data.
    fn presentation_evidence(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        match self.prepared.as_ref() {
            PreparedRead::Compact(snapshot) => value_to_py(py, &delivery::evidence::presentation(snapshot)),
            PreparedRead::Legacy(_) => Ok(py.None()),
        }
    }

    fn normalization_evidence(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        match self.prepared.as_ref() {
            PreparedRead::Compact(snapshot) => value_to_py(py, &delivery::evidence::normalization(snapshot)),
            PreparedRead::Legacy(_) => Ok(py.None()),
        }
    }

    fn has_uncompressed_preparation(&self) -> bool {
        match self.prepared.as_ref() {
            PreparedRead::Compact(compact) => compact.roots.iter().any(|branch| matches!(branch, CompactBranch::Uncompressed(_))),
            PreparedRead::Legacy(legacy) => legacy.has_uncompressed_preparation(),
        }
    }

    fn refs(&self) -> PyResult<Vec<&str>> {
        match self.prepared.as_ref() {
            PreparedRead::Compact(compact) => compact.visible_refs().map_err(compact_error),
            PreparedRead::Legacy(legacy) => legacy.visible_refs().map_err(|error| capture_error(error.into())),
        }
    }

    #[pyo3(signature = (labels, layout = None))]
    fn visual_names(&self, labels: Vec<String>, layout: Option<view::VisualLayout>) -> Vec<String> {
        match self.prepared.as_ref() {
            PreparedRead::Compact(compact) => view::visual_names(
                compact.prepared_capture(), labels, Some(compact), layout.as_ref(),
            ),
            PreparedRead::Legacy(legacy) => view::visual_names(legacy.prepared_capture(), labels, None, None),
        }
    }

    fn recovery_units(&self) -> usize {
        match self.prepared.as_ref() {
            PreparedRead::Compact(compact) => compact.projected_roots().flat_map(|root| &root.groups.groups)
                .map(|group| group.recovery_units).max().unwrap_or(self.recovery_prefix),
            PreparedRead::Legacy(_) => self.recovery_prefix,
        }
    }

    #[pyo3(signature = (scope, indent, details, checkpoint=None, used_note_lines=0))]
    fn comparison(
        &self, py: Python<'_>, scope: Vec<Option<String>>, indent: i64, details: bool, checkpoint: Option<Py<PyAny>>, used_note_lines: usize,
    ) -> PyResult<delivery::NativeCurrent> {
        py.detach(|| run_delivery(checkpoint.as_ref(), |budget| match self.prepared.as_ref() {
            PreparedRead::Compact(compact) if !details => delivery::public_comparison(compact, scope, indent, self.model_render(budget)?, used_note_lines, budget),
            PreparedRead::Compact(compact) => delivery::comparison(compact, scope, indent, details, budget),
            PreparedRead::Legacy(legacy) if !details && !legacy.has_uncompressed_preparation() => {
                delivery::legacy_model_comparison(legacy, scope, indent, self.model_render(budget)?, used_note_lines, budget)
            }
            PreparedRead::Legacy(legacy) => delivery::legacy_comparison(legacy, scope, indent, DisplayOptions {
                compact: self.compact, public_api: self.public_api, details,
            }, budget),
        }))
    }

    #[pyo3(signature = (details, checkpoint=None))]
    fn render(&self, py: Python<'_>, details: bool, checkpoint: Option<Py<PyAny>>) -> PyResult<delivery::NativeRendered> {
        py.detach(|| run_delivery(checkpoint.as_ref(), |budget| match self.prepared.as_ref() {
            _ if !details => Ok(self.model_render(budget)?.clone()),
            PreparedRead::Compact(compact) => delivery::render(compact, details, budget),
            PreparedRead::Legacy(legacy) => delivery::legacy_render(legacy, details, budget),
        }))
    }

    fn inline_child_refs(&self) -> PyResult<Vec<&str>> {
        match self.prepared.as_ref() {
            PreparedRead::Compact(compact) => delivery::inline_child_refs(compact),
            PreparedRead::Legacy(legacy) => delivery::legacy_inline_child_refs(legacy),
        }
    }
}

pub(crate) fn register(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<NativeReadReferences>()?;
    module.add_class::<NativeReadFrame>()?;
    module.add_class::<NativeReadCapture>()?;
    module.add_class::<NumberedReadCapture>()?;
    module.add_class::<NativePrepared>()?;
    delivery::register(module)?;
    module.add("NATIVE_READ_CALLBACK_CONTRACT", 1)?;
    module.add_function(wrap_pyfunction!(open_read_frame, module)?)?;
    module.add_function(wrap_pyfunction!(open_read_envelope, module)?)
}

#[cfg(test)]
mod tests {
    use super::{callback_unchanged, replace_callback_nodes, wire, Value};

    #[test]
    fn unchanged_callback_nodes_reuse_the_admitted_query() {
        let original = wire::decode_json(br#"{"nodes":[{"id":"root","value":[-0.0,1,true]}],"read":{}}"#).unwrap();
        let same = wire::decode_json(br#"[ {"id":"root", "value":[-0.0, 1, true]} ]"#).unwrap();
        assert!(callback_unchanged(Some(&original), &same, false));
        assert!(callback_unchanged(Some(&original), &original, true));
        assert!(!callback_unchanged(None, &same, false));
        assert!(!callback_unchanged(Some(&original), &same, true));
        for changed in [
            br#"[{"id":"root","value":[0.0,1,true]}]"#.as_slice(),
            br#"[{"id":"root","value":[-0.0,1.0,true]}]"#,
            br#"[{"id":"root","value":[-0.0,1,1]}]"#,
            br#"[{"value":[-0.0,1,true],"id":"root"}]"#,
            br#"[{"id":"root","value":[-0.0,true,1]}]"#,
        ] {
            assert!(!callback_unchanged(Some(&original), &wire::decode_json(changed).unwrap(), false));
        }
        let changed = wire::decode_json(br#"{"nodes":[{"id":"root","value":[-0.0,1,true]}],"read":{"a":0}}"#).unwrap();
        assert!(!callback_unchanged(Some(&original), &changed, true));
    }

    #[test]
    fn ordinary_callback_uses_only_the_original_indexed_nodes() {
        let original = wire::decode_json(br#"{"nodes":[{"id":"root","properties":[]}],"read":{"capture":"original"}}"#).unwrap();
        let edited = wire::decode_json(br#"[{"id":"root","properties":[{"key":"new"}]}]"#).unwrap();
        let replaced = replace_callback_nodes(original.clone(), edited.clone()).unwrap();
        assert_eq!(replaced.get("read"), original.get("read"));
        assert_eq!(replaced.get("nodes"), Some(&edited));
        let other = wire::decode_json(br#"[{"id":"other","properties":[]}]"#).unwrap();
        assert!(replace_callback_nodes(original, other).is_none());
        assert!(replace_callback_nodes(replaced, Value::Null).is_none());
    }
}
