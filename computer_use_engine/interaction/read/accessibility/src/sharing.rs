// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Source-conserving local declarations for a finalized interface.

use std::collections::{HashMap, HashSet};
use std::hash::Hash;

use super::{
    disclosure::DisclosurePlan,
    geometric::{region_role_name, BlockId, GeometricPlan},
    numbering::NodeId,
    projection::{CompressionEvidence, FactKey, Projection, ProjectionNode},
    render::{atoms::{action_description_cost, action_descriptions, Action, ActionDisplay, Atom, AtomPlan, Format, Placement, Slot}, lines::reference_set},
    value::Value,
};

mod capture;
mod ranges;
mod slices;
#[cfg(test)]
mod tests;
pub(crate) use capture::capture_sharing_evidence;
pub(crate) use slices::{plan_text_slices, TextSliceDocument, TextSliceRequest};

#[derive(Debug, Eq, PartialEq)]
pub(crate) struct SharingError(pub &'static str);
type Result<T> = std::result::Result<T, SharingError>;

#[derive(Clone, Debug)]
pub(crate) struct SharedActionGroup {
    pub refs: Vec<NodeId>,
    pub actions: Vec<Action>,
    pub estimated_saved_characters: usize,
}

#[derive(Clone, Debug)]
pub(crate) struct SharedFieldGroup {
    pub refs: Vec<NodeId>,
    pub slot_key: String,
    pub slot: Slot,
    pub source_slots: Vec<(NodeId, Slot)>,
    pub estimated_saved_characters: usize,
}

pub(crate) struct SharedActionDescriptions {
    pub refs: Vec<NodeId>,
    pub lists_commands: bool,
    pub text: String,
    pub estimated_saved_characters: usize,
}

#[derive(Default)]
pub(crate) struct BlockSharing {
    /// A complete native edge from this record. It has no column position.
    pub unplaced_prefix: Option<[NodeId; 2]>,
    pub actions: Vec<SharedActionGroup>,
    pub descriptions: Vec<SharedActionDescriptions>,
    pub fields: Vec<SharedFieldGroup>,
    pub ranges: Vec<ranges::Limits>,
}

#[derive(Default)]
pub(crate) struct SharingPlan {
    pub by_block: HashMap<BlockId, BlockSharing>,
    /// Adjacency proven with both original and displayed catalogues.
    pub matching_record_menus: HashMap<NodeId, NodeId>,
    pub omitted_slots: HashMap<NodeId, HashSet<String>>,
    pub omitted_actions: HashMap<NodeId, HashSet<usize>>,
    pub action_exceptions: HashSet<NodeId>,
}

#[derive(Clone, Debug)]
pub(crate) struct ActionCatalogue {
    pub names: Vec<String>,
    pub keys: Vec<Value>,
}

#[derive(Default)]
pub(crate) struct SharingEvidence {
    pub actions: HashMap<NodeId, ActionCatalogue>,
    pub complete_fields: HashSet<FactKey>,
    pub contested_sources: HashSet<NodeId>,
    pub protected_values: HashSet<NodeId>,
}

pub(crate) struct SharingRequest<'a> {
    pub projection: &'a Projection,
    pub interface: &'a GeometricPlan,
    pub atoms: &'a AtomPlan,
    pub evidence: &'a SharingEvidence,
    pub compression: Option<&'a CompressionEvidence>,
    pub disclosure: Option<&'a DisclosurePlan>,
    pub excluded_sources: &'a HashSet<NodeId>,
}

#[derive(Eq, PartialEq, Hash)]
enum Canonical {
    Null,
    Bool(bool),
    Int(i64),
    BigInt(String),
    Float(u64),
    Text(crate::value::TextValue),
    Bytes(Vec<u8>),
    Seq(Vec<Canonical>),
    Map(Vec<(String, Canonical)>),
}

fn canonical(value: &Value) -> Option<Canonical> {
    Some(match value {
        Value::Null => Canonical::Null,
        Value::Bool(value) => Canonical::Bool(*value),
        Value::Int(value) => Canonical::Int(*value),
        Value::BigInt(value) => Canonical::BigInt(value.clone()),
        Value::Float(value) if !value.is_nan() => Canonical::Float(if *value == 0.0 { 0 } else { value.to_bits() }),
        Value::Float(_) => return None,
        Value::Text(value) => Canonical::Text(value.clone()),
        Value::Bytes(value) => Canonical::Bytes(value.clone()),
        Value::Seq(values) => Canonical::Seq(values.iter().map(canonical).collect::<Option<_>>()?),
        Value::Map(values) => {
            let mut values = values.iter().map(|(key, value)| Some((key.clone(), canonical(value)?)))
                .collect::<Option<Vec<_>>>()?;
            values.sort_by(|left, right| left.0.cmp(&right.0));
            Canonical::Map(values)
        }
    })
}

fn field<'a>(fields: &'a [(String, Value)], name: &str) -> Option<&'a Value> {
    fields.iter().find(|(key, _)| key == name).map(|(_, value)| value)
}

fn truthy(value: &Value) -> bool {
    match value {
        Value::Null => false,
        Value::Bool(value) => *value,
        Value::Int(value) => *value != 0,
        Value::BigInt(value) => value != "0",
        Value::Float(value) => *value != 0.0,
        Value::Text(value) => !value.is_empty(),
        Value::Bytes(value) => !value.is_empty(),
        Value::Seq(value) => !value.is_empty(),
        Value::Map(value) => !value.is_empty(),
    }
}

fn python_space(value: char) -> bool {
    value.is_whitespace() || matches!(value, '\u{1c}'..='\u{1f}')
}

#[derive(Eq, PartialEq, Hash)]
struct MemberScope {
    native_scope: NodeId,
    boundary: NodeId,
    blocking: Canonical,
    // A shared literal never unifies operation capabilities or current state.
    state: Option<(Vec<Canonical>, bool)>,
}

fn collection_role(role: &str) -> bool {
    matches!(role, "table" | "grid" | "list" | "outline")
}

