// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Collect inline cells in source order before emitting their local grid or row.

use std::{
    collections::{HashMap, HashSet},
    rc::Rc,
};

use super::{compact_grid, Block, BlockId, LayoutContext, Result, TextError, Writer};

struct Grid<'a> {
    block: &'a Block,
    depth: usize,
    context: LayoutContext,
    next_row: usize,
    source_start: usize,
    row_ends: Vec<usize>,
    numbered_rows: Option<usize>,
    short: HashSet<BlockId>,
    matrix: Vec<Vec<String>>,
    irregular: HashMap<BlockId, String>,
    annotations: HashMap<BlockId, Vec<String>>,
}

struct GridRow<'a> {
    id: BlockId,
    block: &'a Block,
    cells: Vec<String>,
    placed: Vec<(Option<usize>, String)>,
    trailing: Vec<String>,
}

// A spanning member can stand above the grid. Other members keep their row,
// including ones which could not be assigned to a confirmed column.
fn numbered_row(
    placed: &[(Option<usize>, String)],
    standalone_span: bool,
    number: &mut usize,
) -> String {
    if let [(.., text)] = placed {
        if standalone_span {
            return text.clone();
        }
    }
    *number += 1;
    let cells: Vec<_> = placed
        .iter()
        .map(|(slot, text)| match slot {
            Some(col) => format!("C{} {text}", col + 1),
            None => format!("(column unknown) {text}"),
        })
        .collect();
    format!("Row {number}: {}", cells.join(" | "))
}

impl<'a> Grid<'a> {
    fn save_row(&mut self, row: GridRow<'a>, writer: &Writer) {
        if writer.flow.enabled { self.row_ends.push(writer.order.len()); }
        self.annotations.insert(row.id, row.trailing);
        if let Some(number) = &mut self.numbered_rows {
            let line = numbered_row(&row.placed, !row.block.column_spans.is_empty(), number);
            self.irregular.insert(row.id, line);
        } else {
            self.matrix.push(row.cells);
        }
    }

    fn rows(mut self, writer: &mut Writer<'a>) -> Result<()> {
        while let Some(&id) = self.block.children.get(self.next_row) {
            let block = writer.block(id)?;
            if block.column_slots.len() != block.children.len() {
                return Err(TextError::Invalid("geometric grid row slots"));
            }
            let row = GridRow {
                id,
                block,
                cells: vec![String::new(); self.block.columns.len()],
                placed: Vec::new(),
                trailing: Vec::new(),
            };
            self.next_row += 1;
            if !block.children.is_empty() {
                return self.cells(writer, row);
            }
            self.save_row(row, writer);
        }
        let mut ordinary = compact_grid(&self.matrix, &self.block.column_alignments)?.into_iter();
        let indent = "\t".repeat(self.depth);
        for (i, id) in self.block.children.iter().enumerate() {
            let start = writer.lines.len();
            let row = self
                .irregular
                .remove(id)
                .or_else(|| ordinary.next())
                .ok_or(TextError::Invalid("geometric grid row"))?;
            writer.lines.push(format!("{indent}{row}"));
            writer
                .lines
                .extend(self.annotations.remove(id).unwrap_or_default());
            writer.declarations(*id, self.depth, None);
            if let Some(&end) = self.row_ends.get(i) {
                writer.flow.record(self.source_start..end, start..writer.lines.len());
                self.source_start = end;
            }
        }
        Ok(())
    }

    fn cells(mut self, writer: &mut Writer<'a>, mut row: GridRow<'a>) -> Result<()> {
        let index = row.placed.len();
        let Some(&member) = row.block.children.get(index) else {
            self.save_row(row, writer);
            return self.rows(writer);
        };
        let slot = row.block.column_slots[index];
        let context = Rc::clone(&self.context);
        if writer.flow.enabled {
            if let Some(column) = slot {
                let heading = format!("Column {}", column + 1);
                for id in writer.plan.block_sources(member) { writer.flow.cell(id, self.next_row, &heading); }
            }
        }
        let first = writer.order.len();
        writer.capture(
            member,
            self.depth,
            &context,
            self.short.contains(&member),
            move |writer, main, rest| {
                let main =
                    if let Some(span) = row.block.column_spans.iter().find(|s| s.member == index) {
                        format!(
                            "{main} [across columns {}–{}]",
                            span.first + 1,
                            span.last + 1
                        )
                    } else {
                        main
                    };
                if let Some(slot) = slot {
                    if writer.flow.enabled && self.numbered_rows.is_none() && !main.is_empty() && rest.is_empty() {
                        if let [id] = &writer.order[first..] {
                            if writer.nodes[first].hints.is_empty() {
                                writer.flow.inline_cell(*id, row.id, self.next_row, slot, &main);
                            }
                        }
                    }
                    row.cells
                        .get_mut(slot)
                        .ok_or(TextError::Invalid("geometric grid column"))?
                        .clone_from(&main);
                }
                row.placed.push((slot, main));
                row.trailing.extend(rest);
                self.cells(writer, row)
            },
        );
        Ok(())
    }
}

