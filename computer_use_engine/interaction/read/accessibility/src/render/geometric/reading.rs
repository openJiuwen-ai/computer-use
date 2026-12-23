// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Apply confirmed precedence to the text the writer actually emitted. A span
//! carries both inventories so packed rows move with their original formatting.
use std::collections::{HashMap, HashSet};
use std::ops::Range;

use super::{BlockId, NodeId, Result, Writer};
use crate::geometric::order;

#[derive(Clone, Debug, PartialEq, Eq)]
pub(super) struct Span {
    nodes: Range<usize>,
    lines: Range<usize>,
    expanded: bool,
}

impl Span {
    fn new(nodes: Range<usize>, lines: Range<usize>) -> Self {
        Self {
            nodes,
            lines,
            expanded: false,
        }
    }
}

struct GridCell {
    owner: BlockId,
    row: usize,
    column: usize,
    text: String,
}

#[derive(Default)]
pub(super) struct Trace {
    pub enabled: bool,
    spans: Vec<Span>,
    pub predecessors: HashMap<String, Option<String>>,
    cell_labels: HashMap<NodeId, String>,
    grid_cells: HashMap<NodeId, GridCell>,
}

impl Trace {
    pub fn record(&mut self, nodes: Range<usize>, lines: Range<usize>) {
        if self.enabled && !nodes.is_empty() && !lines.is_empty() {
            self.spans.push(Span::new(nodes, lines));
        }
    }

    // A template can consume temporary child lines, or insert declarations.
    // Only independently printable spans may be moved by the final pass.
    pub fn edit(&mut self, old: Range<usize>, added: usize) {
        if !self.enabled {
            return;
        }
        self.spans.retain_mut(|span| {
            if span.lines.end <= old.start {
                return true;
            }
            if span.lines.start >= old.end {
                span.lines =
                    span.lines.start - old.len() + added..span.lines.end - old.len() + added;
                return true;
            }
            false
        });
    }

    pub fn cell(&mut self, id: NodeId, row: usize, heading: &str) {
        if self.enabled {
            self.cell_labels.insert(id, format!("Row {row}, {heading}"));
        }
    }

    // Only the grid writer knows whether this cell has a self-contained inline spelling.
    pub fn inline_cell(
        &mut self,
        id: NodeId,
        owner: BlockId,
        row: usize,
        column: usize,
        text: &str,
    ) {
        self.grid_cells.insert(
            id,
            GridCell {
                owner,
                row,
                column,
                text: text.to_owned(),
            },
        );
    }

    fn split(&self, parent: &Span) -> Vec<Span> {
        let mut children = Vec::new();
        let (mut node, mut line) = (parent.nodes.start, parent.lines.start);
        let first = self
            .spans
            .partition_point(|s| s.nodes.start < parent.nodes.start);
        for s in self.spans[first..]
            .iter()
            .take_while(|s| s.nodes.start < parent.nodes.end)
        {
            if s.nodes.start < node
                || s.nodes.end > parent.nodes.end
                || s.nodes == parent.nodes
                || s.lines.start < line
                || s.lines.end > parent.lines.end
            {
                continue;
            }
            if node < s.nodes.start {
                children.push(Span::new(node..s.nodes.start, line..s.lines.start));
            }
            children.push(s.clone());
            node = s.nodes.end;
            line = s.lines.end;
        }
        if children.is_empty() {
            return parent
                .nodes
                .clone()
                .map(|i| Span {
                    nodes: i..i + 1,
                    lines: if i == parent.nodes.start {
                        parent.lines.clone()
                    } else {
                        parent.lines.end..parent.lines.end
                    },
                    expanded: true,
                })
                .collect();
        }
        if node < parent.nodes.end {
            children.push(Span::new(node..parent.nodes.end, line..parent.lines.end));
        }
        children
    }

