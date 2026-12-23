// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Select readable field placements over the same captured atoms and geometric
//! blocks. Source facts and executable action identities remain independently owned.

use std::collections::{HashMap, HashSet};

use super::{
    geometric::{Block, BlockId, GeometricPlan},
    numbering::NodeId,
    projection::{CompressionEvidence, Projection, ProjectionNode},
    render::atoms::{Atom, AtomPlan, Claim, ClaimKind, Disposition, DispositionKind, Format, Placement, Slot},
    value::Value,
};

pub(crate) mod readable;
pub(crate) mod record;
mod captions;
pub(crate) mod layers;
mod zones;
mod context;

const REQUIRED_CAPABILITIES: [&str; 4] = ["click", "typeText", "replaceText", "focus"];
const INDEPENDENT: [&str; 8] = [
    "selected", "focused", "busy", "invalid", "modal", "incompleteLabelRelation", "actionsUnavailable", "preserveGroup",
];
const DUPLICATE_INDEPENDENT: [&str; 16] = [
    "selected", "focused", "busy", "invalid", "editable", "pressable", "focusable", "selectable",
    "expandable", "submenu", "sensitive", "protected", "modal", "incompleteLabelRelation", "actionsUnavailable",
    "preserveGroup",
];

#[derive(Debug, Eq, PartialEq)]
pub(crate) enum ContentError {
    MissingBlock(BlockId),
    MissingNode(NodeId),
    MissingAtom(NodeId),
    InvalidForest,
    MismatchedSource,
}

type Result<T> = std::result::Result<T, ContentError>;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum MemberMode {
    Complete,
    ActionSource,
    Composed,
    CaptionReference,
    DisplayText,
    Decoration,
    RepeatedCaption,
    EmptyOffscreen,
    Template,
    ContextTitle,
}

/// Only proven, local, non-interactive leaves can be rendered by an owner.
/// Keep the complete layout membership for comparison, coverage and details.
#[derive(Clone, Copy, Debug)]
pub(crate) struct InlineSource {
    pub(crate) owner: NodeId,
    pub(crate) mode: MemberMode,
}

/// A shared field never implies a shared action. The two active receivers
/// in a compound control need an explicit link even after the title moves.
#[derive(Clone, Copy)]
pub(crate) enum Fitted {
    RowTitle(NodeId),
    ToolbarHelp(NodeId),
    UnnamedToolbar(NodeId),
    CompoundTitle(NodeId),
}

impl Fitted {
    pub(crate) fn shared_field(&self) -> Option<(&'static str, NodeId)> {
        match *self {
            Self::RowTitle(id) | Self::CompoundTitle(id) => Some(("name", id)),
            Self::ToolbarHelp(id) => Some(("help", id)),
            Self::UnnamedToolbar(_) => None,
        }
    }
}