impl<'a> Writer<'a> {
    pub(super) fn write_visual_row(
        &mut self,
        children: &'a [BlockId],
        depth: usize,
        context: LayoutContext,
        mut cells: Vec<String>,
        mut trailing: Vec<String>,
    ) -> Result<()> {
        let Some((&child, children)) = children.split_first() else {
            if !cells.is_empty() {
                self.lines
                    .push(format!("{}{}", "\t".repeat(depth), cells.join(" | ")));
            }
            self.lines.extend(trailing);
            return Ok(());
        };
        let capture_context = Rc::clone(&context);
        self.capture(
            child,
            depth,
            &capture_context,
            false,
            move |writer, main, rest| {
                if !main.is_empty() {
                    cells.push(main);
                }
                trailing.extend(rest);
                writer.write_visual_row(children, depth, context, cells, trailing)
            },
        );
        Ok(())
    }

    pub(super) fn write_grid(
        &mut self,
        id: BlockId,
        block: &'a Block,
        mut depth: usize,
        mut context: LayoutContext,
    ) -> Result<()> {
        if let Some(columns) = self.options.grid_columns.get(&id) {
            let heading = format!("{}Visual grid ({columns} columns):", "\t".repeat(depth));
            self.lines.push(heading.clone());
            context = super::nested(&context, &block.key, &heading).into();
            depth += 1;
        }
        // Share presentation facts across certified cells just as for
        // ordinary siblings. Each element's individual diff stays complete.
        let members: Vec<_> = block
            .children
            .iter()
            .filter_map(|row| self.plan.block(*row))
            .flat_map(|row| row.children.iter().copied())
            .collect();
        self.share_unavailable_actions(&members, depth);
        let mut groups = Vec::<Vec<(BlockId, &str)>>::new();
        let mut index = HashMap::new();
        for &key in &members {
            let Some(atom) = self.ordered_leaf(key) else {
                continue;
            };
            if self.local_control_role(atom.id) || atom.reference.parse::<u64>().is_err() {
                continue;
            }
            let identity = (
                atom.parent,
                self.plan.evidence[&atom.id].scope,
                &atom.role,
                &atom.states,
                atom.source_description,
            );
            let i = *index.entry(identity).or_insert_with(|| {
                groups.push(Vec::new());
                groups.len() - 1
            });
            groups[i].push((key, &atom.reference));
        }
        let mut short = HashSet::new();
        for group in groups.iter().filter(|g| g.len() >= 3) {
            let source = self
                .block(group[0].0)?
                .primary_ref
                .expect("atomic grid member");
            let prefix = self.atom_role(source)?;
            let refs = super::reference_set(group.iter().map(|(_, r)| *r))?;
            let heading = format!("Elements {refs} [{prefix}]");
            if heading.len() < (prefix.len() + 1) * group.len() {
                self.lines.push(format!("{}{heading}", "\t".repeat(depth)));
                short.extend(group.iter().map(|(key, _)| *key));
            }
        }
        let irregular_columns = block
            .children
            .iter()
            .filter_map(|&id| self.plan.block(id))
            .any(|row| !row.column_spans.is_empty() || row.column_slots.contains(&None));
        Grid {
            short,
            block,
            depth,
            context,
            next_row: 0,
            source_start: self.order.len(),
            row_ends: Vec::new(),
            numbered_rows: irregular_columns.then_some(0),
            matrix: Vec::new(),
            irregular: HashMap::new(),
            annotations: HashMap::new(),
        }
        .rows(self)
    }
}

#[cfg(test)]
mod tests {
    use super::numbered_row;

    #[test]
    fn irregular_rows_label_only_proven_positions_and_keep_spanning_members_once() {
        let mut number = 0;
        let span = [(Some(0), "17 caption [across columns 1–2]".to_owned())];
        assert_eq!(numbered_row(&span, true, &mut number), span[0].1);
        let cells = [
            (Some(0), "81 first".into()),
            (None, "43 other".into()),
            (Some(2), "52 third".into()),
        ];
        assert_eq!(
            numbered_row(&cells, false, &mut number),
            "Row 1: C1 81 first | (column unknown) 43 other | C3 52 third"
        );
        assert_eq!(
            numbered_row(&[(Some(1), "28 only".into())], false, &mut number),
            "Row 2: C2 28 only"
        );
    }
}
