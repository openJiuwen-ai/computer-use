// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use std::collections::{HashMap, HashSet};

use super::{
    super::{active_text, flag, has_value}, BlockId, Classified, GroupError, GroupRequest, NodeId,
    Result, Value,
};
use crate::render::atoms::Format;

pub(super) fn seq(value: Option<&Value>) -> &[Value] { value.and_then(Value::as_seq).unwrap_or_default() }
pub(super) fn field<'a>(value: &'a Value, field: &str) -> Option<&'a str> { value.get(field).and_then(Value::as_str) }
pub(super) fn present(value: Option<&Value>) -> bool { value.is_some_and(|value| !matches!(value, Value::Null)) }

impl<'r, 'a> Classified<'r, 'a> {
    pub(super) fn native(&self, id: NodeId) -> Option<&'a Value> {
        self.native_nodes.get(self.request.tokens.get(id.0)?.as_str()).copied()
    }

    pub(super) fn reference(&self, id: NodeId) -> Result<&str> {
        self.request.atoms.source_references.get(&id).map(String::as_str)
            .or_else(|| self.request.projection.node(id).map(|node| node.reference.as_str()))
            .or_else(|| self.request.semantic.get("refs").and_then(Value::as_map).and_then(|aliases|
                aliases.iter().find(|(_, token)| token.as_str().and_then(|token| self.aliases.get(token)) == Some(&id))
                    .map(|(reference, _)| reference.as_str())))
            .ok_or(GroupError::MissingSource(id))
    }

    pub(super) fn refs(&self, children: &[BlockId]) -> Result<Vec<NodeId>> {
        let mut refs = Vec::new();
        for child in children {
            refs.extend(self.members.get(child).ok_or(GroupError::MissingBlock(*child))?);
        }
        Ok(refs)
    }

    fn sources(&self, id: NodeId) -> Result<impl Iterator<Item = NodeId> + use<'_, 'r, 'a>> {
        let slots = match self.request.atoms.atoms.get(&id) {
            Some(atom) => atom.slots.as_slice(),
            None if !self.request.atoms.demand.full(id) => &[],
            None => return Err(GroupError::MissingSource(id)),
        };
        Ok(std::iter::once(id)
            .chain(self.folded_sources.get(&id).into_iter().flatten().copied())
            .chain(slots.iter().flat_map(|slot| slot.facts.iter().map(|fact| fact.key.source)))
            .filter(|id| self.recovery_rank.contains_key(id)))
    }

    pub(super) fn recovery(&self, projected: &[NodeId]) -> Result<Vec<NodeId>> {
        let mut ordered = Vec::with_capacity(projected.len());
        for &id in projected {
            ordered.extend(self.sources(id)?);
        }
        let projection = self.request.projection;
        projection.work.count(projection.root, "group_recovery_sources", ordered.len());
        ordered.sort_unstable_by_key(|id| self.recovery_rank[id]);
        ordered.dedup();
        Ok(ordered)
    }

    pub(super) fn permits_descendants(&self, block: BlockId) -> Result<bool> {
        let block = self.request.interface.block(block).ok_or(GroupError::MissingBlock(block))?;
        for id in &block.source_refs {
            if let Some(node) = self.native(*id) {
                if matches!(field(node, "role"), Some("window" | "web_area" | "scroll_area" | "table" | "list")) {
                    let state = node.get("states");
                    if !flag(state.and_then(|state| state.get("modal"))) && !flag(state.and_then(|state| state.get("editable"))) {
                        continue;
                    }
                }
            }
            if self.protections.get(id).is_some_and(|reasons| reasons.iter().any(|reason|
                !matches!(*reason, "incomplete-relation" | "incomplete-child-coverage")))
            {
                return Ok(false);
            }
        }
        Ok(true)
    }
}

fn reason(reasons: &mut Vec<&'static str>, value: &'static str) {
    if !reasons.contains(&value) { reasons.push(value); }
}