    fn print_order(keys: &[usize], edges: &[(usize, usize)]) -> Option<Vec<usize>> {
        let topological = order::stable_order(keys, edges)?;
        let mut priority = keys.to_vec();
        let mut incoming = vec![Vec::new(); keys.len()];
        for &(a, b) in edges {
            incoming[b].push(a);
        }
        for &b in topological.iter().rev() {
            for &a in &incoming[b] {
                priority[a] = priority[a].min(priority[b]);
            }
        }
        let mut preferred = keys.to_vec();
        preferred.sort_unstable_by_key(|&k| (priority[k], k));
        order::stable_order(&preferred, edges)
    }

    fn arrange(
        &mut self,
        count: usize,
        lines: usize,
        edges: &[(usize, usize)],
        budget: &mut super::DeliveryBudget<'_>,
    ) -> Result<(Vec<Span>, Vec<usize>)> {
        self.spans.sort_by_key(|s| {
            (
                s.nodes.start,
                std::cmp::Reverse(s.nodes.end),
                s.lines.start,
                std::cmp::Reverse(s.lines.end),
            )
        });
        self.spans.dedup();
        let mut parts = vec![Span::new(0..count, 0..lines)];
        loop {
            let keys: Vec<_> = (0..parts.len()).collect();
            let mut owner = vec![0; count];
            for (part, key) in parts.iter().zip(&keys) {
                owner[part.nodes.clone()].fill(*key);
            }
            let mut split = HashSet::new();
            let mut projected = Vec::new();
            for &(a, b) in edges {
                budget.step()?;
                let (x, y) = (owner[a], owner[b]);
                if x != y {
                    projected.push((x, y));
                } else if a > b {
                    split.insert(x);
                }
            }
            if split.is_empty() {
                if let Some(order) = Self::print_order(&keys, &projected) {
                    return Ok((parts, order));
                }
                // Contracting two geometrical rows can introduce a cycle even
                // when the actual reading relation is acyclic. Open only those rows.
                let (component, members) = order::components(&keys, &projected);
                let mut endpoints: HashMap<usize, HashSet<usize>> = HashMap::new();
                for &(a, b) in edges {
                    let (x, y) = (owner[a], owner[b]);
                    if x != y && component[&x] == component[&y] {
                        endpoints.entry(x).or_default().insert(a);
                        endpoints.entry(y).or_default().insert(b);
                    }
                }
                for group in members.iter().filter(|group| group.len() > 1) {
                    let candidate = group
                        .iter()
                        .map(|&i| keys[i])
                        .filter(|key| endpoints.get(key).is_some_and(|ends| ends.len() > 1))
                        .min_by_key(|key| (parts[*key].nodes.len(), *key));
                    if let Some(key) = candidate {
                        split.insert(key);
                    }
                }
            }
            debug_assert!(!split.is_empty());
            parts = parts
                .into_iter()
                .enumerate()
                .flat_map(|(index, part)| {
                    if split.contains(&index) {
                        self.split(&part)
                    } else {
                        vec![part]
                    }
                })
                .collect();
        }
    }
}

// When precedence interleaves two native containers, ordinary indentation
// alone would attach the returning fragment to the last printed container.
fn continuation<'a>(
    first: usize,
    preceding: Option<usize>,
    parents: &[Option<usize>],
    nodes: &'a [super::RenderedNode],
) -> Option<&'a str> {
    if preceding.and_then(|i| i.checked_add(1)) == Some(first) {
        return None;
    }
    let parent = parents[first]?;
    let mut last = preceding;
    for _ in 0..nodes.len() {
        let Some(index) = last else { break };
        if index == parent {
            return None;
        }
        last = parents[index];
    }
    Some(&nodes[parent].reference)
}