fn member_scope(request: &SharingRequest<'_>, atom: &Atom, attribute: Option<&str>) -> Result<Option<MemberScope>> {
    let node = request.projection.node(atom.id).ok_or(SharingError("missing sharing source"))?;
    // An equal selected string says nothing about a common field owner,
    // range, focus or capability. Nested regions may report it directly on
    // each numbered object, including one with an unobserved reverse parent.
    let selection = attribute == Some("selectedText") && node.field("selectedText").is_some_and(truthy);
    let unobserved_parent = selection && request.compression.is_some_and(|evidence| {
        evidence.unobserved_parents.contains(&atom.id) && !evidence.splice_conflicts.contains(&atom.id)
    });
    // Direct help belongs to the numbered source. An unobserved reverse
    // parent cannot transfer identity, but a complete outward enumeration
    // can place those exact members' help within the same collection.
    let enumerated = if !unobserved_parent && request.evidence.contested_sources.contains(&atom.id) {
        if attribute != Some("help") { return Ok(None); }
        let Some(evidence) = request.compression else { return Ok(None) };
        Some(evidence)
    } else {
        None
    };
    let mut boundary = atom.id;
    let mut pending = atom.id;
    let mut seen = HashSet::new();
    while seen.insert(pending) {
        let source = request.projection.node(pending).ok_or(SharingError("missing sharing ancestor"))?;
        let role = field(&source.native_fields, "role").and_then(Value::as_str).unwrap_or_default();
        let collection = collection_role(role);
        let local_boundary = if selection {
            collection
        } else {
            attribute.is_some() && pending != atom.id && (collection || region_role_name(role)
                || role == "group" && field(&source.native_fields, "name").is_some_and(truthy))
        };
        if enumerated.is_some_and(|evidence| evidence.splice_conflicts.contains(&pending)) {
            return Ok(None);
        }
        if matches!(role, "window" | "sheet" | "menu" | "menuBar") || source.parent.is_none() || local_boundary {
            if enumerated.is_some() && !collection { return Ok(None); }
            boundary = pending;
            break;
        }
        if let Some(evidence) = enumerated {
            if !evidence.unobserved_parents.contains(&pending) && request.evidence.contested_sources.contains(&pending)
                || !source.parent.is_some_and(|id| evidence.complete_children.contains_key(&id))
            {
                return Ok(None);
            }
        }
        pending = source.parent.expect("sharing ancestor has a parent");
    }
    let Some(blocking) = node.field("blockedBy").map_or_else(|| Some(Canonical::Seq(Vec::new())), canonical) else {
        return Ok(None);
    };
    let state = if selection || matches!(attribute, Some("value" | "itemStatus")) {
        None
    } else {
        let state = ["capabilities", "enabled", "busy", "invalid"].into_iter().map(|key| {
            canonical(node.field(key).unwrap_or(&Value::Null))
        }).collect::<Option<Vec<_>>>();
        let Some(state) = state else { return Ok(None) };
        Some((state, atom.actions_unavailable))
    };
    Ok(Some(MemberScope { native_scope: node.scope, boundary, blocking, state }))
}

struct Planner<'a> {
    request: SharingRequest<'a>,
    display_parents: HashMap<BlockId, BlockId>,
}

impl Planner<'_> {
    fn declaration_parent(&self, refs: &[NodeId]) -> Result<Option<BlockId>> {
        if refs.len() < 2 {
            return Ok(None);
        }
        let interface = self.request.interface;
        let mut paths = Vec::with_capacity(refs.len());
        for &id in refs {
            let mut path = Vec::new();
            let mut seen = HashSet::from([id]);
            let mut parent = self.request.projection.node(id).ok_or(SharingError("unknown sharing source"))?.parent;
            while let Some(id) = parent.filter(|id| seen.insert(*id)) {
                path.push(id);
                parent = self.request.projection.node(id).ok_or(SharingError("unknown sharing ancestor"))?.parent;
            }
            paths.push(path);
        }
        for &id in &paths[0] {
            let Some(&block_id) = interface.ref_locations.get(&id) else { continue };
            if paths.iter().any(|path| {
                path.iter().position(|item| *item == id).is_none_or(|position| {
                    path[..=position].iter().any(|item| self.request.evidence.contested_sources.contains(item))
                })
            }) {
                continue;
            }
            let block = interface.block(block_id).ok_or(SharingError("unknown sharing block"))?;
            if block.primary_ref != Some(id) || block.origin != "native" {
                continue;
            }
            let mut found = HashSet::new();
            let mut pending = block.children.clone();
            let mut visited = HashSet::new();
            while let Some(id) = pending.pop() {
                if !visited.insert(id) {
                    return Err(SharingError("repeated sharing block"));
                }
                let block = interface.block(id).ok_or(SharingError("unknown sharing child block"))?;
                found.extend(block.source_refs.iter().copied());
                pending.extend(block.children.iter().copied());
            }
            if refs.iter().all(|reference| found.contains(reference)) {
                return self.display_parent(refs, block_id).map(Some);
            }
        }
        Ok(None)
    }

    fn display_parent(&self, refs: &[NodeId], native_owner: BlockId) -> Result<BlockId> {
        let interface = self.request.interface;
        let mut paths = Vec::with_capacity(refs.len());
        for id in refs {
            let mut path = Vec::new();
            let mut current = *interface.ref_locations.get(id).ok_or(SharingError("missing sharing block location"))?;
            let mut seen = HashSet::new();
            while current != native_owner {
                if !seen.insert(current) {
                    return Err(SharingError("cyclic sharing block"));
                }
                path.push(current);
                let Some(parent) = self.display_parents.get(&current) else { return Ok(native_owner) };
                current = *parent;
            }
            paths.push(path);
        }
        for &id in &paths[0] {
            if paths.iter().all(|path| path.contains(&id)) {
                let block = interface.block(id).ok_or(SharingError("unknown shared display block"))?;
                if matches!(block.kind, "field" | "region") {
                    return Ok(id);
                }
            }
        }
        Ok(native_owner)
    }

    fn enumerated_declaration_parent(&self, refs: &[NodeId]) -> Result<Option<BlockId>> {
        if let Some(owner) = self.declaration_parent(refs)? {
            return Ok(Some(owner));
        }
        // The declaration enumerates the original targets. Its position only
        // specifies where to print it when native nesting and layout differ.
        // All occurrences were already checked for scope and exact source facts.
        let interface = self.request.interface;
        let mut common: Option<Vec<BlockId>> = None;
        for &id in refs {
            let Some(&location) = interface.ref_locations.get(&id) else { return Ok(None) };
            if !interface.block(location).is_some_and(|block| block.source_refs.contains(&id)) {
                return Ok(None);
            }
            let mut path = vec![location];
            while let Some(parent) = self.display_parents.get(path.last().unwrap()) {
                path.push(*parent);
            }
            path.reverse();
            if let Some(common) = &mut common {
                let length = common.iter().zip(path).take_while(|(left, right)| **left == *right).count();
                common.truncate(length);
                if common.is_empty() { return Ok(None); }
            } else {
                common = Some(path);
            }
        }
        Ok(common.and_then(|path| path.last().copied()))
    }

    fn rendered_refs(&self, refs: &[NodeId]) -> Result<String> {
        let refs = refs.iter().map(|reference| self.request.atoms.source_references.get(reference)
            .map(String::as_str).ok_or(SharingError("missing sharing source"))).collect::<Result<Vec<_>>>()?;
        reference_set(refs.into_iter()).map_err(|_| SharingError("invalid sharing reference"))
    }
}