#[derive(Default)]
pub(crate) struct DisplayDemand {
    pub(crate) audit: usize,
    pub(crate) inline: HashMap<NodeId, InlineSource>,
    pub(crate) recovery_records: bool,
    pub(crate) labelled_in_context: HashSet<NodeId>,
    pub(crate) collection_details: HashSet<(NodeId, &'static str)>,
    pub(crate) described_commands: HashSet<NodeId>,
    pub(crate) distinguish_invoke: HashSet<NodeId>,
    pub(crate) zones: HashMap<NodeId, &'static str>,
    pub(crate) part_content: HashMap<NodeId, MemberMode>,
    pub(crate) fitted: HashMap<NodeId, Fitted>,
    /// Control -> first peer in the same uninterrupted run. All targets
    /// keep their original parents, regions and independent action sets.
    pub(crate) toolbar_strips: HashMap<NodeId, NodeId>,
    pub(crate) incidental_empty_values: HashSet<NodeId>,
    pub(crate) split_captions: HashSet<NodeId>,
    pub(crate) passive_frames: HashSet<NodeId>,
    pub(crate) literal_descriptions: HashSet<(NodeId, &'static str)>,
    pub(crate) radio_choices: HashSet<NodeId>,
    pub(crate) contrast_enabled: HashSet<NodeId>,
    pub(crate) cell_shapes: HashMap<NodeId, &'static str>,
    pub(crate) offscreen_parts: HashSet<NodeId>,
    pub(crate) fixed_ranges: HashSet<NodeId>,
}

impl DisplayDemand {
    pub(crate) fn select(
        projection: &Projection, interface: &GeometricPlan, evidence: &CompressionEvidence, recovery_records: bool,
    ) -> Result<Self> {
        let mut result = Self { recovery_records, ..Self::default() };
        for &id in &interface.target_refs {
            if evidence.reports.get(id.0).is_some_and(|s| s.described_commands) {
                result.described_commands.insert(id);
            }
            if evidence.spatial.get(id.0).is_some_and(|s| s.visibility == crate::geometry::Visibility::Offscreen) {
                context::offscreen_part(projection, evidence, id, &mut result);
            }
            use crate::geometry::Shape;
            let shape = match evidence.spatial.get(id.0).map(|s| s.shape) {
                Some(Shape::ZeroWidth) => "zero width",
                Some(Shape::ZeroHeight) => "zero height",
                Some(Shape::Point) => "zero area",
                _ => continue,
            };
            if role(node(projection, id)?) == "cell" { result.cell_shapes.insert(id, shape); }
        }
        let interactive = |id: NodeId| evidence.reports.get(id.0).is_some_and(|report| report.interaction);
        let contextual = interface.enabled && projection.options.compact && projection.options.public_api
            && projection.options.share_descriptions && projection.options.subtree.is_none();
        for unit in &interface.footprints.enclosures {
            if unit.layers.iter().copied().any(interactive) {
                // Click is usually implicit on an ordinary control. In a
                // co-located set it distinguishes the actual invoke receiver.
                result.distinguish_invoke.insert(unit.owner);
                result.distinguish_invoke.extend(unit.layers.iter().copied());
            }
        }
        for key in interface.active_ids() {
            let field = block(interface, key)?;
            let Some(owner) = field.field_target_ref else { continue };
            // A compound control also has layers *above* its button. The
            // geometric planner already verified containment and every
            // native edge. A caption is not required for distinct receivers.
            if field.layout == "compound-control"
                && field.member_roles.iter().any(|&(id, _)| id != owner && interactive(id))
            {
                result.distinguish_invoke.extend(field.member_roles.iter().map(|&(id, _)| id));
                if contextual && field.member_roles.len() == 2 && field.label_ref.is_none() {
                    context::compound_caption(projection, interface, evidence, owner, &mut result);
                }
            }
            let Some(label) = field.label_ref else { continue };
            if !field.member_roles.contains(&(label, "label")) { continue; }
            let target = node(projection, owner)?;
            if !captions::owned_control(target, field, evidence) { continue; }
            for &(source, _) in &field.member_roles {
                if source == owner { continue; }
                let Some(mode) = captions::select(
                    target, node(projection, source)?, field, interface, projection.options.focused, evidence,
                ) else { continue };
                result.inline.insert(source, InlineSource { owner, mode });
            }
        }
        if contextual {
            zones::select(projection, interface, evidence, &mut result);
            context::select(projection, interface, evidence, &mut result);
            result.select_label_context(projection, interface)?;
        }
        projection.work.count(projection.root, "inline_sources", result.inline.len());
        projection.work.count(projection.root, "recovery_atoms", if recovery_records { result.inline.len() } else { 0 });
        Ok(result)
    }

    /// Resolve the visual label against the enclosing field while the path
    /// is active. A label in another window or sibling field remains explicit.
    /// Do not allocate a label list for every ancestor or a throwaway slot.
    fn select_label_context(&mut self, projection: &Projection, interface: &GeometricPlan) -> Result<()> {
        enum Step { Enter(BlockId, Option<BlockId>), Restore(NodeId, Option<Option<BlockId>>) }
        let mut labels = HashMap::new();
        let mut pending: Vec<_> = interface.roots.iter().rev().map(|&id| Step::Enter(id, None)).collect();
        while let Some(step) = pending.pop() {
            let (id, mut window) = match step {
                Step::Enter(id, window) => (id, window),
                Step::Restore(label, old) => {
                    if let Some(old) = old { labels.insert(label, old); } else { labels.remove(&label); }
                    continue;
                }
            };
            let current = block(interface, id)?;
            if current.kind == "window" { window = Some(id); }
            if let Some(label) = current.label_ref.filter(|id| {
                current.kind == "field" && interface.ref_locations.contains_key(id)
                    && (self.full(*id) || self.inline.get(id)
                        .is_some_and(|source| Some(source.owner) == current.field_target_ref))
            }) {
                pending.push(Step::Restore(label, labels.insert(label, window)));
            }
            if !labels.is_empty() {
                for &source in &current.source_refs {
                    let member = node(projection, source)?;
                    if let Some(label) = member.field("visualLabelRef").and_then(Value::as_str)
                        .and_then(|reference| projection.by_reference(reference))
                    {
                        if label.id != source && label.scope == member.scope && labels.get(&label.id) == Some(&window) {
                            self.labelled_in_context.insert(source);
                        }
                    }
                }
            }
            pending.extend(current.children.iter().rev().map(|&child| Step::Enter(child, window)));
        }
        projection.work.count(projection.root, "contextual_labels", self.labelled_in_context.len());
        Ok(())
    }

    pub(crate) fn full(&self, id: NodeId) -> bool {
        self.recovery_records || !self.inline.contains_key(&id)
    }
}

#[derive(Debug)]
pub(crate) struct FieldMember {
    pub(crate) source: NodeId,
    pub(crate) mode: MemberMode,
    pub(crate) consumed_slots: Vec<String>,
}

#[derive(Debug)]
pub(crate) struct FieldContribution {
    pub(crate) source: NodeId,
    pub(crate) source_slot: Slot,
    pub(crate) target_slot: String,
}

#[derive(Debug)]
pub(crate) struct FieldPresentation {
    pub(crate) block: BlockId,
    pub(crate) target: NodeId,
    pub(crate) slots: Vec<Slot>,
    pub(crate) members: Vec<FieldMember>,
    pub(crate) contributions: Vec<FieldContribution>,
    pub(crate) dispositions: Vec<Disposition>,
    pub(crate) claims: Vec<Claim>,
    pub(crate) heading: Option<NodeId>,
}

#[derive(Debug, Default)]
pub(crate) struct FieldContentPlan {
    pub(crate) fields: Vec<FieldPresentation>,
    pub(crate) layers: HashMap<BlockId, layers::LayerGroup>,
    index: HashMap<BlockId, usize>,
}

impl FieldContentPlan {
    pub(crate) fn get(&self, block: BlockId) -> Option<&FieldPresentation> {
        self.index.get(&block).map(|index| &self.fields[*index])
    }

    pub(crate) fn excluded_sources(&self) -> HashSet<NodeId> {
        self.fields.iter().flat_map(|field|
            std::iter::once(field.target).chain(field.members.iter().map(|member| member.source))
        ).chain(self.layers.values().filter(|group| !group.record)
            .flat_map(|group| group.members.iter().copied())).collect()
    }
}

fn node(projection: &Projection, id: NodeId) -> Result<&ProjectionNode> {
    projection.node(id).ok_or(ContentError::MissingNode(id))
}

fn atom(atoms: &AtomPlan, id: NodeId) -> Result<&Atom> {
    atoms.atoms.get(&id).ok_or(ContentError::MissingAtom(id))
}

fn block(interface: &GeometricPlan, id: BlockId) -> Result<&Block> {
    interface.block(id).ok_or(ContentError::MissingBlock(id))
}

fn require_source(projection: &Projection, interface: &GeometricPlan, atoms: &AtomPlan) -> Result<()> {
    if !atoms.covers(&interface.target_refs) { return Err(ContentError::MismatchedSource); }
    for id in &atoms.order {
        if atom(atoms, *id)?.reference != node(projection, *id)?.reference {
            return Err(ContentError::MismatchedSource);
        }
    }
    Ok(())
}

fn role(node: &ProjectionNode) -> &str {
    node.field("role").and_then(Value::as_str).unwrap_or_default()
}

fn trim(value: &str) -> &str {
    value.trim_matches(|character: char| character.is_whitespace() || matches!(character, '\u{1c}'..='\u{1f}'))
}

fn members(interface: &GeometricPlan, block: &Block) -> Result<Vec<NodeId>> {
    let mut seen = HashSet::new();
    let mut pending: Vec<_> = block.children.iter().rev().copied().collect();
    let mut members = Vec::new();
    while let Some(id) = pending.pop() {
        if !seen.insert(id) { return Err(ContentError::InvalidForest); }
        let entry = interface.block(id).ok_or(ContentError::MissingBlock(id))?;
        members.extend(&entry.source_refs);
        pending.extend(entry.children.iter().rev());
    }
    Ok(members)
}

fn complete(node: &ProjectionNode, slot: &Slot, evidence: Option<&CompressionEvidence>) -> bool {
    node.field("_completeTextValues").and_then(Value::as_seq).is_some_and(|fields|
        fields.iter().any(|field| field.as_str() == Some(slot.key.as_str())))
        || !slot.facts.is_empty() && evidence.is_some_and(|evidence|
            slot.facts.iter().all(|fact| evidence.complete_text.contains(&fact.key)))
}

fn passive_fields<'a>(
    atom: &'a Atom,
    node: &ProjectionNode,
    focused: Option<NodeId>,
    evidence: Option<&CompressionEvidence>,
) -> &'a [Slot] {
    if role(node) != "staticText" || !node.children.is_empty() || !atom.states.is_empty()
        || atom.coverage.partial() || atom.actions_unavailable || !atom.declarations.is_empty()
        || focused == Some(atom.id)
    {
        return &[];
    }
    let Some(capabilities) = node.field("capabilities").filter(|item| item.as_map().is_some()) else { return &[] };
    if REQUIRED_CAPABILITIES.iter().any(|key| capabilities.get(key).and_then(Value::as_str) != Some("unavailable"))
        || node.field("actions").is_none() || node.field("enabled") == Some(&Value::Bool(false))
        || INDEPENDENT.iter().any(|key| super::geometric::truth(node.field(key)))
    {
        return &[];
    }
    let Some(value) = atom.slots.first().and_then(|slot| slot.value.as_str()) else { return &[] };
    if trim(value).is_empty() || value.contains(['\n', '\r', '\t']) { return &[]; }
    if atom.slots.iter().all(|slot| matches!(slot.key.as_str(), "name" | "description" | "value")
        && slot.protection.is_none() && slot.format == Format::Text
        && slot.value.as_str() == Some(value) && complete(node, slot, evidence))
    {
        &atom.slots
    } else {
        &[]
    }
}

