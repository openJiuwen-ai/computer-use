// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! A repeated split control can contain a UI template as well as two real
//! receivers. The shape tells us where each button is. It says nothing about
//! the effect of pressing it. Only the template's own names move to details.

use super::{
    captions::private_glyph, role, CompressionEvidence, DisplayDemand, GeometricPlan, HashMap, InlineSource,
    MemberMode, NodeId, Projection, ProjectionNode, Value,
};
use crate::{
    geometric::{field_text, footprints::Enclosure, truth},
    projection::FactKey,
};

fn complete(facts: &CompressionEvidence, id: NodeId, key: &str) -> bool {
    facts.complete_text.contains(&FactKey {
        source: id,
        attribute: key.to_owned(),
    })
}

fn closed(node: &ProjectionNode, facts: &CompressionEvidence) -> bool {
    facts.complete_children.get(&node.id) == Some(&node.native_children)
        && node.children == node.native_children
        && !facts.incomplete_children.contains(&node.id)
        && !facts.incomplete_content.contains(&node.id)
        && !facts.contested_sources.contains(&node.id)
        && !facts.splice_conflicts.contains(&node.id)
        && ![
            "blockedBy",
            "incompleteLabelRelation",
            "actionsUnavailable",
            "protected",
            "sensitive",
        ]
        .iter()
        .any(|key| truth(node.field(key)))
}

fn passive(node: &ProjectionNode, facts: &CompressionEvidence) -> bool {
    closed(node, facts)
        && !facts.independent_endpoints.contains(&node.id)
        && facts.reports.get(node.id.0).is_some_and(|report| report.passive())
        && node.field("enabled") != Some(&Value::Bool(false))
        && node.fields.iter().all(|(key, value)| match key.as_str() {
            "ref"
            | "role"
            | "name"
            | "roleDescription"
            | "actions"
            | "capabilities"
            | "identifier"
            | "preserveGroup"
            | "enabled"
            | "_factBacked"
            | "_completeTextValues" => true,
            "value" | "textReadOnly" => role(node) == "staticText",
            "offscreen" | "focused" | "focusable" | "blockedBy" => !truth(Some(value)),
            _ => false,
        })
}

/// An identifier-shaped spelling alone is never sufficient. Require a
/// second, independent template signal: an identifier component or a common
/// multi-word stem on a nested, explicitly non-content holder.
fn symbol(name: &str) -> bool {
    name.len() <= 128
        && name.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')
        && name
            .as_bytes()
            .windows(2)
            .filter(|pair| pair[0].is_ascii_lowercase() && pair[1].is_ascii_uppercase())
            .take(2)
            .count()
            == 2
}

fn named_part(node: &ProjectionNode, name: &str) -> bool {
    symbol(name) && field_text(node, "identifier").is_some_and(|id| id.rsplit('_').next() == Some(name))
}

#[derive(PartialEq, Eq, Hash)]
struct Pattern<'a> {
    scope: NodeId,
    series: NodeId,
    region: NodeId,
    position: &'static str,
    names: Vec<&'a str>,
    icon: bool,
}

struct Instance<'a> {
    title: &'a str,
    part: &'a Enclosure,
    leaf: MemberMode,
}