fn string_cost(value: &str) -> usize {
    2 + value.chars().map(|character| match character {
        '"' | '\\' | '\n' | '\r' | '\t' | '\u{8}' | '\u{c}' => 2,
        '\0'..='\u{1f}' => 6,
        _ => 1,
    }).sum::<usize>()
}

fn action_saving(refs: &[NodeId], spelling: &str, actions: &[Action]) -> usize {
    if let Some(names) = collection_command_keys(actions) {
        // Compact local pairs omit the Actions prefix. Charging it once per
        // member would turn two short inline pairs into a longer declaration.
        let commands = names.iter().map(|name| name.len()).sum::<usize>() + ", ".len() * (names.len() - 1);
        let local = refs.len() * (", ".len() + commands);
        let declaration = "Actions [elements ]: ".len() + spelling.chars().count() + commands + 1;
        return local.saturating_sub(declaration);
    }
    let label = "Secondary Actions";
    let content = actions.iter().map(|action| {
        string_cost(&action.label)
            + if action.ambiguous { string_cost(&action.name) + 9 } else { 0 }
    }).sum::<usize>() + actions.len().saturating_sub(1) * 2;
    let local = action_description_cost(actions, ActionDisplay::Summary);
    let individual = refs.len() * (label.len() + ": ".len() + local + 2);
    let declaration = label.len() + " [elements ]: ".len() + spelling.chars().count() + content + 1;
    individual.saturating_sub(declaration)
}

fn field_saving(count: usize, spelling: &str, slot: &Slot) -> usize {
    let content = match &slot.value {
        Value::Text(value) => string_cost(value),
        Value::Bool(true) => 4,
        Value::Bool(false) => 5,
        // Even one digit is enough for this conservative cost estimate.
        Value::Int(_) | Value::Float(_) | Value::BigInt(_) => 1,
        _ => return 0,
    };
    let label = slot.label.map_or(slot.key.as_str(), |label| label);
    let local_label_cost = slot.label.map_or(0, |label| label.chars().count() + 2);
    let individual = count * (local_label_cost + content + 2);
    let declaration = super::render::shared_declaration(label, spelling, "").chars().count() + content + 1;
    individual.saturating_sub(declaration)
}

fn short_field_profitable(count: usize, spelling: &str, slot: &Slot) -> bool {
    let mut cost = 0;
    let mut digits = 0_usize;
    for character in spelling.chars() {
        if character.is_ascii_digit() {
            digits += 1;
        } else {
            cost += digits.div_ceil(3) + 1;
            digits = 0;
        }
    }
    cost += digits.div_ceil(3);
    // Approximate common token lengths for the inline label, separator
    // and value. Include every printed reference in the declaration cost.
    let local = if slot.key == "itemStatus" || slot.value.as_bool().is_some() {
        5
    } else if slot.label.is_some() {
        3
    } else {
        1
    };
    count * local > cost + 10
}

fn grouped<K: Eq + Hash, V>(
    indexes: &mut HashMap<K, usize>, groups: &mut Vec<Vec<V>>, key: K, value: V,
) {
    let index = *indexes.entry(key).or_insert_with(|| {
        groups.push(Vec::new());
        groups.len() - 1
    });
    groups[index].push(value);
}

fn native_role(node: &ProjectionNode) -> Option<&str> {
    field(&node.native_fields, "role").and_then(Value::as_str)
}

fn cell_editor(projection: &Projection, id: NodeId) -> bool {
    projection.node(id).is_some_and(|item| native_role(item) == Some("textField")
        && item.parent.and_then(|parent| projection.node(parent)).and_then(native_role) == Some("cell"))
}

/// Only a logical-record cell can rely on the exact, enumerated table
/// catalogue instead of repeating the same command names beside its value.
/// This includes same-position child cells certified by the logical plan.
/// Unplaced siblings and arbitrary controls retain their local names.
fn table_commands(planner: &Planner<'_>, plan: &mut SharingPlan, group: &mut SharedActionDescriptions) {
    let request = &planner.request;
    // Editors own their commands independently of the cell. Only the
    // explanations may move. All members have the same native role.
    if cell_editor(request.projection, group.refs[0]) { return; }
    let actions = &request.atoms.atoms[&group.refs[0]].actions;
    // action_descriptions lists only commands with distinct descriptions.
    // Keep local keys whenever it would omit any command or qualification.
    if !actions.iter().all(|action| !action.ambiguous && action.name != action.label
        && action.record.get("available").and_then(Value::as_bool) != Some(false)
        && action.record.get("target").is_none_or(|v| *v == Value::Null || v.as_seq().is_some_and(|s| s.is_empty())))
    {
        return;
    }
    let key_cost = action_description_cost(actions, ActionDisplay::SharedDescriptions) + ", Secondary Actions: ".len();
    for id in &group.refs {
        let Some(cell) = request.interface.ref_locations.get(id) else { continue };
        let Some(parent) = planner.display_parents.get(cell) else { continue };
        let Some(row) = (if request.interface.block(*parent).is_some_and(|block| block.kind == "record") {
            Some(parent)
        } else {
            planner.display_parents.get(parent)
        }) else { continue };
        let Some(table) = planner.display_parents.get(row) else { continue };
        if !request.interface.block(*table).is_some_and(|block| block.layout == "logical-records") {
            continue;
        }
        let local = &request.atoms.atoms[id].actions;
        if local.len() != actions.len() || !local.iter().zip(actions).all(|(a,b)| {
            a.name == b.name && a.label == b.label && a.record == b.record && !a.ambiguous
        }) {
            continue;
        }
        plan.omitted_actions.entry(*id).or_default().extend(local.iter().map(|a| a.catalogue_index));
        group.lists_commands = true;
        group.estimated_saved_characters += key_cost;
    }
}

