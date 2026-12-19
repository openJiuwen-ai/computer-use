// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Collect inline cells in source order before emitting their local grid or row.

use std::{
    collections::{HashMap, HashSet},
    rc::Rc,
};

use super::{compact_grid, Block, BlockId, Fields, LayoutContext, Result, TextError, Writer};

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
    formatted: HashMap<BlockId, Vec<String>>,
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
            Some(col) => format!("Column {}: {text}", col + 1),
            None => format!("(column unknown) {text}"),
        })
        .collect();
    format!("Row {number}: {}", cells.join(" | "))
}

impl<'a> Grid<'a> {
    /// Each line of a long grid row must make sense in a later one-cell
    /// update. Use the planned slots, never split a quoted caption on '|'.
    fn long_row(row: &GridRow, number: usize, numbered: Option<&str>) -> Option<Vec<String>> {
        if row.placed.len() < 2 || row.placed.iter().any(|(_, text)| text.is_empty()) {
            return None;
        }
        // Do not turn a keypad or a short values row into a column
        // listing because one member has an extra state or a longer hint.
        let limit = super::width::RECORD_COLUMNS;
        let mut width = (row.placed.len() - 1) * " | ".len();
        let mut long = 0;
        for (_, text) in &row.placed {
            let columns = super::width::width(text);
            width += columns;
            if columns > limit { long = 2; }
            else if columns > limit / 3 { long += 1; }
        }
        if long < 2 || numbered.map_or(width, super::width::width) <= limit { return None; }
        Some(row.placed.iter().map(|(slot, text)| match slot {
            Some(column) => format!("Row {number}, Column {}: {text}", column + 1),
            None => format!("Row {number} (column unknown): {text}"),
        }).collect())
    }

    // The role is already shared above this grid. Keep the field on each
    // physical row so a diff can stand on its own. An exceptional cell only
    // affects its row. Reading-order fragments keep the original local form.
    fn value_row(&self, row: &GridRow, writer: &Writer) -> Option<String> {
        if !writer.projection.options.compact || row.cells.len() < 3 || row.cells.len() != row.placed.len()
            || !row.trailing.is_empty() || !row.block.column_spans.is_empty()
        {
            return None;
        }
        let mut line = String::from("Values: ");
        for (i, (&key, (slot, cell))) in row.block.children.iter().zip(&row.placed).enumerate() {
            if *slot != Some(i) || !self.short.contains(&key) {
                return None;
            }
            let atom = writer.ordered_leaf(key)?;
            let [value] = atom.slots.as_slice() else { return None };
            if writer.projection.node(atom.id)?.text("role") != Some("staticText")
                || value.key != "value" || value.label != Some("Value")
                || !writer.full_item_text(atom.id, value)
            {
                return None;
            }
            // Removing only an existing label saves space even for escaped
            // separators. Never interpret a caption, state or action as data.
            let literal = cell.strip_prefix(&atom.reference)?.strip_prefix(" Value: ")?;
            if !literal.starts_with('"') || literal != super::super::quoted(value.value.as_str()?) {
                return None;
            }
            if i != 0 { line.push_str(" | "); }
            line.push_str(&atom.reference);
            line.push(' ');
            line.push_str(literal);
        }
        Some(line)
    }