fn candidate<'a>(
    projection: &'a Projection,
    facts: &CompressionEvidence,
    owner: &'a ProjectionNode,
    title: &'a str,
    position: &'static str,
    part: &'a Enclosure,
) -> Option<(Pattern<'a>, Instance<'a>)> {
    let button = projection.node(part.owner)?;
    if !facts.reports.get(button.id.0)?.non_content()
        || !closed(button, facts)
        || [
            "linkedLabel",
            "titleRef",
            "labelTargets",
            "description",
            "help",
            "value",
        ]
        .iter()
        .any(|key| truth(button.field(key)))
    {
        return None;
    }
    let (last, wrappers) = part.layers.split_last()?;
    let mut parent = button;
    let mut names = Vec::new();
    let name = field_text(button, "name").unwrap_or_default();
    names.push(name);
    for &id in wrappers {
        let holder = projection.node(id)?;
        if role(holder) != "group"
            || !passive(holder, facts)
            || !facts.reports.get(id.0)?.non_content()
            || parent.children.as_slice() != [id]
            || !complete(facts, id, "name")
        {
            return None;
        }
        let token = field_text(holder, "name")?;
        if !symbol(name) || !symbol(token) || name == token {
            return None;
        }
        let shared = name.bytes().zip(token.bytes()).take_while(|(a, b)| a == b).count();
        if !symbol(&name[..shared]) {
            return None;
        }
        names.push(token);
        parent = holder;
    }
    let label = projection.node(*last)?;
    if parent.children.as_slice() != [*last]
        || role(label) != "staticText"
        || !passive(label, facts)
        || !label.children.is_empty()
        || label.field("textReadOnly") != Some(&Value::Bool(true))
        || !complete(facts, *last, "name")
        || !complete(facts, *last, "value")
    {
        return None;
    }
    let report = facts.reports.get(last.0)?;
    let text = field_text(label, "name")?;
    let value = field_text(label, "value")?;
    let icon = private_glyph(value);
    let leaf = if icon {
        if !report.non_content() || !report.passive_range || !named_part(label, text) {
            return None;
        }
        // The projected button name may be a copy of the icon's name and
        // value. A separate action name must stay on the real button.
        if !name.is_empty()
            && !(named_part(button, name) || {
                let mut sources = button
                    .text_sources
                    .iter()
                    .filter(|source| source.field == "name")
                    .peekable();
                sources.peek().is_some() && sources.all(|s| s.fact.source == *last)
            })
        {
            return None;
        }
        names.extend([text, value]);
        MemberMode::Decoration
    } else {
        if !report.plain_text
            || text != title
            || value != title
            || !complete(facts, button.id, "name")
            || wrappers.is_empty() && !named_part(button, name)
        {
            return None;
        }
        MemberMode::ContextTitle
    };
    let key = Pattern {
        scope: owner.scope,
        series: owner.parent?,
        region: projection.anchor(owner.id)?.region,
        position,
        names,
        icon,
    };
    Some((key, Instance { title, part, leaf }))
}

pub(super) fn select(
    projection: &Projection,
    plan: &GeometricPlan,
    facts: &CompressionEvidence,
    demand: &mut DisplayDemand,
) {
    if plan.footprints.divisions.is_empty() {
        return;
    }
    let enclosures: HashMap<_, _> = plan
        .footprints
        .enclosures
        .iter()
        .map(|unit| (unit.owner, unit))
        .collect();
    let mut parts = HashMap::<_, Vec<_>>::new();
    for division in &plan.footprints.divisions {
        let Some(owner) = projection.node(division.owner) else {
            continue;
        };
        for (id, position) in division.parts {
            demand.zones.insert(id, position);
            demand.distinguish_invoke.insert(id);
        }
        demand.distinguish_invoke.insert(owner.id);
        let Some(title) = field_text(owner, "name") else {
            continue;
        };
        if title.trim().is_empty()
            || title.chars().take(81).count() > 80
            || title.chars().any(char::is_control)
            || !complete(facts, owner.id, "name")
            || !closed(owner, facts)
        {
            continue;
        }
        for (id, position) in division.parts {
            let Some(unit) = enclosures.get(&id) else { continue };
            if unit
                .layers
                .iter()
                .any(|id| demand.inline.contains_key(id) || Some(*id) == projection.options.focused)
            {
                continue;
            }
            if let Some(part) = candidate(projection, facts, owner, title, position, unit) {
                parts.entry(owner.id).or_default().push(part);
            }
        }
    }
    // The same naming convention can occur in unrelated panels.
    // Require two adjacent split controls before treating the matching
    // part as a template, independently for each side.
    for &[a, b] in &plan.footprints.peers {
        let (Some(left), Some(right)) = (parts.get(&a), parts.get(&b)) else {
            continue;
        };
        // A division has at most two parts. Position belongs to the
        // pattern and is independent of provider child enumeration order.
        for (pattern, first) in left {
            let Some((_, next)) = right.iter().find(|(other, _)| other == pattern) else {
                continue;
            };
            if first.title == next.title {
                continue;
            }
            for sample in [first, next] {
                let owner = sample.part.owner;
                if demand.part_content.insert(owner, sample.leaf).is_some() {
                    continue;
                }
                for &id in &sample.part.layers {
                    let mode = if Some(&id) == sample.part.layers.last() {
                        sample.leaf
                    } else {
                        MemberMode::Template
                    };
                    demand.inline.insert(id, InlineSource { owner, mode });
                }
            }
        }
    }
}