fn protections(
    classified: &Classified<'_, '_>,
    id: NodeId,
    uncertain: &HashSet<&str>,
) -> Vec<&'static str> {
    let request = classified.request;
    let Some(native) = classified.native(id) else { return vec!["missing-native-source"] };
    let node = request.projection.node(id);
    let view = |key: &str| node.and_then(|node| node.native_fields.iter().find(|(name, _)| name == key)).map(|(_, value)| value);
    let role = field(native, "role");
    let mut result = Vec::new();
    if !matches!(role, Some("static_text" | "heading" | "paragraph" | "group" | "section" | "list" | "list_item"
        | "row" | "cell" | "column" | "document"))
    {
        result.push("independent-or-unknown-role");
    }
    if let Some(actions) = native.get("actions").and_then(Value::as_seq) {
        if actions.iter().enumerate().any(|(index, action)| {
            let kind = field(action, "kind");
            action.get("available") != Some(&Value::Bool(false))
                && (present(action.get("key")) || !matches!(kind, Some("focus" | "set_value" | "replace_selection")))
                && kind != Some("scroll_into_view")
                && (kind != Some("show_menu") || present(action.get("key")))
                && !request.deferred_actions.is_some_and(|actions| actions.contains(&(id, index)))
        }) {
            result.push("independent-actions");
        }
    } else {
        result.push("unknown-actions");
    }
    if ["click", "typeText", "replaceText", "focus"].iter().any(|key|
        view("capabilities").and_then(|items| items.get(key)).and_then(Value::as_str) == Some("available"))
    {
        result.push("independent-input");
    }
    let state = |key: &str| native.get("states").and_then(|items| items.get(key));
    if ["focused", "focusable", "selected", "selectable", "editable", "protected", "busy", "modal", "has_popup", "virtualized"]
        .iter().any(|key| flag(state(key)))
        || state("enabled") == Some(&Value::Bool(false)) || present(state("checked"))
        || present(state("expanded")) && matches!(role, Some("row" | "list_item"))
        || ["visible", "showing"].iter().any(|key| state(key) == Some(&Value::Bool(false)))
    {
        result.push("active-or-important-state");
    }
    let read_only = |group: &str| native.get(group).and_then(|group| group.get("read_only"));
    if read_only("text") == Some(&Value::Bool(false)) || active_text(native) {
        result.push("input-or-selection");
    }
    if role == Some("document") && read_only("text") != Some(&Value::Bool(true)) {
        result.push("unconfirmed-readonly-document");
    }
    if ["control_value", "numeric_value"].iter().any(|group| read_only(group) == Some(&Value::Bool(false))) {
        result.push("writable-value");
    }
    if seq(native.get("supplements")).iter().any(|item| {
        let key = field(item, "key").unwrap_or_default();
        !key.starts_with("provider.") && !(key == "disclosing" && item.get("value") == Some(&Value::Bool(false)))
    }) {
        result.push("additional-native-meaning");
    }
    if request.tokens.get(id.0).is_some_and(|token| uncertain.contains(token.as_str())) {
        result.push("native-uncertainty");
    }
    if ["error", "invalid", "blockedBy", "modified", "unsaved"].iter().any(|key| has_value(view(key))) {
        result.push("error-or-blocked-state");
    }
    for (_, relation) in native.get("relations").and_then(Value::as_map).into_iter().flatten() {
        let kind = field(relation, "kind");
        let targets = seq(relation.get("targets"));
        if !matches!(kind, Some("children" | "parent" | "window")) && !targets.is_empty() {
            reason(&mut result, "independent-semantic-relation");
        }
        let total = relation.get("total").filter(|value| !matches!(value, Value::Null));
        if (kind == Some("children") || !targets.is_empty() || total.is_some_and(|total| *total != Value::Int(0)))
            && (field(relation, "evidence") == Some("candidate") || field(relation, "enumeration") != Some("enumerated")
                || relation.get("offset").is_some_and(|offset| !matches!(offset, Value::Null | Value::Int(0)))
                || total.is_some_and(|total| *total != Value::Int(targets.len() as i64)))
        {
            reason(&mut result, "incomplete-relation");
        }
    }
    if let Some(atom) = request.atoms.atoms.get(&id) {
        if !atom.actions.is_empty() || atom.actions_unavailable { result.push("displayed-or-unknown-actions"); }
        if !atom.states.is_empty() { result.push("displayed-state"); }
        if atom.coverage.partial() || atom.coverage.unexpanded_menu { result.push("incomplete-child-coverage"); }
        if atom.slots.iter().any(|slot|
            slot.protection.is_some() || matches!(slot.format, Format::Unavailable | Format::Selection | Format::Span | Format::Preview))
        {
            result.push("protected-display-field");
        }
        if atom.slots.iter().flat_map(|slot| &slot.facts).any(|fact| {
            request.tokens.get(fact.key.source.0).is_none_or(|token| !classified.aliases.contains_key(token.as_str()))
        }) {
            result.push("unresolved-field-source");
        }
    }
    result
}

