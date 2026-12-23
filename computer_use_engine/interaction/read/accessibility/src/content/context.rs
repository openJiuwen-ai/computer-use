// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Attribute choices supported by one local layout relationship. No name
//! comparison alone can remove a receiver, or hide an editable value.

use super::{role, CompressionEvidence, DisplayDemand, Fitted, GeometricPlan, HashMap, NodeId, Projection, Value};
use crate::{
    facts::reports::{Catalogue, Flag},
    geometric::{field_text, truth},
};
use unicode_segmentation::UnicodeSegmentation;

/// Offscreen alone says nothing about an object's value or operability.
/// Only collect candidates here. The writer must still account for every
/// displayed field, the parent edge and each individual receiver.
pub(super) fn offscreen_part(
    projection: &Projection,
    facts: &CompressionEvidence,
    id: NodeId,
    demand: &mut DisplayDemand,
) {
    let Some(node) = projection.node(id) else { return };
    if !facts
        .reports
        .get(id.0)
        .is_some_and(|r| r.passive() && r.direct_commands == 0 && r.path_commands == 0)
        || facts.incomplete_content.contains(&id)
        || facts.incomplete_children.contains(&id)
        || facts.contested_sources.contains(&id)
        || facts.splice_conflicts.contains(&id)
        || facts.concrete_inputs.contains(&id)
        || projection.options.focused == Some(id)
        || node.field("offscreen") != Some(&Value::Bool(true))
        || [
            "name",
            "help",
            "description",
            "focused",
            "focusable",
            "editable",
            "busy",
            "selected",
            "selectable",
            "linkedLabel",
            "labelTargets",
            "incompleteLabelRelation",
            "protected",
            "blockedBy",
            "actionsUnavailable",
            "itemStatus",
            "valueDescription",
            "rangeDescription",
            "rangeAllowedValues",
        ]
        .iter()
        .any(|key| truth(node.field(key)))
    {
        return;
    }
    demand.offscreen_parts.insert(id);
    // A step size cannot distinguish any destination in a disabled,
    // read-only range with one reported value. Keep the exact numbers
    // in element details. Missing or disagreeing numeric reports win.
    if role(node) != "scrollBar"
        || node.field("enabled") != Some(&Value::Bool(false))
        || node.field("rangeReadOnly") != Some(&Value::Bool(true))
        || !node.native_children.is_empty()
    {
        return;
    }
    if facts.reports[id.0].single_value_range
        && node.field("rangeMinimum").is_some()
        && node.field("rangeMaximum") == node.field("rangeMinimum")
        && node.field("value").is_some()
        && node.field("rangeValue").is_none()
    {
        demand.fixed_ranges.insert(id);
    }
}

/// A generic readOnly=false state need not denote an input. It is also
/// reported on layout frames with no value, editor or command. Require
/// positive evidence of an ordinary, non-interactive frame, then check
/// the final atom again before moving its generic role to details.
fn passive_frame(projection: &Projection, facts: &CompressionEvidence, id: NodeId) -> bool {
    let Some(node) = projection.node(id) else { return false };
    let Some(report) = facts.reports.get(id.0) else {
        return false;
    };
    report.passive()
        && report.direct_commands == 0
        && report.path_commands == 0
        && !matches!(report.control, Flag::Yes | Flag::Conflict)
        && !matches!(report.content, Flag::Yes | Flag::Conflict)
        && facts.complete_children.get(&id) == Some(&node.children)
        && !facts.incomplete_content.contains(&id)
        && !facts.incomplete_children.contains(&id)
        && !facts.contested_sources.contains(&id)
        && !facts.independent_endpoints.contains(&id)
        && !facts.splice_conflicts.contains(&id)
        && projection.options.focused != Some(id)
        && ["enabled", "visible", "showing"]
            .iter()
            .all(|key| node.field(key) == Some(&Value::Bool(true)))
        && ["editable", "focusable"]
            .iter()
            .all(|key| node.field(key) == Some(&Value::Bool(false)))
        && [
            "control",
            "value",
            "controlValue",
            "documentText",
            "rangeValue",
            "textReadOnly",
            "rangeReadOnly",
            "selectionRange",
            "selectedText",
            "toggleState",
            "valueDescription",
            "spatialPosition",
        ]
        .iter()
        .all(|key| node.field(key).is_none())
        && [
            "name",
            "description",
            "identifier",
            "help",
            "busy",
            "selected",
            "focused",
            "selectable",
            "offscreen",
            "modal",
            "invalid",
            "protected",
            "pressable",
            "blockedBy",
            "incompleteLabelRelation",
        ]
        .iter()
        .all(|key| !truth(node.field(key)))
}

