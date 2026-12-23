// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Serialize chosen geometric blocks and preserve independent diff records.

use std::{
    collections::{HashMap, HashSet},
    rc::Rc,
};

use super::super::collections::{CollectionDocument, CollectionMemberPrefix};
use super::super::content::readable::{ReadableHeading, ReadablePlan};
use super::super::content::{FieldContentPlan, FieldPresentation, MemberMode};
use super::super::delivery_budget::DeliveryBudget;
use super::super::disclosure::{
    coverage::{CoveragePlan, Inspection}, groups::GroupDisclosurePlan, DisclosurePlan,
};
use super::super::geometric::{Block, BlockId, GeometricPlan};
use super::super::numbering::NodeId;
use super::super::projection::Projection;
use super::super::sharing::{SharingPlan, TextSliceDocument};
use super::atoms::{
    atom_lines, atom_notes, coverage_lines, field, remember, ActionDisplay, Atom, AtomPlan, AtomStyle, Format, Placement, Slot,
};
use super::lines::{reference_set, text_items, Fields};
use super::{RecordContext, RenderedNode, RenderedSection, SharedField, SharedFields, TextError};

mod collections;
mod flat_cells;
pub(crate) mod groups;
mod inline;
mod layers;
mod native_items;
mod offscreen;
mod path_prefixes;
mod reading;
mod record_menus;
mod record_reports;
mod text_paths;
mod visual_records;
mod traversal;
mod width;

use traversal::{LayoutContext, Work};

type Result<T> = std::result::Result<T, TextError>;
type Context = [(String, String)];

const PARENT: &str = ", Parent [";
const EMPTY_ACTIONS: &str = ", Actions: <none listed>";

// Only a whole generated trailing parent can replace a standalone recovery
// heading. A provider's quoted field is not a declaration.
pub(super) fn inline_parent(line: &str) -> Option<&str> {
    let body = line.strip_suffix(']')?;
    if !body.contains(PARENT) { return None; }
    let head = crate::line_layout::unquoted_positions(body).find_map(|i| body[i..].strip_prefix(PARENT))?;
    Some(head.strip_suffix(EMPTY_ACTIONS).unwrap_or(head))
}

struct Declaration {
    text: String,
    field: SharedField,
    retry_detail: Option<String>,
}

impl Declaration {
    fn new(
        atoms: &AtomPlan, ids: &[NodeId], label: &str, render: impl FnOnce(&str) -> String,
    ) -> Result<Self> {
        let members = ids.iter().map(|id| {
            atoms.source_references.get(id).cloned().ok_or(TextError::Invalid("shared declaration source"))
        }).collect::<Result<Vec<_>>>()?;
        let refs = reference_set(members.iter().map(String::as_str))?;
        Ok(Self {
            text: render(&refs),
            field: SharedField { label: label.to_owned(), members },
            retry_detail: None,
        })
    }

    fn field(atoms: &AtomPlan, ids: &[NodeId], label: &str, value: &str) -> Result<Self> {
        Self::new(atoms, ids, label, |refs| super::shared_declaration(label, refs, value))
    }

    fn menu(atoms: &AtomPlan, ids: &[NodeId], action: &super::atoms::Action) -> Result<Self> {
        let label = super::atoms::direct_action_label(atoms.captured_details, [action]);
        Self::new(atoms, ids, label, |refs| format!("Elements {refs} each have {label}: {}", field(&action.name)))
    }
}

// Layout can consume temporary lines or move them after initial emission.
// Only the final, visible declarations participate in a delivered comparison.
fn visible_fields<'a>(
    body: &str, declarations: impl Iterator<Item = &'a Declaration>,
) -> (SharedFields, HashMap<usize, String>) {
    let mut fields: HashMap<_, _> = declarations.map(|d| (d.text.as_str(), d)).collect();
    let mut retries = HashMap::new();
    if fields.is_empty() { return (Vec::new(), retries); }
    let visible = body.lines().enumerate().filter_map(|(index, text)| {
        let declaration = fields.remove(text.trim_start_matches('\t'))?;
        if let Some(detail) = &declaration.retry_detail { retries.insert(index, detail.clone()); }
        Some((index, declaration.field.clone()))
    }).collect();
    (visible, retries)
}

// Check final visibility as well as source equality. A note, nested
// caption, excerpt or second reference does not supply a literal Value.
fn selected_values(
    body: &mut String, shared: &SharedFields, slices: Option<&TextSliceDocument>,
) -> Vec<super::SelectionLiteral> {
    let Some(slices) = slices.filter(|s| !s.selected_values.is_empty()) else { return Vec::new() };
    use std::borrow::Cow;
    let mut rows: Vec<_> = body.split('\n').map(Cow::Borrowed).collect();
    let anchors: HashMap<_, _> = body.lines().enumerate().filter_map(|(index, row)| {
        let (id, _) = row.trim_start_matches('\t').split_once(' ')?;
        slices.selected_values.contains(id).then_some((id, index))
    }).collect();
    let mut originals = Vec::new();
    for (line, field) in shared {
        if field.label != "Selected text" { continue; }
        let Some((id, &anchor)) = field.members.iter().find_map(|id| anchors.get_key_value(id.as_str())) else { continue };
        let Some((heading, text)) = rows[*line].split_once("]: ") else { continue };
        let link = format!("same text as element {id}.Value");
        if text.chars().take(link.len() + 1).count() <= link.len() { continue; }
        let row = &rows[anchor];
        if !crate::line_layout::unquoted_positions(row).any(|i| {
            row[i..].strip_prefix(", Value: ").and_then(|s| s.strip_prefix(text))
                .is_some_and(|rest| rest.is_empty() || rest.starts_with(", "))
        }) { continue; }
        let replacement = format!("{heading}]: {link}");
        let original = std::mem::replace(&mut rows[*line], Cow::Owned(replacement));
        originals.push(super::SelectionLiteral { line: *line, anchor, text: original.into_owned() });
    }
    if !originals.is_empty() { *body = rows.join("\n"); }
    originals
}

#[derive(Default)]
pub(crate) struct WriterOptions<'a> {
    pub(crate) readable: bool,
    pub(crate) geometric_v2: bool,
    pub(crate) disclosure: Option<&'a DisclosurePlan>,
    pub(crate) styles: HashMap<NodeId, AtomStyle<'a>>,
    visual_rows: HashMap<NodeId, Vec<String>>,
    shared_slots: HashMap<NodeId, Vec<String>>,
    shared_actions: HashMap<NodeId, Vec<usize>>,
    slices: Option<&'a TextSliceDocument>,
    pub(crate) groups: Option<&'a GroupDisclosurePlan>,
    pub(crate) collections: Option<&'a CollectionDocument>,
    pub(crate) notes_only: HashSet<NodeId>,
    pub(crate) omit_coverage: HashSet<NodeId>,
    pub(crate) outside_viewport: Option<&'a HashSet<NodeId>>,
    pub(crate) intersects_viewport: Option<&'a HashSet<NodeId>>,
    pub(crate) fields: Option<&'a FieldContentPlan>,
    pub(crate) headings: Option<&'a ReadablePlan>,
    declarations: HashMap<BlockId, Vec<Declaration>>,
    sharing: Option<&'a SharingPlan>,
    coverage_headings: HashMap<BlockId, String>,
    pub(crate) grid_columns: HashMap<BlockId, usize>,
    pub(crate) card_rows: HashSet<BlockId>,
}

impl<'a> WriterOptions<'a> {
    pub(crate) fn with_outside_window(mut self, refs: &HashSet<NodeId>) -> Self {
        for id in refs {
            self.styles.entry(*id).or_default().outside_window = true;
        }
        self
    }

    pub(crate) fn from_plans(
        plan: &GeometricPlan,
        atoms: &AtomPlan,
        disclosure: Option<&'a DisclosurePlan>,
        fields: Option<&'a FieldContentPlan>,
        readable: Option<&'a ReadablePlan>,
        coverage: Option<&CoveragePlan<BlockId>>,
    ) -> Result<Self> {
        let mut options = Self {
            geometric_v2: plan.enabled,
            readable: readable.is_some(),
            disclosure,
            fields,
            headings: readable,
            ..Self::default()
        };
        if let Some(readable) = readable {
            for (id, style) in &readable.nodes {
                options.styles.insert(
                    *id,
                    AtomStyle {
                        toggle: style.toggle,
                        note_slots: &style.note_slots,
                        block_slots: &style.block_slots,
                        note_actions: &style.note_actions,
                        toggle_slot: style.toggle_slot,
                        ..AtomStyle::default()
                    },
                );
                if style.notes_only {
                    options.notes_only.insert(*id);
                }
                if !style.visual_row.is_empty() {
                    let row = style
                        .visual_row
                        .iter()
                        .map(|id| {
                            atoms
                                .source_references
                                .get(id)
                                .cloned()
                                .ok_or(TextError::Invalid("readable visual row source"))
                        })
                        .collect::<Result<_>>()?;
                    options.visual_rows.insert(*id, row);
                }
            }
        }
        if let Some(coverage) = coverage {
            options.omit_coverage.clone_from(&coverage.omitted_refs);
            for (block, groups) in &coverage.by_block {
                let statements = options.declarations.entry(*block).or_default();
                for group in groups {
                    let mut declaration = Declaration::field(atoms, &group.refs, "Children", &group.detail)?;
                    if group.inspection != Inspection::None {
                        declaration.retry_detail = Some(group.detail.clone());
                        if group.inspection == Inspection::Row {
                            let calls = declaration.field.subtree_calls();
                            declaration.text.push_str(&format!(". Inspect subtrees: {calls}"));
                        } else {
                            // A single concrete example belongs to the whole range.
                            // Moving its boundary leaves existing per-row hints stable.
                            declaration.text = declaration.field.subtree_targets();
                            if let Inspection::First { start, end, columns } = &group.inspection {
                                let labels = columns.iter().map(ToString::to_string).collect::<Vec<_>>().join(", ");
                                let example = super::atoms::subtree_call(&declaration.field.members[0]);
                                options.coverage_headings.insert(*block, format!(
                                    "Children in rows {start}–{end}, columns {labels}: {}. Inspect by element number, e.g. {example}",
                                    group.detail,
                                ));
                            }
                        }
                    }
                    statements.push(declaration);
                }
            }
        }
        for pattern in &plan.geometric_patterns {
            if pattern.kind == "cards" {
                options
                    .card_rows
                    .extend(pattern.rows.iter().filter_map(|row| plan.by_key(&row.key)));
            } else if pattern.kind == "grid" {
                let rows: Vec<_> = pattern
                    .rows
                    .iter()
                    .filter_map(|row| plan.by_key(&row.key))
                    .collect();
                for id in plan.active_ids() {
                    if plan.block(id).is_some_and(|block| {
                        block.layout == "visual-grid" && block.children == rows
                    }) {
                        options.grid_columns.insert(id, pattern.column_count);
                    }
                }
            }
        }
        Ok(options)
    }