fn share_action_descriptions(
    planner: &Planner<'_>, plan: &mut SharingPlan, groups: Vec<Vec<NodeId>>,
) -> Result<()> {
    let request = &planner.request;
    for members in groups.into_iter().filter(|members| members.len() > 1) {
        // Compare complete native catalogues including order, shortcuts
        // and destinations. Explain each repeated one once in this region.
        let mut indexes = HashMap::new();
        let mut catalogues = Vec::new();
        for id in members {
            let keys = &request.evidence.actions[&id].keys;
            if let Some(keys) = keys.iter().map(canonical).collect::<Option<Vec<_>>>() {
                grouped(&mut indexes, &mut catalogues, keys, id);
            }
        }
        if catalogues.iter().all(|refs| refs.len() < 2) { continue; }
        let mut declarations = Vec::new();
        let mut exceptions = Vec::new();
        let mut extra = 0;
        for refs in catalogues {
            let actions = &request.atoms.atoms[&refs[0]].actions;
            let normal = action_description_cost(actions, ActionDisplay::Summary);
            if refs.len() > 1 && request.interface.same_region(&refs) {
                let text = action_descriptions(actions);
                let overhead = "Action descriptions [elements ]: ".len() + planner.rendered_refs(&refs)?.chars().count()
                    + text.chars().count() + 1;
                let names = action_description_cost(actions, ActionDisplay::SharedDescriptions);
                let saved = (normal.saturating_sub(names) * refs.len()).saturating_sub(overhead);
                if saved > 0 {
                    if let Some(block) = planner.declaration_parent(&refs)? {
                        declarations.push((block, SharedActionDescriptions { refs, text, lists_commands: false, estimated_saved_characters: saved }));
                        continue;
                    }
                }
            }
            // The difference can be in the third command or later. Keep
            // every key and description local on exceptional members.
            let full = action_description_cost(actions, ActionDisplay::LocalException);
            extra += full.saturating_sub(normal) * refs.len();
            exceptions.extend(refs);
        }
        if declarations.iter().map(|(_, group)| group.estimated_saved_characters).sum::<usize>() <= extra {
            continue;
        }
        for (block, mut group) in declarations {
            table_commands(planner, plan, &mut group);
            plan.by_block.entry(block).or_default().descriptions.push(group);
        }
        plan.action_exceptions.extend(exceptions);
    }
    Ok(())
}

/// The compact spelling for these native commands is the exact key, even
/// when a provider also supplied a localized description.
pub(crate) fn collection_command_keys(actions: &[Action]) -> Option<&'static [&'static str]> {
    const SETS: &[&[&str]] = &[
        &["AXPress", "AXShowMenu"],
        &["AXConfirm", "AXShowMenu"],
        &["AXCancel", "AXShowMenu"],
        &["AXCancel", "AXPress", "AXShowMenu"],
    ];
    if !(2..=3).contains(&actions.len()) || !actions.iter().all(crate::render::atoms::standard_ax_command) {
        return None;
    }
    // The local action summary also spells an identical record just once.
    // The complete source comparison keeps every occurrence and its order.
    SETS.iter().copied().find(|set| {
        set.iter().all(|name| actions.iter().any(|action| action.name == *name))
            && actions.iter().enumerate().all(|(i, action)| set.contains(&action.name.as_str())
                && actions[..i].iter().all(|other| other.name != action.name || other.record == action.record))
    })
}

