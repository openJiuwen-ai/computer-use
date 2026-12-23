// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use std::{collections::HashSet, num::NonZeroUsize};

use super::{
    field, put, text, Elision, ElisionKind, FactKey, NodeId, PresentedValue, Projection, ProjectionError, Result,
    Resolution, TextSource, Value, ValuePart, DISPLAY_FIELDS,
};

impl Projection {
    pub(super) fn display_node(&self, id: NodeId) -> Result<&super::ProjectionNode> {
        self.node(id).filter(|node| !node.fields.is_empty())
            .ok_or(ProjectionError::Invalid("unknown or unavailable display source"))
    }

    pub(super) fn admit_node(&self, id: NodeId) -> Result<()> {
        self.display_node(id).map(|_| ())
    }

    fn set_presented(&mut self, id: NodeId, name: &str, value: Value, provenance: PresentedValue) -> Result<()> {
        self.admit_node(id)?;
        if !DISPLAY_FIELDS.contains(&name) {
            return Err(ProjectionError::Invalid("not an editable presentation field"));
        }
        let node = self.node_mut(id)?;
        if let Some((_, current)) = node.fields.iter_mut().find(|(key, _)| key == name) {
            *current = value;
        } else {
            // Source fields retain their insertion order, followed by the
            // editor's new fields and then its independently added annotations.
            let added_fields = node.fields[node.source_display_size..].iter()
                .take_while(|(key, _)| DISPLAY_FIELDS.contains(&key.as_str())).count();
            let position = node.source_display_size + added_fields;
            node.fields.insert(position, (name.to_owned(), value));
        }
        if let Some((_, current)) = node.provenance.iter_mut().find(|(key, _)| key == name) {
            *current = provenance;
        } else {
            node.provenance.push((name.to_owned(), provenance));
        }
        Ok(())
    }

    pub(super) fn suppress(&mut self, id: NodeId, name: &str) -> Result<()> {
        self.set_presented(
            id,
            name,
            Value::text(String::new()),
            PresentedValue { parts: Vec::new(), separator: Some(String::new()) },
        )
    }

    pub(super) fn copy_field(&mut self, target: NodeId, source: NodeId, name: &str) -> Result<()> {
        let displayed = self.display_node(source)?.field(name);
        let original = self.node(source).and_then(|node| field(&node.native_fields, name));
        if displayed != original {
            return Err(ProjectionError::Invalid("presentation value has no matching source field"));
        }
        let value = original.cloned().ok_or(ProjectionError::Invalid("presentation source has no field"))?;
        self.set_presented(target, name, value.clone(), PresentedValue::original(&value, source, name))
    }

    pub(super) fn text_source(&mut self, id: NodeId, part: TextSource) -> Result<()> {
        let original = self.node(part.fact.source).and_then(|node| field(&node.native_fields, &part.fact.attribute));
        if original != Some(&part.text) {
            return Err(ProjectionError::Invalid("projection caption has no matching source field"));
        }
        self.node_mut(id)?.text_sources.push(part);
        Ok(())
    }