    pub(crate) fn with_sharing(
        mut self,
        plan: &GeometricPlan,
        atoms: &AtomPlan,
        sharing: Option<&'a SharingPlan>,
        slices: Option<&'a TextSliceDocument>,
    ) -> Result<Self> {
        self.slices = slices;
        self.sharing = sharing;
        let Some(sharing) = sharing else {
            return Ok(self);
        };
        for &id in &sharing.action_exceptions {
            self.styles.entry(id).or_default().action_display = ActionDisplay::LocalException;
        }
        self.shared_slots = sharing
            .omitted_slots
            .iter()
            .map(|(id, values)| (*id, values.iter().cloned().collect()))
            .collect();
        self.shared_actions = sharing
            .omitted_actions
            .iter()
            .map(|(id, values)| (*id, values.iter().copied().collect()))
            .collect();
        for (block, groups) in &sharing.by_block {
            let table = plan.block(*block).and_then(|block| block.primary_ref)
                .and_then(|id| self.collections?.tables.get(&id));
            let table_field = |ids: &[NodeId], label: &str, value: &str| {
                Declaration::new(atoms, ids, label, |refs| {
                    let scope = table.and_then(|table| collections::listed_cells(table, atoms, ids))
                        .filter(|text| text.len() < "elements ".len() + refs.len())
                        .unwrap_or_else(|| format!("elements {refs}"));
                    format!("{label} [{scope}]: {value}")
                })
            };
            let mut statements = Vec::new();
            for group in &groups.actions {
                // A measured marker area already has the exact receivers
                // of a common command list. Share only this positive pair
                // when every member reports it. Exceptions, including
                // missing capabilities, keep their own description.
                if group.refs.len() >= 3 && group.refs.iter().all(|id| {
                    atoms.atoms.get(id).is_some_and(|a| {
                        a.parent.is_some_and(|p| plan.footprints.marker_areas.contains(&p))
                            && a.states.iter().any(|s| s == "clickable")
                            && a.states.iter().any(|s| s == "focusable")
                    })
                }) {
                    statements.push(Declaration::field(atoms, &group.refs, "Capabilities", "clickable, focusable")?);
                    for &id in &group.refs {
                        self.styles.entry(id).or_default().shared_marker_input = true;
                    }
                }
                if let [menu] = group.actions.as_slice() {
                    if super::atoms::plain_menu(menu) {
                        statements.push(Declaration::menu(atoms, &group.refs, menu)?);
                        continue;
                    }
                }
                if let Some(names) = crate::sharing::collection_command_keys(&group.actions) {
                    statements.push(table_field(&group.refs, "Actions", &names.join(", "))?);
                    continue;
                }
                let labels: Vec<_> = group
                    .actions
                    .iter()
                    .map(|action| {
                        let label = field(&action.label);
                        if action.ambiguous {
                            format!("{label} [name: {}]", super::quoted(&action.name))
                        } else {
                            label
                        }
                    })
                    .collect();
                statements.push(Declaration::field(atoms, &group.refs, "Secondary Actions", &labels.join(", "))?);
                // Reuse the certified command group, including its region and
                // exact receiver set. Never infer editability from a peer.
                // Selection, focus and any restriction stay on their own row.
                if group.refs.len() >= 3
                    && group.actions.iter().any(|a| a.record.get("kind").and_then(|v| v.as_str()) == Some("select"))
                    && group.refs.iter().all(|id| atoms.atoms.get(id).is_some_and(|atom| {
                        !atom.coverage.partial() && !atom.coverage.observation_only
                            && atom.states.iter().any(|s| matches!(s.as_str(), "selectable" | "selected"))
                            && atom.states.iter().any(|s| s == super::lines::TEXT_REPLACEMENT)
                    }))
                {
                    statements.push(Declaration::field(atoms, &group.refs, "Text replacement", "available")?);
                    for &id in &group.refs {
                        self.styles.entry(id).or_default().shared_replacement = true;
                    }
                }
            }
            for range in &groups.ranges {
                let min = super::atoms::slot_value(&range.minimum)?;
                let max = super::atoms::slot_value(&range.maximum)?;
                statements.push(Declaration::field(
                    atoms, &range.refs, "Range", &format!("Minimum: {min}, Maximum: {max}"),
                )?);
            }
            for (index, group) in groups.fields.iter().enumerate() {
                if self
                    .headings
                    .and_then(|plan| plan.heading(*block))
                    .and_then(|heading| heading.shared_index)
                    == Some(index)
                {
                    continue;
                }
                let label = group.slot.label.unwrap_or(&group.slot.key);
                let value = super::atoms::slot_value(&group.slot)?;
                if group.slot_key == "value" && group.slot.value.as_str() == Some("") {
                    statements.push(table_field(&group.refs, label, &value)?);
                } else {
                    statements.push(Declaration::field(atoms, &group.refs, label, &value)?);
                }
            }
            for group in &groups.descriptions {
                for &id in &group.refs {
                    self.styles.entry(id).or_default().action_display = ActionDisplay::SharedDescriptions;
                }
                let label = if group.lists_commands { "Secondary Actions" } else { "Action descriptions" };
                statements.push(Declaration::field(atoms, &group.refs, label, &group.text)?);
            }
            statements.extend(self.declarations.remove(block).unwrap_or_default());
            self.declarations.insert(*block, statements);
        }
        Ok(self)
    }
}

fn nested(context: &Context, key: &str, heading: &str) -> Vec<(String, String)> {
    let mut context = context.to_vec();
    context.push((key.to_owned(), heading.to_owned()));
    context
}

fn append_padded(lines: &mut Vec<String>, depth: usize, values: impl IntoIterator<Item = String>) {
    let indent = "\t".repeat(depth);
    lines.extend(values.into_iter().map(|line| format!("{indent}{line}")));
}

fn floating_row(cells: &[(Option<usize>, String)], columns: usize) -> Result<String> {
    let mut previous = None;
    let mut line = String::new();
    for (index, (slot, text)) in cells.iter().enumerate() {
        if let Some(slot) = slot {
            if *slot >= columns || previous.is_some_and(|previous| *slot <= previous) {
                return Err(TextError::Invalid("floating column order"));
            }
            if let Some(previous) = previous {
                line.push_str(&" | ".repeat(slot - previous));
            } else {
                if index != 0 {
                    line.push_str(" ; ");
                }
                line.push_str(&" | ".repeat(*slot));
            }
            previous = Some(*slot);
        } else if index != 0 {
            line.push_str(" ; ");
        }
        line.push_str(text);
    }
    if let Some(previous) = previous {
        line.push_str(&" | ".repeat(columns - previous - 1));
    }
    Ok(line)
}

fn compact_grid(
    rows: &[Vec<String>],
    alignments: &[&str],
    indent: &str,
    comparison_keys: &mut HashMap<String, String>,
) -> Result<Vec<String>> {
    if rows.is_empty() {
        return Ok(Vec::new());
    }
    let count = alignments.len();
    if rows.iter().any(|row| row.len() != count)
        || alignments
            .iter()
            .any(|kind| !matches!(*kind, "left" | "right" | "center"))
    {
        return Err(TextError::Invalid("compact grid shape"));
    }
    let widths: Vec<Vec<_>> = rows
        .iter()
        .map(|row| row.iter().map(|cell| width::width(cell)).collect())
        .collect();
    let padding: Vec<_> = (0..count)
        .map(|column| {
            let widest = widths.iter().map(|row| row[column]).max().unwrap_or(0);
            let narrowest = widths.iter().map(|row| row[column]).min().unwrap_or(0);
            (widest - narrowest <= 4 && rows.iter().all(|row| !row[column].contains('\u{200d}')))
                .then_some(widest)
        })
        .collect();
    Ok(rows
        .iter()
        .zip(widths)
        .map(|(row, widths)| {
            let mut padded = false;
            let line = row
                .iter()
                .zip(widths)
                .zip(alignments)
                .enumerate()
                .map(|(index, ((text, width), alignment))| {
                    let extra = padding[index].map_or(0, |max| max - width);
                    let left = match *alignment {
                        "right" => extra,
                        "center" => extra / 2,
                        _ => 0,
                    };
                    let right = if index + 1 < count { extra - left } else { 0 };
                    padded |= left != 0 || right != 0;
                    format!("{}{text}{}", " ".repeat(left), " ".repeat(right))
                })
                .collect::<Vec<_>>()
                .join(" | ");
            if padded {
                // Use the original cell strings, never split or trim a rendered
                // line. A caption can itself contain spaces and literal bars.
                use crate::diff::visible::key;
                let plain = format!("{indent}{}", row.join(" | "));
                comparison_keys.insert(key(&format!("{indent}{line}")), key(&plain));
            }
            line
        })
        .collect())
}

struct Writer<'a> {
    plan: &'a GeometricPlan,
    projection: &'a Projection,
    atoms: &'a AtomPlan,
    options: &'a WriterOptions<'a>,
    lines: Vec<String>,
    nodes: Vec<RenderedNode>,
    order: Vec<NodeId>,
    seen: HashSet<NodeId>,
    reading_endpoints: HashSet<NodeId>,
    group_parents: HashSet<BlockId>,
    shared_actions_unavailable: HashSet<NodeId>,
    shared_missing_enablement: HashSet<NodeId>,
    shared_selection_evidence: HashSet<NodeId>,
    shared_state_indices: HashMap<NodeId, usize>,
    // Only affects the full compact body. Individual records keep their own facts.
    inline_omissions: HashMap<NodeId, Vec<String>>,
    caption_links: HashMap<NodeId, String>,
    menus: Vec<NodeId>,
    declaration_counts: HashMap<BlockId, usize>,
    local_declarations: Vec<Declaration>,
    paths: HashMap<String, path_prefixes::RecordPath>,
    local_status: Vec<String>,
    decorations: HashMap<String, (String, char)>,
    comparison_keys: HashMap<String, String>,
    record_fields: Vec<(String, RecordContext)>,
    record_buttons: HashSet<NodeId>,
    group_sections: HashSet<String>,
    background: HashMap<String, Vec<String>>,
    depths: HashMap<NodeId, usize>,
    work: Vec<Work<'a>>,
    captured_member: Option<NodeId>,
    flow: reading::Trace,
}

