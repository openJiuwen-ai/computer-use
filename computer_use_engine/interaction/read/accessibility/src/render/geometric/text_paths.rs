// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Keep a retained unary container with its own visible text. The visual
//! frontier may have moved that container to the end of the same block.
use crate::geometric::ParentReport;
use crate::value::Value;

use super::super::atoms::Placement;
use super::{
    atom_lines, coverage_lines, width, Atom, Block, BlockId, Fields, HashMap, HashSet,
    LayoutContext, NodeId, Result, Writer,
};

struct TextPath {
    ids: Vec<NodeId>,
    line: Option<String>,
    disabled_parent: bool,
}

impl<'a> Writer<'a> {
    fn path_atom(&self, id: NodeId) -> Option<&'a Atom> {
        let key = self.plan.source_block(id)?;
        let block = self.plan.block(key)?;
        let evidence = self.plan.evidence.get(&id)?;
        let atom = self.atoms.atoms.get(&id)?;
        let style = self.style(id);
        if !matches!(block.kind, "tree" | "content") || block.visual_unit
            || block.primary_ref != Some(id) || block.source_refs != [id]
            || evidence.boundary || evidence.incomplete || evidence.hidden
            || self.group_parents.contains(&key)
            || self.options.notes_only.contains(&id) || self.options.declarations.contains_key(&key)
            || !atom.declarations.is_empty() || atom.coverage.unexpanded_menu || !coverage_lines(atom).is_empty()
            || style.toggle.is_some() || style.outside_window || !style.visual_row.is_empty()
            || self.reading_endpoints.contains(&id)
        {
            return None;
        }
        Some(atom)
    }

    // Use a confirmed local menu only to keep the native parent and its text
    // together. Each target keeps its own states and action catalogue.
    fn has_menu(&self, atom: &Atom) -> bool {
        let [command] = atom.actions.as_slice() else { return false };
        let style = self.style(atom.id);
        self.atoms.captured_details && command.source == atom.id && command.reference == atom.reference
            && !atom.actions_unavailable && !command.ambiguous
            && command.name == "AXShowMenu" && command.record.text("kind") == Some("show_menu")
            && !command.record.false_flag("available") && command.record.seq("target").is_empty()
            && !style.note_actions.contains(&command.catalogue_index)
    }

    fn has_local_menu(&self, atom: &Atom) -> bool {
        self.has_menu(atom) && self.style(atom.id).omit_actions.is_empty()
    }

    fn text_path(&self, owner: NodeId, key: BlockId, retained: &HashSet<BlockId>) -> Option<TextPath> {
        let head = self.plan.block(key)?;
        if head.layout != "tree" { return None; }
        let leaf = match head.children.as_slice() {
            [] if !retained.is_empty() => key,
            [child] if head.kind == "tree" => *child,
            _ => return None,
        };
        let text = self.ordered_leaf(leaf)?;
        let node = self.projection.node(text.id)?;
        if node.text("role") != Some("staticText") || !node.native_children.is_empty() { return None; }
        let mut fields = text.slots.iter().filter(|s| matches!(s.key.as_str(), "value" | "name" | "description"));
        let slot = fields.next()?;
        let marker = matches!(slot.key.as_str(), "name" | "value")
            && slot.placement != Placement::Block && slot.value.as_str() == Some("\u{200b}");
        // A deferred click is a capability of this leaf, not a second
        // caption. Keep its original parent and print the leaf separately.
        let with_click = text.slots.len() == 2 && text.slots.iter().any(|s| s.key == "clickState");
        if fields.next().is_some() || !marker && text.slots.len() != 1 && !with_click
            || !self.full_item_text(text.id, slot) || self.path_atom(text.id).is_none()
        {
            return None;
        }
        // Walk only confirmed, complete direct links. Never reach across a
        // different row or region to retrieve a detached ancestor.
        let mut child = text.id;
        let mut groups = Vec::new();
        loop {
            let ParentReport::Confirmed(parent) = *self.plan.native.parent_reports.get(&child)? else { return None };
            if self.plan.projected_parents.get(&child) != Some(&parent) { return None; }
            if parent == owner { break; }
            let source = self.plan.source_block(parent)?;
            if source != key && !retained.contains(&source) { return None; }
            let group = self.projection.node(parent)?;
            let atom = self.path_atom(parent)?;
            if group.text("role") != Some("group") || group.native_children != [child] || group.children != [child]
                || group.scope != node.scope || !marker && !atom.slots.is_empty()
            {
                return None;
            }
            groups.push(atom);
            child = parent;
        }
        let detached = key == leaf;
        if groups.is_empty() || !detached && head.primary_ref != Some(groups[0].id) { return None; }
        let disabled_parent = detached && groups.len() == 1 && groups[0].slots.is_empty()
            && (text.slots.len() == 1 || with_click)
            && self.disabled_text_source(groups[0]) && !self.has_local_menu(text);
        if with_click && !marker && !disabled_parent { return None; }
        // As in inline_marker, keep a zero-width marker visible beside
        // its owner even when the controls' own fields fill the line.
        let line = self.inline_path(&groups, text, marker, disabled_parent)
            .filter(|s| marker || width::width(s) <= width::RECORD_COLUMNS);
        // A long label or a command exception still belongs under its
        // own parent. A shared command changes its spelling, not this edge.
        if line.is_none() && !disabled_parent && (groups.len() != 1 || !detached
            || [groups[0], text].iter().all(|a| !self.has_menu(a)))
        {
            return None;
        }
        let ids = groups.iter().rev().map(|a| a.id).chain([text.id]).collect();
        Some(TextPath { ids, line, disabled_parent })
    }

    fn disabled_text_source(&self, atom: &Atom) -> bool {
        // Like indexed leaves, allow the routine scroll command deferred
        // to details. Never infer an empty catalogue from a compact atom.
        atom.states == ["disabled"] && atom.actions.is_empty() && !atom.actions_unavailable
            && self.projection.node(atom.id).and_then(|node| node.native_fields.value("actions")?.as_seq())
                .is_some_and(|actions| actions.iter().all(|action| action.text("kind") == Some("scroll_into_view")))
    }

    fn inline_path(&self, groups: &[&Atom], text: &Atom, marker: bool, disabled_parent: bool) -> Option<String> {
        if let [group] = groups {
            let disabled = disabled_parent && self.disabled_text_source(text);
            let menus = group.slots.is_empty() && text.slots.len() == 1
                && group.states == text.states && (text.states.is_empty() || text.states == ["collapsed"])
                // A declaration changes where the command is printed, not
                // the proven parent-to-child association or its reading order.
                && self.has_menu(group) && self.has_menu(text);
            let (mut line, lines) = if disabled {
                let mut style = self.style(text.id);
                style.omit_states = true;
                (format!("{} {}", group.reference, group.rendered_role()), atom_lines(text, &style, self.atoms, None).ok()?)
            } else if marker || menus {
                let lines = self.atom_lines(group.id, false, true, None).ok()?;
                let [parent] = lines.as_slice() else { return None };
                (parent.clone(), self.atom_lines(text.id, false, true, None).ok()?)
            } else {
                return None;
            };
            let [value] = lines.as_slice() else { return None };
            if marker {
                // Keep the existing bracketed marker on its real parent. A
                // literal "U+200B" stays ordinary text after the > separator.
                line.push_str(&format!(" [{}]", Self::visible_marker(value)?));
            } else {
                line.push_str(&format!(" > {value}"));
            }
            if disabled { line.push_str(", both disabled"); }
            Some(line)
        } else {
            if marker { return None; }
            let first = groups.first()?;
            if groups.iter().any(|atom| atom.role != first.role || atom.source_description != first.source_description
                || !self.disabled_text_source(atom))
            {
                return None;
            }
            let refs = groups.iter().rev().map(|group| group.reference.as_str()).collect::<Vec<_>>();
            let lines = self.atom_lines(text.id, false, true, None).ok()?;
            let [value] = lines.as_slice() else { return None };
            Some(format!("{} {} (all disabled) > {value}", refs.join(" > "), first.rendered_role()))
        }
    }

    fn text_paths(&self, block: &Block) -> HashMap<BlockId, Option<TextPath>> {
        let mut paths = HashMap::new();
        let Some(owner) = block.primary_ref else { return paths };
        let children = block.children.as_slice();
        if !self.projection.options.compact || block.layout != "tree" || children.is_empty() { return paths; }
        let detached = |key| self.plan.block(key).is_some_and(|b| b.layout == "source-only");
        let tail = children.iter().rev().take_while(|&&key| detached(key)).count();
        // A sole menu pair has the same spelling whether the frontier
        // retained its parent separately or the text stayed nested.
        if tail == 0 && !self.atoms.captured_details { return paths; }
        let (heads, sources) = children.split_at(children.len() - tail);
        let retained = sources.iter().copied().collect();
        // An exception stays under its own parent next to an inline pair.
        // One such pair must not break role sharing throughout a long block.
        let paired = |path: &Option<TextPath>| path.as_ref().is_some_and(|p| p.disabled_parent && p.line.is_some());
        let mut candidates = heads.iter().map(|&head| (head, self.text_path(owner, head, &retained))).peekable();
        let mut previous = false;
        while let Some((head, path)) = candidates.next() {
            let follows_pair = previous;
            previous = paired(&path);
            let Some(path) = path else { continue };
            if path.disabled_parent && path.line.is_none() && !follows_pair
                && !candidates.peek().is_some_and(|(_, next)| paired(next))
            {
                continue;
            }
            for id in &path.ids {
                let key = self.plan.source_block(*id).expect("known native text path");
                if retained.contains(&key) { paths.insert(key, None); }
            }
            paths.insert(head, Some(path));
        }
        paths
    }

    /// Keep two measured literals on the same line. A verified unplaced
    /// prefix follows them, still under its owner. No caller-supplied text
    /// is cut or parsed and every source keeps its own comparison record.
    fn caption_lines(
        &self, block: &Block, paths: &HashMap<BlockId, Option<TextPath>>,
    ) -> Option<Vec<String>> {
        let owner = block.primary_ref?;
        let &[left, right] = self.plan.footprints.text_columns.get(&owner)?;
        let key = self.plan.source_block(owner)?;
        let shared = self.options.sharing?.by_block.get(&key)?;
        let [group] = shared.actions.as_slice() else { return None };
        let n = if shared.unplaced_prefix.is_some() { 3 } else { 2 };
        if !(n..=n * 2).contains(&block.children.len()) || block.children.len() != paths.len()
            || group.refs.len() != 1 + n * 2 || group.refs.first() != Some(&owner)
            || self.projection.node(owner)?.native_children.len() != n
        { return None; }
        let mut items = block.children.iter().filter_map(|key| paths.get(key)?.as_ref());
        let prefix = if let Some(pair) = shared.unplaced_prefix {
            let item = items.next()?;
            if item.ids != pair || group.refs[1..3] != pair { return None; }
            Some(item.line.as_ref()?)
        } else { None };
        let mut columns = Vec::with_capacity(2);
        let paired = &group.refs[group.refs.len() - 4..];
        for (id, members) in [left, right].into_iter().zip(paired.chunks_exact(2)) {
            let item = items.next()?;
            let &[holder, text] = members else { return None };
            let caption = self.atoms.atoms.get(&text)?;
            let [slot] = caption.slots.as_slice() else { return None };
            if item.ids != members || id != text || !caption.states.is_empty()
                || !self.atoms.atoms.get(&holder)?.states.is_empty()
                || slot.key != "value" || slot.has_preview() || slot.value.as_str()?.contains(['|', '\t', '\r', '\n', '\u{200b}'])
            { return None; }
            columns.push(item.line.as_deref()?);
        }
        if items.next().is_some() { return None; }
        let mut lines = if columns.iter().map(|line| width::width(line)).sum::<usize>() + 3 <= width::RECORD_COLUMNS {
            vec![columns.join(" | ")]
        } else if prefix.is_some() {
            columns.into_iter().map(str::to_owned).collect()
        } else {
            return None;
        };
        lines.extend(prefix.cloned());
        Some(lines)
    }

    // Only a verified, single display child can reuse the literal on its
    // parent. A nearby control with an equal name is not a labelling relation.
    fn same_text_child(&self, block: &Block, depth: usize, line: usize) -> Option<(NodeId, String)> {
        let [key] = block.children.as_slice() else { return None };
        if !self.projection.options.compact || block.layout != "tree"
            || block.visual_unit || self.lines.len() != line + 1
        {
            return None;
        }
        let owner = block.primary_ref?;
        let inner = self.ordered_leaf(*key)?;
        let &(anchor, field_key) = self.options.slices?.parent_matches.get(&inner.id)?;
        let parent = self.projection.node(owner)?;
        let child = self.projection.node(inner.id)?;
        let [value] = inner.slots.as_slice() else { return None };
        if anchor != owner || block.source_refs != [owner]
            || !matches!(self.plan.native.parent_reports.get(&inner.id), Some(ParentReport::Confirmed(id)) if *id == owner)
            || self.plan.projected_parents.get(&inner.id) != Some(&owner)
            || parent.native_children != [inner.id] || parent.children != [inner.id]
            || child.text("role") != Some("staticText") || !child.native_children.is_empty()
            || self.path_atom(inner.id).is_none() || self.reading_endpoints.contains(&owner)
            || value.key != "value" || value.label != Some("Value") || value.placement != Placement::Inline
            || value.value.as_str() == Some("\u{200b}") || !self.full_item_text(inner.id, value)
        {
            return None;
        }
        if !self.has_local_menu(inner) || !inner.states.is_empty() && inner.states != ["collapsed"] { return None; }
        let outer = self.atoms.atoms.get(&owner)?;
        let literal = outer.slots.iter().find(|slot| slot.key == field_key)?;
        if literal.value != value.value || !self.displays_full_text(owner, literal) { return None; }
        let relation = match field_key {
            "value" if literal.label == Some("Value") => "same Value",
            "name" if literal.placement == Placement::Caption => "Value matches parent name",
            _ => return None,
        };
        let original = &self.lines[line];
        let text = self.atom_lines(inner.id, false, true, None).ok()?;
        let [shown] = text.as_slice() else { return None };
        // Substitute only the verified duplicate. The normal renderer owns
        // the role, states and command list for each element.
        let mut shared = value.clone();
        shared.label = None;
        shared.value = Value::text(format!("({relation})"));
        let child = self.atom_lines(inner.id, false, true, Some(&[shared])).ok()?;
        let [child] = child.as_slice() else { return None };
        let joined = format!("{original} > {child}");
        (joined.len() < original.len() + 1 + depth + shown.len()
            && width::width(joined.trim_start_matches('\t')) <= width::RECORD_COLUMNS)
            .then_some((inner.id, joined))
    }

    pub(super) fn schedule_text_paths(
        &mut self, block: &'a Block, depth: usize, context: &LayoutContext, owner_line: Option<usize>,
    ) -> Result<()> {
        if self.write_fixed_pair(block, depth, context)? { return Ok(()); }
        if let Some(line) = owner_line {
            if let Some((child, joined)) = self.same_text_child(block, depth, line) {
                self.remember(child, depth, context, None)?;
                self.flow.edit(line..line + 1, 1);
                self.lines[line] = joined;
                return Ok(());
            }
        }
        let mut paths = self.text_paths(block);
        if !paths.is_empty() {
            if let Some(lines) = self.caption_lines(block, &paths) {
                for key in &block.children {
                    if let Some(Some(item)) = paths.get(key) {
                        for (level, &id) in item.ids.iter().enumerate() {
                            self.remember(id, depth + level, context, None)?;
                        }
                    }
                }
                let indent = "\t".repeat(depth);
                self.lines.extend(lines.into_iter().map(|line| format!("{indent}{line}")));
                return Ok(());
            }
        }
        let mut children = block.children.as_slice();
        if let Some(line) = owner_line {
            while let Some((&first, rest)) = children.split_first() {
                if paths.contains_key(&first) || !self.inline_marker(first, depth, context, line)? { break; }
                children = rest;
            }
        }
        if paths.is_empty() {
            self.write_ordered_children(children, depth, context);
            return Ok(());
        }
        // Unrelated siblings keep the ordinary ordered, indexed and outline paths.
        let mut stop = children.len();
        for (i, key) in children.iter().enumerate().rev() {
            let Some(entry) = paths.remove(key) else { continue };
            if stop > i + 1 {
                self.write_ordered_children(&children[i + 1..stop], depth, context);
            }
            stop = i;
            if let Some(path) = entry {
                let context = context.clone();
                self.defer(move |writer| {
                    for (level, id) in path.ids.into_iter().enumerate() {
                        if path.line.is_some() {
                            writer.remember(id, depth + level, &context, None)?;
                        } else {
                            writer.write_atom(id, depth + level, &context, false)?;
                        }
                    }
                    if let Some(line) = path.line {
                        writer.lines.push(format!("{}{line}", "\t".repeat(depth)));
                    }
                    Ok(())
                });
            }
        }
        if stop > 0 { self.write_ordered_children(&children[..stop], depth, context); }
        Ok(())
    }
}
