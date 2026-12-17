// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Serialize prepared logical table and outline plans without recovering new rows.

use super::super::super::collections::{
    CollectionMemberPrefix, CollectionPrefixPlan, ReportedMembers, TableCellPlan, TablePlan, TableRowPlan,
};
use super::super::atoms::{atom_prefix, caption_field, field, role_field, slot_value, Format, Placement, Slot};
use super::super::lines::Fields;
use super::super::CellCaption;
use super::{nested, BlockId, Context, LayoutContext, NodeId, RecordContext, Result, TextError, Writer};
use std::collections::HashSet;

const CELL_NAMES: &str = "cell names = column + row";

// A table may also own unrelated header cells and partially captured rows.
// Only the explicit Records grid can stand in for its own direct leaf cells.
pub(super) fn listed_cells(table: &TablePlan, atoms: &super::AtomPlan, ids: &[NodeId]) -> Option<String> {
    let width = table.column_indices.len();
    let count = table.rows.len().checked_mul(width)?;
    if table.layout != "table" || table.kind != "table" || !table.leading_refs.is_empty()
        || table.column_count.is_some_and(|n| n != width) || ids.len() <= count / 2 || ids.len() > count
    {
        return None;
    }
    let mut members: HashSet<_> = ids.iter().copied().collect();
    let mut exceptions = Vec::new();
    for row in &table.rows {
        if row.partial || row.represented_cell.is_some() || row.cells.len() != width || !row.extra_members.is_empty() {
            return None;
        }
        for (cell, &column) in row.cells.iter().zip(&table.column_indices) {
            if cell.partial || cell.column != column || cell.row_span != 1 || cell.column_span != 1
                || !cell.children.is_empty() || !cell.descendant_refs.is_empty()
            {
                return None;
            }
            if !members.remove(&cell.reference) {
                exceptions.push(atoms.source_references.get(&cell.reference)?.as_str());
            }
        }
    }
    if !members.is_empty() { return None; }
    let table_id = atoms.source_references.get(&table.reference)?;
    let mut scope = format!("all cells in the listed records of table {table_id}");
    match exceptions.as_slice() {
        [] => {}
        [id] => scope.push_str(&format!(" except cell {id}")),
        _ => scope.push_str(&format!(" except cells {}", super::reference_set(exceptions.into_iter()).ok()?)),
    }
    Some(scope)
}

// Only consecutive rows in the delivered order can share a declaration.
// Their individual IDs stay on the rows. No interval of element IDs is implied.
fn listed_row_span(rows: &[TableRowPlan], set: &ReportedMembers, ids: &[&str]) -> Option<String> {
    if set.kind != "rows" || ids.len() < 3 { return None; }
    let start = rows.iter().position(|row| row.reference == set.members[0])?;
    let run = rows.iter().skip(start).take(ids.len());
    if !run.map(|row| row.reference).eq(set.members.iter().copied())
        || !rows.is_sorted_by_key(|row| row.viewport_group)
    {
        return None;
    }
    Some(format!("{} listed rows from element {} through element {}", ids.len(), ids[0], ids.last()?))
}

fn header(prefix: Option<&CollectionPrefixPlan>, generated_column: Option<usize>) -> Result<String> {
    let Some(prefix) = prefix else {
        return Ok(String::new());
    };
    let mut text = role_field(&prefix.role, prefix.source_description);
    if !prefix.states.is_empty() {
        text.push_str(&format!(" ({})", prefix.states.join(", ")));
    }
    let slots = prefix
        .slots
        .iter()
        // A generated heading already spells out this exact 1-based
        // column. A native title, even one with numbers, does not.
        .filter(|slot| !generated_column.is_some_and(|index| {
            slot.key == "columnRange" && slot.label == Some("Column") && slot.format == Format::Span
                && slot.value.num("length") == Some(1)
                && slot.value.num("location").and_then(|n| usize::try_from(n).ok()) == Some(index)
        }))
        .map(|slot| {
            let value = slot_value(slot)?;
            Ok(slot
                .label
                .map_or_else(|| value.clone(), |label| format!("{label}: {value}")))
        })
        .collect::<Result<Vec<_>>>()?;
    if !slots.is_empty() {
        text.push_str(", ");
        text.push_str(&slots.join(", "));
    }
    // Name the cells explicitly: a column heading has its own reference
    // and its own controls, which need not share these characteristics.
    let scope = if prefix.shares_cell_properties() { "cells: " } else { "" };
    Ok(format!(" [{scope}{text}]"))
}