fn duplicate_caption<'a>(
    member: &'a Atom,
    member_node: &ProjectionNode,
    target: &Atom,
    target_node: &ProjectionNode,
    field: &Block,
    interface: &GeometricPlan,
    focused: Option<NodeId>,
    evidence: Option<&CompressionEvidence>,
) -> &'a [Slot] {
    if !field.visual_unit || field.layout != "control-unit" || !matches!(role(target_node), "button" | "link")
        || role(member_node) != "staticText" || !member_node.children.is_empty() || !member.states.is_empty()
        || !member.actions.is_empty() || member.actions_unavailable || !member.declarations.is_empty()
        || member.coverage.partial() || focused == Some(member.id)
    {
        return &[];
    }
    let Some(capabilities) = member_node.field("capabilities").filter(|item| item.as_map().is_some()) else { return &[] };
    if REQUIRED_CAPABILITIES.iter().any(|key| !matches!(capabilities.get(key).and_then(Value::as_str), Some("unknown" | "unavailable")))
        || member_node.field("actions").is_none_or(|value| super::geometric::truth(Some(value)))
        || member_node.field("enabled") == Some(&Value::Bool(false))
        || DUPLICATE_INDEPENDENT.iter().any(|key| super::geometric::truth(member_node.field(key)))
        || member_node.parent != Some(target.id) || interface.projected_parents.get(&member.id) != Some(&target.id)
        || target_node.children != [member.id]
    {
        return &[];
    }
    let mut captions = target.slots.iter().filter(|slot| slot.placement == Placement::Caption);
    let Some(caption) = captions.next().filter(|slot| slot.format == Format::Text) else { return &[] };
    if captions.next().is_some() || !complete(target_node, caption, evidence) { return &[]; }
    let Some(value) = caption.value.as_str().filter(|text| !text.is_empty() && !text.contains(['\n', '\r', '\t']))
        else { return &[] };
    if member.slots.iter().all(|slot| matches!(slot.key.as_str(), "name" | "description" | "value")
        && slot.protection.is_none() && slot.format == Format::Text
        && slot.value.as_str() == Some(value) && complete(member_node, slot, evidence))
    {
        &member.slots
    } else {
        &[]
    }
}