fn command_caption<'a>(projection: &'a Projection, facts: &CompressionEvidence, id: NodeId) -> Option<(&'a str, bool)> {
    let node = projection.node(id)?;
    let source = facts.reports.get(id.0)?;
    if !source.observed
        || source.catalogue != Catalogue::Complete
        || source.path_commands > 0
        || source.direct_commands == source.positioning
        || !source.interaction
        || projection.options.focused == Some(id)
        || facts.concrete_inputs.contains(&id)
        || facts.contested_sources.contains(&id)
        || facts.incomplete_content.contains(&id)
        || facts.semantic_regions.contains(&id)
        || [
            "toggleState",
            "toggleReport",
            "rangeMinimum",
            "rangeMaximum",
            "selectionRange",
            "documentText",
            "textReadOnly",
            "valueDescription",
            "valueExpected",
        ]
        .iter()
        .any(|key| node.field(key).is_some())
        // Some commands also report that no text is selected. Only a
        // complete empty report is neutral. A range (even a caret), a
        // partial read or a real text input still carries its own value.
        || node.field("selectedText").is_some_and(|text| {
            text.as_str() != Some("") || !facts.complete_text.contains(&crate::projection::FactKey {
                source: id, attribute: "selectedText".to_owned(),
            })
        })
        || [
            "focused",
            "selected",
            "editable",
            "protected",
            "invalid",
            "busy",
            "actionsUnavailable",
            "incompleteLabelRelation",
        ]
        .iter()
        .any(|key| truth(node.field(key)))
    {
        return None;
    }
    let title = projection
        .complete_caption(node, "name", facts)
        .or_else(|| projection.complete_caption(node, "description", facts))?;
    (!title.trim().is_empty()).then_some((title, field_text(node, "value") == Some("")))
}

/// Two nested command receivers can have one caption. The compound plan
/// has already verified both bounds and the complete native edge. Never
/// transfer a command, or infer a popup's selection from its title.
pub(super) fn compound_caption(
    projection: &Projection,
    plan: &GeometricPlan,
    facts: &CompressionEvidence,
    button: NodeId,
    demand: &mut DisplayDemand,
) {
    let Some(&parent) = plan.projected_parents.get(&button) else {
        return;
    };
    let (Some(control), Some(group)) = (projection.node(button), projection.node(parent)) else {
        return;
    };
    if role(control) != "button"
        || role(group) != "group"
        || !control.native_children.is_empty()
        || group.native_children != [button]
        || [control, group].iter().any(|node| {
            facts.incomplete_children.contains(&node.id)
                || facts.splice_conflicts.contains(&node.id)
                || [
                    "linkedLabel",
                    "titleRef",
                    "labelTargets",
                    "blockedBy",
                    "hasPopup",
                    "expandable",
                ]
                .iter()
                .any(|key| truth(node.field(key)))
        })
    {
        return;
    }
    let (Some((title, empty)), Some((other, _))) = (
        command_caption(projection, facts, button),
        command_caption(projection, facts, parent),
    ) else {
        return;
    };
    if title != other || title.chars().any(char::is_control) || super::captions::private_glyph(title) {
        return;
    }
    if empty {
        demand.incidental_empty_values.insert(button);
    }
    // A short, local name can be quicker to read than a cross-reference.
    // Longer descriptions are already treated as separate blocks.
    if title.chars().nth(40).is_some()
        && field_text(group, "name") == Some(title)
        && field_text(control, "name") == Some(title)
    {
        demand.fitted.insert(parent, Fitted::CompoundTitle(button));
    }
}