impl<'a> Writer<'a> {
    fn atom(&self, id: NodeId) -> Result<&'a Atom> {
        self.atoms
            .atoms
            .get(&id)
            .ok_or(TextError::Invalid("geometric atom"))
    }

    fn block(&self, id: BlockId) -> Result<&'a Block> {
        self.plan
            .block(id)
            .ok_or(TextError::Invalid("geometric block"))
    }

    fn local_control_role(&self, id: NodeId) -> bool {
        self.projection.node(id).is_some_and(|node| {
            let role = super::lines::role(node);
            super::lines::standard_click(node) || matches!(role,
                "tab" | "slider" | "incrementor" | "scrollBar" | "disclosureTriangle" | "splitButton"
            )
        })
    }

    fn atom_role(&self, id: NodeId) -> Result<String> {
        let atom = self.atom(id)?;
        let mut label = atom.rendered_role();
        if !atom.states.is_empty() {
            label.push_str(&format!(" ({})", atom.states.join(", ")));
        }
        Ok(label)
    }

    // Exactly the portion omitted by atom_prefix in short form. Each
    // receiver keeps its own click, focus, selection and restrictions.
    fn shared_role(&self, id: NodeId) -> Result<String> {
        let atom = self.atom(id)?;
        let mut role = atom.rendered_role();
        let states: Vec<_> = atom.states.iter().map(String::as_str).filter(|s| super::atoms::shared_state(s)).collect();
        if !states.is_empty() { role.push_str(&format!(" ({})", states.join(", "))); }
        Ok(role)
    }

    fn style(&self, id: NodeId) -> AtomStyle<'a> {
        let mut style = self.options.styles.get(&id).copied().unwrap_or_default();
        style.shared_index_basis = self.atoms.shared_index_basis;
        style.visual_row = self.options.visual_rows.get(&id).map_or(&[], Vec::as_slice);
        style.omit_slots = self
            .options
            .shared_slots
            .get(&id)
            .map_or(style.omit_slots, Vec::as_slice);
        if self.captured_member == Some(id) {
            style.packed_shared_slots = Some(style.omit_slots);
        }
        style.omit_actions = self
            .options
            .shared_actions
            .get(&id)
            .map_or(style.omit_actions, Vec::as_slice);
        style.note_omit_actions = style.omit_actions;
        style
    }

    fn values(&self, id: NodeId, slots: &[Slot], shared: bool) -> Result<HashMap<String, String>> {
        let mut values = if shared {
            self.style(id).value_overrides.cloned().unwrap_or_default()
        } else {
            HashMap::new()
        };
        let partial_values = self.projection.node(id).and_then(|node| node.field("_partialTextValues"));
        for slot in slots {
            if values.contains_key(&slot.key) {
                continue;
            }
            let partial = partial_values.and_then(|fields| fields.get(&slot.key)).and_then(|item| item.as_str());
            if let Some(slice) = self
                .options
                .slices
                .filter(|_| shared)
                .and_then(|slices| slices.get(id, &slot.key))
            {
                values.insert(slot.key.clone(), slice.statement());
            } else if let Some(excerpt) = self
                .options
                .disclosure
                .and_then(|disclosure| disclosure.get(id, &slot.key))
            {
                if slot.value.as_str() != Some(&excerpt.source.value) {
                    return Err(TextError::Invalid("prepared excerpt does not match source"));
                }
                let fragments: Vec<_> = excerpt
                    .fragments
                    .iter()
                    .map(|fragment| field(&fragment.text))
                    .collect();
                values.insert(
                    slot.key.clone(),
                    format!(
                        "{} [excerpt: {}/{} {}chars; captured details: element {}]",
                        fragments.join(" … "),
                        excerpt.shown,
                        excerpt.total,
                        if partial.is_some() { "captured " } else { "" },
                        excerpt.source.reference,
                    ),
                );
            }
            if let Some(note) = partial {
                if let Some(value) = values.get_mut(&slot.key) {
                    value.push(' ');
                    value.push_str(note);
                } else {
                    values.insert(slot.key.clone(), format!("{note} {}", super::atoms::slot_value(slot)?));
                }
            } else if slots.len() > 1 && slot.value.as_str() == Some("\u{200b}")
                && self.projection.options.compact && matches!(slot.key.as_str(), "name" | "value")
                && self.projection.node(id).is_some_and(|node| node.text("role") == Some("staticText"))
                && slots.iter().any(|s| s.placement == Placement::Block || self.style(id).block_slots.contains(&s.key))
                && self.full_item_text(id, slot)
            {
                // A separate help or URL block precludes the usual bracketed
                // marker. Keep the actual character distinct from "U+200B".
                values.insert(slot.key.clone(), "U+200B (zero-width space)".into());
            }
        }
        Ok(values)
    }

    fn atom_lines(
        &self,
        id: NodeId,
        short: bool,
        shared: bool,
        slots: Option<&[Slot]>,
    ) -> Result<Vec<String>> {
        self.atom_lines_with_prefix(id, short, shared, slots, None, false)
    }

    fn atom_lines_with_prefix(
        &self,
        id: NodeId,
        short: bool,
        shared: bool,
        slots: Option<&[Slot]>,
        member: Option<&CollectionMemberPrefix>,
        repeat_role: bool,
    ) -> Result<Vec<String>> {
        let atom = self.atom(id)?;
        let values = self.values(id, slots.unwrap_or(&atom.slots), shared)?;
        let mut style = self.style(id);
        style.slots = slots;
        // With all common facts in the heading, an unnamed marker
        // still needs a role beside its reference.
        style.short = short && !self.local_control_role(id) && !(style.shared_marker_input && atom.slots.is_empty());
        style.value_overrides = Some(&values);
        style.include_native_notes = !shared;
        style.shared_actions_unavailable = shared && self.shared_actions_unavailable.contains(&id);
        style.shared_missing_enablement = shared && self.shared_missing_enablement.contains(&id);
        style.shared_selection_evidence = shared && self.shared_selection_evidence.contains(&id);
        style.role_first = shared && self.record_buttons.contains(&id);
        style.column_header_group = shared && self.options.collections
            .is_some_and(|plan| plan.column_header_groups.contains_key(&id));
        if !shared {
            style.omit_slots = &[];
            style.omit_actions = &[];
            style.shared_replacement = false;
            style.shared_marker_input = false;
            style.action_display = ActionDisplay::Summary;
            style.label_overrides = None;
        }
        let mut labels = style.label_overrides.cloned().unwrap_or_default();
        if let Some(slices) = self.options.slices.filter(|_| shared) {
            for slot in slots.unwrap_or(&atom.slots) {
                if slices.anchors.contains(&(id, slot.key.clone())) {
                    labels.insert(slot.key.clone(), super::atoms::capitalize_key(&slot.key));
                } else if slot.key != "name" && slot.label.is_none() && slices.get(id, &slot.key).is_some() {
                    labels.insert(slot.key.clone(), "Text".to_owned());
                }
            }
        }
        let mut omissions = style.omit_slots.to_vec();
        // Equal spelling is local to this control. Only combine literal,
        // displayed slots. The input value and independent details stay intact.
        if shared && self.projection.options.compact && member.is_none()
            && self.options.slices.is_some_and(|slices| slices.placeholder_matches.contains(&id))
        {
            let fields = slots.unwrap_or(&atom.slots);
            if let Some(hint) = fields.iter().find(|slot| slot.key == "placeholder") {
                let visible = |slot: &Slot| !labels.contains_key(&slot.key) && !values.contains_key(&slot.key)
                    && !style.block_slots.contains(&slot.key) && self.full_item_text(id, slot);
                if visible(hint) && fields.iter().any(|name| name.key == "name"
                    && name.label.is_none() && name.value == hint.value && visible(name))
                {
                    labels.insert("name".to_owned(), "Name and placeholder".to_owned());
                    omissions.push(hint.key.clone());
                }
            }
        }
        // A searchable caption and a value can change independently.
        // Only two complete local fields may share a label.
        if shared && self.projection.options.compact && (atom.role == "cell"
            || self.projection.node(id).is_some_and(|node| node.text("role") == Some("staticText")))
        {
            let fields = slots.unwrap_or(&atom.slots);
            let local = |slot: &Slot| !labels.contains_key(&slot.key) && !values.contains_key(&slot.key)
                && !style.block_slots.contains(&slot.key) && self.full_item_text(id, slot)
                && !member.is_some_and(|m| m.slot_keys.contains(&slot.key))
                && matches!(&*slot.facts, [f] if f.key.source == id && f.key.attribute == slot.key && f.value == slot.value);
            if let Some(name) = fields.iter().find(|slot| slot.key == "name" && slot.complete_caption && local(slot)) {
                if fields.iter().any(|v| v.key == "value" && v.label == Some("Value")
                    && v.placement == Placement::Inline && v.format == Format::Text && v.value == name.value && local(v))
                {
                    labels.insert("value".to_owned(), "Name and value".to_owned());
                    omissions.push("name".to_owned());
                }
            }
        }
        if !labels.is_empty() {
            style.label_overrides = Some(&labels);
        }
        if shared {
            if let Some(state) = self.shared_state_indices.get(&id) {
                style.states_to_remove = std::slice::from_ref(state);
            }
            if let Some(keys) = self.inline_omissions.get(&id) {
                omissions.extend(keys.iter().cloned());
            }
        }
        if let Some(member) = member {
            omissions.extend(member.slot_keys.iter().cloned());
            style.states_to_remove = &member.state_indices;
            style.prefix_member = !repeat_role;
        }
        style.omit_slots = &omissions;
        let mut lines = atom_lines(atom, &style, self.atoms, None)?;
        if shared {
            if let (Some(head), Some(link)) = (lines.first_mut(), self.caption_links.get(&id)) {
                head.push_str(link);
            }
        }
        Ok(lines)
    }

    fn remember(
        &mut self,
        id: NodeId,
        depth: usize,
        context: &Context,
        slots: Option<&[Slot]>,
    ) -> Result<()> {
        self.remember_member(id, depth, context, slots, false)
    }

    fn remember_member(
        &mut self, id: NodeId, depth: usize, context: &Context, slots: Option<&[Slot]>, prefix_member: bool,
    ) -> Result<()> {
        if !self.seen.insert(id) {
            return Err(TextError::Invalid("geometric duplicate target"));
        }
        if !self.atoms.demand.full(id) {
            let source = self.projection.node(id).ok_or(TextError::Invalid("inline source"))?;
            let owner = self.atoms.demand.inline[&id].owner;
            let target = self.atom(owner)?;
            self.nodes.push(RenderedNode {
                reference: source.reference.clone(), parent: Some(target.reference.clone()),
                depth, layout: context.to_vec(), ..RenderedNode::default()
            });
            self.order.push(id);
            return Ok(());
        }
        let atom = self.atom(id)?;
        if atom.coverage.unexpanded_menu {
            self.menus.push(id);
        }
        let values = self.values(id, slots.unwrap_or(&atom.slots), false)?;
        let mut style = self.style(id);
        // Record the displayed sources before constructing the independent
        // record below, which restores even fields printed in declarations.
        if !style.omit_slots.iter().any(|key| key == "itemStatus") {
            let status = slots.unwrap_or(&atom.slots).iter().find(|slot| slot.key == "itemStatus");
            if let Some(status) = status {
                self.local_status.extend(status.facts.iter().filter_map(|fact| {
                    self.atoms.source_references.get(&fact.key.source).cloned()
                }));
            }
        }
        style.prefix_member = prefix_member;
        style.shared_marker_input = false;
        // The declaration already carries this exact, current unknown state.
        // Keep identical headings when a separate action or help is restored.
        style.shared_missing_enablement = self.shared_missing_enablement.contains(&id);
        // A shared description leaves all keys on the control. Keep that
        // exact spelling, or recovery adds a second, shorter catalogue with
        // a misleading details hint. Restore a summary for displaced keys.
        let local_actions = style.omit_actions.is_empty() && !self.options.notes_only.contains(&id);
        let local_summary = local_actions && style.action_display == ActionDisplay::Summary;
        if !local_actions { style.action_display = ActionDisplay::Summary; }
        style.omit_slots = &[];
        style.omit_actions = &[];
        style.label_overrides = None;
        style.slots = slots;
        style.value_overrides = Some(&values);
        style.include_native_notes = true;
        let related = self
            .projection
            .node(id)
            .ok_or(TextError::Invalid("geometric projected target"))?
            .seq("labelTargets");
        let related = text_items(related)?
            .into_iter()
            .map(str::to_owned)
            .collect();
        let mut recovery = Vec::new();
        if let Some(disclosure) = self.options.disclosure {
            for (_, excerpt) in disclosure.entries().filter(|(owner, _)| *owner == id) {
                recovery.push(format!(
                    "Omitted: {} of {} {}characters from {}; captured details: element {}",
                    excerpt.omitted(),
                    excerpt.total,
                    if excerpt.source.partial { "captured " } else { "" },
                    excerpt.source.attribute,
                    atom.reference,
                ));
            }
        }
        if let Some(groups) = self.options.groups {
            for group in groups
                .groups
                .iter()
                .filter(|group| group.projected_refs.first() == Some(&id))
            {
                let refs = group
                    .projected_refs
                    .iter()
                    .map(|id| self.atom(*id).map(|atom| atom.reference.as_str()))
                    .collect::<Result<Vec<_>>>()?;
                recovery.push(format!(
                    "Omitted: captured content for elements {}; captured details: section {}",
                    reference_set(refs.into_iter())?,
                    group.section_key
                ));
            }
        }
        self.nodes.push(remember(
            atom, self.atoms, depth, context, &style, related, &recovery, local_summary,
        )?);
        self.order.push(id);
        Ok(())
    }

    fn coverage(&mut self, id: NodeId, depth: usize) -> Result<()> {
        let atom = self.atom(id)?;
        if !self.options.omit_coverage.contains(&id) {
            append_padded(&mut self.lines, depth + 1, coverage_lines(atom));
        }
        Ok(())
    }

    fn displaced_link(&self, parent: NodeId, child: NodeId) -> Option<(&'a str, &'a str)> {
        let visible = |id| {
            if self.options.notes_only.contains(&id) || self.plan.evidence.get(&id)?.hidden { return None; }
            self.projection.node(id)
        };
        let (group, member) = (visible(parent)?, visible(child)?);
        (member.scope == group.scope && member.seq("blockedBy") == group.seq("blockedBy"))
            .then_some((group.reference.as_str(), member.reference.as_str()))
    }

    // A flattened group at the end of a tree has lost the indentation of
    // its children. A visual record already names their links in its heading.
    fn detached_refs(&self, key: BlockId, parent: NodeId, context: &Context) -> Option<String> {
        if context.last().and_then(|(key, _)| self.plan.by_key(key)).and_then(|id| self.plan.block(id))
            .is_some_and(|block| block.layout == "visual-record" && block.children.contains(&key))
        {
            return None;
        }
        let group = self.projection.node(parent)?;
        // Empty intermediate groups can be folded out of the projection.
        // Only claim containment for the remaining numbered descendants.
        let children: Vec<_> = group.children.iter()
            .filter_map(|&child| self.displaced_link(parent, child).map(|(_, member)| member))
            .collect();
        if children.is_empty() { return None; }
        Some(reference_set(children.iter().copied()).unwrap_or_else(|_| children.join(", ")))
    }

    // Keep the independent recovery heading in sync when an action
    // catalogue or the set of children changes in a later frame.
    fn retain_links(&mut self, record: usize, refs: &str) -> String {
        let children = format!(", Contains [{refs}]");
        let text = &mut self.nodes[record].text;
        text.insert_str(text.find('\n').unwrap_or(text.len()), &children);
        children
    }

    fn write_atom(
        &mut self,
        id: NodeId,
        depth: usize,
        context: &Context,
        short: bool,
    ) -> Result<()> {
        self.remember(id, depth, context, None)?;
        if !self.options.notes_only.contains(&id) {
            let lines = self.atom_lines(id, short, true, None)?;
            append_padded(&mut self.lines, depth, lines);
            self.coverage(id, depth)?;
        }
        Ok(())
    }

    fn declarations(&mut self, id: BlockId, depth: usize, at: Option<usize>) {
        if let Some(lines) = self
            .options
            .declarations
            .get(&id)
            .filter(|lines| !lines.is_empty())
        {
            *self.declaration_counts.entry(id).or_insert(0) += 1;
            let prefix = "\t".repeat(depth + 1);
            let at = at.unwrap_or(self.lines.len()).min(self.lines.len());
            self.flow.edit(at..at, lines.len());
            self.lines
                .splice(at..at, lines.iter().map(|line| format!("{prefix}{}", line.text)));
        }
    }

    fn capture_lines(
        &mut self,
        id: BlockId,
        depth: usize,
        start: usize,
    ) -> Result<(String, Vec<String>)> {
        self.flow.edit(start..self.lines.len(), 0);
        let mut lines = self.lines.split_off(start).into_iter();
        if let Some(main) = lines.next() {
            let indent = "\t".repeat(depth);
            return Ok((
                main.strip_prefix(&indent).unwrap_or(&main).to_owned(),
                lines.collect(),
            ));
        }
        if self
            .block(id)?
            .primary_ref
            .is_some_and(|id| self.options.notes_only.contains(&id))
        {
            return Ok((String::new(), Vec::new()));
        }
        Err(TextError::Invalid("geometric inline unit has no content"))
    }

    fn packed_atom(&self, id: NodeId, depth: usize, short: bool) -> Result<(String, Vec<String>)> {
        let lines = self.atom_lines(id, short, true, None)?;
        self.pack_lines(id, depth, lines)
    }

    fn pack_lines(
        &self,
        id: NodeId,
        depth: usize,
        lines: Vec<String>,
    ) -> Result<(String, Vec<String>)> {
        if !self.options.readable {
            return Ok((lines.join(" "), Vec::new()));
        }
        let mut lines = lines.into_iter();
        let head = lines
            .next()
            .ok_or(TextError::Invalid("geometric packed atom"))?;
        let lines: Vec<_> = lines.collect();
        if lines.is_empty() {
            return Ok((head, lines));
        }
        let indent = "\t".repeat(depth + 1);
        let reference = &self.atom(id)?.reference;
        let trailing = std::iter::once(format!("{indent}{reference}:"))
            .chain(lines.into_iter().map(|line| format!("{indent}{line}")))
            .collect();
        Ok((head, trailing))
    }

    fn write_field_heading(
        &mut self,
        id: NodeId,
        depth: usize,
        context: &Context,
    ) -> Result<String> {
        self.remember(id, depth, context, None)?;
        let mut lines = self.atom_lines(id, false, true, None)?.into_iter();
        let indent = "\t".repeat(depth);
        let atom = lines
            .next()
            .ok_or(TextError::Invalid("geometric field heading"))?;
        let heading = format!("{indent}Field: {atom}");
        self.lines.push(heading.clone());
        append_padded(&mut self.lines, depth, lines);
        self.coverage(id, depth)?;
        Ok(heading)
    }

    fn field_heading(
        &mut self,
        plan: &ReadableHeading,
        depth: usize,
        context: &Context,
    ) -> Result<String> {
        self.remember(plan.reference, depth, context, None)?;
        if plan.transparent {
            return Ok(String::new());
        }
        let indent = "\t".repeat(depth);
        let line = if let Some(slot) = &plan.caption {
            let source = *plan
                .sources
                .first()
                .ok_or(TextError::Invalid("geometric heading source"))?;
            let mut values = self.values(source, std::slice::from_ref(slot), false)?;
            let text = values
                .remove(&slot.key)
                .map_or_else(|| super::atoms::slot_value(slot), Ok)?;
            let refs = plan
                .sources
                .iter()
                .map(|source| self.atom(*source).map(|atom| atom.reference.as_str()))
                .collect::<Result<Vec<_>>>()?;
            format!(
                "{indent}{text} [elements {}]:",
                reference_set(refs.into_iter())?
            )
        } else {
            format!("{indent}{} Field:", self.atom(plan.reference)?.reference)
        };
        self.lines.push(line.clone());
        Ok(line)
    }

    // A bare [number role] after a command can mean its label or a
    // different target. Name only relations established by the layout.
    fn bound_member(&self, block: &Block, source: NodeId, head: &str) -> Result<String> {
        if block.label_ref == Some(source) {
            return Ok(format!(", Label [{head}]"));
        }
        if block.layout == "compound-control" && block.field_target_ref
            .is_some_and(|target| self.plan.projected_parents.get(&target) == Some(&source))
        {
            // The compound planner proved the native parent edge. An empty
            // rendered list alone says nothing about the native catalogue.
            let atom = self.atom(source)?;
            let empty = atom.actions.is_empty() && !atom.actions_unavailable
                && self.projection.node(source).is_some_and(|node| {
                    matches!(node.native_fields.value("actions").and_then(|v| v.as_seq()), Some([]))
                });
            let actions = if empty { EMPTY_ACTIONS } else { "" };
            return Ok(format!("{PARENT}{head}{actions}]"));
        }
        Ok(format!(" [{head}]"))
    }

    fn write_field(
        &mut self,
        block: &Block,
        plan: &FieldPresentation,
        mut depth: usize,
        context: &Context,
    ) -> Result<()> {
        let inline = block.layout == "control-unit";
        let mut context = context.to_vec();
        if let Some(heading) = plan.heading.filter(|_| !inline) {
            let heading = self.write_field_heading(heading, depth, &context)?;
            context.push((block.key.clone(), heading));
            depth += 1;
        }
        self.remember(plan.target, depth, &context, Some(&plan.slots))?;
        let target_line = self.lines.len();
        let lines = self.atom_lines(plan.target, false, true, Some(&plan.slots))?;
        append_padded(&mut self.lines, depth, lines);
        self.coverage(plan.target, depth)?;
        let heading = format!(
            "{}{}",
            "\t".repeat(depth),
            self.atom_lines(plan.target, false, false, Some(&plan.slots))?[0]
        );
        let context = nested(&context, &block.key, &heading);
        for member in &plan.members {
            let id = &member.source;
            if Some(*id) == plan.heading && !inline {
                continue;
            }
            self.remember(*id, depth + 1, &context, None)?;
            match member.mode {
                MemberMode::Decoration => {
                    let source = self.projection.node(*id).ok_or(TextError::Invalid("decoration source"))?;
                    let glyph = source.field("value").or_else(|| source.field("name"))
                        .and_then(|name| name.as_str()).and_then(|s| s.chars().next())
                        .ok_or(TextError::Invalid("decoration glyph"))?;
                    let owner = self.atom(plan.target)?.reference.clone();
                    self.decorations.insert(source.reference.clone(), (owner, glyph));
                }
                MemberMode::Complete if !self.options.notes_only.contains(id) => {
                    let mut lines = self.atom_lines(*id, false, true, None)?.into_iter();
                    if inline {
                        let head = lines
                            .next()
                            .ok_or(TextError::Invalid("geometric field member"))?;
                        let source = self.bound_member(block, *id, head.trim_start_matches('\t'))?;
                        self.lines[target_line].push_str(&source);
                    }
                    append_padded(&mut self.lines, depth + 1, lines);
                    self.coverage(*id, depth + 1)?;
                }
                MemberMode::CaptionReference => {
                    let atom = self.atom(*id)?;
                    let head = format!("{}: {}", atom.rendered_role(), atom.reference);
                    let source = self.bound_member(block, *id, &head)?;
                    self.lines[target_line].push_str(&source);
                }
                MemberMode::ActionSource => {
                    let mut actions: Vec<(&str, Vec<String>)> = Vec::new();
                    for action in &self.atom(*id)?.actions {
                        if self
                            .style(*id)
                            .note_actions
                            .contains(&action.catalogue_index)
                        {
                            continue;
                        }
                        let mut label = field(&action.label);
                        if action.ambiguous {
                            label.push_str(&format!(" [name: {}]", super::quoted(&action.name)));
                        }
                        if let Some((_, labels)) = actions
                            .iter_mut()
                            .find(|(owner, _)| *owner == action.reference.as_str())
                        {
                            labels.push(label);
                        } else {
                            actions.push((&action.reference, vec![label]));
                        }
                    }
                    append_padded(
                        &mut self.lines,
                        depth + 1,
                        actions.into_iter().map(|(owner, labels)| {
                            format!("Secondary Actions [element {owner}]: {}", labels.join(", "))
                        }),
                    );
                }
                _ => {}
            }
        }
        Ok(())
    }

    // Only a proven single-control toolbar can use this form. If the final
    // text needs notes, declarations or a recovery instruction, keep the
    // ordinary two-level display. Parent and control retain separate records.
    fn write_toolbar_item(&mut self, block: &Block, depth: usize, context: &Context) -> Result<bool> {
        let (Some(bar), &[child]) = (block.primary_ref, block.children.as_slice()) else { return Ok(false) };
        let Some(id) = self.block(child)?.primary_ref else { return Ok(false) };
        if !self.atoms.demand.toolbar_strips.contains_key(&id)
            || self.options.declarations.contains_key(&child)
            || self.options.notes_only.contains(&id)
            || self.options.notes_only.contains(&bar)
        {
            return Ok(false);
        }
        let parent = self.atom_lines(bar, false, true, None)?;
        let control = self.atom_lines(id, false, true, None)?;
        let ([heading], [button]) = (parent.as_slice(), control.as_slice()) else { return Ok(false) };
        self.remember(id, depth, context, None)?;
        self.remember(bar, depth + 1, context, None)?;
        self.lines.push(format!("{}{button}{PARENT}{heading}]", "\t".repeat(depth)));
        self.coverage(id, depth)?;
        self.coverage(bar, depth)?;
        Ok(true)
    }

    fn write_bound_sources(
        &mut self,
        block: &Block,
        depth: usize,
        context: &Context,
    ) -> Result<()> {
        let mut refs = Vec::new();
        for member in &block.children {
            let child = self.block(*member)?;
            if !child.children.is_empty()
                || child
                    .primary_ref
                    .is_none_or(|reference| refs.contains(&reference))
            {
                return Err(TextError::Invalid("geometric unit source inventory"));
            }
            refs.extend(child.primary_ref);
        }
        let target = block
            .field_target_ref
            .filter(|target| refs.contains(target))
            .ok_or(TextError::Invalid("geometric unit target"))?;
        self.remember(target, depth, context, None)?;
        let mut main = self.atom_lines(target, false, true, None)?.into_iter();
        let mut line = main
            .next()
            .ok_or(TextError::Invalid("geometric unit target content"))?;
        let mut trailing = Vec::new();
        append_padded(&mut trailing, depth, main);
        for id in &refs {
            if *id == target {
                continue;
            }
            self.remember(*id, depth + 1, context, None)?;
            if self.options.notes_only.contains(id) {
                continue;
            }
            let mut atom = self.atom_lines(*id, false, true, None)?.into_iter();
            let head = atom
                .next()
                .ok_or(TextError::Invalid("geometric unit member content"))?;
            line.push_str(&self.bound_member(block, *id, &head)?);
            append_padded(&mut trailing, depth + 1, atom);
        }
        self.lines.push(format!("{}{line}", "\t".repeat(depth)));
        self.lines.extend(trailing);
        for id in refs {
            self.coverage(id, depth)?;
        }
        let mut pending: Vec<_> = block.children.iter().rev().copied().collect();
        while let Some(member) = pending.pop() {
            self.declarations(member, depth, None);
            pending.extend(self.block(member)?.children.iter().rev().copied());
        }
        Ok(())
    }

    fn write_records(&mut self, block: &Block, depth: usize, context: &Context) -> Result<()> {
        if block.columns.len() != block.column_prefix_refs.len() {
            return Err(TextError::Invalid("record column prefixes"));
        }
        let indent = "\t".repeat(depth);
        let mut headings = block
            .columns
            .iter()
            .zip(&block.column_prefix_refs)
            .map(|(label, owner)| {
                owner.map_or_else(|| Ok(label.clone()), |owner| self.atom_role(owner))
            })
            .collect::<Result<Vec<_>>>()?;
        let flat = self.options.collections.and_then(|c| c.flat.get(&block.key));
        let mut table_context = None;
        let mut notes = Vec::new();
        let mut selectable = None;
        if let Some(records) = flat {
            self.visible_members(&records.visible, &indent, &[])?;
            table_context = Some(format!("table:{}", self.atom(records.owner)?.reference));
            for (label, heading) in headings.iter_mut().zip(&records.headings) {
                if let Some(title) = heading.as_ref().and_then(|h| h.caption(self.projection)) {
                    *label = format!("{label} {title}");
                }
            }
            if let Some(total) = records.row_count.filter(|&total| total > block.children.len()) {
                notes.push(format!("{} of {total} rows", block.children.len()));
            }
            if let Some((note, covered)) = self.selection_scope(block) {
                notes.push(note);
                selectable = Some(covered);
            }
        }
        let extent = if notes.is_empty() { String::new() } else { format!(" ({})", notes.join(", ")) };
        let label = if block.origin == "visual" { "Visual records" } else { "Records" };
        let heading = format!("{indent}{label}{extent}: {}", headings.join(" | "));
        self.lines.push(heading.clone());
        let logical = block.layout == "logical-records";
        let mut matrix = Vec::new();
        let mut irregular = HashMap::new();
        let mut annotations = HashMap::new();
        let mut row_start = self.order.len();
        for (row_index, row_id) in block.children.iter().enumerate() {
            let row = self.block(*row_id)?;
            let shared_selectable = selectable.as_ref().is_some_and(|rows| rows[row_index]);
            let heading_owner = if logical { table_context.as_ref().unwrap_or(&block.key) } else { &row.key };
            let row_context = nested(context, heading_owner, &heading);
            let mut cells = if logical { Vec::new() } else { vec![String::new(); block.columns.len()] };
            let mut ordered = Vec::new();
            let mut trailing = Vec::new();
            let mut parts = Vec::new();
            let mut nested = logical && flat.is_some() && row.children.len() == block.columns.len()
                && row.children.iter().any(|key| self.plan.block(*key).is_some_and(|b| !b.children.is_empty()));
            let defaults: Vec<_> = (0..row.children.len()).map(Some).collect();
            let slots = if row.column_slots.is_empty() {
                &defaults
            } else {
                &row.column_slots
            };
            if slots.len() != row.children.len() {
                return Err(TextError::Invalid("geometric record slots"));
            }
            for (slot, member) in slots.iter().zip(&row.children) {
                let member = self.block(*member)?;
                let id = member
                    .primary_ref
                    .filter(|_| logical || member.children.is_empty())
                    .ok_or(TextError::Invalid("geometric record cell"))?;
                if self.flow.enabled {
                    if let Some(heading) = slot.and_then(|slot| headings.get(slot)) {
                        let number = self.projection.node(id).and_then(|n| n.field("rowRange"))
                            .and_then(|r| r.get("location")).and_then(|v| v.as_i64())
                            .and_then(|r| usize::try_from(r).ok()).unwrap_or(row_index);
                        self.flow.cell(id, number.saturating_add(1), heading);
                        for &key in &member.children {
                            if let Some(child) = self.block(key)?.primary_ref {
                                self.flow.cell(child, number.saturating_add(1), heading);
                            }
                        }
                    }
                }
                self.remember(id, depth + 1, &row_context, None)?;
                let prefix = slot
                    .and_then(|slot| block.column_prefix_refs.get(slot))
                    .copied()
                    .flatten()
                    .is_some();
                let (mut main, rest) = if logical {
                    self.pack_flat_cell(id, depth + 1, prefix)?
                } else {
                    self.packed_atom(id, depth + 1, prefix)?
                };
                if logical {
                    if let Some(node) = self.projection.node(id) {
                        for (field, label) in [("rowRange","rows"),("columnRange","columns")] {
                            if let Some(range) = node.field(field) {
                                let start = range.get("location").and_then(crate::value::Value::as_i128);
                                let len = range.get("length").and_then(crate::value::Value::as_i128);
                                if let (Some(start),Some(len)) = (start,len.filter(|n| *n>1)) {
                                    main.push_str(&format!(" [{label} {}–{}]",start+1,start+len));
                                }
                            }
                        }
                    }
                }
                if let Some(slot) = slot.filter(|_| !logical) {
                    cells
                        .get_mut(slot)
                        .ok_or(TextError::Invalid("geometric record column"))?
                        .clone_from(&main);
                }
                ordered.push((*slot, main));
                nested &= rest.is_empty();
                trailing.extend(rest);
                if !member.children.is_empty() {
                    let column = slot.and_then(|slot| block.columns.get(slot))
                        .ok_or(TextError::Invalid("logical record child column"))?;
                    let mut children = Vec::new();
                    let mut notes = Vec::new();
                    for &key in &member.children {
                        let child = self.block(key)?.primary_ref.ok_or(TextError::Invalid("logical child cell"))?;
                        self.remember(child, depth + 2, &row_context, None)?;
                        let (mut head, detail) = self.pack_flat_cell(child, depth + 2, false)?;
                        nested &= detail.is_empty();
                        if nested {
                            if let Some(part) = self.cell_part(child, &head) { parts.push(part); }
                            else { nested = false; }
                        }
                        // Several children can share one column and the same state.
                        // Keep each value immediately beside its own number.
                        if (shared_selectable || member.children.len() > 1) && detail.is_empty() {
                            if let Some(shown) = self.local_cell(child, &head, shared_selectable, true) { head = shown; }
                        }
                        children.push(head);
                        notes.extend(detail);
                    }
                    trailing.push(format!("{indent}\t\t{column} (children of {}): {}",
                        self.atom(id)?.reference, children.join(" | ")));
                    trailing.extend(notes);
                }
            }
            let plain = flat.is_some() && trailing.is_empty();
            annotations.insert(*row_id, trailing);
            if logical {
                let logical_row = row.children.first().and_then(|key| self.plan.block(*key))
                    .and_then(|cell| cell.primary_ref).and_then(|id| self.projection.node(id))
                    .and_then(|node| node.field("rowRange")).and_then(|range| range.get("location"))
                    .and_then(|index| index.as_i128().and_then(|index| index.checked_add(1)))
                    .ok_or(TextError::Invalid("logical record row index"))?;
                if plain {
                    if let Some((values, refs)) = self.flat_values(&row.children, &block.columns, &ordered, shared_selectable) {
                        let line = format!("Row {logical_row}: {values}");
                        self.record_fields.push((line.clone(), RecordContext::CellValues(refs)));
                        irregular.insert(*row_id, line);
                        continue;
                    }
                }
                if nested {
                    if let Some(values) = self.nested_values(&row.children, &ordered, &parts, shared_selectable) {
                        annotations.remove(row_id);
                        irregular.insert(*row_id, format!("Row {logical_row}: {values}"));
                        continue;
                    }
                }
                let sparse = ordered.len() != block.columns.len();
                let cells = ordered.into_iter().zip(&row.children).map(|((slot, text), &child)| {
                    // Mixed rows still keep each proven name/value pair next
                    // to its own number and state. A plain Value stays labelled.
                    let text = self.plan.block(child).and_then(|member| member.primary_ref)
                        .and_then(|id| self.local_cell(id, &text, shared_selectable, false))
                        .unwrap_or(text);
                    let label = slot.and_then(|slot| block.columns.get(slot)).ok_or(TextError::Invalid("logical record column"))?;
                    Ok(if sparse { format!("{label} = {text}") } else { text })
                }).collect::<Result<Vec<_>>>()?;
                irregular.insert(*row_id, format!("Row {logical_row}: {}", cells.join(" | ")));
            } else if slots.contains(&None) {
                irregular.insert(*row_id, floating_row(&ordered, cells.len())?);
            } else {
                matrix.push(cells);
            }
        }
        let rows = if block.column_alignments.is_empty() {
            matrix.into_iter().map(|cells| cells.join(" | ")).collect()
        } else {
            compact_grid(&matrix, &block.column_alignments, &format!("{indent}\t"), &mut self.comparison_keys)?
        };
        let mut ordinary = rows.into_iter();
        for row_id in &block.children {
            // The range note describes several records. It must survive
            // expansion or reordering of any one record by a reading edge.
            if let Some(note) = self.options.coverage_headings.get(row_id) {
                self.lines.push(format!("{indent}\t{note}"));
            }
            let start = self.lines.len();
            let line = irregular
                .remove(row_id)
                .or_else(|| ordinary.next())
                .ok_or(TextError::Invalid("geometric record row"))?;
            self.lines.push(format!("{indent}\t{line}"));
            self.lines
                .extend(annotations.remove(row_id).unwrap_or_default());
            self.declarations(*row_id, depth + 1, None);
            let mut end = row_start;
            for member in &self.block(*row_id)?.children {
                let children = &self.block(*member)?.children;
                end += 1 + children.len();
                for (key, level) in std::iter::once((*member, depth + 1))
                    .chain(children.iter().map(|&child| (child, depth + 2)))
                {
                    self.declarations(key, level, None);
                    let id = self.block(key)?.primary_ref.ok_or(TextError::Invalid("geometric record owner"))?;
                    self.coverage(id, level)?;
                }
            }
            self.flow.record(row_start..end, start..self.lines.len());
            row_start = end;
        }
        Ok(())
    }

    fn visible_marker(caption: &str) -> Option<String> {
        let (before, after) = caption.split_once('\u{200b}')?;
        (!after.contains('\u{200b}')).then(|| format!("{before}U+200B{after}"))
    }

    // Keep a leading zero-width text leaf at its existing position and
    // print its number on the owner's line. Mixed text stays literal. A
    // separate source record still serves element reads and diffs.
    fn inline_marker(&mut self, key: BlockId, depth: usize, context: &Context, line: usize) -> Result<bool> {
        let block = self.block(key)?;
        let Some(id) = block.primary_ref else { return Ok(false) };
        if !block.children.is_empty() || block.source_refs != [id] || block.layout != "tree"
            || self.options.declarations.contains_key(&key) || self.options.notes_only.contains(&id)
            || !self.options.headings.and_then(|plan| plan.node(id)).is_some_and(|style| style.zero_width_space)
        {
            return Ok(false);
        }
        let text = self.atom_lines(id, false, true, None)?;
        let [caption] = text.as_slice() else { return Ok(false) };
        let Some(shown) = Self::visible_marker(caption) else { return Ok(false); };
        self.remember(id, depth, context, None)?;
        self.flow.edit(line..line + 1, 1);
        self.lines[line].push_str(&format!(" [{shown}]"));
        Ok(true)
    }

    fn write_block(
        &mut self,
        id: BlockId,
        depth: usize,
        context: LayoutContext,
        inherited_prefix: bool,
    ) -> Result<()> {
        let block = self.block(id)?;
        if let Some(frame) = block.primary_ref.filter(|id| self.atoms.demand.passive_frames.contains(id)) {
            // Compare the original receiver. The single visible descendant
            // keeps its own reference, coverage and retry instruction.
            self.remember(frame, depth, &context, None)?;
            self.children(&block.children, depth, &context, false);
            return Ok(());
        }
        if self.group_parents.contains(&id) {
            return self.write_grouped(block, id, depth, context);
        }
        if let Some(field) = self.options.fields.and_then(|fields| fields.get(id)) {
            return self.write_field(block, field, depth, &context);
        }
        if let Some(group) = self.options.fields.and_then(|fields| fields.layers.get(&id)) {
            if self.write_layers(block, group, depth, &context, inherited_prefix)? { return Ok(()); }
        }
        if let Some(table) = self
            .options
            .collections
            .and_then(|collections| collections.tables.get(&block.primary_ref?))
        {
            return self.write_table(table, depth, context);
        }
        let indent = "\t".repeat(depth);
        match block.layout {
            "source-only" => {
                let parent = block
                    .primary_ref
                    .filter(|_| block.children.is_empty())
                    .ok_or(TextError::Invalid("geometric source-only target"))?;
                let line = self.lines.len();
                let record = self.nodes.len();
                self.write_atom(parent, depth, &context, false)?;
                if self.lines.len() > line {
                    if let Some(refs) = self.detached_refs(id, parent, &context) {
                        let children = self.retain_links(record, &refs);
                        self.lines[line].push_str(&children);
                    }
                }
                return Ok(());
            }
            "control-unit" | "compound-control" => {
                return self.write_bound_sources(block, depth, &context)
            }
            "visual-row" | "record-row" => {
                self.declare_sibling_reports(&block.children, depth);
                return self.write_visual_row(
                    block,
                    depth,
                    context,
                    Vec::new(),
                    Vec::new(),
                );
            }
            "visual-grid" => return self.write_grid(id, block, depth, context),
            "visual-record" => return self.write_visual_record(id, block, depth, context),
            "record-blocks" => {
                let prefix = block
                    .shared_prefix_ref
                    .map(|id| self.atom_role(id))
                    .transpose()?;
                let label = if !block.children.is_empty()
                    && block
                        .children
                        .iter()
                        .all(|id| self.options.card_rows.contains(id))
                {
                    "Items"
                } else {
                    "Records (visual grouping)"
                };
                let prefix = prefix.map_or_else(String::new, |prefix| format!(" [{prefix}]"));
                let heading = format!("{indent}{label}{prefix}:");
                self.lines.push(heading.clone());
                let context = nested(&context, &block.key, &heading).into();
                self.write_record_members(block, depth + 1, &context);
                return Ok(());
            }
            "records" | "logical-records" => return self.write_records(block, depth, &context),
            "inline" => {
                let prefix = block
                    .shared_prefix_ref
                    .map(|id| self.shared_role(id))
                    .transpose()?;
                let heading = prefix.as_ref().map_or_else(
                    || format!("{indent}Visual row:"),
                    |prefix| format!("{indent}Elements [{prefix}]:"),
                );
                let child_context = if inherited_prefix {
                    context.to_vec()
                } else {
                    self.lines.push(heading.clone());
                    nested(&context, &block.key, &heading)
                };
                let child_depth = depth + usize::from(!inherited_prefix);
                self.declare_sibling_reports(&block.children, child_depth);
                let mut cells = Vec::new();
                let mut trailing = Vec::new();
                for child in &block.children {
                    let child = self.block(*child)?;
                    let id = child
                        .primary_ref
                        .filter(|_| child.children.is_empty())
                        .ok_or(TextError::Invalid("geometric inline member"))?;
                    self.remember(id, child_depth, &child_context, None)?;
                    let (main, rest) = self.packed_atom(id, child_depth, prefix.is_some())?;
                    cells.push(main);
                    trailing.extend(rest);
                }
                self.lines
                    .push(format!("{}{}", "\t".repeat(child_depth), cells.join(" | ")));
                self.lines.extend(trailing);
                return Ok(());
            }
            _ => {}
        }
        if block.kind == "field" && block.primary_ref.is_none() {
            return self.write_field_block(id, block, depth, context);
        }
        if block.kind == "region" {
            if block.region_role == Some("toolbar") && !self.atoms.demand.toolbar_strips.is_empty()
                && self.write_toolbar_item(block, depth, &context)?
            {
                return Ok(());
            }
            let role = match block.region_role {
                Some("navigation") => "Navigation",
                Some("toolbar") => "Toolbar",
                _ => "Region",
            };
            let position = block
                .position
                .as_ref()
                .map_or_else(String::new, |position| format!(" [{position}]"));
            let mut heading = format!("{indent}{role}{position}:");
            let label = block.primary_ref.or(block.label_ref);
            let mut trailing = Vec::new();
            if let Some(label) = label {
                self.remember(label, depth, &context, None)?;
                // The pane heading already shows this element's inferred position.
                if let Some(side) = block.position.as_deref().filter(|_| block.primary_ref == Some(label)) {
                    if self.atom(label)?.slots.iter().any(|slot| {
                        slot.key == "spatialPosition" && slot.label == Some("Position") && slot.facts.is_empty()
                            && slot.value.as_str() == Some(side) && self.full_item_text(label, slot)
                    }) {
                        self.inline_omissions.entry(label).or_default().push("spatialPosition".to_owned());
                    }
                }
                let mut lines = self.atom_lines(label, false, true, None)?.into_iter();
                let main = lines
                    .next()
                    .ok_or(TextError::Invalid("geometric region label"))?;
                heading.push_str(&format!(" {main}"));
                trailing.extend(lines);
            }
            self.lines.push(heading.clone());
            append_padded(&mut self.lines, depth, trailing);
            if let Some(label) = label {
                self.coverage(label, depth)?;
            }
            let context: LayoutContext = nested(&context, &block.key, &heading).into();
            let mut remaining = block.children.as_slice();
            while let Some((&child, rest)) = remaining.split_last() {
                if block.primary_ref.is_some() {
                    if let Some(start) = self.retained_containers(remaining, depth + 1, &context) {
                        remaining = &remaining[..start];
                        continue;
                    }
                }
                remaining = rest;
                let context = Rc::clone(&context);
                self.defer(move |writer| {
                    let member = writer.block(child)?;
                    if member.primary_ref == label {
                        writer.declarations(child, depth, None);
                        writer.children(&member.children, depth + 1, &context, false);
                    } else {
                        writer.schedule(child, depth + 1, &context, false);
                    }
                    Ok(())
                });
            }
            // A synthetic section can include its own label among the
            // children. Only a source region owns the entire child list.
            if block.primary_ref.is_some() {
                self.declare_sibling_reports(&block.children, depth + 1);
            }
            return Ok(());
        }
        let first_line = self.lines.len();
        let child_depth = if let Some(id) = block.primary_ref {
            self.write_atom(
                id,
                depth,
                &context,
                inherited_prefix,
            )?;
            depth + 1
        } else {
            depth
        };
        let parent = block.primary_ref.filter(|_| self.lines.len() > first_line);
        // An inferred position only qualifies this heading. In particular
        // it is not a new region boundary for descendants or their menus.
        let context = if let Some(position) = self.plan.footprints.bands.get(&id)
            .filter(|_| self.projection.options.compact && parent.is_some())
        {
            let heading = &mut self.lines[first_line];
            if let Some(caption) = heading.strip_prefix(&indent) {
                *heading = format!("{indent}Region [{position}]: {caption}");
            }
            nested(&context, &block.key, heading).into()
        } else { context };
        if let Some(parent) = parent {
            for child in &block.children {
                if let Some(child) = self.block(*child)?.primary_ref {
                    self.inherit_item_caption(parent, child);
                }
            }
        }
        self.schedule_text_paths(block, child_depth, &context, parent.map(|_| first_line))
    }

    fn write_field_block(
        &mut self,
        id: BlockId,
        block: &'a Block,
        depth: usize,
        context: LayoutContext,
    ) -> Result<()> {
        let indent = "\t".repeat(depth);
        let geometric = self.options.geometric_v2
            && matches!(block.layout, "fields" | "field-inline")
            && block.label_ref.is_some();
        let at = self.lines.len();
        let heading = match (geometric, block.label_ref) {
            (true, Some(label)) => {
                if let Some(style) = self.options.headings.and_then(|plan| plan.heading(id)) {
                    self.field_heading(style, depth, &context)?
                } else if block.heading_style == "caption" {
                    self.remember(label, depth, &context, None)?;
                    let atom = self.atom(label)?;
                    let slot = atom
                        .slots
                        .first()
                        .ok_or(TextError::Invalid("geometric caption slot"))?;
                    let mut values = self.values(label, std::slice::from_ref(slot), false)?;
                    let value = values
                        .remove(&slot.key)
                        .map_or_else(|| super::atoms::slot_value(slot), Ok)?;
                    let heading = format!("{indent}{} {value}:", atom.reference);
                    self.lines.push(heading.clone());
                    heading
                } else {
                    let mut heading = self.write_field_heading(label, depth, &context)?;
                    heading.push(':');
                    self.lines[at].push(':');
                    heading
                }
            }
            (_, Some(label)) => self.write_field_heading(label, depth, &context)?,
            (_, None) => {
                let heading = format!("{indent}Field:");
                self.lines.push(heading.clone());
                heading
            }
        };
        let transparent = geometric && heading.is_empty();
        let context = if transparent {
            context
        } else {
            nested(&context, &block.key, &heading).into()
        };
        self.write_field_children(
            block,
            &block.children,
            depth,
            context,
            geometric,
            transparent,
            at,
            true,
        )
    }

    #[allow(clippy::too_many_arguments)]
    fn write_field_children(
        &mut self,
        block: &'a Block,
        children: &'a [BlockId],
        depth: usize,
        context: LayoutContext,
        geometric: bool,
        transparent: bool,
        heading: usize,
        first: bool,
    ) -> Result<()> {
        let Some((&child, rest)) = children.split_first() else {
            return Ok(());
        };
        let member = self.block(child)?;
        let label = member.primary_ref == block.label_ref;
        self.defer({
            let context = Rc::clone(&context);
            move |writer| {
                writer.write_field_children(
                    block,
                    rest,
                    depth,
                    context,
                    geometric,
                    transparent,
                    heading,
                    first && label,
                )
            }
        });
        if label {
            self.declarations(child, depth, None);
            if !geometric {
                self.children(&member.children, depth + 1, &context, false);
            }
        } else {
            if first && geometric && !transparent && block.layout == "field-inline" {
                let start = self.lines.len();
                self.defer(move |writer| {
                    if start < writer.lines.len() {
                        writer.flow.edit(start..start + 1, 0);
                        writer.flow.edit(heading..heading + 1, 1);
                        let line = writer.lines.remove(start);
                        writer.lines[heading].push(' ');
                        writer.lines[heading].push_str(line.trim_start_matches('\t'));
                    }
                    Ok(())
                });
            }
            self.schedule(child, depth + usize::from(!transparent), &context, false);
        }
        Ok(())
    }
}

