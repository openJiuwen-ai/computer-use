// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Local summaries of passive offscreen parts. Never identify a cell
//! from a missing rectangle or merge a receiver with its neighbour.

use super::{coverage_lines, width, Block, Context, NodeId, Result, Writer};
use crate::geometric::ParentReport;

impl Writer<'_> {
    fn offscreen_line(&self, id: NodeId) -> Option<String> {
        if !self.atoms.demand.offscreen_parts.contains(&id)
            || self.options.notes_only.contains(&id)
            || self.reading_endpoints.contains(&id)
        {
            return None;
        }
        let atom = self.atoms.atoms.get(&id)?;
        let key = self.plan.ref_locations.get(&id)?;
        if !atom.actions.is_empty()
            || atom.actions_unavailable
            || !atom.declarations.is_empty()
            || atom.coverage.partial()
            || atom.coverage.observation_only
            || !coverage_lines(atom).is_empty()
            || self.options.declarations.contains_key(key)
            || self.group_parents.contains(key)
            || self.style(id).outside_window
            || atom.reference.parse::<u64>().is_err()
        {
            return None;
        }
        let lines = self.atom_lines(id, false, true, None).ok()?;
        let [line] = lines.as_slice() else {
            return None;
        };
        line.strip_prefix(&atom.reference)?.strip_prefix(' ').map(str::to_owned)
    }

    fn fixed_pair(&self, block: &Block) -> Option<([NodeId; 2], String)> {
        if self.atoms.demand.fixed_ranges.is_empty()
            || !self.atoms.captured_details
            || block.layout != "tree"
            || !self.projection.options.compact
        {
            return None;
        }
        let &[first, last] = block.children.as_slice() else {
            return None;
        };
        let member = |key| {
            let child = self.plan.block(key)?;
            let id = child.primary_ref?;
            (child.layout == "tree"
                && child.source_refs == [id]
                && child.children.is_empty()
                && self.atoms.demand.fixed_ranges.contains(&id))
            .then_some(id)
        };
        let ids = [member(first)?, member(last)?];
        let parent = match self.plan.native.parent_reports.get(&ids[0])? {
            ParentReport::Confirmed(parent) => *parent,
            _ => return None,
        };
        if !matches!(self.plan.native.parent_reports.get(&ids[1]), Some(ParentReport::Confirmed(p)) if *p == parent)
            || self.projection.node(parent)?.native_children != ids
        {
            return None;
        }
        let left = self.atoms.atoms.get(&ids[0])?;
        let right = self.atoms.atoms.get(&ids[1])?;
        let report = self.offscreen_line(ids[0])?;
        if report != self.offscreen_line(ids[1])? {
            return None;
        }
        Some((
            ids,
            format!("Elements {}, {}: {report}", left.reference, right.reference),
        ))
    }

    pub(super) fn write_fixed_pair(&mut self, block: &Block, depth: usize, context: &Context) -> Result<bool> {
        let Some((ids, line)) = self.fixed_pair(block) else {
            return Ok(false);
        };
        for id in ids {
            self.remember(id, depth, context, None)?;
        }
        self.lines.push(format!("{}{line}", "\t".repeat(depth)));
        Ok(true)
    }

    /// Only row extras, never the record's cells. A passive heading may
    /// have its own children. Keep the two levels and every reference.
    pub(super) fn offscreen_extras(&self, owner: NodeId, members: &[(NodeId, usize)]) -> Option<String> {
        if members.len() < 2 || !self.projection.options.compact || !self.atoms.captured_details {
            return None;
        }
        let mut parts = Vec::new();
        let mut remaining = members;
        let part = |id, parent| {
            let source = self.projection.node(id)?;
            if source.parent != Some(parent)
                || !matches!(self.plan.native.parent_reports.get(&id),
                Some(ParentReport::Confirmed(p)) if *p == parent)
            {
                return None;
            }
            let atom = self.atoms.atoms.get(&id)?;
            let role = atom.rendered_role();
            if self.offscreen_line(id)? != format!("{role} Offscreen: true") {
                return None;
            }
            Some((atom.reference.as_str(), role))
        };
        while let Some((&(id, 1), rest)) = remaining.split_first() {
            let (reference, role) = part(id, owner)?;
            let mut group = format!("{reference} {role}");
            let count = rest.iter().take_while(|(_, depth)| *depth == 2).count();
            let (children, tail) = rest.split_at(count);
            if self
                .projection
                .node(id)?
                .native_children
                .iter()
                .copied()
                .ne(children.iter().map(|&(child, _)| child))
            {
                return None;
            }
            if !children.is_empty() {
                let mut refs = Vec::with_capacity(children.len());
                let mut kind = None;
                for &(child, _) in children {
                    let (number, role) = part(child, id)?;
                    if !self.projection.node(child)?.native_children.is_empty()
                        || *kind.get_or_insert(role.clone()) != role
                    {
                        return None;
                    }
                    refs.push(number);
                }
                group.push_str(&format!(" [children: {} {}]", refs.join(", "), kind?));
            }
            remaining = tail;
            parts.push(group);
        }
        let line = format!("Offscreen elements: {}", parts.join(" | "));
        (remaining.is_empty() && width::width(&line) <= width::RECORD_COLUMNS).then_some(line)
    }
}
