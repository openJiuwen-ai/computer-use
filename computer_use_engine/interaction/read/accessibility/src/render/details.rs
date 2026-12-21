// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Captured diagnostics and uncompressed records, independent of the UI provider.

use std::collections::HashMap;
use std::fmt::Write;

use crate::{capture::ReadCapture, numbering::{NodeId, PartAliases}};
use super::super::value::{diagnostic, Value};
use super::text::{json, JsonFormat};
use super::{quoted, RenderedNode, RenderedSection, TextError};

const FIRST_FIELDS: [&str; 9] = [
    "role",
    "identifier",
    "url",
    "role_description",
    "name",
    "description",
    "control_value.value",
    "text.content",
    "numeric_value.value",
];

type Result<T> = std::result::Result<T, TextError>;

fn text(value: &str) -> Value {
    Value::text(value.to_owned())
}

fn map<const N: usize>(items: [(&str, Value); N]) -> Value {
    Value::Map(items.into_iter().map(|(key, value)| (key.to_owned(), value)).collect())
}

fn member_text<'a>(item: &'a Value, key: &'static str) -> Result<&'a str> {
    item.get(key).and_then(Value::as_str).ok_or(TextError::Invalid(key))
}

fn member_seq<'a>(item: &'a Value, key: &'static str) -> Result<&'a [Value]> {
    item.get(key).and_then(Value::as_seq).ok_or(TextError::Invalid(key))
}

fn encode_issue(issue: &Value, typed_alternatives: Option<&Value>) -> Result<Value> {
    let continuation = issue.get("continuation").filter(|value| **value != Value::Null);
    let continuation = continuation.map_or(Value::Null, |value| Value::Map(
        ["token", "kind", "consistency", "unit", "total", "delivered"].into_iter()
            .filter_map(|key| value.get(key).filter(|value| **value != Value::Null)
                .map(|value| (key.to_owned(), diagnostic::encode(value))))
            .collect(),
    ));
    let value = map([
        ("path", Value::Seq(member_seq(issue, "path")?.to_vec())),
        ("state", text(member_text(issue, "state")?)),
        ("detail", issue.get("detail").cloned().unwrap_or(Value::Null)),
        ("continuation", continuation),
        (
            "alternatives",
            typed_alternatives.cloned().unwrap_or_else(||
                issue.get("alternatives").map_or_else(|| Value::Seq(Vec::new()), diagnostic::encode)),
        ),
    ]);
    Ok(value)
}

fn issue_node(issue: &Value) -> Option<&Value> {
    let path = issue.get("path")?.as_seq()?;
    (path.first()?.as_str()? == "nodes").then_some(())?;
    path.get(1)
}

fn belongs_to(value: &Value, token: &str) -> bool {
    match value {
        Value::Text(value) => value == token,
        Value::BigInt(value) => value == token,
        Value::Int(value) => value.to_string() == token,
        _ => false,
    }
}

pub(crate) fn render_issues<'a>(
    session: &str, observation: &str, alternatives: Option<&Value>, element: Option<&str>,
    indexed: impl Iterator<Item = (usize, &'a Value)>, alias: impl Fn(&str) -> Option<Value>,
) -> Result<(String, Vec<Value>)> {
    let mut records = Vec::new();
    for (index, issue) in indexed {
        let owner = issue_node(issue);
        if owner.zip(element).is_some_and(|(owner, element)| !belongs_to(owner, element)) {
            continue;
        }
        let reference = owner.and_then(Value::as_str)
            .and_then(&alias).unwrap_or(Value::Null);
        records.push(map([
            ("index", Value::Int(index as i64)),
            ("ref", reference),
            ("issue", encode_issue(issue, alternatives.and_then(|items| items.get(&index.to_string())))?),
        ]));
    }
    if records.is_empty() {
        return Ok((String::new(), records));
    }
    let identity = map([("session", text(session)), ("observation", text(observation))]);
    let mut body = format!("Native read issues {}:", json(&identity, JsonFormat::Diagnostic)?);
    for record in &records {
        body.push_str("\n\t");
        body.push_str(&json(record, JsonFormat::Diagnostic)?);
    }
    Ok((body, records))
}

/// Positions in immutable capture arrays, never a display number or a
/// rendered detail. Fact rows already follow observation node order.
#[derive(Default)]
pub(crate) struct DetailIndex {
    relations: HashMap<NodeId, Vec<usize>>,
    issues: HashMap<NodeId, Vec<usize>>,
    global: Vec<usize>,
}