fn caption(slots: &mut Vec<Slot>, source: &str, incoming: &[Slot]) -> Option<String> {
    let mut captions = slots.iter().enumerate().filter(|(_, slot)| slot.placement == Placement::Caption);
    let existing = captions.next();
    if existing.is_some_and(|(_, slot)| slot.value != incoming[0].value) || captions.next().is_some() { return None; }
    let facts = incoming.iter().flat_map(|slot| slot.facts.iter().cloned());
    if let Some((index, _)) = existing {
        slots[index].facts.extend(facts);
        return Some(slots[index].key.clone());
    }
    let mut selected = incoming[0].clone();
    selected.key = format!("field-label:{source}");
    selected.label = None;
    selected.placement = Placement::Caption;
    selected.facts = facts.collect();
    let key = selected.key.clone();
    slots.insert(0, selected);
    Some(key)
}

fn help(slots: &mut Vec<Slot>, source: &str, incoming: &[Slot]) -> String {
    let equivalent = slots.iter_mut().find(|slot| (slot.key == "help" || slot.key.starts_with("field-help:"))
        && slot.value == incoming[0].value);
    let facts = incoming.iter().flat_map(|slot| slot.facts.iter().cloned());
    if let Some(slot) = equivalent {
        slot.facts.extend(facts);
        slot.placement = Placement::Block;
        return slot.key.clone();
    }
    let mut selected = incoming[0].clone();
    selected.key = format!("field-help:{source}");
    selected.label = Some("Help");
    selected.placement = Placement::Block;
    selected.facts = facts.collect();
    let key = selected.key.clone();
    slots.push(selected);
    key
}