/// The declaration names each original target. Rows and cells stay separate,
/// as do selections and independent command sets on individual members.
fn peer_commands<'a>(
    request: &'a SharingRequest<'_>, atom: &Atom, source: &ActionCatalogue,
) -> Option<(NodeId, &'a str, Vec<(Canonical, Canonical)>)> {
    if !request.atoms.captured_details || request.projection.options.subtree.is_some() || atom.actions.is_empty() {
        return None;
    }
    let node = request.projection.node(atom.id)?;
    let role = field(&node.native_fields, "role")?.as_str()?;
    let parent = node.parent?;
    let owner = request.projection.node(parent)?;
    let owner_role = field(&owner.native_fields, "role").and_then(Value::as_str);
    // Element pages retain descriptions inline. The standard command keys
    // on sibling list entries carry no description text in the compact view.
    let keys = collection_command_keys(&atom.actions);
    let list_entry = role == "textField" && owner_role == Some("list")
        && matches!(keys, Some(["AXConfirm", "AXShowMenu"]));
    if !request.projection.options.share_descriptions && !list_entry { return None; }
    let tree_item = role == "row" && field(&node.native_fields, "subrole").and_then(Value::as_str) == Some("tree_item");
    let tree_branch = tree_item && field(&owner.native_fields, "subrole").and_then(Value::as_str) == Some("tree_item");
    // An item can expose both invocation and selection. The child
    // controls keep their own commands, even when one has the same name.
    let select = atom.actions.iter().any(|action| action.record.get("kind").and_then(Value::as_str) == Some("select"));
    let selectable_item = role == "row" && (owner_role == Some("list") || tree_item) && select;
    let selection_only = atom.actions.iter().all(|action| matches!(
        action.record.get("kind").and_then(Value::as_str),
        Some("select" | "add_to_selection" | "remove_from_selection")
    ));
    let table_selection = role == "row" && matches!(owner_role, Some("table" | "grid"))
        && atom.actions.len() > 1 && selection_only
        && atom.states.iter().any(|state| matches!(state.as_str(), "selected" | "selectable"));
    let radio_selection = role == "radioButton" && owner_role == Some("group") && select && selection_only;
    if !atom.actions.iter().all(|action| {
        !action.item_invoke && !action.toolbar_invoke && !action.ambiguous
            && action.record.get("available").and_then(Value::as_bool) != Some(false)
            && action.record.get("target").is_none_or(|v| *v == Value::Null || v.as_seq().is_some_and(|s| s.is_empty()))
    }) {
        return None;
    }
    // A measured field of independent markers can repeat the same small
    // catalogue many times. Move only the complete spelling, never the
    // click, focus or enabled state. Buttons and text inputs are not markers.
    let markers = request.interface.footprints.marker_areas.contains(&parent)
        && !atom.coverage.partial() && !atom.coverage.observation_only
        && (keys.is_some() || matches!(atom.actions.as_slice(), [a] if crate::render::atoms::plain_menu(a))
            || atom.actions.iter().all(|a| {
            !crate::render::atoms::standard_ax_command(a) && a.label == a.name
                && matches!(a.record.get("kind").and_then(Value::as_str),
                Some("invoke" | "toggle" | "show_menu" | "expand" | "collapse"))
        }));
    let column = request.interface.footprints.toggle_columns.get(&atom.id).filter(|_| {
        !atom.coverage.partial() && !atom.coverage.observation_only
            && (matches!(keys, Some(["AXPress", "AXShowMenu"])) || atom.actions.iter().all(|a| {
                !crate::render::atoms::standard_ax_command(a) && a.label == a.name
                    && matches!(a.record.get("kind").and_then(Value::as_str), Some("invoke" | "toggle" | "show_menu"))
            }))
    });
    let parent = if let Some(&first) = column {
        first
    } else if list_entry || markers {
        parent
    } else if matches!(keys, Some(["AXPress", "AXShowMenu"])) {
        match (role, owner_role) {
            ("row", Some("table")) => parent,
            ("cell", Some("row")) if !request.evidence.contested_sources.contains(&parent) => {
                let table = owner.parent?;
                let root = request.projection.node(table)?;
                (field(&root.native_fields, "role")?.as_str()? == "table").then_some(table)?
            }
            _ => return None,
        }
    } else {
        if !tree_branch && !table_selection && matches!(owner_role, Some("table" | "grid" | "cell" | "row"))
            || !radio_selection && !matches!(role, "button" | "menuButton" | "row")
            || !atom.actions.iter().all(|action| {
                (!crate::render::atoms::standard_ax_command(action)
                    || crate::render::lines::sort_command(node, &action.record))
                    && action.label == action.name
                    && match action.record.get("kind").and_then(Value::as_str) {
                        Some("invoke") => role != "row" || selectable_item,
                        Some("expand" | "collapse") => true,
                        Some("select" | "add_to_selection" | "remove_from_selection") => role == "row" || radio_selection,
                        _ => false,
                    }
            })
        {
            return None;
        }
        parent
    };
    // Native and displayed records must agree in order, names, shortcuts
    // and issue evidence. Each member retains its own catalogue indices.
    let catalogue = source.keys.iter().zip(&atom.actions).map(|(key, action)| {
        Some((canonical(key)?, canonical(&action.record)?))
    }).collect::<Option<Vec<_>>>()?;
    let role = if tree_item && select { "tree_item" } else { role };
    Some((parent, role, catalogue))
}

type MenuSignature<'a> = (&'a Value, &'a Value, &'a str, &'a str);

fn record_menu<'a>(request: &SharingRequest<'a>, id: NodeId) -> Option<MenuSignature<'a>> {
    let atom = request.atoms.atoms.get(&id)?;
    let source = request.evidence.actions.get(&id)?;
    let [action] = atom.actions.as_slice() else { return None };
    if request.excluded_sources.contains(&id) || request.evidence.contested_sources.contains(&id)
        || atom.actions_unavailable || atom.coverage.partial() || atom.coverage.observation_only
        || source.names.len() != 1 || source.names[0] != action.name || source.keys.len() != 1
        || action.source != id || !crate::render::atoms::plain_menu(action)
        || request.compression.is_some_and(|e| {
            let report = &e.reports[id.0];
            report.path_commands != 0 || report.direct_commands != 1 + report.positioning
        })
    { return None; }
    Some((&source.keys[0], &action.record, &action.name, &action.label))
}

/// A leading zero-width space has no positive rectangle to assign to a
/// column. Its complete native path can still prove that it belongs to
/// this record. Include both IDs only if both have the *same* command.
/// Neither the marker nor its wrapper supplies geometry to any other rule.
fn prefix_menu(
    request: &SharingRequest<'_>, block: BlockId, members: &[NodeId], menu: MenuSignature<'_>,
) -> Option<[NodeId; 2]> {
    use crate::geometric::{role, ParentReport};
    use crate::geometry::Shape;
    let &[owner, first, ..] = members else { return None };
    let plan = request.interface;
    let root = plan.block(block)?;
    let source = request.projection.node(owner)?;
    let &[holder, next, ..] = source.native_children.as_slice() else { return None };
    if role(source) != "group" || root.primary_ref != Some(owner) || first != next
        || source.native_children != source.children
    { return None; }
    let facts = request.compression?;
    let wrapper = request.projection.node(holder)?;
    let &[leaf] = wrapper.native_children.as_slice() else { return None };
    let text = request.projection.node(leaf)?;
    let frame = request.atoms.atoms.get(&holder)?;
    if role(wrapper) != "group" || wrapper.children != [leaf] || !text.native_children.is_empty()
        || !frame.states.is_empty() || !frame.slots.is_empty() || !frame.declarations.is_empty()
        || !crate::content::readable::zero_width_space(request.atoms.atoms.get(&leaf)?, text)
        || !root.children.contains(plan.ref_locations.get(&holder)?)
        || root.children.first() != plan.ref_locations.get(&leaf)
    { return None; }
    for (id, parent) in [(holder, owner), (leaf, holder)] {
        let status = facts.spatial.get(id.0)?;
        let node = request.projection.node(id)?;
        if status.excluded() || status.shape != Shape::ZeroWidth || node.scope != source.scope
            || !matches!(plan.native.parent_reports.get(&id), Some(ParentReport::Confirmed(p)) if *p == parent)
            || plan.projected_parents.get(&id) != Some(&parent)
            || facts.incomplete_content.contains(&id) || facts.independent_endpoints.contains(&id)
            || request.projection.options.focused == Some(id)
            || request.projection.anchor(id)?.region != request.projection.anchor(owner)?.region
            || record_menu(request, id)? != menu
        { return None; }
    }
    Some([holder, leaf])
}