// Short, independently established titles let a reader associate a value
// with its own target without counting separators across a long header.
// Bound the title repetition to a quarter of a compact record per row.
fn field_labels(table: &TablePlan) -> Option<Vec<String>> {
    if !matches!(table.layout, "table" | "aligned-table" | "viewport-table")
        || table.column_indices.len() < 2 || table.headings.len() != table.column_indices.len()
    {
        return None;
    }
    let mut labels = Vec::new();
    let mut budget = super::width::RECORD_COLUMNS / 4;
    for heading in &table.headings {
        let title = &heading.as_ref()?.label;
        if title.trim().is_empty() || title.contains(['\r', '\n']) { return None; }
        let label = if title.ends_with(':') || title.starts_with(char::is_numeric) {
            super::super::quoted(title)
        } else {
            caption_field(title)
        };
        budget = budget.checked_sub(super::width::width(&label) + 2)?;
        if labels.contains(&label) { return None; }
        labels.push(label);
    }
    Some(labels)
}

// Prefer the packed form unless the entire row supports displaying
// the nested title under its own column. Construct each atom only once.
struct CellText {
    inline: Option<String>,
    packed: Option<String>,
}

impl<'a> Writer<'a> {
    fn collection_slots<'p>(
        &self,
        details: &HashSet<(NodeId, &str)>,
        reference: NodeId,
        index: usize,
        prefix: Option<&'p CollectionPrefixPlan>,
    ) -> Result<(Vec<Slot>, Option<&'p CollectionMemberPrefix>)> {
        // Prefixes are validated in provider order. Carry the original
        // ordinal through viewport grouping instead of rescanning every row.
        let prefix = prefix.and_then(|prefix| prefix.members.get(index))
            .filter(|member| member.reference == reference);
        let visible = self
            .atom(reference)?
            .slots
            .iter()
            .filter(|slot| !details.contains(&(reference, slot.key.as_str())))
            .cloned()
            .collect();
        Ok((visible, prefix))
    }

    // A leading spanning row has a separate hierarchy. Putting a common
    // cell flag on the column would also rewrite every other record when
    // just one flag changes. Keep the scope on this one complete line.
    fn record_focus(&self, table: &TablePlan, row: &TableRowPlan, index: usize) -> bool {
        self.projection.options.compact && !table.leading_refs.is_empty() && table.layout == "table"
            && !row.partial && row.cells.len() >= 3 && row.cells.len() == table.column_indices.len()
            && row.cells.iter().zip(&table.column_prefixes).all(|(cell, prefix)| {
                !cell.partial && cell.row_span == 1 && cell.column_span == 1
                    && prefix.as_ref().and_then(|prefix| prefix.members.get(index))
                        .is_some_and(|m| m.reference == cell.reference && m.state_indices.is_empty())
                    && self.atoms.atoms.get(&cell.reference).is_some_and(|a| {
                        a.states.iter().any(|s| s == "reports focus")
                    })
            })
    }

    // The first cell may carry the only identifying text in a different
    // node. Repeat just the displayed prefix in a diff. Never turn a
    // descendant's editable value into a name on the cell or row.
    fn first_cell_context(
        &self, row: &TableRowPlan, cell: &TableCellPlan, lines: &[String],
    ) -> Option<CellCaption> {
        if lines.is_empty() || row.cells.len() < 2 || cell.column != 0 || cell.column_span != 1
            || cell.row_span != 1 || row.record_caption.is_some() || lines.len() != cell.children.len() + 1
        {
            return None;
        }
        let owner = &self.atoms.atoms.get(&cell.reference)?.reference;
        if lines[0].trim_start_matches('\t') != format!("Within cell {owner}:") { return None; }
        let title = |id| self.atoms.atoms.get(&id)?.slots.iter().find(|slot| {
            (slot.placement == Placement::Caption || slot.key == "value")
                && slot.format == Format::Text && self.displays_full_text(id, slot)
        });
        if title(row.reference).is_some() || title(cell.reference).is_some() { return None; }
        let mut labels = cell.children.iter().zip(&lines[1..]).enumerate().filter_map(|(index, (&id, line))| {
            Some((index, self.atoms.atoms.get(&id)?, title(id)?, line.trim_start_matches('\t')))
        });
        let (child, atom, slot, line) = labels.next()?;
        if labels.next().is_some() || slot.placement == Placement::Block { return None; }
        let value = slot_value(slot).ok()?;
        let mut text = atom_prefix(atom, &self.style(atom.id), false);
        text.push(' ');
        if let Some(label) = slot.label { text.push_str(&format!("{label}: ")); }
        text.push_str(&value);
        if super::width::width(&text) > super::width::RECORD_COLUMNS
            || !line.strip_prefix(&text).is_some_and(|tail| tail.is_empty() || tail.starts_with(", "))
        {
            return None;
        }
        Some(CellCaption { child, text })
    }

    // Keep each target's own atom and reference even when multiple short
    // targets fit in one outline record. Full branches retain their hierarchy.
    fn cell_branch(
        &mut self,
        table: &TablePlan,
        details: &HashSet<(NodeId, &str)>,
        cell: &TableCellPlan,
        row_depth: usize,
        context: &Context,
        row: &TableRowPlan,
        row_index: usize,
        trailing: &mut Vec<String>,
        row_width: usize,
        record_focus: bool,
    ) -> Result<CellText> {
        let column = table.column_indices.binary_search(&cell.column)
            .map_err(|_| TextError::Invalid("collection cell column"))?;
        let outline = table.layout == "outline";
        let mut work = Vec::new();
        let projected_parent = row.represented_cell.as_ref().map(|represented| {
            represented.folded_wrappers.last().copied().unwrap_or(cell.reference)
        });
        if let Some(parent) = projected_parent {
            let node = self.projection.node(parent).ok_or(TextError::Invalid("represented outline cell"))?;
            work.extend(node.children.iter().rev().map(|&id| (id, row_depth + 1)));
        } else {
            work.push((cell.reference, row_depth + usize::from(outline)));
        }
        let mut inline = None;
        let mut pieces = Vec::new();
        // A long action catalogue on the row need not turn each passive,
        // single caption into a separate "Within cell" block.
        let mut packed_width = if !outline && cell.inline_chain.len() == 2 { 0 } else { row_width };
        let mut compact_record = self.projection.options.compact && !row.partial && !cell.children.is_empty()
            && (outline && trailing.is_empty() || matches!(table.layout, "table" | "viewport-table" | "aligned-table"))
            && cell.descendant_refs.iter().all(|id| {
                let Some(node) = self.projection.node(*id) else { return false };
                let role = node.field("role").and_then(crate::value::Value::as_str);
                (node.children.is_empty() || matches!(role, Some("container" | "group" | "cell")))
                    && !matches!(role, Some("table" | "outline" | "list" | "menu" | "tree" | "textArea" | "webArea"))
                    && !self.reading_endpoints.contains(id)
            });
        while let Some((id, depth)) = work.pop() {
            if id != cell.reference && projected_parent.is_none() {
                if let Some(owner) = self.atom(id)?.parent {
                    self.inherit_item_caption(owner, id);
                }
            }
            let in_column = id == cell.reference && !outline;
            let prefix = table.column_prefixes[column].as_ref().filter(|_| in_column);
            let (mut slots, member) = self.collection_slots(details, id, row_index, prefix)?;
            let local;
            let member = if let Some(m) = member.filter(|_| record_focus) {
                let focus = self.atom(id)?.states.iter().position(|s| s == "reports focus")
                    .ok_or(TextError::Invalid("missing record focus evidence"))?;
                local = CollectionMemberPrefix {
                    reference: id, state_indices: vec![focus], slot_keys: m.slot_keys.clone(),
                };
                Some(&local)
            } else { member };
            self.remember(id, depth, context, Some(&slots))?;
            // When the entire prefix moved up, keep the bare public number
            // distinct from the cell's own caption, including numeric text.
            if self.projection.options.compact
                && (record_focus || prefix.is_some_and(CollectionPrefixPlan::shares_cell_properties))
                && member.is_some_and(|m| self.atoms.atoms.get(&id).is_some_and(|a| m.state_indices.len() == a.states.len()))
            {
                for slot in &mut slots {
                    if slot.placement == Placement::Caption && slot.label.is_none()
                        && slot.format == Format::Text && self.full_item_text(id, slot)
                    {
                        slot.format = Format::Literal;
                    }
                }
            }
            if projected_parent.is_some() && self.atom(id)?.parent == projected_parent {
                let owner = self.atom(row.reference)?.reference.clone();
                self.nodes.last_mut().expect("remembered cell member").parent = Some(owner);
            }
            let display_slots;
            let shown = if let Some((target, caption)) = &row.record_caption {
                if *target == id {
                    display_slots = slots.iter().filter(|slot| slot.key != caption.key).cloned().collect::<Vec<_>>();
                    &display_slots
                } else { &slots }
            } else { &slots };
            let lines = self.atom_lines_with_prefix(id, false, true, Some(shown), member)?;
            let (own, notes) = self.pack_lines(id, depth, lines)?;
            let node = self.projection.node(id).ok_or(TextError::Invalid("collection projected cell"))?;
            if compact_record {
                packed_width += 2 + super::width::width(&own);
                compact_record = packed_width <= super::width::RECORD_COLUMNS && notes.is_empty() && !own.contains('\n');
                if compact_record { pieces.push(own.clone()); }
            }
            if in_column {
                inline = Some(own);
            } else {
                trailing.push(format!("{}{own}", "\t".repeat(depth)));
            }
            trailing.extend(notes);
            let mut child_depth = depth + 1;
            if in_column && table.column_indices.len() > 1 && !node.children.is_empty() {
                trailing.push(format!("{}Within cell {}:", "\t".repeat(child_depth), node.reference));
                // Give the ownership line real descendants so a detail-only
                // change repeats the cell reference as well as the row.
                child_depth += 1;
            }
            work.extend(node.children.iter().rev().map(|&child| (child, child_depth)));
        }
        let packed = (compact_record && !pieces.is_empty()).then(|| pieces.join("  "));
        Ok(CellText { inline, packed })
    }

    fn table_location(&self, reference: NodeId) -> Result<BlockId> {
        self.plan
            .ref_locations
            .get(&reference)
            .copied()
            .ok_or(TextError::Invalid("collection source block"))
    }

    fn schedule_table_source(
        &mut self,
        reference: NodeId,
        depth: usize,
        context: LayoutContext,
        skip_seen: bool,
    ) {
        self.defer(move |writer| {
            if !skip_seen || !writer.seen.contains(&reference) {
                let id = writer.table_location(reference)?;
                writer.schedule(id, depth, &context, false);
            }
            Ok(())
        });
    }

    fn remaining_rows(&mut self, table: &'a TablePlan, depth: usize, context: LayoutContext) {
        let eligible = |id: &NodeId| {
            let key = self.table_location(*id).ok()?;
            let block = self.plan.block(key)?;
            (block.source_refs.as_slice() == [*id] && block.children.is_empty()
                && !self.options.declarations.contains_key(&key) && !self.options.notes_only.contains(id))
                .then(|| table.unread_row_indices.get(id)).flatten()
        };
        let spans: Vec<_> = table.remaining_refs.chunk_by(|left, right| {
            eligible(left).zip(eligible(right)).is_some_and(|(&(a, i, why), &(b, j, next))| {
                a.checked_add(1) == Some(b) && i.checked_add(1) == Some(j) && why == next
            })
        }).collect();
        for span in spans.into_iter().rev() {
            if span.len() < 3 {
                for &id in span.iter().rev() {
                    self.schedule_table_source(id, depth, context.clone(), true);
                }
                continue;
            }
            let context = context.clone();
            self.defer(move |writer| {
                if span.iter().any(|id| writer.seen.contains(id)) {
                    for &id in span.iter().rev() {
                        writer.schedule_table_source(id, depth, context.clone(), true);
                    }
                    return Ok(());
                }
                for &id in span { writer.remember(id, depth, &context, None)?; }
                let (first, index, reason) = table.unread_row_indices[&span[0]];
                let (last, end, _) = table.unread_row_indices[span.last().unwrap()];
                let basis = if writer.atoms.shared_index_basis { "Indices" } else { "Indices (0-based)" };
                writer.lines.push(format!("{}Rows {first}–{last}; {basis} {index}–{end} respectively; cells not read ({reason})",
                    "\t".repeat(depth)));
                Ok(())
            });
        }
    }

    fn displayed_name(&self, id: NodeId) -> Option<&str> {
        let atom = self.atoms.atoms.get(&id)?;
        let slot = atom.slots.iter().find(|slot| slot.key == "name")?;
        self.full_item_text(id, slot).then(|| slot.value.as_str()).flatten()
    }

    fn displayed_value(&self, id: NodeId) -> Option<&Slot> {
        let slot = self.atoms.atoms.get(&id)?.slots.iter().find(|slot| slot.key == "value")?;
        (slot.placement == Placement::Inline && slot.format == Format::Text && self.displays_full_text(id, slot))
            .then_some(slot)
    }

    pub(super) fn pack_flat_cell(&mut self, id: NodeId, depth: usize, short: bool) -> Result<(String, Vec<String>)> {
        if self.projection.options.compact {
            if let Some(node) = self.projection.node(id) {
                let atom = self.atom(id)?;
                // The flat-record writer already emits the exact one-based row
                // and column. Keep merged ranges and non-native fields local.
                for key in ["rowRange", "columnRange"] {
                    if atom.slots.iter().any(|slot| slot.key == key && slot.format == Format::Span
                        && node.field(key) == Some(&slot.value)
                        && slot.value.get("length").and_then(crate::value::Value::as_i64) == Some(1)
                        && !slot.facts.is_empty() && slot.facts.iter().all(|fact| fact.key.source == id
                            && fact.key.attribute == key && fact.value == slot.value))
                    {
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
        if value.protection.is_some() || value.label != Some("Value")
            || !["rowRange", "columnRange"].iter().all(|key| hidden.iter().any(|field| field == key))
        {
            return None;
        }
        let raw = value.value.as_str()?;
        if source != format!("{} cell ({state}) Name and value: {}", atom.reference, field(raw)) {
            return None;
        }
        let literal = super::super::quoted(raw);
        if super::width::width(&literal) > super::width::RECORD_COLUMNS { return None; }
        Some((&atom.reference, state, literal))
    }

    /// Use the column order already declared in the record header. Changing
    /// its caption must not rewrite every row in the delivered diff.
    pub(super) fn flat_values(
        &self, children: &[BlockId], columns: &[String], ordered: &[(Option<usize>, String)],
    ) -> Option<String> {
        if children.len() < 2 { return None; }
        let mut shared = None;
        let mut cells = Vec::with_capacity(children.len());
        for (&child, (slot, source)) in children.iter().zip(ordered) {
            let id = self.plan.block(child)?.primary_ref?;
            let (reference, state, literal) = self.plain_cell_value(id, source)?;
            if shared.is_some_and(|other| state != other) { return None; }
            shared = Some(state);
            let text = format!("{literal} [element {reference}]");
            cells.push(if children.len() == columns.len() {
                text
            } else {
                format!("{} = {text}", columns.get((*slot)?)?)
            });
        }
        Some(format!("(shown cells {}) {}", shared?, cells.join(" | ")))
    }

    // A displayed column title and row name must reproduce each entire name,
    // in order, including the separating space. Never parse a business value
    // or reuse a pattern inferred from neighboring cells. The member's own
    // name remains in its comparison record and detailed observation.
    fn factor_coordinate_names(&mut self, table: &TablePlan) -> bool {
        if !self.projection.options.compact || table.rows.len() < 2 || table.headings.len() < 2
            || !matches!(table.layout, "aligned-table" | "table")
        {
            return false;
        }
        let mut saved = 0;
        for row in &table.rows {
            let Some(name) = self.displayed_name(row.reference) else { return false };
            if row.cells.len() != table.headings.len() { return false; }
            for (cell, heading) in row.cells.iter().zip(&table.headings) {
                let Some(title) = heading.as_ref().map(|h| h.label.as_str()).filter(|s| !s.is_empty()) else { return false };
                let Some(label) = self.displayed_name(cell.reference) else { return false };
                if label.strip_prefix(title).and_then(|s| s.strip_prefix(' ')) != Some(name)
                    // The complete input value stays next to its own reference.
                    // Only its exact coordinate name moves to the table heading.
                    || !self.displayed_value(cell.reference)
                        .is_some_and(|value| matches!(value.protection, None | Some("input")))
                {
                    return false;
                }
                saved += label.chars().count();
            }
        }
        if saved <= CELL_NAMES.len() + 3 { return false; }
        for cell in table.rows.iter().flat_map(|row| &row.cells) {
            self.inline_omissions.entry(cell.reference).or_default().push("name".to_owned());
        }
        true
    }

    pub(super) fn visible_members(
        &mut self, sets: &[ReportedMembers], indent: &str, rows: &[TableRowPlan],
    ) -> Result<()> {
        for set in sets {
            let ids: Vec<_> = set.members.iter().map(|&id| self.atom(id).map(|a| a.reference.as_str()))
                .collect::<Result<_>>()?;
            let refs = super::reference_set(ids.iter().copied()).unwrap_or_else(|_| ids.join(", "));
            let scope = if set.partial { " (partial)" } else { "" };
            let mut list = match ids.len() {
                0 => "none".to_owned(),
                1 => format!("element {refs}"),
                _ => format!("elements {refs}"),
            };
            if self.projection.options.compact {
                if let Some(span) = listed_row_span(rows, set, &ids).filter(|s| s.len() < list.len()) {
                    list = span;
                }
            }
            self.lines.push(format!("{indent}Reported visible {}{scope}: {list}", set.kind));
        }
        Ok(())
    }

    pub(super) fn write_table(
        &mut self,
        table: &'a TablePlan,
        depth: usize,
        context: LayoutContext,
    ) -> Result<()> {
        self.write_atom(table.reference, depth, &context, false)?;
        let indent = "\t".repeat(depth + 1);
        self.visible_members(&table.visible, &indent, &table.rows)?;
        if table.leading_refs.is_empty() {
            return self.write_records_body(table, depth, context, indent);
        }
        let records_context = context.clone();
        self.defer(move |writer| writer.write_records_body(table, depth, records_context, indent));
        for &reference in table.leading_refs.iter().rev() {
            self.schedule_table_source(reference, depth + 1, context.clone(), false);
        }
        Ok(())
    }

    fn write_records_body(
        &mut self,
        table: &'a TablePlan,
        depth: usize,
        context: LayoutContext,
        indent: String,
    ) -> Result<()> {
        let mut headings = vec![format!("Rows{}", header(table.row_prefix.as_ref(), None)?)];
        for (position, ((column, prefix), label)) in table
            .column_indices
            .iter()
            .zip(&table.column_prefixes)
            .zip(&table.column_labels)
            .enumerate()
        {
            let (label, generated_column) = if let Some(heading) = table.headings.get(position).and_then(Option::as_ref) {
                (heading.caption(self.projection).ok_or(TextError::Invalid("collection heading source"))?, None)
            } else if let Some(label) = label {
                (caption_field(label), None)
            } else if table.layout == "outline" {
                ("Cells".to_owned(), None)
            } else {
                (format!("Column {}", column + 1), Some(*column))
            };
            headings.push(format!("{label}{}", header(prefix.as_ref(), generated_column)?));
        }
        let (label, separator) = if table.layout == "outline" {
            (if table.partial { "Outline (captured rows)" } else { "Outline" }, "; ")
        } else if table.layout == "aligned-table" {
            ("Captured records", " | ")
        } else if table.layout == "viewport-table" {
            ("Visible records", " | ")
        } else {
            ("Records", " | ")
        };
        let mut details = Vec::new();
        if table.layout == "aligned-table" && table.row_count.is_none() {
            details.push("total unknown".to_owned());
        } else if matches!(table.layout, "table" | "aligned-table") && table.partial {
            if let Some(total) = table.row_count.filter(|&total| total > table.rows.len()) {
                details.push(format!("{} of {total} rows", table.rows.len()));
            } else if table.layout == "table" {
                details.push("captured rows".to_owned());
            }
        }
        if self.factor_coordinate_names(table) {
            details.push(CELL_NAMES.to_owned());
        }
        let note = if details.is_empty() { String::new() } else { format!(" ({})", details.join(", ")) };
        let heading = format!("{indent}{label}{note}: {}", headings.join(separator));
        self.lines.push(heading.clone());
        let details: HashSet<_> = table.detail_fields.iter()
            .map(|field| (field.reference, field.slot.key.as_str())).collect();
        let owner = self.atom(table.reference)?.reference.as_str();
        let row_context: LayoutContext =
            nested(&context, &format!("table:{owner}"), &heading).into();
        let row_depth = depth + 2;
        let mut remaining_context = context.clone();
        let mut remaining_heading = None;
        if table.layout == "viewport-table" && !table.remaining_refs.is_empty()
            || table.layout == "aligned-table" && table.remaining_refs.len() > 1 {
            let heading = format!("{indent}Other captured members:");
            remaining_context = nested(&context, &format!("table:{owner}:remaining"), &heading).into();
            remaining_heading = Some(heading);
        }
        self.remaining_rows(table, depth + 1, remaining_context);
        if let Some(heading) = remaining_heading {
            self.defer(move |writer| {
                writer.lines.push(heading);
                Ok(())
            });
        }
        for column in table.columns.iter().rev() {
            self.schedule_table_source(column.reference, depth + 1, row_context.clone(), true);
        }
        if table.layout == "rows" {
            for row in table.rows.iter().rev() {
                let context = row_context.clone();
                self.defer(move |writer| {
                    writer.write_atom(row.reference, row_depth, &context, false)?;
                    writer.declarations(writer.table_location(row.reference)?, row_depth, None);
                    let owner = writer.projection.node(row.reference).ok_or(TextError::Invalid("collection row"))?;
                    for &child in owner.children.iter().rev() {
                        writer.schedule_table_source(
                            child,
                            row_depth + 1,
                            context.clone(),
                            false,
                        );
                    }
                    Ok(())
                });
            }
            return Ok(());
        }
        let labels = self.projection.options.compact.then(|| field_labels(table)).flatten();
        let numbered = self.projection.options.compact && table.layout == "table"
            && table.column_indices.len() >= 3 && table.headings.iter().all(Option::is_none)
            && table.column_labels.iter().all(Option::is_none);
        let mut level_runs = table.outline_level_runs.iter().peekable();
        let mut current_level = None;
        let mut rows: Vec<_> = table.rows.iter().enumerate().collect();
        if rows.iter().any(|(_, row)| row.viewport_group.is_some()) {
            rows.sort_by_key(|(_, row)| row.viewport_group);
        }
        let mut previous_group = None;
        let mut viewport_context = None;
        for (index, row) in rows {
            if row.viewport_group != previous_group {
                if let Some(group) = row.viewport_group {
                    let heading = format!("{}{}:", "\t".repeat(row_depth), group.label());
                    viewport_context = Some(nested(&row_context, &format!("viewport:{owner}:{}", group.label()), &heading));
                    self.lines.push(heading);
                }
                previous_group = row.viewport_group;
            }
            let first_node = self.order.len();
            if current_level.as_ref().is_some_and(|(end, _)| index == *end) {
                current_level = None;
            }
            if let Some(run) = level_runs.next_if(|run| index == run.rows.start) {
                let caption = format!("{}Outline level {}:", "\t".repeat(row_depth), run.level);
                let key = format!("outline-level:{owner}:{}", self.atom(row.reference)?.reference);
                current_level = Some((run.rows.end, nested(&row_context, &key, &caption)));
                self.lines.push(caption);
            }
            let context = current_level.as_ref().map(|(_, level)| level.as_slice())
                .or_else(|| viewport_context.as_deref()).unwrap_or(row_context.as_ref());
            let row_depth = row_depth + usize::from(current_level.is_some() || viewport_context.is_some());
            let (mut slots, member) =
                self.collection_slots(&details, row.reference, index, table.row_prefix.as_ref())?;
            if let Some(cell) = &row.represented_cell {
                slots.extend(cell.fields.iter().cloned());
            }
            if let Some((_, caption)) = &row.record_caption {
                if !slots.iter().any(|slot| slot.placement == caption.placement) {
                    slots.push(caption.clone());
                }
            }
            // Diffs reuse this display caption; semantic signatures and action
            // bindings still belong to the individual captured objects.
            let local_state = self.atom(row.reference)?.states.iter().any(|label| !crate::render::atoms::shared_state(label));
            self.remember_member(row.reference, row_depth, context, Some(&slots), member.is_some() && local_state)?;
            let row_number = row.displayed_index().and_then(|index| index.checked_add(1)).filter(|_| {
                matches!(table.layout, "table" | "viewport-table")
                    && row.cells.iter().any(|cell| details.contains(&(cell.reference, "rowRange")))
            });
            if row_number.is_some() {
                slots.retain(|slot| slot.key != "index");
            }
            let lines =
                self.atom_lines_with_prefix(row.reference, false, true, Some(&slots), member)?;
            let (mut row_text, mut trailing) = self.pack_lines(row.reference, row_depth, lines)?;
            if table.layout == "outline" && row_text == self.atom(row.reference)?.reference {
                row_text.push(' ');
                row_text.push_str(&self.atom_role(row.reference)?);
            }
            let mut cells = vec![match row_number {
                Some(number) if row_text == self.atom(row.reference)?.reference => format!("{row_text} Row: {number}"),
                Some(number) => format!("{row_text}, Row: {number}"),
                None => row_text,
            }];
            let record_focus = self.record_focus(table, row, index);
            if record_focus { cells[0].push_str(", all cells report focus"); }
            let mut row_width = super::width::width(&cells[0]);
            let complete = (numbered || labels.is_some()) && !row.partial
                && row.cells.len() == table.column_indices.len()
                && row.cells.iter().zip(&table.column_indices).all(|(cell, column)| {
                    !cell.partial && cell.column == *column && cell.column_span == 1 && cell.row_span == 1
                });
            let mut label = None;
            let mut unpacked = None;
            for (position, cell) in row.cells.iter().enumerate() {
                let first = self.order.len();
                let start = trailing.len();
                let CellText { mut inline, packed } = self.cell_branch(
                    table, &details, cell, row_depth, context, row, index, &mut trailing, row_width, record_focus,
                )?;
                let leading = position == 0 && start == 0 && inline.is_some();
                if leading && (packed.is_none() || numbered && complete) {
                    label = self.first_cell_context(row, cell, &trailing);
                }
                if let Some(text) = packed {
                    let original = inline.replace(text);
                    if leading && label.is_some() {
                        unpacked = original.map(|cell| (cell, std::mem::take(&mut trailing)));
                    } else {
                        trailing.truncate(start);
                    }
                }
                if let Some(inline) = inline {
                    row_width += super::width::width(&inline) + separator.len();
                    cells.push(inline);
                }
                if self.flow.enabled && table.layout != "aligned-table" {
                    if let Ok(column) = table.column_indices.binary_search(&cell.column) {
                        for &id in &self.order[first..] { self.flow.cell(id, cell.row + 1, &headings[column + 1]); }
                    }
                }
            }
            let first_line = self.lines.len();
            let indent = "\t".repeat(row_depth);
            // A nested first cell can identify a record. Keep the packed
            // form if a different cell also needs its own detail block.
            let complete = complete && cells.len() == row.cells.len() + 1;
            if let Some((cell, children)) = unpacked {
                if complete && trailing.is_empty() {
                    cells[1] = cell;
                    trailing = children;
                } else {
                    label = None;
                }
            }
            let branch = numbered && label.is_some() && trailing.len() == row.cells[0].children.len() + 1;
            let fields = labels.as_ref().filter(|_| trailing.is_empty());
            if complete && (branch || fields.is_some()) {
                let mut cells = cells.into_iter();
                let anchor = cells.next().expect("row before its fields");
                self.lines.push(format!("{indent}{anchor}"));
                if let Some(labels) = fields {
                    self.record_fields.push((anchor, RecordContext::Fields(labels.len())));
                    self.lines.extend(labels.iter().zip(cells).map(|(label, cell)| format!("{indent}\t{label}: {cell}")));
                } else if let Some(caption) = label {
                    let remaining = trailing.len() + 1..trailing.len() + cells.len();
                    self.record_fields.push((anchor, RecordContext::Columns { caption, remaining }));
                    for (index, (column, cell)) in table.column_indices.iter().zip(cells).enumerate() {
                        self.lines.push(format!("{indent}\tC{} {cell}", column + 1));
                        if index == 0 { self.lines.extend(trailing.drain(..).skip(1)); }
                    }
                }
            } else {
                let join = if table.layout == "outline" { "  " } else { separator };
                let anchor = cells.join(join);
                self.lines.push(format!("{indent}{anchor}"));
                if let Some(caption) = label {
                    self.record_fields.push((anchor, RecordContext::FirstCell(caption)));
                }
            }
            self.lines.extend(trailing);
            for &(member, depth) in &row.extra_members {
                self.write_atom(member, row_depth + depth, context, false)?;
            }
            let mut pending = vec![self.table_location(row.reference)?];
            while let Some(block) = pending.pop() {
                self.declarations(block, row_depth, None);
                pending.extend(self.block(block)?.children.iter().rev().copied());
            }
            self.flow.record(first_node..self.order.len(), first_line..self.lines.len());
        }
        Ok(())
    }
}
