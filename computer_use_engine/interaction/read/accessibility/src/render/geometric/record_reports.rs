// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Reports on row-sized cells and their independently addressable controls.
//! Both lists name the actual reporters. Neither implies keyboard focus or
//! gives a leaf the enabled state of its ancestor.

use std::collections::BTreeMap;

use super::{BlockId, Declaration, Fields, Format, HashMap, NodeId, Result, Writer};
use crate::render::lines::Enablement;

const MIN_REPORTS: usize = 4;
const MAX_ROWS: usize = 8;

impl Writer<'_> {
    // Scan forward so appending a row does not repartition earlier records.
    // Ordinary outlines retain the existing level-aware traversal.
    pub(super) fn cell_runs(&self, children: &[BlockId]) -> HashMap<usize, usize> {
        let mut ends = HashMap::new();
        let geometry = &self.plan.footprints;
        if geometry.record_cells.len() < MIN_REPORTS
            || children.len() < MIN_REPORTS
            || !self.projection.options.compact
            || !self.atoms.captured_details
            || self.projection.options.subtree.is_some()
        {
            return ends;
        }
        let row = |key| {
            let block = self.plan.block(key)?;
            let id = block.primary_ref?;
            if block.layout != "record-path"
                || block.source_refs != [id]
                || self.options.notes_only.contains(&id)
                || self
                    .atoms
                    .atoms
                    .get(&id)?
                    .slots
                    .iter()
                    .any(|slot| slot.key == "disclosureLevel")
            {
                return None;
            }
            Some(id)
        };
        let mut start = 0;
        while start < children.len() {
            let Some(mut last) = row(children[start]) else {
                start += 1;
                continue;
            };
            let mut end = start + 1;
            while end < children.len() && end - start < MAX_ROWS {
                let Some(next) = row(children[end]) else { break };
                if geometry.previous_rows.get(&next) != Some(&last) {
                    break;
                }
                last = next;
                end += 1;
            }
            if end - start >= MIN_REPORTS {
                ends.insert(end, start);
            }
            start = end;
        }
        ends
    }

    // Remove only the verified, single-column field and one state.
    // A selection, action or help always stays on the original endpoint.
    fn cell_report(&self, cell: NodeId) -> Option<(i64, usize)> {
        let atom = self.atoms.atoms.get(&cell)?;
        let focus = atom.states.iter().position(|label| label == "reports focus")?;
        if self.shared_state_indices.contains_key(&cell)
            || atom.coverage.partial()
            || self.options.notes_only.contains(&cell)
        {
            return None;
        }
        let range = atom.slots.iter().find(|s| s.key == "columnRange")?;
        let column = range.value.num("location")?;
        if column < 0
            || range.value.num("length") != Some(1)
            || range.format != Format::Span
            || range.label != Some("Column")
            || self.style(cell).omit_slots.contains(&range.key)
            || range.facts.is_empty()
            || !range
                .facts
                .iter()
                .all(|f| f.key.source == cell && f.key.attribute == range.key && f.value == range.value)
        {
            return None;
        }
        Some((column.checked_add(1)?, focus))
    }

    pub(super) fn write_cell_reports(&mut self, run: &[BlockId], depth: usize) -> Result<()> {
        let mut columns = BTreeMap::<_, Vec<_>>::new();
        let mut commands = Vec::new();
        for &key in run {
            let Some(id) = self.block(key)?.primary_ref else {
                continue;
            };
            let Some(path) = self.plan.footprints.record_cells.get(&id) else {
                continue;
            };
            if let Some((column, position)) = self.cell_report(path.cell) {
                columns.entry(column).or_default().push((path.cell, position));
            }
            if let Some(id) = path.command {
                if self
                    .atoms
                    .atoms
                    .get(&id)
                    .is_some_and(|cmd| cmd.enablement == Enablement::Missing && !cmd.coverage.partial())
                    && !self.shared_missing_enablement.contains(&id)
                    && !self.options.notes_only.contains(&id)
                {
                    commands.push(id);
                }
            }
        }
        for (column, members) in columns {
            if members.len() < MIN_REPORTS {
                continue;
            }
            let cells = members.iter().map(|&(id, _)| id).collect::<Vec<_>>();
            if !self.plan.same_region(&cells) {
                continue;
            }
            let value = format!("Column {column}, each reports focus");
            let declaration = Declaration::field(self.atoms, &cells, "Cell reports", &value)?;
            for (id, position) in members {
                self.shared_state_indices.insert(id, position);
                self.inline_omissions
                    .entry(id)
                    .or_default()
                    .push("columnRange".to_owned());
            }
            self.lines.push(format!("{}{}", "\t".repeat(depth), declaration.text));
            self.local_declarations.push(declaration);
        }
        if commands.len() >= MIN_REPORTS && self.plan.same_region(&commands) {
            let declaration = Declaration::field(self.atoms, &commands, "Enabled", "<unknown>")?;
            self.shared_missing_enablement.extend(commands);
            self.lines.push(format!("{}{}", "\t".repeat(depth), declaration.text));
            self.local_declarations.push(declaration);
        }
        Ok(())
    }
}
