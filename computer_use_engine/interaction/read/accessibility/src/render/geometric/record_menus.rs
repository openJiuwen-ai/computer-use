// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Combine a few adjacent, complete per-record declarations. The earlier
//! sharing pass owns all action decisions. This pass only changes where an
//! identical command is printed after ordering, notes and path shortening.

use super::{BlockId, Declaration, DeliveryBudget, HashMap, HashSet, NodeId, Result, Writer};
use crate::{
    geometric::role,
    render::atoms::{plain_menu, Action},
};

const MAX_RECORDS: usize = 4;
const MAX_RECEIVERS: usize = 32;
const MAX_LINES: usize = 6;

struct Record<'a> {
    owner: NodeId,
    parent: NodeId,
    refs: &'a [NodeId],
    first: usize,
    menu: &'a Action,
    shape: Vec<(&'a str, usize)>,
}

impl Record<'_> {
    fn follows(&self, previous: &Self, writer: &Writer<'_>) -> bool {
        self.parent == previous.parent
            && writer
                .options
                .sharing
                .is_some_and(|plan| plan.matching_record_menus.get(&self.owner) == Some(&previous.owner))
            && previous.first.checked_add(previous.refs.len()) == Some(self.first)
            && self.shape == previous.shape
    }
}

/// A menu on just the heading, or on a subset selected across a region
/// boundary, stays local. Match the complete native preorder, including
/// any zero-width prefix whose two sources were certified separately.
fn record<'a>(writer: &Writer<'a>, key: BlockId) -> Option<(&'a str, Record<'a>)> {
    let [statement] = writer.options.declarations.get(&key)?.as_slice() else {
        return None;
    };
    let [group] = writer.options.sharing?.by_block.get(&key)?.actions.as_slice() else {
        return None;
    };
    let [menu] = group.actions.as_slice() else { return None };
    let refs = group.refs.as_slice();
    let owner = writer.plan.block(key)?.primary_ref?;
    let parent = writer.projection.node(owner)?.parent?;
    if !plain_menu(menu) || !(3..=10).contains(&refs.len()) || refs.first() != Some(&owner) {
        return None;
    }
    let first: usize = writer.atoms.source_references.get(&owner)?.parse().ok()?;
    let mut pending = vec![owner];
    let mut shape = Vec::with_capacity(refs.len());
    for (offset, &id) in refs.iter().enumerate() {
        let node = writer.projection.node(id)?;
        let atom = writer.atoms.atoms.get(&id)?;
        if pending.pop() != Some(id)
            || atom.reference != first.checked_add(offset)?.to_string()
            || node.native_children.len() >= refs.len()
            || atom.slots.iter().any(|slot| {
                slot.has_preview()
                    || slot
                        .value
                        .as_str()
                        .is_some_and(|text| text.len() > 512 || text.contains(['\n', '\r', '\t']))
            })
        {
            return None;
        }
        pending.extend(node.native_children.iter().rev().copied());
        shape.push((role(node), node.native_children.len()));
    }
    pending.is_empty().then_some((
        &statement.text,
        Record {
            owner,
            parent,
            refs,
            first,
            menu,
            shape,
        },
    ))
}

fn depth(line: &str) -> usize {
    line.len() - line.trim_start_matches('\t').len()
}

impl Writer<'_> {
    pub(super) fn share_record_menus(&mut self, budget: &mut DeliveryBudget<'_>) -> Result<()> {
        let records = &self.plan.footprints.records;
        if records.len() < 3
            || self.projection.options.subtree.is_some()
            || self
                .options
                .sharing
                .is_none_or(|plan| plan.matching_record_menus.len() < 2)
        {
            return Ok(());
        }
        let mut matches = HashMap::new();
        for &(key, _) in records {
            budget.step()?;
            if let Some((declaration, row)) = record(self, key) {
                matches.insert(declaration, row);
            }
        }
        if matches.len() < 3 {
            return Ok(());
        }
        // Resolve only unique generated statements. User text looking like
        // a declaration must not be removed, moved or used as proof.
        let mut occurrences = HashSet::new();
        for line in &self.lines {
            budget.step()?;
            let body = line.trim_start_matches('\t');
            if body.starts_with("Elements ") && !occurrences.insert(body) {
                matches.remove(body);
            }
        }
        let mut edits = Vec::new();
        let mut start = 0;
        while start + 1 < self.lines.len() {
            budget.step()?;
            let level = depth(&self.lines[start]);
            let mut at = start;
            let mut previous = None;
            let mut members = Vec::new();
            let mut skip = Vec::new();
            let mut bytes = 0;
            while let Some((heading, declaration)) = self.lines.get(at).zip(self.lines.get(at + 1)) {
                let Some(row) = matches.get(declaration.trim_start_matches('\t')) else {
                    break;
                };
                if depth(heading) != level
                    || depth(declaration) != level + 1
                    || skip.len() == MAX_RECORDS
                    || members.len() + row.refs.len() > MAX_RECEIVERS
                    || previous.is_some_and(|p| !row.follows(p, self))
                    || !heading[level..]
                        .strip_prefix(&self.atoms.atoms[&row.owner].reference)
                        .is_some_and(|s| s.starts_with(' '))
                {
                    break;
                }
                let mut end = at + 2;
                while end - at <= MAX_LINES && self.lines.get(end).is_some_and(|line| depth(line) > level) {
                    end += 1;
                }
                if !(3..=MAX_LINES).contains(&(end - at)) {
                    break;
                }
                bytes += self.lines[at..end].iter().map(String::len).sum::<usize>();
                if bytes > 2048 {
                    break;
                }
                skip.push(at + 1);
                members.extend_from_slice(row.refs);
                at = end;
                previous = Some(row);
            }
            if let Some(last) = previous.filter(|_| skip.len() >= 3) {
                let declaration = Declaration::menu(self.atoms, &members, last.menu)?;
                if !occurrences.contains(declaration.text.as_str()) {
                    edits.push((start, format!("{}{}", "\t".repeat(level), declaration.text), skip));
                    self.local_declarations.push(declaration);
                }
            }
            start = at.max(start + 1);
        }
        if !edits.is_empty() {
            let mut edits = edits.into_iter().peekable();
            let mut skip = Vec::new().into_iter().peekable();
            let mut lines = Vec::with_capacity(self.lines.len());
            for (index, line) in self.lines.drain(..).enumerate() {
                budget.step()?;
                if let Some((_, header, omitted)) = edits.next_if(|(start, ..)| *start == index) {
                    lines.push(header);
                    skip = omitted.into_iter().peekable();
                }
                if skip.next_if_eq(&index).is_none() {
                    lines.push(line);
                }
            }
            self.lines = lines;
        }
        Ok(())
    }
}
