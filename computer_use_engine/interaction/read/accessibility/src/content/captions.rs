// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Information contributed by a *confirmed* visual control's inner label.
//! Selection has no dependency on formatted text or filtered action labels.

use super::{
    role, Block, Claim, ClaimKind, CompressionEvidence, ContentError, Disposition, DispositionKind,
    FieldMember, FieldPresentation, GeometricPlan, MemberMode, NodeId, Projection, ProjectionNode, Result, Slot,
};
use crate::{projection::FactKey, render::atoms::source_facts, value::Value};

pub(super) fn private_glyph(text: &str) -> bool {
    let mut chars = text.chars();
    matches!(chars.next(), Some('\u{e000}'..='\u{f8ff}' | '\u{f0000}'..='\u{ffffd}' | '\u{100000}'..='\u{10fffd}'))
        && chars.next().is_none()
}

pub(super) fn owned_control(owner: &ProjectionNode, block: &Block, facts: &CompressionEvidence) -> bool {
    block.visual_unit && block.layout == "control-unit"
        && matches!(role(owner), "button" | "menuButton" | "popUpButton" | "link" | "radioButton" | "checkBox" | "switch")
        && owner.native_children == owner.children
        && facts.complete_children.get(&owner.id) == Some(&owner.children)
        && !facts.incomplete_children.contains(&owner.id)
        && facts.reports.get(owner.id.0).is_some_and(|source| source.interaction)
}

pub(super) fn select(
    owner: &ProjectionNode, child: &ProjectionNode, block: &Block, layout: &GeometricPlan,
    focus: Option<NodeId>, facts: &CompressionEvidence,
) -> Option<MemberMode> {
    let face = block.label_ref == Some(child.id);
    if role(child) != "staticText" || focus == Some(child.id)
        || child.parent != Some(owner.id) || !child.native_children.is_empty()
        || layout.projected_parents.get(&child.id) != Some(&owner.id)
    { return None; }
    let source = facts.reports.get(child.id.0)?;
    if !source.passive() || !source.plain_text
        || !facts.complete_children.get(&child.id)?.is_empty()
        || facts.contested_sources.contains(&child.id) || facts.incomplete_content.contains(&child.id)
        || facts.independent_endpoints.contains(&child.id)
    { return None; }
    // Keep independently meaningful fields and addressability. A disabled
    // parent may also have a disabled child, but never infer the reverse.
    if child.field("enabled") == Some(&Value::Bool(false)) && owner.field("enabled") != child.field("enabled")
        || child.field("textReadOnly") != Some(&Value::Bool(true))
        // Read-only text sets preserveGroup on the source. The visual unit
        // retains that source. Only its redundant wrapper is optional.
        || child.fields.iter().any(|(key, value)| match key.as_str() {
            "ref" | "role" | "name" | "value" | "roleDescription" | "actions" | "capabilities" |
            "textReadOnly" | "preserveGroup" | "enabled" | "_factBacked" | "_completeTextValues" => false,
            "offscreen" => face && crate::geometric::truth(Some(value)),
            // An empty, offscreen counter may already have an identifier.
            // Its first non-empty range must still be a separate source.
            "identifier" => child.field("offscreen") != Some(&Value::Bool(true)),
            "focused" | "focusable" | "blockedBy" => crate::geometric::truth(Some(value)),
            _ => true,
        })
    { return None; }
    let name = owner.field("name")?.as_str()?;
    let value = child.field("value")?.as_str()?;
    let complete = |source, key: &str| facts.complete_text.contains(&FactKey { source, attribute: key.to_owned() });
    if name.trim().is_empty() || private_glyph(name) || !complete(owner.id, "name") { return None; }
    if child.field("offscreen") == Some(&Value::Bool(true)) {
        return (!face && value.is_empty() && source.non_content()
            && child.field("name").and_then(Value::as_str).is_none_or(str::is_empty))
            .then_some(MemberMode::EmptyOffscreen);
    }
    if child.field("name")?.as_str()? != value || value.trim() != value || value.is_empty()
        || value.chars().any(char::is_control) || value.chars().take(49).count() > 48
        || !complete(child.id, "name") || !complete(child.id, "value")
    { return None; }
    if face && name == value { return Some(MemberMode::RepeatedCaption); }
    if !source.read_only_caption { return None; }
    if private_glyph(value) { return Some(MemberMode::Decoration); }
    face.then_some(MemberMode::DisplayText)
}

pub(super) fn contribute(
    plan: &mut FieldPresentation, projection: &Projection, member: &ProjectionNode, mode: MemberMode, audit: usize,
) -> Result<()> {
    let visible = matches!(mode, MemberMode::DisplayText | MemberMode::RepeatedCaption | MemberMode::ContextTitle);
    let caption_target = if mode == MemberMode::ContextTitle {
        projection.node(plan.target).and_then(|part| part.parent).ok_or(ContentError::MismatchedSource)?
    } else { plan.target };
    let destination = if mode != MemberMode::DisplayText { "name".to_owned() }
        else { format!("field-display:{}", member.reference) };
    let mut facts = Vec::new();
    let mut consumed_slots = Vec::new();
    for attribute in ["name", "value", "role", "roleDescription", "textReadOnly", "enabled", "offscreen", "identifier", "actions"] {
        let displayed = visible && matches!(attribute, "name" | "value")
            || mode == MemberMode::DisplayText && attribute == "role";
        for fact in source_facts(member, attribute) {
            if displayed {
                plan.claims.push(Claim {
                    fact: fact.key.clone(), value: fact.value.clone(), target: caption_target, kind: ClaimKind::Equivalent,
                });
                facts.push(fact.clone());
            }
            plan.dispositions.push(Disposition {
                fact, target: if displayed { caption_target } else { member.id },
                slot: if displayed { destination.clone() } else { attribute.to_owned() },
                kind: if displayed { DispositionKind::Equivalent } else { DispositionKind::Details },
            });
        }
        if displayed { consumed_slots.push(attribute.to_owned()); }
    }
    if mode == MemberMode::RepeatedCaption {
        let slot = plan.slots.iter_mut().find(|s| s.key == "name").ok_or(ContentError::MismatchedSource)?;
        slot.facts.extend(facts);
    } else if mode == MemberMode::DisplayText {
        let value = member.field("name").ok_or(ContentError::MismatchedSource)?.clone();
        let usage = projection.work.slot(audit, projection.root, plan.target, member.id, "field-display");
        plan.slots.push(Slot::display_caption(destination, value, facts, usage));
    }
    plan.members.push(FieldMember { source: member.id, mode, consumed_slots });
    Ok(())
}