/// The membership of this declaration is exact. Never turn one menu on a
/// container into an implicit default for its children or neighbouring rows.
fn share_record_menus(planner: &Planner<'_>, plan: &mut SharingPlan) -> Result<()> {
    let request = &planner.request;
    let previous = &request.interface.footprints.previous_rows;
    let mut complete = HashMap::new();
    // Keep a locally consistent run even when a card also contains a
    // separately laid-out heading, metadata row or command area.
    let runs = request.interface.footprints.records.iter().flat_map(|(block, members)| {
        request.interface.record_runs(members).map(move |run| (block, run, run.len() == members.len()))
    });
    for (block, members, whole) in runs.filter(|(_, refs, _)| refs.len() >= 3) {
        let mut common = None;
        let mut refs = Vec::new();
        for &id in members {
            if plan.omitted_actions.contains_key(&id) { continue; }
            let Some(signature) = record_menu(request, id) else { continue };
            if *common.get_or_insert(signature) == signature { refs.push(id); }
        }
        if refs.len() < 3 { continue; }
        let uniform = whole && members.len() == refs.len();
        let prefix = common.filter(|_| uniform).and_then(|menu| prefix_menu(request, *block, members, menu));
        if let Some(pair) = prefix { refs.splice(1..1, pair); }
        let first = &request.atoms.atoms[&refs[0]].actions[0];
        let cost = crate::render::atoms::direct_action_label(request.atoms.captured_details, [first]).len()
            + ": ".len() + first.name.chars().count();
        let declaration = "Elements  each have ".len() + planner.rendered_refs(&refs)?.chars().count() + cost + 1;
        let saved = (refs.len() * cost).saturating_sub(declaration);
        if saved == 0 { continue; }
        if uniform && !previous.is_empty() {
            if let Some(signature) = common {
                complete.insert(refs[0], signature);
            }
        }
        for &id in &refs {
            let index = request.atoms.atoms[&id].actions[0].catalogue_index;
            plan.omitted_actions.entry(id).or_default().insert(index);
        }
        let shared = plan.by_block.entry(*block).or_default();
        shared.unplaced_prefix = prefix;
        shared.actions.push(SharedActionGroup {
            refs, actions: vec![first.clone()], estimated_saved_characters: saved,
        });
    }
    // Two adjacent captions can render the same command even when the
    // native descriptions or issue records differ. Keep the original
    // comparison here, while both source catalogues are still available.
    for (&id, signature) in &complete {
        if let Some(&prior) = previous.get(&id) {
            if complete.get(&prior) == Some(signature) {
                plan.matching_record_menus.insert(id, prior);
            }
        }
    }
    Ok(())
}

fn share_actions(planner: &Planner<'_>, plan: &mut SharingPlan) -> Result<()> {
    let request = &planner.request;
    let mut scopes = HashMap::new();
    let mut indexes = HashMap::new();
    let mut occurrences = Vec::new();
    let mut peer_indexes = HashMap::new();
    let mut peers = Vec::new();
    let mut description_indexes = HashMap::new();
    let mut descriptions = Vec::new();
    for &id in &request.atoms.order {
        if request.excluded_sources.contains(&id) || request.evidence.contested_sources.contains(&id) {
            continue;
        }
        let Some(source) = request.evidence.actions.get(&id) else { continue };
        let atom = &request.atoms.atoms[&id];
        if atom.actions_unavailable || atom.actions.iter().any(|action| action.source != id)
            || atom.actions.iter().map(|action| &action.name).ne(source.names.iter())
        {
            continue;
        }
        // Cell editors can expose both native commands and additional
        // named actions. Compare their complete, ordered catalogues.
        if request.atoms.captured_details && request.projection.options.share_descriptions
            && request.projection.options.subtree.is_none()
            && atom.actions.iter().any(|action| action.label != action.name)
        {
            let role = request.projection.node(id).and_then(native_role);
            let editor = cell_editor(request.projection, id);
            if (editor || matches!(role, Some("row" | "cell"))) && atom.actions.iter().all(|action| {
                !action.item_invoke && !action.toolbar_invoke
                    && (matches!(action.record.get("kind").and_then(Value::as_str), Some("invoke" | "custom"))
                        || editor && crate::render::atoms::standard_ax_command(action))
            }) {
                let Some(mut scope) = member_scope(request, atom, Some("actions"))? else { continue };
                if request.projection.node(scope.boundary).and_then(native_role).is_some_and(collection_role) {
                    // The shared text describes keys only. Each editor still
                    // prints its own state, availability and every key.
                    if editor { scope.state = None; }
                    grouped(&mut description_indexes, &mut descriptions, (scope, role), id);
                }
                continue;
            }
        }
        if let Some((parent, role, keys)) = peer_commands(request, atom, source) {
            let Some(scope) = member_scope(request, atom, Some("actions"))? else { continue };
            // Only the same reported selection container can unite tree levels.
            // Empty or partial reports retain the original sibling grouping.
            let selection = request.compression.and_then(|e| e.selection_containers.get(&id)).copied()
                .filter(|owner| !request.evidence.contested_sources.contains(owner));
            let owner = match role {
                "radioButton" if selection != Some(parent) => continue,
                "tree_item" if selection == Some(scope.boundary)
                    && request.projection.node(scope.boundary).is_some_and(|n|
                        field(&n.native_fields, "role").and_then(Value::as_str) == Some("outline"))
                    => (scope.boundary, role),
                "tree_item" => (parent, "row"),
                _ => (parent, role),
            };
            grouped(&mut peer_indexes, &mut peers, (scope, owner, keys), id);
            continue;
        }
        if !atom.actions.iter().any(|action| {
            matches!(action.record.get("kind").and_then(Value::as_str), Some("raise" | "scroll_into_view"))
        }) {
            continue;
        }
        let Some(scope) = member_scope(request, atom, None)? else { continue };
        let next = scopes.len();
        let scope = *scopes.entry(scope).or_insert(next);
        for (position, (action, raw)) in atom.actions.iter().zip(&source.keys).enumerate() {
            // Only ancillary mechanisms may move entirely to a declaration.
            // The keys for the item's own commands travel with its reference.
            let kind = action.record.get("kind").and_then(Value::as_str);
            if !matches!(kind, Some("raise" | "scroll_into_view")) {
                continue;
            }
            let (Some(raw), Some(record)) = (canonical(raw), canonical(&action.record)) else { continue };
            let key = (scope, raw, &action.name, &action.label, action.ambiguous, record);
            grouped(&mut indexes, &mut occurrences, key, (id, position));
        }
    }
    // Operations with exactly the same readership form one declaration.
    // Each occurrence keeps its own native index, even if an extra operation
    // appears before it on one member.
    let mut bundles = Vec::new();
    let mut support = HashMap::new();
    for group in occurrences.into_iter().filter(|group| group.len() >= 2) {
        let refs: Vec<_> = group.iter().map(|&(id, _)| id).collect();
        grouped(&mut support, &mut bundles, refs, group);
    }
    for refs in peers.iter().flat_map(|ids| request.interface.region_runs(ids)) {
        if refs.len() < 2 { continue; }
        if refs.len() < 3 && (request.interface.footprints.toggle_columns.contains_key(&refs[0])
            || request.projection.node(refs[0]).and_then(|n| n.parent)
                .is_some_and(|id| request.interface.footprints.marker_areas.contains(&id)))
        { continue; }
        let positions = 0..request.atoms.atoms[&refs[0]].actions.len();
        bundles.push(positions.map(|i| refs.iter().map(|&id| (id, i)).collect()).collect());
    }
    for bundle in bundles {
        let refs: Vec<_> = bundle[0].iter().map(|&(id, _)| id).collect();
        let Some(block) = planner.enumerated_declaration_parent(&refs)? else { continue };
        let actions: Vec<_> = bundle.iter().map(|group| {
            let (id, position) = group[0];
            request.atoms.atoms[&id].actions[position].clone()
        }).collect();
        let saved = action_saving(&refs, &planner.rendered_refs(&refs)?, &actions);
        if saved == 0 { continue; }
        for (id, position) in bundle.into_iter().flatten() {
            let action = &request.atoms.atoms[&id].actions[position];
            if !plan.omitted_actions.entry(id).or_default().insert(action.catalogue_index) {
                return Err(SharingError("shared action occurrence has multiple declarations"));
            }
        }
        plan.by_block.entry(block).or_default().actions.push(SharedActionGroup {
            refs, actions, estimated_saved_characters: saved,
        });
    }
    share_action_descriptions(planner, plan, descriptions)
}

