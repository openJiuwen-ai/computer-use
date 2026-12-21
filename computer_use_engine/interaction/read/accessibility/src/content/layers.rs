// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Display one declaration for an exact local set of independent receivers.
//! Only the action *spelling* is shared. There is no inference that the
//! commands produce the same menu, or that the parent can receive them.

use super::{captions::private_glyph, role, AtomPlan, CompressionEvidence, Format, NodeId, Projection, Slot, Value};
use crate::geometric::{footprints::Enclosure, seq, truth};

#[derive(Debug, Default)]
pub(crate) struct LayerGroup {
    pub(crate) members: Vec<NodeId>,
    pub(crate) containers: Vec<NodeId>,
    pub(crate) titles: Vec<NodeId>,
    pub(crate) glyphs: Vec<(NodeId, char)>,
    pub(crate) texts: Vec<NodeId>,
    pub(crate) inline: Option<Inline>,
    pub(crate) record: bool,
    pub(crate) independent_title: Option<NodeId>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Inline {
    RepeatedTitle,
    SplitTitle,
    Image,
}

fn literal(slot: &Slot) -> Option<&str> {
    if slot.protection.is_some() || slot.format != Format::Text || slot.has_preview() {
        return None;
    }
    slot.value
        .as_str()
        .filter(|value| !value.trim().is_empty() && !value.contains(['\r', '\n', '\t']))
}

pub(super) fn select(
    projection: &Projection,
    unit: &Enclosure,
    atoms: &AtomPlan,
    evidence: &CompressionEvidence,
) -> Option<LayerGroup> {
    let owner = atoms.atoms.get(&unit.owner)?;
    let record = role(projection.node(unit.owner)?) == "row";
    let image = unit.layers.len() == 1
        && role(projection.node(unit.layers[0])?) == "image"
        && atoms.demand.incidental_empty_values.contains(&unit.layers[0]);
    let heading = owner.slots.iter().find(|slot| slot.key == "name").or_else(|| {
        owner
            .slots
            .iter()
            .find(|slot| (record || image) && slot.key == "description")
    })?;
    let caption = literal(heading)?;
    let split = atoms.demand.split_captions.contains(&unit.owner);
    if owner.coverage.partial()
        || owner.coverage.observation_only
        || private_glyph(caption)
        || evidence.incomplete_content.contains(&unit.owner)
    {
        return None;
    }
    let mut group = LayerGroup {
        record,
        ..LayerGroup::default()
    };
    let mut common = None;
    for &id in &unit.layers {
        let node = projection.node(id)?;
        let member = atoms.atoms.get(&id)?;
        let report = evidence.reports.get(id.0)?;
        if atoms.focused == Some(id)
            || atoms.selected.contains(&id)
            || member.coverage.partial()
            || member.coverage.observation_only
            || member.actions_unavailable
            || !member.states.is_empty()
            || !member.declarations.is_empty()
            || evidence.incomplete_content.contains(&id)
            || evidence.contested_sources.contains(&id)
            || evidence.incomplete_children.contains(&id)
            || evidence.independent_endpoints.contains(&id)
            || report.path_commands != 0
            || report.direct_commands != 1 + report.positioning
            || [
                "focusable",
                "selectable",
                "focused",
                "selected",
                "editable",
                "pressable",
                "busy",
                "invalid",
                "sensitive",
                "protected",
                "modal",
                "incompleteLabelRelation",
            ]
            .iter()
            .any(|key| truth(node.field(key)))
            || node.field("enabled") == Some(&Value::Bool(false))
            || !seq(node.field("blockedBy")).is_empty()
        {
            return None;
        }
        let [action] = member.actions.as_slice() else {
            return None;
        };
        if action.source != id
            || !crate::render::atoms::plain_menu(action)
            || common.replace(&action.record).is_some_and(|old| *old != action.record)
        {
            return None;
        }
        if image && member.slots.is_empty() {
            group.inline = Some(Inline::Image);
            group.members.push(id);
            return Some(group);
        }
        if split {
            let [value] = member.slots.as_slice() else { return None };
            if value.key != "value" || literal(value).is_none() {
                return None;
            }
            group.texts.push(id);
            group.members.push(id);
            continue;
        }
        let container = match role(node) {
            "group" if member.role == "container" => true,
            "staticText" => false,
            _ => return None,
        };
        if record && container {
            // A path, summary or identifying subtitle is independent even
            // when it happens to end with the name already on the row.
            if let [slot] = member.slots.as_slice() {
                if matches!(slot.key.as_str(), "name" | "description") && literal(slot)? != caption {
                    if group.independent_title.replace(id).is_some() {
                        return None;
                    }
                    group.members.push(id);
                    continue;
                }
            }
        }
        if container {
            group.containers.push(id);
        }
        let mut title = false;
        let mut glyph = None;
        for slot in &member.slots {
            if !matches!(slot.key.as_str(), "name" | "value") {
                return None;
            }
            let text = literal(slot)?;
            if text == caption {
                title = true;
            } else if !container && private_glyph(text) {
                glyph = text.chars().next();
            } else {
                // Includes numbers on badges, shortcut hints and status text.
                return None;
            }
        }
        if title && glyph.is_some() {
            return None;
        }
        if title {
            group.titles.push(id);
        }
        if let Some(symbol) = glyph {
            group.glyphs.push((id, symbol));
        } else if !container && title {
            group.texts.push(id);
        } else if !container {
            return None;
        }
        group.members.push(id);
    }
    if record && (group.containers.len() < 2 || group.texts.is_empty()) {
        return None;
    }
    // Avoid spending a whole line explaining a short identical caption.
    // One exception is a complete, identical menu on the command and
    // the actual text. Both IDs can then stay beside that exact key.
    if split || group.members.len() == 1 && group.glyphs.is_empty() {
        let [action] = owner.actions.as_slice() else {
            return None;
        };
        let report = evidence.reports.get(unit.owner.0)?;
        if group.texts != group.members
            || owner.actions_unavailable
            || !owner.declarations.is_empty()
            || action.source != unit.owner
            || !crate::render::atoms::plain_menu(action)
            || common != Some(&action.record)
            || report.path_commands != 0
            || report.direct_commands != 1 + report.positioning
            || evidence.contested_sources.contains(&unit.owner)
        {
            return None;
        }
        group.inline = Some(if split {
            Inline::SplitTitle
        } else {
            Inline::RepeatedTitle
        });
    }
    Some(group)
}