    pub(super) fn adopt(
        &mut self,
        id: NodeId,
        parts: &[TextSource],
        name: &str,
        separator: &str,
        preserve_occurrences: bool,
    ) -> Result<()> {
        self.admit_node(id)?;
        if !DISPLAY_FIELDS.contains(&name) {
            return Err(ProjectionError::Invalid("not an editable presentation field"));
        }
        let original = self.node(id).expect("admitted display source");
        for part in parts {
            let duplicate = original.text_sources.iter().any(|existing| {
                existing.fact == part.fact && existing.field == name && existing.text == part.text
            });
            if !duplicate {
                let source = self.node(part.fact.source)
                    .and_then(|node| field(&node.native_fields, &part.fact.attribute));
                if source != Some(&part.text) {
                    return Err(ProjectionError::Invalid("projection caption has no matching source field"));
                }
            }
        }
        let node = self.node_mut(id)?;
        for part in parts {
            if !node.text_sources.iter().any(|existing| {
                existing.fact == part.fact && existing.field == name && existing.text == part.text
            }) {
                let mut part = part.clone();
                part.field = name.to_owned();
                node.text_sources.push(part);
            }
            if !node.source_refs.contains(&part.fact.source) {
                node.source_refs.push(part.fact.source);
            }
        }
        let sources = if preserve_occurrences {
            parts.iter().map(|part| ValuePart { value: part.text.clone(), facts: vec![part.fact.clone()] }).collect()
        } else {
            let mut grouped: Vec<ValuePart> = Vec::new();
            for part in node.text_sources.iter().filter(|part| part.field == name) {
                if let Some(existing) = grouped.iter_mut().find(|existing| existing.value == part.text) {
                    existing.facts.push(part.fact.clone());
                } else {
                    grouped.push(ValuePart { value: part.text.clone(), facts: vec![part.fact.clone()] });
                }
            }
            grouped
        };
        // A single title already has the right bytes. Keep its shared
        // backing, even when several equivalent fields contributed facts.
        let value = if let [ValuePart { value: source @ Value::Text(_), .. }] = sources.as_slice() {
            let adopted = source.clone();
            if self.work.enabled() {
                let original = source.as_str().expect("text pattern");
                let shared = std::ptr::eq(original, adopted.as_str().expect("text clone"));
                self.work.count(self.root, "adopted_text_bytes", original.len());
                self.work.count(self.root, "composed_text_bytes", if shared { 0 } else { original.len() });
            }
            adopted
        } else {
            let values = sources.iter().map(|part| {
                text(&part.value).ok_or(ProjectionError::Invalid("presentation text composition requires string values"))
            }).collect::<Result<Vec<_>>>()?;
            let joined = values.join(separator);
            if self.work.enabled() {
                self.work.count(self.root, "adopted_text_bytes", values.iter().map(|value| value.len()).sum());
                self.work.count(self.root, "composed_text_bytes", joined.len());
            }
            Value::text(joined)
        };
        if let Some(index) = self.active_stage {
            let current = self.display_node(id)?;
            if current.field(name) != Some(&value) {
                let reference = current.reference.clone();
                self.stages[index].affected_refs.insert(reference);
            }
        }
        self.set_presented(id, name, value, PresentedValue { parts: sources, separator: Some(separator.to_owned()) })
    }

    pub(super) fn elide(
        &mut self,
        source: NodeId,
        kind: ElisionKind,
        destinations: Vec<NodeId>,
        rule: &'static str,
        event: &str,
        target: Option<NodeId>,
    ) -> Result<()> {
        self.admit_node(source)?;
        if (kind == ElisionKind::Fold && destinations.len() != 1)
            || (kind == ElisionKind::Empty && !destinations.is_empty())
        {
            return Err(ProjectionError::Invalid("invalid presentation elision destinations"));
        }
        for &destination in &destinations {
            self.admit_node(destination)?;
        }
        let mut change = self.source_change(source, event)?;
        if let Some(target) = target {
            let target = self.node(target).ok_or(ProjectionError::Invalid("unknown presentation target"))?;
            put(&mut change, "targetRef", Value::text(target.reference.clone()));
        }
        let next = Elision {
            source,
            kind,
            destinations,
            rule,
            evidence: vec![FactKey { source, attribute: "children".to_owned() }],
            resolution: Resolution::Pending,
        };
        let anchor = &mut self.sources.anchors[self.indexes[&source]];
        if let Some(index) = anchor.elision_index {
            self.elisions[index.get() - 1] = next;
        } else {
            self.elisions.push(next);
            anchor.elision_index = NonZeroUsize::new(self.elisions.len());
        }
        self.work.count(self.root, "elision_writes", 1);
        self.changes.push(Value::Map(change));
        Ok(())
    }

    fn source_change(&self, id: NodeId, kind: &str) -> Result<super::Fields> {
        let source = self.node(id).ok_or(ProjectionError::Invalid("unknown presentation source"))?;
        Ok(vec![
            ("sourceRef".to_owned(), Value::text(source.reference.clone())),
            ("kind".to_owned(), Value::text(kind.to_owned())),
        ])
    }