fn empty_icon(projection: &Projection, facts: &CompressionEvidence, id: NodeId) -> bool {
    let Some(node) = projection.node(id) else { return false };
    let Some(report) = facts.reports.get(id.0) else {
        return false;
    };
    role(node) == "image"
        && node.native_children.is_empty()
        && facts.complete_children.get(&id).is_some_and(Vec::is_empty)
        && report.observed
        && report.catalogue == Catalogue::Complete
        && report.path_commands == 0
        && report.direct_commands == 1 + report.positioning
        && projection.options.focused != Some(id)
        && field_text(node, "value") == Some("")
        && !facts.independent_endpoints.contains(&id)
        && !facts.concrete_inputs.contains(&id)
        && !facts.incomplete_content.contains(&id)
        && !facts.contested_sources.contains(&id)
        && !facts.incomplete_children.contains(&id)
        && ![
            "name",
            "help",
            "description",
            "valueDescription",
            "toggleState",
            "selected",
            "focused",
            "editable",
            "protected",
            "focusable",
            "invalid",
            "busy",
            "actionsUnavailable",
            "incompleteLabelRelation",
        ]
        .iter()
        .any(|key| truth(node.field(key)))
}

fn text_run<'a>(projection: &'a Projection, facts: &CompressionEvidence, id: NodeId) -> Option<&'a str> {
    let node = projection.node(id)?;
    let report = facts.reports.get(id.0)?;
    if !report.observed
        || report.catalogue != Catalogue::Complete
        || facts.incomplete_content.contains(&id)
        || facts.contested_sources.contains(&id)
        || facts.concrete_inputs.contains(&id)
        || facts.independent_endpoints.contains(&id)
        || role(node) != "staticText"
    {
        return None;
    }
    let text = projection.complete_caption(node, "value", facts)?;
    (!text.trim().is_empty() && field_text(node, "name").is_none_or(|name| name.is_empty() || name == text))
        .then_some(text)
}

// A named command can present a literal caption or one icon via a
// measured, otherwise empty wrapper. The icon and any commands are kept.
fn wrapped_title(
    projection: &Projection,
    facts: &CompressionEvidence,
    wrapper: NodeId,
    leaf: NodeId,
    title: &str,
) -> bool {
    let Some(node) = projection.node(wrapper) else {
        return false;
    };
    if role(node) != "group"
        || node.native_children != [leaf]
        || node.children != [leaf]
        || facts.independent_endpoints.contains(&wrapper)
        || facts.incomplete_content.contains(&wrapper)
        || facts.incomplete_children.contains(&wrapper)
        || facts.contested_sources.contains(&wrapper)
        || facts.concrete_inputs.contains(&wrapper)
        || projection.options.focused == Some(wrapper)
        || !facts.reports.get(wrapper.0).is_some_and(|r| {
            r.observed
                && r.catalogue == Catalogue::Complete
                && r.path_commands == 0
                && r.direct_commands <= 1 + r.positioning
        })
        || [
            "name",
            "description",
            "value",
            "help",
            "selected",
            "focused",
            "busy",
            "protected",
            "editable",
            "invalid",
            "focusable",
            "incompleteLabelRelation",
        ]
        .iter()
        .any(|key| truth(node.field(key)))
    {
        return false;
    }
    text_run(projection, facts, leaf).is_some_and(|text| text == title || super::captions::private_glyph(text))
}

fn fitted_control(
    projection: &Projection,
    facts: &CompressionEvidence,
    owner: NodeId,
    child: NodeId,
) -> Option<Fitted> {
    let wrapper = projection.node(owner)?;
    let target = projection.node(child)?;
    let report = facts.reports.get(owner.0)?;
    // A toolbar's own focus endpoint remains on the toolbar. It does not
    // give a duplicate Help string a meaning distinct from the button title.
    let focusable_bar = role(wrapper) == "toolbar"
        && report.observed
        && report.catalogue == Catalogue::Complete
        && !report.non_focus_interaction;
    if (!report.passive() && !focusable_bar)
        || !facts.reports.get(child.0)?.interaction
        || facts.complete_children.get(&owner)?.as_slice() != [child]
        || projection.options.focused == Some(owner)
        || [owner, child]
            .iter()
            .any(|id| facts.contested_sources.contains(id) || facts.incomplete_content.contains(id))
        || facts.independent_endpoints.contains(&owner)
        || facts.concrete_inputs.contains(&owner)
        || [
            "editable",
            "selectable",
            "selected",
            "focused",
            "linkedLabel",
            "titleRef",
            "labelTargets",
            "incompleteLabelRelation",
            "actionsUnavailable",
            "blockedBy",
        ]
        .iter()
        .any(|key| truth(wrapper.field(key)))
    {
        return None;
    }
    let label = projection.complete_caption(target, "name", facts)?;
    if label.trim().is_empty() || label.chars().any(char::is_control) {
        return None;
    }
    match role(wrapper) {
        "row"
            if !truth(wrapper.field("focusable"))
                && wrapper.field("value").is_none()
                && projection.complete_caption(wrapper, "name", facts) == Some(label) =>
        {
            Some(Fitted::RowTitle(child))
        }
        "toolbar"
            if report.complete_help
                && field_text(wrapper, "help") == Some(label)
                && wrapper
                    .native_fields
                    .iter()
                    .any(|(key, value)| key == "help" && value.as_str() == Some(label))
                && wrapper.field("name").and_then(Value::as_str).is_none_or(str::is_empty) =>
        {
            Some(Fitted::ToolbarHelp(child))
        }
        // Each toolbar may expose a name in Help, or no caption at all.
        // Geometry stays useful when there is no field to move.
        "toolbar"
            if ["name", "description", "help", "value", "fullDescription"]
                .iter()
                .all(|key| !truth(wrapper.field(key))) =>
        {
            Some(Fitted::UnnamedToolbar(child))
        }
        _ => None,
    }
}