fn empty_value_eligible(request: &SharingRequest<'_>, atom: &Atom, node: &ProjectionNode) -> bool {
    let Some(evidence) = request.compression else { return false };
    let id = atom.id;
    !request.evidence.protected_values.contains(&id)
        && !evidence.concrete_inputs.contains(&id)
        && request.atoms.focused != Some(id)
        && !request.atoms.selected.contains(&id)
        && !["focused", "selected", "editable", "protected"].iter().any(|name| {
            node.field(name).and_then(Value::as_bool) == Some(true)
        })
        && !node.field("selectedText").is_some_and(truthy)
        && !atom.slots.iter().any(|slot| matches!(slot.protection, Some("input" | "focus")))
}

fn auxiliary_text(atom: &Atom, key: &str) -> bool {
    let captions: &[&str] = if key == "help" { &["name", "description"] } else { &["name"] };
    atom.slots.iter().any(|slot| {
        captions.contains(&slot.key.as_str()) && slot.format == Format::Text && !slot.has_preview()
            && slot.value.as_str().is_some_and(|value| !value.trim_matches(python_space).is_empty())
    })
}

fn declare_field(
    planner: &Planner<'_>, plan: &mut SharingPlan, group: &[(NodeId, &Slot)],
) -> Result<bool> {
    if group.len() < 2 { return Ok(false); }
    let request = &planner.request;
    let mut refs = group.iter().map(|(id, _)| *id).collect::<Vec<_>>();
    let slot = group[0].1;
    let selection = slot.key == "selectedText" && slot.value.as_str().is_some_and(|s| !s.is_empty());
    // Nested display regions do not delimit a direct selection report.
    // Its explicit member list, not its visual placement, identifies the sources.
    if !selection && !request.interface.same_region(&refs) { return Ok(false); }
    let block = if selection || refs.iter().any(|id| request.evidence.contested_sources.contains(id)) {
        planner.enumerated_declaration_parent(&refs)?
    } else {
        planner.declaration_parent(&refs)?
    };
    let Some(block) = block else { return Ok(false) };
    // Layout is owned by visible slots. A folded caption's own empty
    // status still has a distinct source number in both output and diff.
    if slot.key == "itemStatus" {
        for &(owner, slot) in group {
            refs.extend(slot.facts.iter().map(|fact| fact.key.source).filter(|id| *id != owner));
        }
    }
    let spelling = planner.rendered_refs(&refs)?;
    let saved = field_saving(group.len(), &spelling, slot);
    let short = slot.value.as_bool().is_some() || slot.value.as_str() == Some("") || slot.format == Format::Number;
    if saved == 0 || short && !short_field_profitable(group.len(), &spelling, slot) {
        return Ok(false);
    }
    for &(id, _) in group {
        if !plan.omitted_slots.entry(id).or_default().insert(slot.key.clone()) {
            return Err(SharingError("shared field occurrence has multiple declarations"));
        }
    }
    plan.by_block.entry(block).or_default().fields.push(SharedFieldGroup {
        refs, slot_key: slot.key.clone(), slot: slot.clone(),
        source_slots: group.iter().map(|&(id, slot)| (id, slot.clone())).collect(),
        estimated_saved_characters: saved,
    });
    Ok(true)
}

fn share_empty_fields(
    planner: &Planner<'_>, plan: &mut SharingPlan, members: &[(NodeId, &Slot)],
) -> Result<()> {
    let interface = planner.request.interface;
    let mut indexes = HashMap::new();
    let mut candidates = Vec::new();
    for &(id, slot) in members {
        let mut parent = planner.request.projection.node(id).ok_or(SharingError("unknown empty sharing source"))?.parent;
        let mut seen = HashSet::from([id]);
        while let Some(current) = parent.filter(|current| seen.insert(*current)) {
            if planner.request.evidence.contested_sources.contains(&current) {
                break;
            }
            if let Some(&block) = interface.ref_locations.get(&current) {
                let candidate = interface.block(block).ok_or(SharingError("unknown empty sharing block"))?;
                if candidate.primary_ref == Some(current) && candidate.origin == "native" {
                    grouped(&mut indexes, &mut candidates, block, (id, slot));
                }
            }
            parent = planner.request.projection.node(current).ok_or(SharingError("unknown empty sharing ancestor"))?.parent;
        }
    }
    candidates.sort_by_key(|candidate| std::cmp::Reverse(candidate.len()));
    let mut consumed = HashSet::new();
    for mut candidate in candidates {
        candidate.retain(|(id, _)| !consumed.contains(id));
        if declare_field(planner, plan, &candidate)? {
            consumed.extend(candidate.into_iter().map(|(id, _)| id));
        }
    }
    Ok(())
}