pub(super) fn uncertain(snapshot: &Value) -> HashSet<&str> {
    seq(snapshot.get("issues")).iter().filter_map(|issue| {
        if matches!(field(issue, "state"), Some("absent" | "unsupported")) { return None; }
        let [Value::Text(scope), Value::Text(token), ..] = seq(issue.get("path")) else { return None };
        (scope == "nodes").then_some(token.as_str())
    }).collect()
}

/// Each source occurs once in the validated block tree. All descendants
/// are contiguous in traversal order, even for an unprinted wrapper.
#[derive(Default)]
pub(super) struct Membership {
    members: Vec<NodeId>,
    ranges: HashMap<BlockId, std::ops::Range<usize>>,
    protected: Vec<usize>,
}

impl Membership {
    fn get(&self, child: &BlockId) -> Option<&[NodeId]> {
        self.members.get(self.ranges.get(child)?.clone())
    }

    pub(super) fn safe(&self, child: BlockId) -> Result<bool> {
        let range = self.ranges.get(&child).ok_or(GroupError::MissingBlock(child))?;
        Ok(!range.is_empty() && self.protected[range.start] == self.protected[range.end])
    }

    fn build(classified: &Classified<'_, '_>) -> Result<Self> {
        let request = classified.request;
        let mut index = Self::default();
        index.protected.push(0);
        let mut protected = 0;
        let mut pending: Vec<_> = request.interface.roots.iter().rev().map(|root| (*root, false)).collect();
        while let Some((id, entered)) = pending.pop() {
            if entered {
                index.ranges.get_mut(&id).expect("visited block").end = index.members.len();
                continue;
            }
            let block = request.interface.block(id).ok_or(GroupError::MissingBlock(id))?;
            if index.ranges.insert(id, index.members.len()..0).is_some() { return Err(GroupError::InvalidMembership); }
            for &source in &block.source_refs {
                index.members.push(source);
                if classified.sources(source)?.any(|id| classified.protections.contains_key(&id)) { protected += 1; }
                index.protected.push(protected);
            }
            pending.push((id, true));
            pending.extend(block.children.iter().rev().map(|child| (*child, false)));
        }
        let p = request.projection;
        p.work.count(p.root, "group_members", index.members.len());
        p.work.count(p.root, "group_recovery_sources", 0);
        Ok(index)
    }
}