impl DetailIndex {
    fn build(capture: &ReadCapture, edges: &[Value], issues: &[Value]) -> Self {
        capture.work.capture("detail_index_builds");
        let mut out = Self::default();
        for (i, edge) in edges.iter().enumerate() {
            if let Some(id) = edge.get("source").and_then(Value::as_str).and_then(|s| capture.ordinal(s)) {
                out.relations.entry(id).or_default().push(i);
            }
        }
        for (i, issue) in issues.iter().enumerate() {
            let id = match issue_node(issue) {
                None => { out.global.push(i); continue; }
                Some(Value::Text(token)) => capture.ordinal(token),
                Some(Value::BigInt(token)) => capture.ordinal(token),
                Some(Value::Int(number)) => capture.ordinal(&number.to_string()),
                _ => None,
            };
            if let Some(id) = id { out.issues.entry(id).or_default().push(i); }
        }
        out
    }
}

enum DetailRows<'a> {
    All {
        references: HashMap<&'a str, &'a str>,
        aliases: HashMap<&'a str, &'a str>,
        nodes: HashMap<&'a str, &'a Value>,
        relations: HashMap<&'a str, Vec<&'a Value>>,
    },
    One {
        capture: &'a ReadCapture,
        aliases: &'a PartAliases,
        reference: &'a str,
        token: &'a str,
        node: &'a Value,
        relations: Vec<&'a Value>,
        issues: Vec<usize>,
    },
}

pub(crate) struct DetailSource<'a> {
    pub(crate) backend: &'a str,
    pub(crate) session: &'a str,
    pub(crate) observation: &'a str,
    pub(crate) scope: &'a [Value],
    facts: &'a Value,
    issues: &'a [Value],
    typed_alternatives: Option<&'a Value>,
    rows: DetailRows<'a>,
}

impl<'a> DetailSource<'a> {
    pub(crate) fn new(
        backend: &'a str,
        session: &'a str,
        observation: &'a str,
        scope: &'a [Value],
        facts: &'a Value,
        issues: &'a [Value],
        refs: impl IntoIterator<Item = (&'a str, &'a str)>,
    ) -> Result<Self> {
        let mut references = HashMap::new();
        let mut aliases = HashMap::new();
        for (reference, token) in refs {
            if references.insert(reference, token).is_some() || aliases.insert(token, reference).is_some() {
                return Err(TextError::Invalid("duplicate detail alias"));
            }
        }
        let mut nodes = HashMap::new();
        for node in member_seq(facts, "nodes")? {
            nodes.insert(member_text(node, "node")?, node);
        }
        let mut relations = HashMap::<_, Vec<_>>::new();
        for relation in member_seq(facts, "relations")? {
            relations
                .entry(member_text(relation, "source")?)
                .or_default()
                .push(relation);
        }
        Ok(Self {
            backend,
            session,
            observation,
            scope,
            facts,
            issues,
            typed_alternatives: None,
            rows: DetailRows::All { references, aliases, nodes, relations },
        })
    }

    pub(crate) fn for_element(
        capture: &'a ReadCapture, aliases: &'a PartAliases, id: NodeId, reference: &'a str, scope: &'a [Value],
    ) -> Result<Self> {
        let snapshot = &capture.snapshot;
        let facts = &snapshot.facts;
        let token = &capture.tokens()[id.0];
        let node = member_seq(facts, "nodes")?.get(id.0)
            .filter(|node| node.get("node").and_then(Value::as_str) == Some(token))
            .ok_or(TextError::Invalid("detail row identity"))?;
        let edges = member_seq(facts, "relations")?;
        let issues = member_seq(&snapshot.observation, "issues")?;
        let index = capture.detail_index.get_or_init(|| DetailIndex::build(capture, edges, issues));
        let relations = index.relations.get(&id).into_iter().flatten().map(|&i| &edges[i]).collect();
        let mut selected = index.global.clone();
        selected.extend(index.issues.get(&id).into_iter().flatten().copied());
        selected.sort_unstable();
        Ok(Self {
            backend: member_text(&snapshot.observation, "backend")?,
            session: capture.part().session,
            observation: snapshot.observation.get("id").and_then(Value::as_str).unwrap_or_default(),
            scope, facts, issues, typed_alternatives: snapshot.metadata.get("issue_alternatives"),
            rows: DetailRows::One { capture, aliases, reference, token, node, relations, issues: selected },
        })
    }