impl Writer<'_> {
    fn reading_hidden(&self) -> HashSet<NodeId> {
        let mut hidden = self.options.notes_only.clone();
        if let Some(groups) = self.options.groups {
            for group in &groups.groups {
                hidden.extend(group.projected_refs.iter().copied());
            }
        }
        hidden
    }

    pub(super) fn reading_constraints(&self) -> Vec<(usize, usize)> {
        if self.plan.native.reading_edges.is_empty() {
            return Vec::new();
        }
        let hidden = self.reading_hidden();
        let positions: HashMap<_, _> = self
            .order
            .iter()
            .enumerate()
            .filter(|(_, id)| !hidden.contains(*id))
            .map(|(i, &id)| (id, i))
            .collect();
        let mut edges: Vec<_> = self
            .plan
            .native.reading_edges
            .iter()
            .filter_map(|(a, b)| Some((*positions.get(a)?, *positions.get(b)?)))
            .collect();
        if edges.iter().all(|(a, b)| a <= b) {
            return Vec::new();
        }
        edges.sort_unstable();
        edges.dedup();
        let keys: Vec<_> = (0..self.order.len()).collect();
        let edges = order::resolve_cycles(&keys, &edges);
        if edges.iter().all(|(a, b)| a <= b) {
            Vec::new()
        } else {
            edges
        }
    }

    pub(super) fn finish_reading_order(
        &mut self,
        edges: &[(usize, usize)],
        budget: &mut super::DeliveryBudget<'_>,
    ) -> Result<()> {
        let keys = &self.order;
        let hidden = self.reading_hidden();
        let (parts, order) = self
            .flow
            .arrange(keys.len(), self.lines.len(), edges, budget)?;
        let mut text = Vec::new();
        let mut ids = Vec::with_capacity(keys.len());
        let by_ref: HashMap<_, _> = self
            .nodes
            .iter()
            .enumerate()
            .map(|(i, n)| (n.reference.as_str(), i))
            .collect();
        let parents: Vec<_> = self
            .nodes
            .iter()
            .map(|n| n.parent.as_deref().and_then(|p| by_ref.get(p)).copied())
            .collect();
        let mut cursor = 0;
        let mut preceding_cell = None;
        for (slot, key) in parts.iter().zip(order) {
            budget.step()?;
            text.extend_from_slice(&self.lines[cursor..slot.lines.start]);
            let part = &parts[key];
            if let Some(parent) =
                continuation(part.nodes.start, ids.last().copied(), &parents, &self.nodes)
            {
                let indent = "\t".repeat(self.nodes[part.nodes.start].depth.saturating_sub(1));
                text.push(format!("{indent}Within element {parent}:"));
            }
            let previous = preceding_cell.take();
            if part.expanded {
                let i = part.nodes.start;
                let id = self.order[i];
                if !hidden.contains(&id) {
                    let node = &self.nodes[i];
                    if let Some(cell) = self.flow.grid_cells.get(&id) {
                        let fragment = format!("Column {}: {}", cell.column + 1, cell.text);
                        if previous == Some((cell.owner, cell.column, text.len())) {
                            let row = text.last_mut().expect("preceding inline cell");
                            row.push_str(" | ");
                            row.push_str(&fragment);
                        } else {
                            text.push(format!(
                                "{}Row {}: {fragment}",
                                "\t".repeat(node.depth),
                                cell.row
                            ));
                        }
                        preceding_cell = Some((cell.owner, cell.column + 1, text.len()));
                    } else {
                        let mut content = self.atom_lines(id, false, true, None)?;
                        if let Some(label) = self.flow.cell_labels.get(&id) {
                            content[0] = format!("{label} = {}", content[0]);
                        }
                        super::append_padded(&mut text, node.depth, content);
                        text.extend(node.hints.iter().cloned());
                    }
                }
            } else {
                text.extend_from_slice(&self.lines[part.lines.clone()]);
            }
            ids.extend(part.nodes.clone());
            cursor = slot.lines.end;
        }
        text.extend_from_slice(&self.lines[cursor..]);
        for (position, &index) in ids.iter().enumerate() {
            let after = position.checked_sub(1).map(|i| ids[i]);
            if after != index.checked_sub(1) {
                self.flow.predecessors.insert(
                    self.nodes[index].reference.clone(),
                    after.map(|i| self.nodes[i].reference.clone()),
                );
            }
        }
        self.lines = text;
        self.order = ids.iter().map(|&i| self.order[i]).collect();
        let mut nodes: Vec<_> = self.nodes.drain(..).map(Some).collect();
        self.nodes = ids
            .iter()
            .map(|&i| nodes[i].take().expect("disjoint rendering spans"))
            .collect();
        Ok(())
    }
}