fn empty_text(projection: &Projection, facts: &CompressionEvidence, id: NodeId, neighbour: NodeId) -> bool {
    let Some(node) = projection.node(id) else { return false };
    let Some(peer) = projection.node(neighbour) else {
        return false;
    };
    facts
        .reports
        .get(id.0)
        .is_some_and(|report| report.passive() && report.direct_commands == 0)
        && !facts.independent_endpoints.contains(&id)
        && !facts.contested_sources.contains(&id)
        && !facts.incomplete_content.contains(&id)
        && !facts.concrete_inputs.contains(&id)
        && !facts.semantic_regions.contains(&id)
        && projection.options.focused != Some(id)
        && ["name", "value"].iter().any(|key| {
            projection
                .complete_caption(peer, key, facts)
                .is_some_and(|value| !value.trim().is_empty())
        })
        && field_text(node, "value") == Some("")
        && field_text(node, "name").is_none_or(str::is_empty)
        && node.field("enabled") != Some(&Value::Bool(false))
        && ![
            "identifier",
            "focusable",
            "selected",
            "selectable",
            "focused",
            "busy",
            "offscreen",
            "blockedBy",
            "editable",
            "protected",
            "invalid",
            "linkedLabel",
            "labelTargets",
            "titleRef",
            "incompleteLabelRelation",
        ]
        .iter()
        .any(|key| truth(node.field(key)))
}