    pub(super) fn fold(&mut self, source: NodeId, owner: NodeId, rule: &'static str, event: &str) -> Result<()> {
        self.admit_node(source)?;
        self.admit_node(owner)?;
        let source_node = self.node(source).expect("admitted display source");
        let mut sources = source_node.source_refs.clone();
        sources.insert(0, source);
        let actions = if event == "label" {
            source_node.field("actions").and_then(Value::as_seq).filter(|actions| !actions.is_empty()).map(|actions| {
                actions.iter().map(|action| {
                    action.get("name").cloned().ok_or(ProjectionError::Invalid("semantic action has no name"))
                }).collect::<Result<Vec<_>>>()
            }).transpose()?
        } else {
            None
        };
        let anchor = &mut self.sources.anchors[self.indexes[&source]];
        if let Some(index) = anchor.fold_index {
            self.folded_into[index.get() - 1].1 = owner;
        } else {
            self.folded_into.push((source, owner));
            anchor.fold_index = NonZeroUsize::new(self.folded_into.len());
        }
        let target = self.node_mut(owner)?;
        for id in sources {
            if !target.source_refs.contains(&id) {
                target.source_refs.push(id);
            }
        }
        self.elide(source, ElisionKind::Fold, vec![owner], rule, event, Some(owner))?;
        if let Some(actions) = actions {
            let mut change = self.source_change(source, "actions")?;
            put(&mut change, "actions", Value::Seq(actions));
            self.changes.push(Value::Map(change));
        }
        Ok(())
    }

    pub(super) fn finalize_folds(&mut self) -> Result<()> {
        self.resolve_owners()?;
        self.resolve_elisions()
    }

    /// Resolve every link once. Keep the original insertion order, including
    /// when a child was folded before its own owner acquired a destination.
    fn resolve_owners(&mut self) -> Result<()> {
        let mut complete = vec![false; self.folded_into.len()];
        let mut path = Vec::new();
        for start in 0..self.folded_into.len() {
            if complete[start] { continue; }
            let mut slot = start;
            let owner = loop {
                let target = self.folded_into[slot].1;
                if complete[slot] { break target; }
                if path.len() == self.folded_into.len() {
                    return Err(ProjectionError::Invalid("projection fold contains a cycle"));
                }
                path.push(slot);
                let Some(next) = self.anchor(target).and_then(|anchor| anchor.fold_index) else { break target };
                slot = next.get() - 1;
            };
            for slot in path.drain(..) {
                complete[slot] = true;
                self.folded_into[slot].1 = owner;
            }
        }
        Ok(())
    }

    /// The source anchor indexes the original edge and its eventual result.
    /// Traverse dependencies iteratively so a deep hierarchy cannot overflow
    /// the reader's stack. Direct unique lists need no second allocation.
    fn resolve_elisions(&mut self) -> Result<()> {
        let mut stack = Vec::new();
        let (mut visits, mut edges, mut outputs) = (0, 0, 0);
        for entry in &mut self.elisions { entry.resolution = Resolution::Pending; }
        for start in 0..self.elisions.len() {
            if self.elisions[start].resolved().is_some() { continue; }
            self.elisions[start].resolution = Resolution::Visiting;
            stack.push((start, 0, false));
            while let Some((index, cursor, indirect)) = stack.last_mut() {
                let entry = &self.elisions[*index];
                if let Some(&child) = entry.destinations.get(*cursor) {
                    *cursor += 1;
                    edges += 1;
                    let Some(next) = self.elision_index(child) else { continue };
                    *indirect = true;
                    match self.elisions[next].resolution {
                        Resolution::Pending => {
                            self.elisions[next].resolution = Resolution::Visiting;
                            stack.push((next, 0, false));
                        }
                        Resolution::Visiting => return Err(ProjectionError::Invalid("projection elision contains a cycle")),
                        _ => {}
                    }
                    continue;
                }
                let original = &entry.destinations;
                let direct = !*indirect && original.len() <= 8
                    && original.iter().enumerate().all(|(i, id)| !original[..i].contains(id));
                let result = if direct {
                    outputs += original.len();
                    Resolution::Direct
                } else {
                    let mut seen = HashSet::new();
                    let mut targets = Vec::new();
                    for id in original {
                        let branch = self.resolved_elision(*id).unwrap_or_else(|| std::slice::from_ref(id));
                        targets.extend(branch.iter().copied().filter(|id| seen.insert(*id)));
                    }
                    outputs += targets.len();
                    if targets == *original { Resolution::Direct } else { Resolution::Expanded(targets) }
                };
                visits += 1;
                self.elisions[*index].resolution = result;
                stack.pop();
            }
        }
        self.work.count(self.root, "elision_visits", visits);
        self.work.count(self.root, "elision_edges", edges);
        self.work.count(self.root, "elision_outputs", outputs);
        Ok(())
    }
}
