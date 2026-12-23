// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Reuse structural decisions for a different numbering of this capture.

use crate::semantic::bindings::Rebind;
use super::{NodeData, PresentedValue, Projection, ProjectionError, ProjectionNode, Result, Value};

fn has_links(data: &NodeData) -> bool {
    data.native_fields.iter().chain(&data.fields).any(|(key, value)| match key.as_str() {
        "titleRef" | "editorRef" | "editorOwnerRef" | "disclosedBy" | "visualLabelRef" | "visualChainChild"
        | "control" | "rangeAllowedValues" | "errorRelations" | "layoutGroups" => true,
        "labelTargets" | "blockedBy" | "ownedModals" | "_contextRefs" =>
            value.as_seq().is_some_and(|list| !list.is_empty()),
        _ => false,
    })
}

fn has_generated_value(node: &ProjectionNode, mapper: &Rebind<'_>) -> bool {
    let recipe = mapper.recipe;
    if !recipe.has_elements() { return false; }
    recipe.owns_element(node.id)
        || node.text_sources.iter().any(|part| recipe.element_target(part.fact.source, &part.fact.attribute).is_some())
        || node.provenance.iter().flat_map(|(_, value)| &value.parts)
            .flat_map(|part| &part.facts).any(|key| recipe.element_target(key.source, &key.attribute).is_some())
}

fn bind_presented(mapper: &Rebind<'_>, presented: &mut PresentedValue) -> Option<Value> {
    let mut changed = false;
    for part in &mut presented.parts {
        for key in &part.facts {
            if mapper.recipe.element_target(key.source, &key.attribute).is_some() {
                mapper.generated_value(key.source, &key.attribute, &mut part.value);
                changed = true;
                break;
            }
        }
    }
    if !changed { return None; }
    if let [part] = presented.parts.as_slice() { return Some(part.value.clone()); }
    let parts = presented.parts.iter().map(|part| part.value.as_str()).collect::<Option<Vec<_>>>()?;
    Some(Value::text(parts.join(presented.separator.as_deref()?)))
}

impl Projection {
    pub(crate) fn bind(&mut self, mapper: &Rebind<'_>) -> Result<()> {
        self.work.count(self.root, "alias_updates", 1);
        self.references.clear();
        for node in &mut self.nodes {
            let id = node.id;
            mapper.name(id).clone_into(&mut node.reference);
            self.references.insert(node.reference.clone(), id);
            let links = has_links(&node.data);
            let generated = has_generated_value(node, mapper);
            if !links && !generated { continue; }
            self.work.count(self.root, "alias_field_updates", 1);
            let data = std::sync::Arc::make_mut(&mut node.data);
            for (field, value) in data.native_fields.iter_mut().chain(&mut data.fields) {
                if links { mapper.field(field, value); }
                if generated { mapper.generated_value(id, field, value); }
            }
            if generated {
                for part in &mut data.text_sources {
                    mapper.generated_value(part.fact.source, &part.fact.attribute, &mut part.text);
                }
                for (field, presented) in &mut data.provenance {
                    if let Some(rebound) = bind_presented(mapper, presented) {
                        if let Some((_, value)) = data.fields.iter_mut().find(|(key, _)| key == field) {
                            *value = rebound;
                        }
                    }
                }
            }
        }
        for caption in &mut self.caption_equivalences {
            bind_presented(mapper, &mut caption.composition);
        }
        for event in &mut self.changes { mapper.change(event); }
        for stage in &mut self.stages {
            stage.affected_refs = stage.affected_refs.iter().map(|previous| {
                mapper.lookup(previous).map(str::to_owned).ok_or(ProjectionError::Invalid("missing trace identity"))
            }).collect::<Result<_>>()?;
        }
        Ok(())
    }
}