fn collection_row(request: &SharingRequest<'_>, node: &ProjectionNode) -> bool {
    field(&node.native_fields, "role").and_then(Value::as_str) == Some("row")
        && node.parent.is_some_and(|id| {
            request.compression.is_some_and(|evidence| evidence.complete_children.contains_key(&id))
                && request.projection.node(id).and_then(|parent| field(&parent.native_fields, "role"))
                    .and_then(Value::as_str).is_some_and(collection_role)
        })
}

fn share_fields(planner: &Planner<'_>, plan: &mut SharingPlan) -> Result<()> {
    let request = &planner.request;
    let compact = request.projection.options.share_descriptions && request.projection.options.subtree.is_none();
    let mut indexes = HashMap::new();
    let mut groups = Vec::new();
    let mut limits = ranges::Candidates::default();
    for &id in &request.atoms.order {
        if request.excluded_sources.contains(&id) {
            continue;
        }
        let atom = &request.atoms.atoms[&id];
        let node = request.projection.node(id).ok_or(SharingError("missing field sharing source"))?;
        let strip = request.atoms.demand.toolbar_strips.get(&id);
        let mut bounds = [None; 2];
        for slot in &atom.slots {
            let supported = match (slot.key.as_str(), slot.protection, &slot.value) {
                ("help" | "description", None, Value::Text(value)) => !value.is_empty() && auxiliary_text(atom, &slot.key),
                ("value", None, Value::Text(value)) => value.is_empty() && empty_value_eligible(request, atom, node),
                ("itemStatus", Some("state"), Value::Text(value)) => compact && value.is_empty(),
                // Numeric limits can be shared. The value, toggle state and
                // allowed steps stay next to the control they describe.
                ("rangeMinimum" | "rangeMaximum", Some("state"), _) =>
                    compact && slot.format == Format::Number && request.atoms.captured_details,
                ("selectedText", Some("selection"), Value::Text(value)) if !value.is_empty() =>
                    compact && request.atoms.captured_details
                        && slot.facts.iter().all(|fact| fact.key.source == id && fact.key.attribute == slot.key),
                // Empty native selections remain useful on explicit table pages.
                // Share only the exact field, never the caret or active range.
                ("selectedText", Some("selection"), Value::Text(value)) => value.is_empty()
                    && request.atoms.captured_details
                    && field(&node.native_fields, "role").and_then(Value::as_str) == Some("textField")
                    && node.parent.and_then(|id| request.projection.node(id))
                        .and_then(|parent| field(&parent.native_fields, "role")).and_then(Value::as_str) == Some("table"),
                ("canSelectMultiple" | "selectionRequired", Some("state"), Value::Bool(_)) =>
                    compact && collection_row(request, node),
                _ => false,
            };
            if !supported || slot.has_preview() || slot.placement != Placement::Inline
                || slot.facts.is_empty() || request.disclosure.is_some_and(|plan| plan.get(id, &slot.key).is_some())
                || slot.facts.iter().any(|fact| !request.evidence.complete_fields.contains(&fact.key)
                    || fact.value != slot.value
                    || request.evidence.contested_sources.contains(&id) && fact.key.source != id)
            {
                continue;
            }
            if strip.is_some() && matches!(slot.key.as_str(), "rangeMinimum" | "rangeMaximum") {
                bounds[usize::from(slot.key == "rangeMaximum")] = Some(slot);
                continue;
            }
            let Some(scope) = member_scope(request, atom, Some(&slot.key))? else { continue };
            let value = match &slot.value {
                Value::Text(text) => (Some(text.as_str()), None),
                Value::Float(number) => (None, Some(Canonical::Float(number.to_bits()))),
                value => (None, canonical(value)),
            };
            grouped(&mut indexes, &mut groups, (scope, slot.key.as_str(), slot.label, slot.format.name(), value), (id, slot));
        }
        if let (Some(&first), [Some(low), Some(high)]) = (strip, bounds) {
            limits.add(planner, atom, first, low, high)?;
        }
    }
    limits.declare(planner, plan)?;
    for members in groups {
        if members.len() < 2 { continue; }
        if members[0].1.value.as_str() == Some("") {
            share_empty_fields(planner, plan, &members)?;
        } else {
            declare_field(planner, plan, &members)?;
        }
    }
    Ok(())
}

pub(crate) fn plan_sharing(request: SharingRequest<'_>) -> Result<SharingPlan> {
    let target_refs: HashSet<_> = request.interface.target_refs.iter().copied().collect();
    if target_refs.len() != request.interface.target_refs.len()
        || !request.atoms.covers(&request.interface.target_refs)
    {
        return Err(SharingError("sharing requires matching interface and atom sources"));
    }
    let mut display_parents = HashMap::new();
    for id in request.interface.active_ids() {
        let block = request.interface.block(id).expect("active sharing block");
        for &child in &block.children {
            if display_parents.insert(child, id).is_some() {
                return Err(SharingError("shared display block has multiple parents"));
            }
        }
    }
    let planner = Planner { request, display_parents };
    let mut result = SharingPlan::default();
    share_actions(&planner, &mut result)?;
    share_record_menus(&planner, &mut result)?;
    share_fields(&planner, &mut result)?;
    Ok(result)
}

impl super::content::readable::Sharing for SharingPlan {
    fn fields(&self, block: BlockId) -> impl Iterator<Item = super::content::readable::SharedField<'_>> {
        self.by_block.get(&block).into_iter().flat_map(|group| &group.fields).map(|group| {
            super::content::readable::SharedField {
                refs: &group.refs, slot_key: &group.slot_key, slot: &group.slot,
            }
        })
    }

    fn omitted(&self, source: NodeId, key: &str) -> bool {
        self.omitted_slots.get(&source).is_some_and(|slots| slots.contains(key))
    }
}