    fn token(&self, reference: &str) -> Option<&'a str> {
        match &self.rows {
            DetailRows::All { references, .. } => references.get(reference).copied(),
            DetailRows::One { reference: key, token, .. } => (*key == reference).then_some(*token),
        }
    }

    fn alias(&self, token: &str) -> Option<Value> {
        match &self.rows {
            DetailRows::All { aliases, .. } => Some(text(aliases.get(token)?)),
            DetailRows::One { capture, aliases, .. } => Some(Value::text(aliases.alias(capture.ordinal(token)?)?.to_string())),
        }
    }

    fn node(&self, token: &str) -> Option<&'a Value> {
        match &self.rows {
            DetailRows::All { nodes, .. } => nodes.get(token).copied(),
            DetailRows::One { token: key, node, .. } => (*key == token).then_some(*node),
        }
    }

    fn relations(&self, token: &str) -> &[&'a Value] {
        match &self.rows {
            DetailRows::All { relations, .. } => relations.get(token).map(Vec::as_slice).unwrap_or_default(),
            DetailRows::One { relations, .. } => relations,
        }
    }

    #[cfg(test)]
    pub(crate) fn with_typed_alternatives(mut self, alternatives: Option<&'a Value>) -> Self {
        self.typed_alternatives = alternatives;
        self
    }

    pub(crate) fn read_issues(&self, element: Option<&str>) -> Result<(String, Vec<Value>)> {
        let format = |i: usize| (i, &self.issues[i]);
        match (&self.rows, element) {
            (DetailRows::One { issues, token, .. }, Some(wanted)) if *token == wanted => render_issues(
                self.session, self.observation, self.typed_alternatives, element,
                issues.iter().copied().map(format), |token| self.alias(token),
            ),
            _ => render_issues(
                self.session, self.observation, self.typed_alternatives, element,
                self.issues.iter().enumerate(), |token| self.alias(token),
            ),
        }
    }

    fn record(&self, reference: &str, node: &Value, first_fields: &[&str]) -> Result<String> {
        let mut output = format!("{reference} native element");
        let token = member_text(node, "node")?;
        let paths = node.get("fieldPaths").and_then(Value::as_map).ok_or(TextError::Invalid("fieldPaths"))?;
        let ordered = first_fields
            .iter()
            .copied()
            .filter(|name| paths.iter().any(|(key, _)| key == name))
            .chain(paths.iter().map(|(key, _)| key.as_str()).filter(|name| !first_fields.contains(name)));
        let values = node.get("values").ok_or(TextError::Invalid("values"))?;
        let status = node.get("fieldStatus").ok_or(TextError::Invalid("fieldStatus"))?;
        for name in ordered {
            let name_text = quoted(name);
            if let Some(value) = values.get(name) {
                let value = json(value, JsonFormat::Literal)?;
                let _ = write!(output, "\n\t{name_text}: {value}");
            }
            if let Some(value) = status.get(name) {
                let expanded = crate::facts::field_status_details(value, self.issues)
                    .ok_or(TextError::Invalid("field issue index"))?;
                let value = json(&expanded, JsonFormat::Literal)?;
                let _ = write!(output, "\n\t{name_text} status: {value}");
            }
        }
        let actions = node.get("actions").ok_or(TextError::Invalid("actions"))?;
        let _ = write!(output, "\n\tNative actions: {}", json(&crate::action_keys::details(actions), JsonFormat::Literal)?);
        for relation in self.relations(token) {
            let property = quoted(member_text(relation, "property")?);
            let mut fields = relation
                .as_map()
                .ok_or(TextError::Invalid("relation"))?
                .iter()
                .filter(|(key, _)| !matches!(key.as_str(), "source" | "property" | "targets"))
                .cloned()
                .collect::<Vec<_>>();
            let mut targets = Vec::new();
            for item in member_seq(relation, "targets")? {
                let token = item.as_str().ok_or(TextError::Invalid("relation target"))?;
                let target = self.alias(token).unwrap_or_else(|| map([("native", text(token)), ("ref", Value::Null)]));
                targets.push(target);
            }
            fields.push(("targets".to_owned(), Value::Seq(targets)));
            let _ = write!(
                output,
                "\n\tRelation {property}: {}",
                json(&Value::Map(fields), JsonFormat::Literal)?
            );
        }
        Ok(output)
    }

    pub(crate) fn element_source(&self, reference: &str) -> Result<String> {
        let token = self.token(reference).ok_or(TextError::Invalid("element was not recorded"))?;
        self.render_element(reference, token)
    }

    fn render_element(&self, reference: &str, token: &str) -> Result<String> {
        let identity = map([
            ("backend", text(self.backend)),
            ("session", text(self.session)),
            ("observation", text(self.observation)),
            ("node", text(token)),
            ("scope", Value::Seq(self.scope.to_vec())),
            (
                "observed",
                self.facts
                    .get("observed")
                    .cloned()
                    .unwrap_or_else(|| Value::Map(Vec::new())),
            ),
        ]);
        let mut output = format!("Source: {}\n", json(&identity, JsonFormat::Literal)?);
        if let Some(node) = self.node(token) {
            if node.get("observed").and_then(Value::as_bool) == Some(false) {
                output.push_str("Collection: referenced element was not expanded; retained boundary facts follow.\n");
            }
            output.push_str(&self.record(reference, node, &FIRST_FIELDS)?);
        } else {
            let _ = write!(
                output,
                "{reference} native element: referenced but not collected in this capture."
            );
        }
        let (issues, _) = self.read_issues(Some(token))?;
        if !issues.is_empty() {
            output.push('\n');
            output.push_str(&issues);
        }
        Ok(output)
    }

    pub(crate) fn fallback(
        &self,
        members: &[String],
        error: &str,
        detail: &str,
        refresh: bool,
    ) -> Result<RenderedSection> {
        let root = members.first().ok_or(TextError::Invalid("fallback root"))?;
        let prefix = format!(
            "Presentation fallback for {root}: uncompressed collected facts ({error}: {}). Relations: element references.",
            quoted(detail),
        );
        let mut text = prefix.clone();
        let mut nodes = Vec::with_capacity(members.len());
        for reference in members {
            let token = self.token(reference).ok_or(TextError::Invalid("fallback reference"))?;
            let node = self.node(token).ok_or(TextError::Invalid("fallback node"))?;
            let record = self.record(reference, node, &[])?;
            text.push('\n');
            text.push_str(&record);
            nodes.push(RenderedNode {
                reference: reference.clone(),
                content: format!("{reference} native element"),
                text: record,
                ..RenderedNode::default()
            });
        }
        Ok(RenderedSection {
            decorations: Default::default(),
            shared: Vec::new(),
            selection_literals: Vec::new(),
            empty_values: Default::default(),
            retry_details: Default::default(),
            comparison_keys: Default::default(),
            record_fields: Vec::new(),
            local_status: Vec::new(),
            text,
            nodes,
            prefix,
            suffix: String::new(),
            frame_hint: None,
            viewport_notes: Vec::new(),
            viewport_root: None,
            refresh,
        })
    }
}