#[derive(Clone)]
pub(crate) struct GeometricRendered {
    pub(crate) reading_predecessors: HashMap<String, Option<String>>,
    pub(crate) section: RenderedSection,
    pub(crate) background: HashMap<String, Vec<String>>,
}

pub(crate) fn render_geometric(
    plan: &GeometricPlan,
    projection: &Projection,
    atoms: &AtomPlan,
    options: &WriterOptions<'_>,
    budget: &mut DeliveryBudget<'_>,
) -> Result<GeometricRendered> {
    render_in_order(plan, projection, atoms, options, budget, None)
}

fn render_in_order(
    plan: &GeometricPlan, projection: &Projection, atoms: &AtomPlan, options: &WriterOptions<'_>,
    budget: &mut DeliveryBudget<'_>, corrections: Option<&[(usize, usize)]>,
) -> Result<GeometricRendered> {
    let mut depths = HashMap::new();
    if options.groups.is_some() {
        let mut pending: Vec<_> = projection.roots.iter().map(|id| (*id, 0)).collect();
        while let Some((id, depth)) = pending.pop() {
            budget.step()?;
            let node = projection
                .node(id)
                .ok_or(TextError::Invalid("geometric group depth target"))?;
            if depths.insert(id, depth).is_some() {
                return Err(TextError::Invalid("geometric group depth inventory"));
            }
            pending.extend(node.children.iter().map(|id| (*id, depth + 1)));
        }
    }
    let mut writer = Writer {
        plan,
        projection,
        atoms,
        options,
        lines: Vec::new(),
        nodes: Vec::new(),
        order: Vec::new(),
        seen: HashSet::new(),
        reading_endpoints: plan.native.reading_edges.iter().flat_map(|&(from, to)| [from, to]).collect(),
        group_parents: options.groups.into_iter().flat_map(|plan| plan.groups.iter().map(|g| g.parent)).collect(),
        shared_actions_unavailable: HashSet::new(),
        shared_missing_enablement: HashSet::new(),
        shared_selection_evidence: HashSet::new(),
        shared_state_indices: HashMap::new(),
        inline_omissions: HashMap::new(),
        caption_links: HashMap::new(),
        menus: Vec::new(),
        declaration_counts: HashMap::new(),
        local_declarations: Vec::new(),
        paths: HashMap::new(),
        local_status: Vec::new(),
        decorations: HashMap::new(),
        comparison_keys: HashMap::new(),
        record_fields: Vec::new(),
        record_buttons: HashSet::new(),
        group_sections: HashSet::new(),
        background: HashMap::new(),
        depths,
        work: Vec::new(),
        captured_member: None,
        flow: Default::default(),
    };
    writer.flow.enabled = corrections.is_some();
    writer.run(budget)?;
    if let Some(edges) = corrections {
        writer.finish_reading_order(edges, budget)?;
    } else {
        let edges = writer.reading_constraints();
        if !edges.is_empty() {
            drop(writer);
            return render_in_order(plan, projection, atoms, options, budget, Some(&edges));
        }
    }
    let mut expected: HashSet<_> = plan.target_refs.iter().copied().collect();
    if let Some(collections) = options.collections {
        for reference in collections.folded_outline_members() {
            expected.remove(&reference);
        }
    }
    if writer.seen != expected {
        return Err(TextError::Invalid("serialized interface target inventory"));
    }
    if options
        .declarations
        .iter()
        .any(|(block, lines)| !lines.is_empty() && writer.declaration_counts.get(block) != Some(&1))
    {
        return Err(TextError::Invalid(
            "serialized interface declaration inventory",
        ));
    }
    if options.groups.is_some_and(|groups| {
        groups.groups.len() != writer.group_sections.len()
            || groups.groups.iter().any(|group| {
                !writer.group_sections.contains(&group.section_key)
                    || writer.background.contains_key(&group.section_key)
                        != group.background.is_some()
            })
    }) {
        return Err(TextError::Invalid("serialized group recovery inventory"));
    }
    let mut groups: Vec<(Option<i64>, Vec<&str>)> = Vec::new();
    for id in &writer.menus {
        budget.step()?;
        let atom = writer.atom(*id)?;
        if let Some((_, group)) = groups
            .iter_mut()
            .find(|(total, _)| *total == atom.coverage.total)
        {
            group.push(&atom.reference);
        } else {
            groups.push((atom.coverage.total, vec![&atom.reference]));
        }
    }
    let suffix = if groups.is_empty() {
        String::new()
    } else {
        let groups = groups
            .into_iter()
            .map(|(total, refs)| {
                let total = total.map_or_else(
                    || "total unknown".to_owned(),
                    |total| format!("0/{total} children"),
                );
                Ok(format!("{} ({total})", reference_set(refs.into_iter())?))
            })
            .collect::<Result<Vec<_>>>()?;
        let mut summary = format!("Menus unexpanded: {}.", groups.join("; "));
        if options.headings.is_some_and(|plan| plan.application_menu_bar)
            && writer.menus.iter().filter_map(|&id| projection.node(id)).any(|node| {
                node.parent == Some(projection.root)
                    && node.field("role").and_then(crate::value::Value::as_str) == Some("menuBarItem")
                    && node.field("name").and_then(crate::value::Value::as_str).is_some_and(|name| !name.trim().is_empty())
            })
        {
            summary.push_str(" To list commands, use app.read(view=\"tree\", menu_path=[title]) with the displayed menu title.");
        }
        summary
    };
    let mut notes = Vec::new();
    for id in &writer.order {
        budget.step()?;
        if !atoms.demand.full(*id) { continue; }
        let atom = writer.atom(*id)?;
        let values = writer.values(*id, &atom.slots, false)?;
        let mut style = writer.style(*id);
        style.value_overrides = Some(&values);
        if let Some(note) = atom_notes(atom, &style, true)? {
            notes.push(format!("\t{note}"));
        }
    }
    if !notes.is_empty() {
        writer
            .lines
            .push("Native notes (original element references):".to_owned());
        writer.lines.extend(notes);
    }
    let mut prefix = if !options.geometric_v2
        && plan
            .active_ids()
            .filter_map(|id| plan.block(id))
            .any(|block| block.kind == "field" && block.origin == "visual")
    {
        "Fields group visually related controls; each number keeps its original target.".to_owned()
    } else {
        String::new()
    };
    let mut frame_hint = None;
    if let Some(id) = options.headings.and_then(|plan| plan.window_frame_close) {
        if !prefix.is_empty() {
            prefix.push('\n');
        }
        let reference = &writer.atom(id)?.reference;
        let hint = format!(
            "Only the window frame is listed in this AX view. To close this window, use app.element({reference}).click()."
        );
        prefix.push_str(&hint);
        frame_hint = Some(hint);
    }
    if atoms.shared_index_basis {
        if !prefix.is_empty() {
            prefix.push('\n');
        }
        prefix.push_str("Index is 0-based.");
        if atoms
            .atoms
            .values()
            .flat_map(|atom| &atom.slots)
            .any(|slot| matches!(slot.key.as_str(), "rowRange" | "columnRange"))
        {
            prefix.push_str(" Row/Column are 1-based.");
        }
    }
    writer.share_path_prefixes(budget)?;
    writer.share_record_menus(budget)?;
    let mut lines = writer.lines;
    if !prefix.is_empty() {
        lines.insert(0, prefix.clone());
    }
    if !suffix.is_empty() {
        lines.push(suffix.clone());
    }
    let mut text = lines.join("\n");
    let (shared, retry_details) = visible_fields(&text, options.declarations.values().flatten().chain(&writer.local_declarations));
    let selection_literals = selected_values(&mut text, &shared, options.slices);
    let section = RenderedSection {
        shared,
        retry_details,
        selection_literals,
        text,
        nodes: writer.nodes,
        local_status: writer.local_status,
        decorations: writer.decorations,
        empty_values: atoms.demand.incidental_empty_values.iter()
            .filter_map(|id| atoms.atoms.get(id))
            .filter(|atom| !atom.slots.iter().any(|s| s.key == "value"))
            .map(|atom| atom.reference.clone()).collect(),
        comparison_keys: writer.comparison_keys,
        record_fields: writer.record_fields,
        frame_hint,
        prefix,
        suffix,
        viewport_notes: Vec::new(),
        viewport_root: None,
        refresh: false,
    };
    Ok(GeometricRendered {
        reading_predecessors: writer.flow.predecessors,
        section,
        background: writer.background,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn deep_blocks_and_inline_captures_fit_the_read_worker_stack() {
        use crate::{
            geometric::GeometricContext,
            geometry::Geometry,
            projection::ProjectionOptions,
            render::atoms::{plan_atoms, AtomOptions},
            value::Value,
        };

        const COUNT: usize = 2000;
        let aliases = (0..COUNT)
            .map(|index| (index.to_string(), NodeId(index)))
            .collect();
        let mut children = Vec::new();
        for index in (0..COUNT).rev() {
            let role = if index == 0 { "window" } else { "group" };
            children = vec![Value::Map(vec![
                ("ref".into(), Value::text(index.to_string())),
                ("role".into(), Value::text(role.to_owned())),
                ("name".into(), Value::text(format!("Layer {index}"))),
                ("children".into(), Value::Seq(children)),
            ])];
        }
        let projection = Projection::prepare(
            children.pop().unwrap(),
            &aliases,
            ProjectionOptions::default(),
        )
        .unwrap();
        let geometry = Geometry::default();
        let mut plan = GeometricPlan::seed(
            &GeometricContext {
                projection: &projection,
                geometry: &geometry,
                facts: None,
                shapes: None,
            },
            true,
        )
        .unwrap();
        let atoms = plan_atoms(&projection, &AtomOptions::default()).unwrap();
        let options = WriterOptions::default();

        let direct = std::thread::scope(|scope| {
            std::thread::Builder::new()
                .stack_size(512 * 1024)
                .spawn_scoped(scope, || {
                    render_geometric(&plan, &projection, &atoms, &options, &mut DeliveryBudget::default())
                        .unwrap()
                        .section
                })
                .unwrap()
                .join()
                .unwrap()
        });
        assert_eq!(direct.nodes.len(), COUNT);
        assert_eq!(direct.text.lines().count(), COUNT);
        assert_eq!(direct.nodes[COUNT - 1].reference, (COUNT - 1).to_string());
        assert_eq!(direct.nodes[COUNT - 1].depth, COUNT - 1);
        assert!(direct.text.ends_with("Layer 1999"));

        // Both visual formats capture the child before emitting its cell.
        // Wrapping one child preserves every line and diff record.
        for reference in 0..COUNT - 1 {
            let parent = plan.source_block(NodeId(reference)).unwrap();
            let child = plan.source_block(NodeId(reference + 1)).unwrap();
            let mut row = Block::new(format!("visual:{reference}"), "tree", None, vec![child]);
            row.layout = "visual-row";
            let inline = if reference % 2 == 0 {
                row.column_slots = vec![Some(0)];
                let row = plan.insert(row);
                let mut grid = Block::new(format!("grid:{reference}"), "tree", None, vec![row]);
                grid.layout = "visual-grid";
                grid.columns = vec!["Cell".to_owned()];
                grid.column_alignments = vec!["left"];
                plan.insert(grid)
            } else {
                plan.insert(row)
            };
            plan.block_mut(parent).unwrap().children = vec![inline];
        }
        let inline = std::thread::scope(|scope| {
            std::thread::Builder::new()
                .stack_size(512 * 1024)
                .spawn_scoped(scope, || {
                    render_geometric(&plan, &projection, &atoms, &options, &mut DeliveryBudget::default())
                        .unwrap()
                        .section
                })
                .unwrap()
                .join()
                .unwrap()
        });
        assert_eq!(inline, direct);
    }

    #[test]
    fn aligns_unicode_cells_and_keeps_floating_items() {
        assert_eq!(
            compact_grid(
                &[
                    vec!["中文".into(), "a".into()],
                    vec!["e\u{301}".into(), "b".into()]
                ],
                &["right", "left"],
                "",
                &mut HashMap::new(),
            )
            .unwrap(),
            vec!["中文 | a", "   e\u{301} | b"],
        );
        assert_eq!(
            floating_row(
                &[
                    (None, String::new()),
                    (Some(1), "part".into()),
                    (None, "extra".into())
                ],
                3
            )
            .unwrap(),
            " ;  | part ; extra | ",
        );
    }
}
