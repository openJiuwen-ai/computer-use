// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Complete atomic slot placement only after layout and disclosure evidence exists.

use std::collections::HashMap;

use crate::{
    disclosure::DisclosurePlan,
    facts::FactSnapshot,
    geometric::GeometricPlan,
    numbering::NodeId,
    projection::{CompressionEvidence, Projection},
    value::Value,
};

use super::{AtomPlan, FactKey, Fields, Placement, Result, TextError};

mod urls;
pub(super) use urls::{select_urls, UrlPlan};
pub(crate) use urls::{plan_urls, Caption as UrlCaption};

#[derive(Default)]
pub(crate) struct AtomFinalizeOptions<'a> {
    pub(crate) compact: bool,
    pub(crate) public_api: bool,
    pub(crate) share_descriptions: bool,
    pub(crate) subtree: bool,
    pub(crate) interface: Option<&'a GeometricPlan>,
    pub(crate) disclosure: Option<&'a DisclosurePlan>,
    pub(crate) evidence: Option<&'a CompressionEvidence>,
    pub(crate) snapshot: Option<&'a FactSnapshot>,
    pub(crate) semantic: Option<&'a Value>,
    pub(crate) tokens: &'a [String],
}

pub(super) fn complete_field(
    projection: &Projection,
    id: NodeId,
    field: &str,
    evidence: Option<&CompressionEvidence>,
) -> bool {
    let Some(evidence) = evidence else { return false };
    projection
        .node(id)
        .and_then(|node| node.provenance.iter().find(|(key, _)| key == field))
        .is_some_and(|(_, presented)| {
            !presented.parts.is_empty()
                && presented.parts.iter().all(|part| {
                    !part.facts.is_empty() && part.facts.iter().all(|fact| evidence.complete_text.contains(fact))
                })
        })
}

fn quoted_size(text: &str) -> usize {
    2 + text
        .chars()
        .map(|value| match value {
            '"' | '\\' | '\n' | '\r' | '\t' | '\u{8}' | '\u{c}' => 2,
            '\0'..='\u{1f}' | '\u{7f}'..='\u{9f}' | '\u{2028}' | '\u{2029}' => 6,
            _ => value.len_utf8(),
        })
        .sum::<usize>()
}

fn field_size(value: &str) -> usize {
    let whitespace = |value: char| value.is_whitespace() || matches!(value, '\u{1c}'..='\u{1f}');
    let quote = value.is_empty()
        || value != value.trim_matches(whitespace)
        || value.contains(|value| {
            matches!(value, ',' | '"' | '>' | '\\' | '|' | ';' | '{' | '}'
            | '\0'..='\u{1f}' | '\u{7f}'..='\u{9f}' | '\u{2028}' | '\u{2029}')
        })
        || value.starts_with(['<', '+', '~', '|'])
        || value.contains("(partial:")
        || value.contains("(showing ")
        || value.starts_with("same text as element ") || value.starts_with("same title as window ");
    if quote {
        quoted_size(value)
    } else {
        value.len()
    }
}

fn prefers_inline(value: &str, label: Option<&str>, depth: usize) -> bool {
    // A paragraph block turns CR and CRLF into LF and can hide a
    // line-ending-only edit from the visible diff. Keep those bytes quoted.
    if value.contains('\r') {
        return true;
    }
    if !value.contains('\n') {
        return false;
    }
    let block = 1
        + depth
        + 1
        + label.unwrap_or("Value").len()
        + 2
        + value
            .split('\n')
            .map(|paragraph| depth + 3 + field_size(paragraph))
            .sum::<usize>()
        + value.bytes().filter(|byte| *byte == b'\n').count();
    let scalar = quoted_size(value) + 2 + label.map_or(0, |label| label.len() + 2);
    block.saturating_sub(scalar) >= 8
}

fn finalize_text_slots(atoms: &mut AtomPlan, projection: &Projection, options: &AtomFinalizeOptions<'_>) -> Result<()> {
    if options.evidence.is_none() {
        return Ok(());
    }
    let mut depths = HashMap::new();
    for id in &atoms.order {
        let atom = atoms.atoms.get_mut(id).ok_or(TextError::Invalid("multiline atom"))?;
        let depth = atom
            .parent
            .and_then(|parent| depths.get(&parent).copied())
            .map_or(0, |depth: usize| depth + 1);
        depths.insert(*id, depth);
        for slot in &mut atom.slots {
            // A fully displayed fragment is still a fragment. Only a complete
            // source can stand in for another item's matching caption.
            slot.complete_caption = matches!(slot.key.as_str(), "name" | "description")
                && complete_field(projection, *id, &slot.key, options.evidence);
            if slot.placement == Placement::Block
                && !slot.has_preview()
                && options
                    .disclosure
                    .is_none_or(|disclosure| disclosure.get(*id, &slot.key).is_none())
                && complete_field(projection, *id, &slot.key, options.evidence)
                && slot
                    .value
                    .as_str()
                    .is_some_and(|value| prefers_inline(value, slot.label, depth))
            {
                slot.placement = Placement::Inline;
            }
        }
    }
    Ok(())
}

// A folded label still participates in name lookup. Distinguish the
// control's own caption (including a promoted description) from a title
// supplied solely by the label. Only cite a complete matching field.
fn record_folded_captions(atoms: &mut AtomPlan, projection: &Projection, evidence: &CompressionEvidence) {
    for &(source, owner) in &projection.folded_into {
        let (Some(label), Some(atom)) = (projection.node(source), atoms.atoms.get(&owner)) else { continue };
        if label.native_fields.text("role") != Some("staticText") {
            continue;
        }
        let Some(title) = atom.slots.iter().find(|s| s.key == "name" && s.complete_caption) else { continue };
        let Some(key) = ["name", "description"].into_iter().find(|key| {
            label.native_fields.value(key) == Some(&title.value)
                && evidence.complete_text.contains(&FactKey { source, attribute: (*key).to_owned() })
        }) else { continue };
        let reference = &label.reference;
        let field = super::capitalize_key(key);
        let reported = |id, attribute: &str| title.facts.iter().any(|fact| {
            fact.key.source == id && fact.key.attribute == attribute && fact.value == title.value
        });
        let hint = if key == "name" && reported(owner, "name") {
            format!(", same name on label {reference}")
        } else if reported(owner, "name") || reported(owner, "description") {
            format!(", same text as label {reference}.{field}")
        } else if reported(source, key) && title.facts.iter().all(|fact| fact.key.source == source) {
            format!(", caption from label {reference}.{field}")
        } else {
            continue;
        };
        atoms.folded_captions.entry(owner).or_default().push_str(&hint);
    }
}

pub(crate) fn finalize_atoms(
    atoms: &mut AtomPlan,
    projection: &Projection,
    options: &AtomFinalizeOptions<'_>,
) -> Result<()> {
    finalize_text_slots(atoms, projection, options)?;
    if let Some(evidence) = options.evidence {
        record_folded_captions(atoms, projection, evidence);
    }
    let deferred_indices = atoms.demand.collection_details.iter().filter(|(_, key)| *key == "index").take(3).count();
    atoms.shared_index_basis = deferred_indices + atoms
        .atoms
        .values()
        .flat_map(|atom| &atom.slots)
        .filter(|slot| slot.key == "index")
        .take(3)
        .count()
        >= 3;
    Ok(())
}