pub(crate) fn element_details(reference: &str, sources: &[DetailSource<'_>]) -> Result<String> {
    let mut selected = Vec::new();
    let mut identity = None;
    let mut instance = None;
    for source in sources {
        let Some(token) = source.token(reference) else {
            continue;
        };
        let key = (source.backend, source.session, token);
        if identity.replace(key).is_some_and(|previous| previous != key) {
            return Err(TextError::Invalid("conflicting captured identities"));
        }
        if let Some(current) = source.scope.get(1).filter(|value| **value != Value::Null) {
            if instance.replace(current).is_some_and(|previous| previous != current) {
                return Err(TextError::Invalid("conflicting captured identities"));
            }
        }
        if !selected.iter().any(|(previous, _): &(&DetailSource<'_>, _)| {
            std::ptr::eq(previous.facts, source.facts) && previous.scope == source.scope
        }) {
            selected.push((source, token));
        }
    }
    if selected.is_empty() {
        return Err(TextError::Invalid("element was not recorded"));
    }
    let mut output = format!("Captured element {reference}:");
    for (source, token) in selected {
        output.push_str("\n\n");
        output.push_str(&source.render_element(reference, token)?);
    }
    Ok(output)
}

pub(crate) fn detail_slice(text: &str, start: usize, length: usize) -> Option<(&str, usize, usize)> {
    let end = start.checked_add(length)?;
    let mut start_byte = None;
    let mut end_byte = None;
    let mut total = 0;
    for (index, (offset, _)) in text.char_indices().enumerate() {
        if index == start {
            start_byte = Some(offset);
        }
        if index == end {
            end_byte = Some(offset);
        }
        total = index + 1;
    }
    let start_byte = if total == start { text.len() } else { start_byte? };
    let end_byte = end_byte.unwrap_or(text.len());
    Some((&text[start_byte..end_byte], end.min(total), total))
}
