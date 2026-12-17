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

use super::{AtomPlan, ClaimKind, DispositionKind, FactKey, Fields, Placement, Result, Slot, TextError};

mod urls;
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

fn share_wrapper_title(
    atoms: &mut AtomPlan,
    projection: &Projection,
    target: NodeId,
    options: &AtomFinalizeOptions<'_>,
) {
    let (Some(control), Some(evidence)) = (projection.node(target), options.evidence) else { return };
    let Some(wrapper) = control.parent.and_then(|id| projection.node(id)) else { return };
    if !projection.wrapper_title(wrapper, control, evidence) {
        return;
    }
    // Only a fully rendered caption on this same compound line can stand
    // in for the wrapper's title. Neither the wrapper nor its role moves.
    for id in [target, wrapper.id] {
        if !atoms.atoms.get(&id).is_some_and(|atom| atom.slots.iter().any(|slot| {
            slot.key == "name" && slot.placement == Placement::Caption && !slot.has_preview()
                && slot.protection.is_none()
        })) || options.disclosure.is_some_and(|plan| plan.get(id, "name").is_some()) {
            return;
        }
    }
    let atom = atoms.atoms.get_mut(&wrapper.id).expect("validated compound wrapper");
    atom.slots.retain(|slot| slot.key != "name");
    for item in atom.dispositions.iter_mut().filter(|item| item.slot == "name" && item.target == wrapper.id) {
        item.kind = DispositionKind::Equivalent;
        item.target = target;
        for claim in atom.claims.iter_mut().filter(|claim| claim.fact == item.fact.key) {
            claim.kind = ClaimKind::Equivalent;
            claim.target = target;
        }
    }
}

fn share_field_labels(atoms: &mut AtomPlan, projection: &Projection, options: &AtomFinalizeOptions<'_>) -> Result<()> {
    let Some(interface) = options.interface.filter(|interface| interface.enabled) else {
        return Ok(());
    };
    if !options.compact || !options.public_api || !options.share_descriptions || options.subtree {
        return Ok(());
    }
    let mut applicable = HashMap::new();
    let mut pending: Vec<_> = interface.roots.iter().rev().map(|id| (*id, Vec::new())).collect();
    while let Some((id, mut labels)) = pending.pop() {
        let block = interface.block(id).ok_or(TextError::Invalid("field label block"))?;
        if let Some(target) = block.field_target_ref.filter(|_| block.layout == "compound-control") {
            share_wrapper_title(atoms, projection, target, options);
        }
        if block.kind == "window" {
            labels.clear();
        }
        if let Some(label) = block.label_ref.filter(|id| {
            block.kind == "field" && atoms.atoms.contains_key(id) && interface.ref_locations.contains_key(id)
        }) {
            labels.push(label);
        }
        for source in &block.source_refs {
            applicable.insert(*source, labels.clone());
        }
        pending.extend(block.children.iter().rev().map(|id| (*id, labels.clone())));
    }
    for id in &atoms.order {
        let atom = atoms.atoms.get_mut(id).ok_or(TextError::Invalid("field label atom"))?;
        let label = atom
            .slots
            .iter()
            .find(|slot| slot.key == "visualLabelRef")
            .and_then(|slot| slot.value.as_seq())
            .and_then(|values| {
                let [label] = values else { return None };
                projection.by_reference(label.as_str()?)
            });
        let Some(label) = label else { continue };
        if label.id == *id
            || !applicable.get(id).is_some_and(|labels| labels.contains(&label.id))
            || projection.node(*id).is_none_or(|node| node.scope != label.scope)
        {
            continue;
        }
        atom.slots.retain(|slot| slot.key != "visualLabelRef");
        for item in atom
            .dispositions
            .iter_mut()
            .filter(|item| item.slot == "visualLabelRef" && item.target == *id)
        {
            item.slot = "field-label-context".to_owned();
            item.kind = DispositionKind::Equivalent;
        }
        for item in atom
            .claims
            .iter_mut()
            .filter(|item| item.fact.source == *id && item.fact.attribute == "visualLabelRef")
        {
            item.kind = ClaimKind::Equivalent;
        }
    }
    Ok(())
}

pub(super) fn complete_slot(
    projection: &Projection,
    id: NodeId,
    slot: &Slot,
    evidence: Option<&CompressionEvidence>,
) -> bool {
    let Some(evidence) = evidence else { return false };
    projection
        .node(id)
        .and_then(|node| node.provenance.iter().find(|(key, _)| key == &slot.key))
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
        || value.contains("+menu") || value.starts_with("same text as element ");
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
                && complete_slot(projection, *id, slot, options.evidence);
            if slot.placement == Placement::Block
                && !slot.has_preview()
                && options
                    .disclosure
                    .is_none_or(|disclosure| disclosure.get(*id, &slot.key).is_none())
                && complete_slot(projection, *id, slot, options.evidence)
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
    share_field_labels(atoms, projection, options)?;
    finalize_text_slots(atoms, projection, options)?;
    if let Some(evidence) = options.evidence {
        record_folded_captions(atoms, projection, evidence);
    }
    urls::finalize_urls(atoms, projection, options)?;
    // Four marks amortize the in-band legend, even on rows with no other fields.
    atoms.compact_menu = atoms.captured_details && options.compact
        && atoms.atoms.values().filter(|atom| super::plain_menu(atom)).take(4).count() == 4;
    atoms.shared_index_basis = atoms
        .atoms
        .values()
        .flat_map(|atom| &atom.slots)
        .filter(|slot| slot.key == "index")
        .take(3)
        .count()
        >= 3;
    Ok(())
}