pub(super) fn classify<'r, 'a>(request: &'r GroupRequest<'a>) -> Result<Classified<'r, 'a>> {
    let capture = ["backend", "session", "id"].map(|field| request.snapshot.observation.get(field).and_then(Value::as_str));
    let [Some(backend), Some(session), Some(id)] = capture else { return Err(GroupError::MissingCapture) };
    let token_index: HashMap<_, _> = request.tokens.iter().enumerate().map(|(i, token)| (token.as_str(), NodeId(i))).collect();
    let mut aliases = HashMap::new();
    let mut recovery_rank = HashMap::new();
    for &id in &request.projection.source_order {
        let next = recovery_rank.len();
        recovery_rank.entry(id).or_insert(next);
    }
    let references = request.semantic.get("refs").and_then(Value::as_map).unwrap_or_default();
    for (_, token) in references {
        let source = token.as_str().and_then(|token| token_index.get(token).map(|&id| (token, id)));
        if let Some((token, id)) = source {
            aliases.insert(token, id);
            let next = recovery_rank.len();
            recovery_rank.entry(id).or_insert(next);
        }
    }
    let nodes = request.snapshot.observation.get("nodes").and_then(Value::as_map).unwrap_or_default();
    let mut native_nodes = HashMap::with_capacity(nodes.len());
    for (token, node) in nodes {
        // Preserve Value::get semantics even when classifying a partial capture.
        native_nodes.entry(token.as_str()).or_insert(node);
    }
    let mut folded_sources = HashMap::<NodeId, Vec<NodeId>>::new();
    for &(source, owner) in &request.projection.folded_into {
        folded_sources.entry(owner).or_default().push(source);
    }
    let mut classified = Classified {
        request, protections: HashMap::new(), members: Membership::default(),
        native_nodes, native_fields: Default::default(),
        capture: [backend, session, id].map(str::to_owned), aliases, recovery_rank, folded_sources,
    };
    let uncertain = uncertain(&request.snapshot.observation);
    for id in &request.projection.source_order {
        let mut reasons = protections(&classified, *id, &uncertain);
        if !request.atoms.demand.full(*id) { reasons.push("owned-caption"); }
        if !reasons.is_empty() { classified.protections.insert(*id, reasons); }
    }
    for (_, native) in nodes {
        for (_, relation) in native.get("relations").and_then(Value::as_map).into_iter().flatten() {
            if matches!(field(relation, "kind"), Some("children" | "parent" | "window")) { continue; }
            for target in seq(relation.get("targets")).iter().filter_map(Value::as_str) {
                if let Some(id) = classified.aliases.get(target) {
                    classified.protections.entry(*id).or_default().push("semantic-relation-endpoint");
                }
            }
        }
    }
    classified.members = Membership::build(&classified)?;
    Ok(classified)
}

pub(super) struct Field<'a> {
    pub(super) provider: &'a str,
    pub(super) value: &'a Value,
    pub(super) normalized: &'a Value,
}

pub(super) type Fields<'a> = HashMap<(NodeId, &'a str), Vec<Field<'a>>>;

/// Only eligible content or background groups need to bind recovered fields.
/// Keep capture values borrowed until a slot actually needs an owned copy.
pub(super) fn fields<'a>(classified: &Classified<'_, 'a>) -> Fields<'a> {
    let request = classified.request;
    let references = request.semantic.get("refs").and_then(Value::as_map).unwrap_or_default();
    let mut reference_ids = HashMap::with_capacity(references.len());
    for (reference, token) in references {
        let source = token.as_str().and_then(|token| classified.aliases.get(token)).copied();
        reference_ids.entry(reference.as_str()).or_insert(source);
    }
    let mut fields = Fields::new();
    let records: HashMap<_, _> = seq(request.snapshot.facts.get("nodes")).iter().filter_map(|record|
        field(record, "node").map(|token| (token, record))).collect();
    for row in seq(request.semantic.get("fields")) {
        let (Some(reference), Some(provider), Some(field_value)) = (field(row, "ref"), field(row, "key"), row.get("value"))
            else { continue };
        let Some(source) = reference_ids.get(reference).copied().flatten() else { continue };
        let Some(record) = request.tokens.get(source.0).and_then(|token| records.get(token.as_str()).copied()) else { continue };
        if record.get("observed") == Some(&Value::Bool(false)) || field(field_value, "representation") != Some("field")
            || record.get("fieldPaths").and_then(|paths| paths.get(provider)).is_none()
            || record.get("fieldStatus").and_then(|items| items.get(provider))
                .and_then(|status| field(status, "state")).is_some_and(|state| state != "complete")
        {
            continue;
        }
        let Some(value) = record.get("values").and_then(|items| items.get(provider)) else { continue };
        let Some(attribute) = field(field_value, "field") else { continue };
        #[cfg(test)]
        super::INDEXED_FIELDS.set(super::INDEXED_FIELDS.get() + 1);
        fields.entry((source, attribute)).or_default().push(Field {
            provider, value, normalized: field_value.get("normalized").unwrap_or(&Value::Null),
        });
    }
    fields
}