pub(crate) fn plan_fields(
    projection: &Projection,
    interface: &GeometricPlan,
    atoms: &AtomPlan,
    evidence: Option<&CompressionEvidence>,
    captured_details: bool,
) -> Result<FieldContentPlan> {
    require_source(projection, interface, atoms)?;
    let mut output = FieldContentPlan::default();
    if let Some(evidence) = evidence.filter(|_| captured_details) {
        for unit in &interface.footprints.enclosures {
            if let Some(group) = layers::select(projection, unit, atoms, evidence) {
                output.layers.insert(unit.block, group);
            }
        }
    }
    for block_id in interface.active_ids() {
        let field = block(interface, block_id)?;
        if field.layout == "compound-control" { continue; }
        let Some(target_id) = field.field_target_ref else { continue };
        let Some(target) = atoms.atoms.get(&target_id) else { continue };
        let target_node = node(projection, target_id)?;
        let mut plan = FieldPresentation {
            block: block_id, target: target_id, slots: target.slots.clone(),
            members: Vec::new(), contributions: Vec::new(), dispositions: Vec::new(), claims: Vec::new(), heading: None,
        };
        let roles: HashMap<_, _> = field.member_roles.iter().copied().collect();
        for source in members(interface, field)? {
            if source == target_id { continue; }
            let member_node = node(projection, source)?;
            let relation = roles.get(&source).copied();
            if let Some(display) = atoms.demand.inline.get(&source) {
                if display.owner != target_id || !matches!(relation, Some("label" | "content")) {
                    return Err(ContentError::MismatchedSource);
                }
                captions::contribute(&mut plan, projection, member_node, display.mode, atoms.demand.audit)?;
                continue;
            }
            let member = atom(atoms, source)?;
            let duplicate = if captured_details && relation == Some("label") {
                duplicate_caption(member, member_node, target, target_node, field, interface, atoms.focused, evidence)
            } else { &[] };
            let incoming = if !duplicate.is_empty() { duplicate }
                else if captured_details { passive_fields(member, member_node, atoms.focused, evidence) }
                else { &[] };
            let destination = match (incoming.is_empty(), relation) {
                (false, Some("label")) => caption(&mut plan.slots, &member.reference, incoming),
                (false, Some("help")) => Some(help(&mut plan.slots, &member.reference, incoming)),
                _ => None,
            };
            let Some(destination) = destination else {
                plan.members.push(FieldMember { source, mode: MemberMode::Complete, consumed_slots: Vec::new() });
                continue;
            };
            let consumed_slots: Vec<_> = incoming.iter().map(|slot| slot.key.clone()).collect();
            let mode = if !duplicate.is_empty() { MemberMode::CaptionReference }
                else if !member.actions.is_empty() { MemberMode::ActionSource }
                else { MemberMode::Composed };
            plan.contributions.extend(incoming.iter().map(|slot| FieldContribution {
                source, source_slot: slot.clone(), target_slot: destination.clone(),
            }));
            plan.dispositions.extend(member.dispositions.iter().cloned().map(|mut disposition| {
                if consumed_slots.contains(&disposition.slot) {
                    disposition.target = target_id;
                    disposition.slot = destination.clone();
                    disposition.kind = DispositionKind::Equivalent;
                } else {
                    disposition.kind = DispositionKind::Details;
                }
                disposition
            }));
            let represented: HashSet<_> = incoming.iter().flat_map(|slot| slot.facts.iter().map(|fact| &fact.key)).collect();
            plan.claims.extend(member.claims.iter().filter(|claim| represented.contains(&claim.fact)).cloned().map(|mut claim| {
                claim.target = target_id;
                claim.kind = ClaimKind::Equivalent;
                claim
            }));
            plan.members.push(FieldMember { source, mode, consumed_slots });
        }
        if let Some(label) = field.label_ref {
            if plan.members.iter().any(|member| member.source == label && member.mode == MemberMode::Complete) {
                plan.heading = Some(label);
            }
        }
        output.index.insert(block_id, output.fields.len());
        output.fields.push(plan);
    }
    // A native inner holder can prevent a button from becoming a direct
    // control-unit. Use the same field writer for a proven enclosed branch,
    // without changing the original tree or creating display-only targets.
    if !atoms.demand.part_content.is_empty() {
        let existing: HashSet<_> = output.fields.iter().map(|field| field.target).collect();
        for unit in &interface.footprints.enclosures {
            let owner = unit.owner;
            if !atoms.demand.part_content.contains_key(&owner) || existing.contains(&owner) { continue; }
            let mut plan = FieldPresentation {
                block: unit.block, target: owner, slots: atom(atoms, owner)?.slots.clone(), members: Vec::new(),
                contributions: Vec::new(), dispositions: Vec::new(), claims: Vec::new(), heading: None,
            };
            for &member in &unit.layers {
                let inline = atoms.demand.inline.get(&member).filter(|s| s.owner == owner)
                    .ok_or(ContentError::MismatchedSource)?;
                captions::contribute(&mut plan, projection, node(projection, member)?, inline.mode, atoms.demand.audit)?;
            }
            output.index.insert(unit.block, output.fields.len());
            output.fields.push(plan);
        }
    }
    Ok(output)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{geometric::GeometricContext, render::atoms::plan_atoms, wire::decode_json};

    #[test]
    fn exact_passive_caption_can_move_but_unknown_input_remains_independent() {
        for (capability, mode) in [("unavailable", MemberMode::Composed), ("unknown", MemberMode::Complete)] {
            let fixture = format!(r#"{{
                "ref":"0","role":"window","children":[
                    {{"ref":"1","role":"staticText","name":"Label", "_completeTextValues":["name"],
                     "actions":[], "capabilities":{{"click":"{capability}","typeText":"unavailable",
                      "replaceText":"unavailable","focus":"unavailable"}},"children":[]}},
                    {{"ref":"2","role":"textField","children":[]}}
                ]
            }}"#);
            let aliases = (0..3).map(|id| (id.to_string(), NodeId(id))).collect();
            let projection = Projection::prepare(decode_json(fixture.as_bytes()).unwrap(), &aliases, Default::default()).unwrap();
            let atoms = plan_atoms(&projection, &Default::default()).unwrap();
            let context = GeometricContext { projection: &projection, geometry: &HashMap::new(), facts: None, shapes: None };
            let mut interface = GeometricPlan::seed(&context, true).unwrap();
            let label = interface.source_block(NodeId(1)).unwrap();
            let target = interface.source_block(NodeId(2)).unwrap();
            let mut field = Block::new("field".to_owned(), "field", None, vec![label, target]);
            field.field_target_ref = Some(NodeId(2));
            field.label_ref = Some(NodeId(1));
            field.member_roles = vec![(NodeId(1), "label"), (NodeId(2), "control")];
            let field = interface.insert(field);
            let root = interface.roots[0];
            interface.block_mut(root).unwrap().children = vec![field];
            let interface = interface.freeze().unwrap();
            let output = plan_fields(&projection, &interface, &atoms, None, true).unwrap();
            let selected = output.get(field).unwrap();
            assert_eq!(selected.members[0].source, NodeId(1));
            assert_eq!(selected.members[0].mode, mode);
            if mode == MemberMode::Composed {
                assert_eq!(selected.slots[0].key, "field-label:1");
                assert_eq!(selected.contributions[0].source, NodeId(1));
                assert_eq!(selected.slots[0].facts[0].key.source, NodeId(1));
                assert!(selected.dispositions.iter().any(|entry|
                    entry.fact.key.source == NodeId(1) && entry.target == NodeId(2) && entry.kind == DispositionKind::Equivalent));
                assert_eq!(selected.heading, None);
            } else {
                assert!(selected.contributions.is_empty());
                assert_eq!(selected.heading, Some(NodeId(1)));
            }
        }
    }
}
