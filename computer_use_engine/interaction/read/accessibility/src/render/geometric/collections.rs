// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Serialize prepared logical table and outline plans without recovering new rows.

use super::super::super::collections::{
    CollectionMemberPrefix, CollectionPrefixPlan, TableCellPlan, TablePlan, TableRowPlan,
};
use super::super::atoms::{caption_field, field, slot_value, Slot};
use super::{nested, BlockId, Context, LayoutContext, NodeId, Result, TextError, Writer};
use std::collections::HashSet;

fn header(prefix: Option<&CollectionPrefixPlan>) -> Result<String> {
    let Some(prefix) = prefix else {
        return Ok(String::new());
    };
    let mut text = field(&prefix.role);
    if !prefix.states.is_empty() {
        text.push_str(&format!(" ({})", prefix.states.join(", ")));
    }
    let slots = prefix
        .slots
        .iter()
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
    Ok(format!(" [{text}]"))
}

impl<'a> Writer<'a> {
    fn collection_slots<'p>(
        &self,
        details: &HashSet<(NodeId, &str)>,
        reference: NodeId,
        prefix: Option<&'p CollectionPrefixPlan>,
    ) -> Result<(Vec<Slot>, Option<&'p CollectionMemberPrefix>)> {
        let prefix = prefix.and_then(|prefix| {
            prefix
                .members
                .iter()
                .find(|item| item.reference == reference)
        });
        let visible = self
            .atom(reference)?
            .slots
            .iter()
            .filter(|slot| !details.contains(&(reference, slot.key.as_str())))
            .cloned()
            .collect();
        Ok((visible, prefix))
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
        trailing: &mut Vec<String>,
        row_width: usize,
    ) -> Result<Option<String>> {
        let column = table.column_indices.iter().position(|index| *index == cell.column)
            .ok_or(TextError::Invalid("collection cell column"))?;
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
        let start = trailing.len();
        let mut pieces = Vec::new();
        let mut packed_width = row_width;
        let mut compact_record = self.projection.options.compact && !row.partial && !cell.children.is_empty()
            && (outline && trailing.is_empty() || matches!(table.layout, "table" | "viewport-table"))
            && cell.descendant_refs.iter().all(|id| {
                let Some(node) = self.projection.node(*id) else { return false };
                let role = node.field("role").and_then(crate::value::Value::as_str);
                (node.children.is_empty() || matches!(role, Some("container" | "group" | "cell")))
                    && !matches!(role, Some("table" | "outline" | "list" | "menu" | "tree" | "textArea" | "webArea"))
                    && !self.plan.reading_edges.iter().any(|&(a, b)| a == *id || b == *id)
            });
        while let Some((id, depth)) = work.pop() {
            let in_column = id == cell.reference && !outline;
            let prefix = table.column_prefixes[column].as_ref().filter(|_| in_column);
            let (slots, member) = self.collection_slots(details, id, prefix)?;
            self.remember(id, depth, context, Some(&slots))?;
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
            if in_column && table.column_indices.len() > 1 && !node.children.is_empty() {
                trailing.push(format!("{}Within cell {}:", "\t".repeat(depth + 1), node.reference));
            }
            work.extend(node.children.iter().rev().map(|&child| (child, depth + 1)));
        }
        if compact_record && !pieces.is_empty() {
            trailing.truncate(start);
            inline = Some(pieces.join("  "));
        }
        Ok(inline)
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

    pub(super) fn write_table(
        &mut self,
        table: &'a TablePlan,
        depth: usize,
        context: LayoutContext,
    ) -> Result<()> {
        self.write_atom(table.reference, depth, &context, false)?;
        let indent = "\t".repeat(depth + 1);
        let mut headings = vec![format!("Rows{}", header(table.row_prefix.as_ref())?)];
        for (position, ((column, prefix), label)) in table
            .column_indices
            .iter()
            .zip(&table.column_prefixes)
            .zip(&table.column_labels)
            .enumerate()
        {
            let label = if let Some(heading) = table.headings.get(position).and_then(Option::as_ref) {
                heading.caption(self.projection).ok_or(TextError::Invalid("collection heading source"))?
            } else {
                label.as_ref().map_or_else(
                    || {
                        if table.layout == "outline" {
                            "Cells".to_owned()
                        } else {
                            format!("Column {}", column + 1)
                        }
                    },
                    |label| caption_field(label),
                )
            };
            headings.push(format!("{label}{}", header(prefix.as_ref())?));
        }
        let (label, separator) = if table.layout == "outline" {
            (if table.partial { "Outline (captured rows)" } else { "Outline" }, "; ")
        } else if table.layout == "viewport-table" {
            ("Visible records", " | ")
        } else {
            ("Records", " | ")
        };
        let heading = format!("{indent}{label}: {}", headings.join(separator));
        self.lines.push(heading.clone());
        let details: HashSet<_> = table.detail_fields.iter()
            .map(|field| (field.reference, field.slot.key.as_str())).collect();
        let owner = self.atom(table.reference)?.reference.as_str();
        let row_context: LayoutContext =
            nested(&context, &format!("table:{owner}"), &heading).into();
        let row_depth = depth + 2;
        let mut remaining_context = context.clone();
        let mut remaining_heading = None;
        if table.layout == "viewport-table" && !table.remaining_refs.is_empty() {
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
                    for cell in row.cells.iter().rev() {
                        writer.schedule_table_source(
                            cell.reference,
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
                self.collection_slots(&details, row.reference, table.row_prefix.as_ref())?;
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
            let row_number = row.index.and_then(|index| index.checked_add(1)).filter(|_| {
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
                Some(number) => format!("{row_text} Row: {number}"),
                None => row_text,
            }];
            let mut row_width = super::width::width(&cells[0]);
            for cell in &row.cells {
                let first = self.order.len();
                if let Some(inline) = self.cell_branch(
                    table, &details, cell, row_depth, context, row, &mut trailing, row_width,
                )? {
                    row_width += super::width::width(&inline) + separator.len();
                    cells.push(inline);
                }
                if self.flow.enabled {
                    if let Some(column) = table.column_indices.iter().position(|&c| c == cell.column) {
                        for &id in &self.order[first..] { self.flow.cell(id, cell.row + 1, &headings[column + 1]); }
                    }
                }
            }
            let first_line = self.lines.len();
            self.lines
                .push(format!("{}{}", "\t".repeat(row_depth), cells.join(if table.layout == "outline" { "  " } else { separator })));
            self.lines.extend(trailing);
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