    fn save_row(&mut self, row: GridRow<'a>, writer: &mut Writer) {
        if writer.flow.enabled { self.row_ends.push(writer.order.len()); }
        let numbered = self.numbered_rows.as_mut().map(|number| {
            numbered_row(&row.placed, !row.block.column_spans.is_empty(), number)
        });
        let number = self.numbered_rows.unwrap_or(self.next_row);
        let lines = writer.projection.options.compact.then(|| Self::long_row(&row, number, numbered.as_deref())).flatten();
        if let Some(lines) = lines {
            self.formatted.insert(row.id, lines);
        } else if let Some(line) = numbered {
            self.formatted.insert(row.id, vec![line]);
        } else if let Some(line) = self.value_row(&row, writer) {
            self.formatted.insert(row.id, vec![line]);
        } else if let Some((line, controls)) = writer.key_row(&row) {
            self.formatted.insert(row.id, vec![line.clone()]);
            writer.record_fields.push((line, controls));
        } else {
            // Never assign a column to a spanning or displaced source.
            // A later edit or padding also cancels the exact row match.
            if row.trailing.is_empty() && row.block.column_spans.is_empty()
                && row.placed.iter().enumerate().all(|(i, (slot, _))| *slot == Some(i))
            {
                if let Some(controls) = writer.independent_controls(row.block, &row.cells) {
                    writer.record_fields.push((row.cells.join(" | "), controls));
                }
            }
            self.matrix.push(row.cells);
        }
        self.annotations.insert(row.id, row.trailing);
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
        let indent = "\t".repeat(self.depth);
        let mut ordinary = compact_grid(
            &self.matrix, &self.block.column_alignments, &indent, &mut writer.comparison_keys,
        )?.into_iter();
        for (i, id) in self.block.children.iter().enumerate() {
            let start = writer.lines.len();
            if let Some(lines) = self.formatted.remove(id) {
                writer.lines.extend(lines.into_iter().map(|line| format!("{indent}{line}")));
            } else {
                let row = ordinary.next().ok_or(TextError::Invalid("geometric grid row"))?;
                writer.lines.push(format!("{indent}{row}"));
            }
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
    fn key_row(&self, row: &GridRow) -> Option<(String, super::RecordContext)> {
        if !row.trailing.is_empty() || !row.block.column_spans.is_empty() || !self.has_key_face(row.block) {
            return None;
        }
        // A shorter last row can start under the second column. Printing
        // a leading separator looks like an empty command. State only the
        // confirmed positions and keep them attached to the correct key.
        let sparse;
        let cells = if row.placed.len() == row.cells.len() {
            &row.cells
        } else {
            sparse = row.placed.iter().map(|(column, text)| Some(format!("Column {}: {text}", column.as_ref()? + 1)))
                .collect::<Option<Vec<_>>>()?;
            &sparse
        };
        let controls = self.independent_controls(row.block, cells)?;
        Some((cells.join(" | "), controls))
    }

    fn has_key_face(&self, block: &Block) -> bool {
        block.children.iter().any(|&key| self.plan.block(key).is_some_and(|c| c.layout == "control-unit"))
    }

    fn single_control(&self, key: BlockId) -> Option<&'a super::Atom> {
        if let Some(atom) = self.ordered_leaf(key) { return Some(atom); }
        let block = self.plan.block(key)?;
        if block.layout != "control-unit" { return None; }
        let field = self.options.fields?.get(key)?;
        if field.members.iter().any(|member| !matches!(member.mode,
            super::MemberMode::DisplayText | super::MemberMode::RepeatedCaption | super::MemberMode::Decoration
        )) { return None; }
        self.atoms.atoms.get(&field.target)
    }

    // A row tells us which independent commands are adjacent. It does not
    // require the reader to match several long action lists to labels on
    // the same line. Keep the original order and the same indent. Grids,
    // mixed label/field rows and cells with their own notes stay together.
    fn separate_choices(&self, block: &Block, cells: &[String]) -> bool {
        if !self.projection.options.compact || block.layout != "visual-row" || cells.len() < 2
            || block.children.len() != cells.len()
        { return false; }
        if self.has_key_face(block) {
            return cells.iter().map(|cell| super::width::width(cell)).sum::<usize>() + (cells.len() - 1) * 3
                > super::width::RECORD_COLUMNS || block.children.iter().any(|&key| self.single_control(key).is_none());
        }
        let mut choices = true;
        let mut menus = true;
        for &key in &block.children {
            let Some(child) = self.plan.block(key) else { return false };
            let Some(id) = child.primary_ref else { return false };
            if child.layout != "tree" || child.source_refs != [id] || !child.children.is_empty() { return false; }
            choices &= self.atoms.demand.radio_choices.contains(&id);
            menus &= self.projection.node(id).is_some_and(|node|
                matches!(super::super::lines::role(node), "popUpButton" | "menuButton"));
            if !choices && !menus { return false; }
        }
        cells.iter().map(|cell| super::width::width(cell)).sum::<usize>()
            + (cells.len() - 1) * " | ".len() > super::width::RECORD_COLUMNS
    }

    fn independent_controls(&self, block: &Block, cells: &[String]) -> Option<super::RecordContext> {
        if !self.projection.options.compact || block.layout != "visual-row" || cells.len() < 2
            || block.children.len() != cells.len()
            || cells.len() < 8 && !self.has_key_face(block) && !block.children.iter().any(|&key| self.plan.block(key)
                .and_then(|b| b.primary_ref).is_some_and(|id| self.atoms.demand.incidental_empty_values.contains(&id)))
        {
            return None;
        }
        // Offsets come from joining generated fields. A literal separator
        // inside a caption never creates an extra cell.
        let mut spans = Vec::with_capacity(cells.len());
        let mut start = 0;
        for (&key, cell) in block.children.iter().zip(cells) {
            let item = self.single_control(key)?;
            if !self.local_control_role(item.id) { return None; }
            let end = start + cell.len();
            spans.push((item.reference.clone(), start..end));
            start = end + " | ".len();
        }
        Some(super::RecordContext::Controls(super::super::ControlRow { cells: spans }))
    }

    pub(super) fn write_visual_row(
        &mut self,
        block: &'a Block,
        depth: usize,
        context: LayoutContext,
        mut cells: Vec<String>,
        mut trailing: Vec<String>,
    ) -> Result<()> {
        let Some(&child) = block.children.get(cells.len()) else {
            cells.retain(|cell| !cell.is_empty());
            if trailing.is_empty() && self.separate_choices(block, &cells) {
                let indent = "\t".repeat(depth);
                self.lines.extend(cells.into_iter().map(|cell| format!("{indent}{cell}")));
                return Ok(());
            }
            if !cells.is_empty() {
                let row = cells.join(" | ");
                if trailing.is_empty() {
                    if let Some(controls) = self.independent_controls(block, &cells) {
                        self.record_fields.push((row.clone(), controls));
                    }
                }
                self.lines.push(format!("{}{row}", "\t".repeat(depth)));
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
                cells.push(main);
                trailing.extend(rest);
                writer.write_visual_row(block, depth, context, cells, trailing)
            },
        );
        Ok(())
    }

    // A visible grid header travels with each changed row. Scope the
    // capability to exact controls, keeping their role and other state local.
    fn grid_heading(&mut self, members: &[BlockId], columns: usize) -> Result<String> {
        let title = format!("Visual grid ({columns} columns):");
        if !self.atoms.captured_details { return Ok(title); }
        let fields: Vec<_> = members.iter().filter_map(|&key| {
            let atom = self.ordered_leaf(key)?;
            let state = atom.states.iter().position(|label| label == "text-input")?;
            let field = self.projection.node(atom.id)?;
            let parent = self.projection.node(atom.parent?)?;
            if field.text("role") != Some("textField") || parent.text("role") != Some("table")
                || parent.scope != field.scope || atom.reference.parse::<u64>().is_err()
            {
                return None;
            }
            Some((atom.id, state))
        }).collect();
        if fields.len() < 3 { return Ok(title); }
        let ids = fields.iter().map(|&(id, _)| id).collect::<Vec<_>>();
        let header = super::Declaration::new(self.atoms, &ids, "text-input", |refs| {
            format!("Visual grid ({columns} columns, text-input [elements {refs}]):")
        })?;
        if header.text.len() >= title.len() + fields.len() * "text-input".len() {
            return Ok(title);
        }
        self.shared_state_indices.extend(fields);
        let line = header.text.clone();
        self.local_declarations.push(header);
        Ok(line)
    }

    pub(super) fn write_grid(
        &mut self,
        id: BlockId,
        block: &'a Block,
        mut depth: usize,
        mut context: LayoutContext,
    ) -> Result<()> {
        // Share presentation facts across certified cells just as for
        // ordinary siblings. Each element's individual diff stays complete.
        let members: Vec<_> = block
            .children
            .iter()
            .filter_map(|row| self.plan.block(*row))
            .flat_map(|row| row.children.iter().copied())
            .collect();
        if let Some(&columns) = self.options.grid_columns.get(&id) {
            let heading = format!("{}{}", "\t".repeat(depth), self.grid_heading(&members, columns)?);
            self.lines.push(heading.clone());
            context = super::nested(&context, &block.key, &heading).into();
            depth += 1;
        }
        self.declare_sibling_reports(&members, depth);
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
            let prefix = self.shared_role(source)?;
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
            formatted: HashMap::new(),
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
            "Row 1: Column 1: 81 first | (column unknown) 43 other | Column 3: 52 third"
        );
        assert_eq!(
            numbered_row(&[(Some(1), "28 only".into())], false, &mut number),
            "Row 2: Column 2: 28 only"
        );
    }
}