/// A short title inside a measured command bar may recur on a control
/// elsewhere, alone or with a qualifier ("Language", "Select language").
/// Resolve that ambiguity beside the original control, without inferring
/// any semantic equivalence. The cue can never remove text or a receiver.
fn locate_commands(
    projection: &Projection,
    plan: &GeometricPlan,
    facts: &CompressionEvidence,
    demand: &mut DisplayDemand,
) {
    let commands = &plan.footprints.band_commands;
    let landmarks = &plan.footprints.landmark_commands;
    if commands.is_empty() && landmarks.is_empty() {
        return;
    }
    let title = |id| {
        let node = projection.node(id)?;
        let name = projection.complete_caption(node, "name", facts)?;
        (name.len() <= 96 && !name.trim().is_empty() && !name.chars().any(char::is_control))
            .then(|| ((node.scope, role(node)), name.trim().to_lowercase()))
    };
    if !landmarks.is_empty() {
        // A landmark helps only with the same name across distinct
        // areas. Include the native region in the comparison even for
        // nested controls that cannot themselves carry the hint.
        // Only index captions that can actually earn a qualifier. A single
        // toolbar does not require copying every other name in a document.
        let mut peers = HashMap::new();
        for (&id, &label) in landmarks {
            let Some((kind, name)) = title(id) else { continue };
            let names = peers.entry(kind).or_insert_with(HashMap::new);
            let (first, distinct) = names.entry(name).or_insert((label, false));
            *distinct |= *first != label;
        }
        for &id in &plan.target_refs {
            if landmarks.contains_key(&id) {
                continue;
            }
            let Some(node) = projection.node(id) else { continue };
            let Some(names) = peers.get_mut(&(node.scope, role(node))) else {
                continue;
            };
            let Some(anchor) = projection.anchor(id) else { continue };
            if !anchor.visible_path
                || !anchor.positional
                || !plan.evidence.get(&id).is_some_and(|e| !e.hidden && !e.incomplete)
            {
                continue;
            }
            let Some((_, name)) = title(id) else { continue };
            let Some((first, distinct)) = names.get_mut(&name) else {
                continue;
            };
            let area = projection
                .node(anchor.region)
                .and_then(crate::geometric::footprints::landmark);
            *distinct |= Some(*first) != area;
        }
        for (&id, &label) in landmarks {
            if title(id)
                .and_then(|(kind, name)| peers.get(&kind)?.get(&name))
                .is_some_and(|(_, distinct)| *distinct)
            {
                demand.zones.entry(id).or_insert(label);
            }
        }
    }
    let mut index = HashMap::<_, HashMap<_, Vec<_>>>::new();
    for (&id, &place) in commands {
        let Some((key, name)) = title(id) else { continue };
        index.entry(key).or_default().entry(name).or_default().push((id, place));
    }
    // Two commands in measured regions can be one another's only competitors.
    // Repeating the same position on every one of them would add nothing.
    for matches in index.values().flat_map(|names| names.values()) {
        if matches.iter().skip(1).any(|&(_, place)| place != matches[0].1) {
            for &(id, place) in matches {
                demand.zones.entry(id).or_insert(place);
            }
        }
    }
    // At most two lookups per word boundary of a bounded caption. Remove
    // matched entries, even for a long list with many identical buttons.
    // A complete word can refine another command ("New file"). A string
    // inside a word ("Move" in "Remove") does not justify a position.
    for &id in &plan.target_refs {
        if index.is_empty() {
            break;
        }
        if commands.contains_key(&id) || !plan.evidence.get(&id).is_some_and(|e| !e.hidden && !e.incomplete) {
            continue;
        }
        let Some(node) = projection.node(id) else { continue };
        let Some(names) = index.get_mut(&(node.scope, role(node))) else {
            continue;
        };
        let Some((key, text)) = title(id) else { continue };
        for (at, _) in text.split_word_bound_indices() {
            for part in [&text[..at], &text[at..]] {
                if part.is_empty() || part != text && part.chars().nth(1).is_none() {
                    continue;
                }
                if let Some(matches) = names.remove(part) {
                    for (target, place) in matches {
                        demand.zones.entry(target).or_insert(place);
                    }
                }
            }
        }
        if names.is_empty() {
            index.remove(&key);
        }
    }
}

