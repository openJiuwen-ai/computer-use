// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Format one flat logical row. A visually prominent value may come first
//! while each cell keeps its own reference, selection and commands.

use super::{field, BlockId, Fields, Format, NodeId, Result, Writer};
use crate::geometric::footprints::CellFace;

/// A child remains a cell in its own right. Only the common report and
/// identical literals may be factored out, never the child's reference.
pub(super) struct CellPart {
    id: NodeId,
    reference: String,
    state: String,
    literal: Option<String>,
}

impl CellPart {
    fn shown(&self) -> String {
        self.literal
            .as_ref()
            .map_or_else(|| self.reference.clone(), |v| format!("{} {v}", self.reference))
    }
}

fn cell_summary(state: &str, cells: Vec<String>, shared_selectable: bool) -> String {
    let body = cells.join(" | ");
    if shared_selectable && state == "selectable" {
        body
    } else {
        format!("(shown cells {state}) {body}")
    }
}

impl Writer<'_> {
    pub(super) fn pack_flat_cell(&mut self, id: NodeId, depth: usize, short: bool) -> Result<(String, Vec<String>)> {
        if self.projection.options.compact {
            if let Some(node) = self.projection.node(id) {
                let atom = self.atom(id)?;
                // The flat-record writer already emits the exact one-based row
                // and column. Keep merged ranges and non-native fields local.
                for key in ["rowRange", "columnRange"] {
                    if atom.slots.iter().any(|slot| {
                        slot.key == key
                            && slot.format == Format::Span
                            && node.field(key) == Some(&slot.value)
                            && slot.value.get("length").and_then(crate::value::Value::as_i64) == Some(1)
                            && !slot.facts.is_empty()
                            && slot.facts.iter().all(|fact| {
                                fact.key.source == id && fact.key.attribute == key && fact.value == slot.value
                            })
                    }) {
                        self.inline_omissions.entry(id).or_default().push(key.to_owned());
                    }
                }
            }
        }
        self.packed_atom(id, depth, short)
    }

    // A bare quoted cell represents both its Name and Value. Retain the
    // Value label when the matching Name is absent or unconfirmed.
    pub(super) fn plain_cell_value(&self, id: NodeId, source: &str) -> Option<(&str, &str, String)> {
        let atom = self.atoms.atoms.get(&id)?;
        let [state] = atom.states.as_slice() else { return None };
        if atom.role != "cell" || !matches!(state.as_str(), "selected" | "selectable") || atom.actions_unavailable {
            return None;
        }
        let value = self.displayed_value(id)?;
        let hidden = self.inline_omissions.get(&id)?;
        if value.protection.is_some()
            || value.label != Some("Value")
            || !["rowRange", "columnRange"]
                .iter()
                .all(|key| hidden.iter().any(|field| field == key))
        {
            return None;
        }
        let raw = value.value.as_str()?;
        if source != format!("{} cell ({state}) Name and value: {}", atom.reference, field(raw)) {
            return None;
        }
        let literal = super::super::quoted(raw);
        if super::width::width(&literal) > super::width::RECORD_COLUMNS {
            return None;
        }
        Some((&atom.reference, state, literal))
    }

    /// Selection is a local state. Selectability can be a property of a
    /// whole run of logical records. Never infer it from "selected", from
    /// a column header, or from a neighbouring cell. Include child cells.
    pub(super) fn selection_scope(&self, block: &super::Block) -> Option<(String, Vec<bool>)> {
        if !self.projection.options.compact || block.layout != "logical-records" || block.children.len() < 4 {
            return None;
        }
        let mut numbers = Vec::new();
        let mut covered = Vec::with_capacity(block.children.len());
        let mut previous = 0;
        let mut reusable = 0;
        for &key in &block.children {
            let row = self.plan.block(key)?;
            let first = self.plan.block(*row.children.first()?)?.primary_ref?;
            let number = self
                .projection
                .node(first)?
                .field("rowRange")?
                .get("location")?
                .as_i64()?
                .checked_add(1)?;
            if number <= previous {
                return None;
            }
            previous = number;
            let mut plain = true;
            let mut supports = |key| {
                let Some(id) = self.plan.block(key).and_then(|b| b.primary_ref) else {
                    return false;
                };
                let Some(atom) = self.atoms.atoms.get(&id) else {
                    return false;
                };
                if atom.role != "cell" || !self.projection.node(id).is_some_and(|node| node.flag("selectable")) {
                    return false;
                }
                let unselected = atom.states == ["selectable"];
                plain &= unselected;
                unselected || atom.states == ["selected"]
            };
            let complete = row.children.len() == block.columns.len()
                && row.children.iter().all(|&key| {
                    supports(key)
                        && self.plan.block(key).is_some_and(|cell| {
                            cell.children.iter().all(|&child| {
                                self.plan.block(child).is_some_and(|b| b.children.is_empty()) && supports(child)
                            })
                        })
                });
            // A mixed row needs the local contrast beside each receiver.
            covered.push(complete && plain);
            if complete {
                numbers.push(number.to_string());
                reusable += usize::from(plain);
            }
        }
        if reusable < 3 {
            return None;
        }
        let mut note = String::from("shown cells selectable");
        if numbers.len() != covered.len() {
            let range = super::reference_set(numbers.iter().map(String::as_str)).ok()?;
            note.push_str(&format!(" in rows {range}"));
        }
        (note.len() < reusable * "(shown cells selectable) ".len() && note.len() <= super::width::RECORD_COLUMNS)
            .then_some((note, covered))
    }

    /// Keep the cell itself when a child, an extra note or incomplete
    /// coverage prevents packing a whole row. A missing value is not "".
    pub(super) fn local_cell(&self, id: NodeId, source: &str, shared: bool, child: bool) -> Option<String> {
        if shared {
            let atom = self.atoms.atoms.get(&id)?;
            if atom.role == "cell"
                && atom.states == ["selectable"]
                && source == format!("{} cell (selectable)", atom.reference)
            {
                return Some(format!("{} cell", atom.reference));
            }
        }
        let (reference, state, value) = self.plain_cell_value(id, source)?;
        if shared && state == "selectable" {
            Some(format!("{reference} cell {value}"))
        } else if child {
            Some(format!("{reference} {value} cell ({state})"))
        } else {
            Some(format!("{reference} cell ({state}) {value}"))
        }
    }

    /// Use the column order already declared in the record header. Changing
    /// its caption must not rewrite every row in the delivered diff.
    pub(super) fn flat_values(
        &self,
        children: &[BlockId],
        columns: &[String],
        ordered: &[(Option<usize>, String)],
        shared_selectable: bool,
    ) -> Option<(String, Vec<String>)> {
        if children.len() < 2 {
            return None;
        }
        let mut shared = None;
        let mut cells = Vec::with_capacity(children.len());
        let mut refs = Vec::with_capacity(children.len());
        for (&child, (slot, source)) in children.iter().zip(ordered) {
            let id = self.plan.block(child)?.primary_ref?;
            let (reference, state, literal) = self.plain_cell_value(id, source)?;
            if shared.is_some_and(|other| state != other) {
                return None;
            }
            shared = Some(state);
            refs.push(reference.to_owned());
            let text = format!("{literal} [element {reference}]");
            cells.push(if children.len() == columns.len() {
                text
            } else {
                format!("{} = {text}", columns.get((*slot)?)?)
            });
        }
        Some((cell_summary(shared?, cells, shared_selectable), refs))
    }

    pub(super) fn cell_part(&self, id: NodeId, source: &str) -> Option<CellPart> {
        let atom = self.atoms.atoms.get(&id)?;
        let [state] = atom.states.as_slice() else { return None };
        let omitted = self.inline_omissions.get(&id)?;
        if atom.role != "cell"
            || !matches!(state.as_str(), "selected" | "selectable")
            || atom.actions_unavailable
            || !atom.declarations.is_empty()
            || atom.coverage.partial()
            || atom.coverage.observation_only
            || atom.coverage.unexpanded_menu
            || self.reading_endpoints.contains(&id)
            || !["rowRange", "columnRange"]
                .iter()
                .all(|key| omitted.iter().any(|k| k == key))
        {
            return None;
        }
        let value = if atom
            .slots
            .iter()
            .all(|slot| matches!(slot.key.as_str(), "rowRange" | "columnRange"))
        {
            // A literal that happens to look like an empty cell isn't one.
            if source != format!("{} cell ({state})", atom.reference) {
                return None;
            }
            None
        } else {
            let (_, _, text) = self.plain_cell_value(id, source)?;
            Some(text)
        };
        // A second cell can report the same value but no usable rectangle.
        // Preserve that difference without inferring visibility or whether
        // an action can be dispatched to either cell.
        let reference = match self.atoms.demand.cell_shapes.get(&id) {
            Some(shape) => format!("{} ({shape})", atom.reference),
            None => atom.reference.clone(),
        };
        Some(CellPart {
            id,
            reference,
            state: state.clone(),
            literal: value,
        })
    }

    /// Logical placement already checked table, parent, unit spans and
    /// coordinates. Join only complete rows with no additional local notes.
    /// A sibling label is not the value of the cell that owns it.
    pub(super) fn nested_values(
        &self,
        children: &[BlockId],
        ordered: &[(Option<usize>, String)],
        parts: &[CellPart],
        shared_selectable: bool,
    ) -> Option<String> {
        let state = &parts.first()?.state;
        let mut remaining = parts;
        let mut columns = Vec::with_capacity(children.len());
        for (index, (&key, (slot, head))) in children.iter().zip(ordered).enumerate() {
            if *slot != Some(index) {
                return None;
            }
            let cell = self.plan.block(key)?;
            let part = self.cell_part(cell.primary_ref?, head)?;
            if *state != part.state {
                return None;
            }
            let (direct, rest) = remaining.split_at_checked(cell.children.len())?;
            remaining = rest;
            if direct.iter().any(|p| p.state != *state) {
                return None;
            }
            // Lead with the actual source of the only displayed value.
            // The parent is still the logical cell and all three retain
            // independent IDs, selection evidence and commands.
            if let [a, b] = direct {
                let (face, peer) = if a.literal.is_some() { (a, b) } else { (b, a) };
                if let Some(literal) = face.literal.as_ref().filter(|_| {
                    part.literal.is_none()
                        && peer.literal.is_none()
                        && self.plan.footprints.cell_faces.get(&part.id) == Some(&CellFace::Primary(face.id))
                }) {
                    columns.push(format!(
                        "{} cell {literal} [parent cell {}, sibling cell {}]",
                        face.reference, part.reference, peer.reference
                    ));
                    continue;
                }
            }
            let mut column = part.shown();
            if !direct.is_empty() {
                let entries = match direct {
                    [a, b] if a.literal.is_some() && a.literal == b.literal => {
                        format!("{} and {} both {}", a.reference, b.reference, a.literal.as_deref()?)
                    }
                    // A bare leading number beside a file name is easily
                    // read as its target. Make each child an explicit cell
                    // without claiming the provider returned an empty name.
                    cells if cells.iter().any(|p| p.literal.is_none()) => cells
                        .iter()
                        .map(|p| {
                            let mut cell = format!("{} cell", p.reference);
                            if let Some(value) = &p.literal {
                                cell.push(' ');
                                cell.push_str(value);
                            }
                            cell
                        })
                        .collect::<Vec<_>>()
                        .join(", "),
                    _ => direct.iter().map(CellPart::shown).collect::<Vec<_>>().join(", "),
                };
                column.push_str(&format!(" [children {entries}]"));
            }
            columns.push(column);
        }
        let summary = cell_summary(state, columns, shared_selectable);
        (remaining.is_empty() && super::width::width(&summary) <= 2 * super::width::RECORD_COLUMNS).then_some(summary)
    }
}
