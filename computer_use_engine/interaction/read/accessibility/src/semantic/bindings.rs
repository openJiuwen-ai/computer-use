// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Late binding for the structured reference fields of one capture. Numbers
//! inside application text, property paths, action names, indices and ranges
//! are never inspected. Generated prose keeps its original typed inputs.

use super::{missing, reference_set, text, NodeId, PartAliases, Result, Value};
use crate::value::SemanticTree;
use std::collections::HashMap;

#[derive(Debug)]
pub(super) enum Annotation {
    Detached(NodeId),
    Edge(NodeId, NodeId, &'static str),
    Unread(Vec<NodeId>),
    Group(Vec<NodeId>, String),
}

#[derive(Debug, Default)]
pub(crate) struct Recipe {
    pub(super) notes: Vec<Annotation>,
    pub(super) element_fields: HashMap<NodeId, Vec<(&'static str, NodeId)>>,
}

impl Recipe {
    pub(crate) fn has_elements(&self) -> bool { !self.element_fields.is_empty() }

    pub(crate) fn owns_element(&self, id: NodeId) -> bool { self.element_fields.contains_key(&id) }

    pub(super) fn annotations(&self, aliases: &PartAliases) -> Result<Vec<Value>> {
        let number = |id: &NodeId| aliases.alias(*id).ok_or_else(|| missing("annotation member"));
        self.notes.iter().map(|note| Ok(text(match note {
            Annotation::Detached(id) =>
                format!("{} has no expanded containment path from the requested roots", number(id)?),
            Annotation::Edge(parent, child, reason) =>
                format!("{} contains {} ({reason})", number(parent)?, number(child)?),
            Annotation::Unread(members) => {
                let values = members.iter().map(|id| Ok(number(id)?.to_string())).collect::<Result<Vec<_>>>()?;
                format!("Uncollected: {}", values.join(", "))
            }
            Annotation::Group(members, label) => {
                let mut numbers = members.iter().map(|id| Ok(number(id)? as u128)).collect::<Result<Vec<_>>>()?;
                numbers.sort_unstable();
                format!("{} {label}", reference_set(&numbers))
            }
        }))).collect()
    }

    pub(crate) fn element_target(&self, id: NodeId, attribute: &str) -> Option<NodeId> {
        self.element_fields.get(&id)?.iter().find(|(name, _)| *name == attribute).map(|(_, target)| *target)
    }
}

/// Both inventories are complete bijections of the same native identities.
/// The vector is indexed by native node, never by a (potentially sparse)
/// public number. Renumbering can be a permutation or include gaps.
pub(crate) struct Rebind<'a> {
    old: HashMap<String, NodeId>,
    new: Vec<String>,
    aliases: &'a PartAliases,
    pub(crate) recipe: &'a Recipe,
}

impl<'a> Rebind<'a> {
    pub(crate) fn new(old: &PartAliases, aliases: &'a PartAliases, recipe: &'a Recipe) -> Self {
        let old = old.ordered().iter().map(|&(id, number)| (number.to_string(), id)).collect();
        let mut new = vec![String::new(); aliases.ordered().len()];
        for &(id, number) in aliases.ordered() {
            new[id.0] = number.to_string();
        }
        Self { old, new, aliases, recipe }
    }

    pub(crate) fn name(&self, id: NodeId) -> &str { &self.new[id.0] }

    pub(crate) fn lookup(&self, previous: &str) -> Option<&str> {
        self.old.get(previous).map(|&id| self.name(id))
    }

    fn replace(&self, previous: &mut String) {
        if let Some(current) = self.lookup(previous) {
            if previous != current { current.clone_into(previous); }
        }
    }

    fn scalar(&self, value: &mut Value) {
        if let Value::Text(previous) = value {
            if let Some(name) = self.lookup(previous).filter(|&name| name != previous.as_str()) {
                *previous = name.into();
            }
        }
    }

    fn list(&self, value: &mut Value) {
        if let Value::Seq(items) = value {
            for item in items { self.scalar(item); }
        }
    }