pub(super) fn select(
    projection: &Projection,
    plan: &GeometricPlan,
    facts: &CompressionEvidence,
    demand: &mut DisplayDemand,
) {
    locate_commands(projection, plan, facts, demand);
    for &(id, key) in &facts.literal_descriptions {
        let Some(node) = projection.node(id) else { continue };
        if !matches!(
            role(node),
            "button" | "link" | "textField" | "searchField" | "staticText"
        ) || facts.incomplete_content.contains(&id)
            || facts.contested_sources.contains(&id)
            || truth(node.field("protected"))
            || node.field("toggleState").is_some()
        {
            continue;
        }
        let Some(value) = projection.complete_caption(node, "value", facts) else {
            continue;
        };
        if value.len() <= 160
            && value.trim() == value
            && !value.chars().any(char::is_control)
            && field_text(node, key) == Some(value)
        {
            demand.literal_descriptions.insert((id, key));
        }
    }
    demand.passive_frames.extend(
        plan.footprints
            .unary_frames
            .iter()
            .copied()
            .filter(|&id| passive_frame(projection, facts, id)),
    );
    for unit in &plan.footprints.enclosures {
        if let Some(row) = projection.node(unit.owner).filter(|n| role(n) == "row") {
            if field_text(row, "value") != Some("")
                || row.field("index").is_none()
                || projection.options.focused == Some(unit.owner)
                || [
                    "toggleState",
                    "toggleReport",
                    "rangeMinimum",
                    "rangeMaximum",
                    "valueDescription",
                    "documentText",
                ]
                .iter()
                .any(|key| row.field(key).is_some())
            {
                continue;
            }
            let Some(title) = projection
                .complete_caption(row, "name", facts)
                .or_else(|| projection.complete_caption(row, "description", facts))
            else {
                continue;
            };
            if unit.layers.iter().any(|id| {
                projection.node(*id).is_some_and(|member| {
                    role(member) == "staticText"
                        && projection.complete_caption(member, "value", facts) == Some(title)
                        && !facts.incomplete_content.contains(id)
                        && !facts.contested_sources.contains(id)
                })
            }) {
                demand.incidental_empty_values.insert(unit.owner);
            }
            continue;
        }
        let Some(owner) = projection.node(unit.owner) else {
            continue;
        };
        if !matches!(role(owner), "link" | "button" | "group") {
            continue;
        }
        let Some((title, empty)) = command_caption(projection, facts, unit.owner) else {
            continue;
        };
        if let [left, right] = unit.layers.as_slice() {
            if !unit.adjacent_text {
                if empty && wrapped_title(projection, facts, *left, *right, title) {
                    demand.incidental_empty_values.insert(unit.owner);
                }
                continue;
            }
            let Some(a) = text_run(projection, facts, *left) else {
                continue;
            };
            let Some(b) = text_run(projection, facts, *right) else {
                continue;
            };
            if title.strip_prefix(a).and_then(|s| s.strip_prefix(' ')) == Some(b) {
                demand.split_captions.insert(unit.owner);
                if empty {
                    demand.incidental_empty_values.insert(unit.owner);
                }
            }
            continue;
        }
        let [id] = unit.layers.as_slice() else { continue };
        if empty_icon(projection, facts, *id) {
            demand.incidental_empty_values.insert(*id);
            if empty {
                demand.incidental_empty_values.insert(unit.owner);
            }
            continue;
        }
        if !empty {
            continue;
        }
        // A single measured copy of the command's title already explains
        // its face. The command's empty scalar is not the caption's text.
        if text_run(projection, facts, *id) == Some(title) {
            demand.incidental_empty_values.insert(unit.owner);
        }
    }
    for &(id, neighbour) in &plan.footprints.narrow_text {
        if empty_text(projection, facts, id, neighbour) {
            demand.incidental_empty_values.insert(id);
        }
    }
    // In a short line, positive evidence distinguishes alternatives to
    // disabled peers. Include the middle of a run, not just its edges.
    // Leave a missing or contradicted report on the affected endpoint.
    for line in &plan.footprints.command_lines {
        let reported = |id: NodeId| {
            let node = projection.node(id)?;
            if node.field("enabledReport").is_some() || facts.splice_conflicts.contains(&id) {
                return None;
            }
            node.field("enabled")?.as_bool()
        };
        if line.iter().any(|&id| reported(id) == Some(false)) {
            demand
                .contrast_enabled
                .extend(line.iter().copied().filter(|&id| reported(id) == Some(true)));
        }
    }
    for &[left, right] in &plan.footprints.peers {
        match projection.node(left).map(role) {
            Some("radioButton") => {
                demand.radio_choices.extend([left, right]);
                continue;
            }
            Some("button" | "link") => {}
            _ => continue,
        }
        // The layout establishes that these are peer commands. Whether
        // each command contributes a value is local to that endpoint.
        let a = command_caption(projection, facts, left);
        let b = command_caption(projection, facts, right);
        if let (Some((first, x)), Some((second, y))) = (a, b) {
            if first == second {
                continue;
            }
            if x {
                demand.incidental_empty_values.insert(left);
            }
            if y {
                demand.incidental_empty_values.insert(right);
            }
        }
    }
    for &(owner, control) in &plan.footprints.fitted {
        if !demand.part_content.contains_key(&control) {
            if let Some(kind) = fitted_control(projection, facts, owner, control) {
                demand.fitted.insert(owner, kind);
            }
        }
    }
    for strip in &plan.footprints.toolbar_strips {
        let eligible = |&(bar, id): &(NodeId, NodeId)| {
            matches!(demand.fitted.get(&bar), Some(Fitted::UnnamedToolbar(c) | Fitted::ToolbarHelp(c)) if *c == id)
                && facts.reports.get(id.0).is_some_and(|report| {
                    report.observed && report.catalogue == Catalogue::Complete && report.path_commands == 0
                })
                && !facts.incomplete_children.contains(&bar)
                && !facts.incomplete_children.contains(&id)
                && !facts.splice_conflicts.contains(&bar)
                && !facts.splice_conflicts.contains(&id)
        };
        for members in strip.split(|pair| !eligible(pair)).filter(|run| run.len() >= 3) {
            demand
                .toolbar_strips
                .extend(members.iter().map(|&(_, id)| (id, members[0].1)));
        }
    }
}