    pub(crate) fn field(&self, name: &str, value: &mut Value) {
        match name {
            "ref" | "titleRef" | "editorRef" | "editorOwnerRef" | "disclosedBy" | "visualLabelRef"
                | "visualChainChild" | "sourceRef" | "targetRef" | "childRef" => self.scalar(value),
            "blockedBy" => {
                self.list(value);
                if let Value::Seq(items) = value {
                    items.sort_unstable_by(|a, b| a.as_str().cmp(&b.as_str()));
                }
            }
            "labelTargets" | "ownedModals" | "_contextRefs" | "geometrySources" | "members"
                | "primaryTargets" => self.list(value),
            "rangeAllowedValues" | "errorRelations" | "layoutGroups" | "groups" => {
                if let Value::Seq(items) = value {
                    for item in items {
                        match name {
                            "rangeAllowedValues" => {
                                if let Some(target) = item.get_mut("element") { self.scalar(target); }
                            }
                            "errorRelations" => {
                                if let Some(targets) = item.get_mut("targets") { self.list(targets); }
                            }
                            _ => if let Some(members) = item.get_mut("members") { self.list(members); },
                        }
                    }
                }
            }
            "control" => {
                if let Some(Value::Seq(members)) = value.get_mut("members") {
                    for member in members {
                        if let Some(reference) = member.get_mut("ref") { self.scalar(reference); }
                    }
                }
            }
            "sources" | "valueLines" | "parts" | "internalPositions" => {
                if let Value::Seq(rows) = value {
                    for row in rows { self.change(row); }
                }
            }
            _ => (),
        }
    }

    pub(crate) fn change(&self, change: &mut Value) {
        if let Value::Map(fields) = change {
            for (key, value) in fields { self.field(key, value); }
        }
    }

    pub(crate) fn generated_value(&self, owner: NodeId, field: &str, value: &mut Value) {
        if let Some(target) = self.recipe.element_target(owner, field) {
            *value = text(format!("element {}", self.name(target)));
        }
    }

    pub(crate) fn semantic(&self, semantic: &mut SemanticTree) -> Result<()> {
        for name in ["refs", "root_contexts", "value_fields"] {
            let Some(Value::Map(entries)) = semantic.get_mut(name) else { return Err(missing(name)) };
            for (reference, value) in entries {
                self.replace(reference);
                if name == "root_contexts" {
                    if let Value::Seq(rows) = value {
                        for row in rows {
                            if let Value::Seq(pair) = row {
                                if let Some(source) = pair.first_mut() { self.scalar(source); }
                            }
                        }
                    }
                }
            }
        }
        let annotations = self.recipe.annotations(self.aliases)?;
        if let Some(Value::Seq(output)) = semantic.get_mut("annotations") {
            for (slot, value) in output.iter_mut().zip(annotations) { *slot = value; }
        }
        for name in ["fields", "text_refs"] {
            let Some(Value::Seq(ledger)) = semantic.get_mut(name) else { return Err(missing(name)) };
            for row in ledger {
                let Some(Value::Text(reference)) = row.get_mut("ref") else { return Err(missing("field reference")) };
                let id = *self.old.get(reference.as_str()).ok_or_else(|| missing("field source"))?;
                if self.name(id) != reference.as_str() { *reference = self.name(id).into(); }
                if name != "fields" { continue; }
                let Some(entry) = row.get_mut("value") else { continue };
                let Some(field) = entry.get("field").and_then(Value::as_str) else { continue };
                if field == "rangeAllowedValues" {
                    if let Some(values) = entry.get_mut("normalized") { self.field("rangeAllowedValues", values); }
                } else if let Some(target) = self.recipe.element_target(id, field) {
                    if let Some(value) = entry.get_mut("normalized") {
                        *value = text(format!("element {}", self.name(target)));
                    }
                }
            }
        }
        let Some(Value::Seq(roots)) = semantic.get_mut("roots") else { return Err(missing("roots")) };
        let mut pending: Vec<_> = roots.iter_mut().collect();
        while let Some(node) = pending.pop() {
            let id = *node.get("ref").and_then(Value::as_str).and_then(|name| self.old.get(name))
                .ok_or_else(|| missing("semantic source"))?;
            let Value::Map(fields) = node else { return Err(missing("semantic record")) };
            for (field, value) in fields {
                if field == "children" {
                    if let Value::Seq(children) = value { pending.extend(children); }
                } else {
                    self.field(field, value);
                    self.generated_value(id, field, value);
                }
            }
        }
        Ok(())
    }
}
