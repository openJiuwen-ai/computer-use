// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use super::{
    nested, width, Atom, Block, BlockId, Context, Declaration, Fields, LayoutContext, NodeId, Result, TextError, Writer,
};
use crate::content::layers::LayerGroup;
use crate::render::atoms::{direct_action_label, plain_menu, standard_ax_command};

impl<'a> Writer<'a> {
    fn detached_menu(&self, key: BlockId) -> Option<&'a Atom> {
        let block = self.plan.block(key)?;
        if block.layout != "source-only" || !block.children.is_empty() {
            return None;
        }
        let id = block.primary_ref?;
        let evidence = self.plan.evidence.get(&id)?;
        let atom = self.atoms.atoms.get(&id)?;
        if block.source_refs != [id]
            || evidence.boundary
            || evidence.hidden
            || evidence.incomplete
            || atom.role != "container"
            || atom.source_description
            || !atom.states.is_empty()
            || !atom.slots.is_empty()
            || !atom.declarations.is_empty()
            || atom.actions_unavailable
            || self.reading_endpoints.contains(&id)
            || atom.coverage.unexpanded_menu
            || atom.coverage.observation_only
            || atom.coverage.partial()
            || !super::coverage_lines(atom).is_empty()
            || !self.local_layer(id, false)
            || atom.reference.parse::<u64>().is_err()
        {
            return None;
        }
        let menu = match atom.actions.as_slice() {
            [menu] => menu,
            [cancel, menu]
                if standard_ax_command(cancel)
                    && cancel.record.text("kind") == Some("cancel")
                    && !cancel.ambiguous
                    && cancel.record.seq("target").is_empty()
                    && !cancel.record.false_flag("available") =>
            {
                menu
            }
            _ => return None,
        };
        (plain_menu(menu)
            && atom
                .actions
                .iter()
                .all(|a| a.source == id && a.reference == atom.reference))
        .then_some(atom)
    }

    /// Group consecutive sources from the same layout frontier, never
    /// their children. Keep independent edges, actions and recovery text.
    pub(super) fn retained_containers(
        &mut self,
        children: &'a [BlockId],
        depth: usize,
        context: &LayoutContext,
    ) -> Option<usize> {
        if children.len() < 3
            || !self.atoms.captured_details
            || !self.projection.options.share_descriptions
            || self.projection.options.subtree.is_some()
            || !self.projection.options.compact
        {
            return None;
        }
        let last = self.detached_menu(*children.last()?)?;
        let mut members = Vec::new();
        // Keep both the declaration and the uncancellable formatting run local.
        for &key in children.iter().rev().take(12) {
            let Some(atom) = self.detached_menu(key) else { break };
            if self.plan.evidence[&atom.id].scope != self.plan.evidence[&last.id].scope
                || atom
                    .actions
                    .iter()
                    .map(|a| &a.record)
                    .ne(last.actions.iter().map(|a| &a.record))
            {
                break;
            }
            let Some(refs) = self.detached_refs(key, atom.id, context) else {
                break;
            };
            members.push((atom.id, refs));
        }
        if members.len() < 3 {
            return None;
        }
        members.reverse();
        let sources: Vec<_> = members.iter().map(|m| m.0).collect();
        if !self.plan.same_region(&sources) {
            return None;
        }
        let label = direct_action_label(self.atoms.captured_details, &last.actions);
        let names = last
            .actions
            .iter()
            .map(|action| super::field(&action.name))
            .collect::<Vec<_>>()
            .join(", ");
        let header = Declaration::new(self.atoms, &sources, label, |refs| {
            format!("Containers {refs} each have {label}: {names}")
        })
        .ok()?;
        if width::width(&header.text) > width::RECORD_COLUMNS {
            return None;
        }
        let start = children.len() - members.len();
        let context = context.clone();
        self.defer(move |writer| {
            writer.lines.push(format!("{}{}", "\t".repeat(depth), header.text));
            writer.local_declarations.push(header);
            let indent = "\t".repeat(depth + 1);
            let mut columns = 0;
            for (id, refs) in members {
                let record = writer.nodes.len();
                writer.remember(id, depth, &context, None)?;
                writer.retain_links(record, &refs);
                let link = format!("{} contains {refs}", writer.atom(id)?.reference);
                if columns == 0 || columns + 3 + link.len() > width::RECORD_COLUMNS {
                    writer.lines.push(format!("{indent}{link}"));
                    columns = link.len();
                } else {
                    writer.lines.last_mut().unwrap().push_str(&format!(" | {link}"));
                    columns += 3 + link.len();
                }
            }
            Ok(())
        });
        Some(start)
    }
}

impl Writer<'_> {
    fn local_layer(&self, id: NodeId, shared_menu: bool) -> bool {
        let Some(block) = self.plan.ref_locations.get(&id) else {
            return false;
        };
        let style = self.style(id);
        !self.group_parents.contains(block)
            && !self.options.declarations.contains_key(block)
            && !self.options.notes_only.contains(&id)
            && style.note_actions.is_empty()
            && if shared_menu {
                style.omit_actions.len() == 1
            } else {
                style.omit_actions.is_empty()
            }
            && !style.outside_window
            && style.visual_row.is_empty()
            && style.toggle.is_none()
    }

    pub(super) fn write_layers(
        &mut self,
        block: &Block,
        group: &LayerGroup,
        depth: usize,
        context: &Context,
        inherited_prefix: bool,
    ) -> Result<bool> {
        let Some(owner) = block.primary_ref else {
            return Ok(false);
        };
        let Some(key) = self.plan.source_block(owner) else {
            return Ok(false);
        };
        let slots = &self.atom(owner)?.slots;
        use crate::content::layers::Inline;
        let title = slots.iter().find(|slot| slot.key == "name").or_else(|| {
            slots
                .iter()
                .find(|slot| (group.record || group.inline == Some(Inline::Image)) && slot.key == "description")
        });
        if inherited_prefix
            || self.options.notes_only.contains(&owner)
            || !title.is_some_and(|slot| self.full_item_text(owner, slot))
            || !group.members.iter().all(|&id| {
                self.local_layer(id, group.record)
                    && self
                        .atoms
                        .atoms
                        .get(&id)
                        .is_some_and(|atom| atom.slots.iter().all(|s| self.full_item_text(id, s)))
            })
        {
            return Ok(false);
        }
        let first = self.atom(group.members[0])?;
        let command = &first.actions[0];
        let label = direct_action_label(self.atoms.captured_details, [command]);
        // Row summaries use the ordinary typed record declaration. Only
        // consume a complete match, including the owner and every layer.
        if group.record {
            let Some([statement]) = self.options.declarations.get(&key).map(Vec::as_slice) else {
                return Ok(false);
            };
            let ids = std::iter::once(&owner).chain(&group.members);
            if statement.field.label != label
                || ids.map(|id| self.atoms.atoms[id].reference.as_str()).ne(statement
                    .field
                    .members
                    .iter()
                    .map(String::as_str))
            {
                return Ok(false);
            }
        } else if self.options.declarations.contains_key(&key) {
            return Ok(false);
        }
        let name = command
            .record
            .text("name")
            .ok_or(TextError::Invalid("menu command key"))?;
        if let Some(inline) = group.inline {
            // Keep each action next to its receiver. An image can have
            // its own menu without the enclosing button's invoke command.
            if !self.local_layer(owner, false) {
                return Ok(false);
            }
            let lines = self.atom_lines(owner, false, true, None)?;
            let [heading] = lines.as_slice() else {
                return Ok(false);
            };
            let suffix = match inline {
                Inline::RepeatedTitle => {
                    if !heading.ends_with(&format!("Actions: {}", super::field(name))) {
                        return Ok(false);
                    }
                    format!("(also on text {})", first.reference)
                }
                Inline::SplitTitle => {
                    if !heading.ends_with(&format!("Actions: {}", super::field(name))) {
                        return Ok(false);
                    }
                    let [left, right] = group.texts.as_slice() else {
                        return Ok(false);
                    };
                    let run = |id| -> Result<String> {
                        let atom = self.atom(id)?;
                        let value = atom.slots[0]
                            .value
                            .as_str()
                            .ok_or(TextError::Invalid("missing caption text"))?;
                        Ok(format!("{} {}", atom.reference, crate::render::quoted(value)))
                    };
                    format!("(also on text {} and {})", run(*left)?, run(*right)?)
                }
                Inline::Image => {
                    let child = self.atom_lines(first.id, false, true, None)?;
                    let [image] = child.as_slice() else { return Ok(false) };
                    format!("[{image}]")
                }
            };
            let line = format!("{}{heading} {suffix}", "\t".repeat(depth));
            if super::width::width(line.trim_start_matches('\t')) > super::width::RECORD_COLUMNS {
                return Ok(false);
            }
            self.remember(owner, depth, context, None)?;
            let context = nested(context, &block.key, &line);
            for &id in &group.members {
                self.remember(id, depth + 1, &context, None)?;
            }
            self.lines.push(line);
            return Ok(true);
        }
        let refs = |ids: &[NodeId]| -> Result<String> {
            Ok(ids
                .iter()
                .map(|id| self.atom(*id).map(|a| a.reference.as_str()))
                .collect::<Result<Vec<_>>>()?
                .join(", "))
        };
        let mut parts = Vec::new();
        if !group.containers.is_empty() {
            let kind = if group.containers.len() == 1 {
                "Container"
            } else {
                "Containers"
            };
            parts.push(format!("{kind} {}", refs(&group.containers)?));
        }
        for &(id, _) in &group.glyphs {
            parts.push(format!("glyph {}", self.atom(id)?.reference));
        }
        let text_only = !group.texts.is_empty() && group.titles == group.texts;
        if !group.texts.is_empty() {
            let kind = if group.texts.len() == 1 { "text" } else { "texts" };
            let suffix = if text_only { " (same title)" } else { "" };
            parts.push(format!("{kind} {}{suffix}", refs(&group.texts)?));
        }
        let mut line = parts.join(", ");
        if !text_only && group.titles.len() == group.members.len() {
            line.push_str(" (same title)");
        } else if !text_only && !group.titles.is_empty() {
            line.push_str(&format!(" (same title: {})", refs(&group.titles)?));
        }
        for &(id, glyph) in &group.glyphs {
            let source = self.atom(id)?.reference.clone();
            let primary = self.atom(owner)?.reference.clone();
            self.decorations.insert(source, (primary, glyph));
        }
        let shared = if group.members.len() > 1 { " on each" } else { "" };
        let separator = if group.members.len() > 1 { " — " } else { ", " };
        let start = self.lines.len();
        self.write_atom(owner, depth, context, false)?;
        // Only the menu spelling is common. In particular, a press or
        // confirm action listed before it never moves to either child.
        let mut attached = false;
        if group.members.len() == 2
            && group.containers == [first.id]
            && !group.record
            && self.lines.len() == start + 1
            && self.local_layer(owner, false)
            && self
                .atom(owner)?
                .actions
                .iter()
                .any(|a| a.source == owner && a.record == command.record && plain_menu(a))
        {
            if let Some(receivers) = line.strip_prefix("Container ") {
                let suffix = format!(" [menu also on container {receivers}]");
                let heading = &mut self.lines[start];
                if heading.ends_with(&super::field(name))
                    && width::width(heading.trim_start_matches('\t')) + width::width(&suffix) <= width::RECORD_COLUMNS
                {
                    heading.push_str(&suffix);
                    attached = true;
                }
            }
        }
        let heading = self.lines.get(start).ok_or(TextError::Invalid("missing layer owner"))?;
        let context = nested(context, &block.key, heading);
        for &id in &group.members {
            if Some(id) == group.independent_title {
                self.write_atom(id, depth + 1, &context, false)?;
            } else {
                self.remember(id, depth + 1, &context, None)?;
            }
        }
        if attached {
            return Ok(true);
        }
        if !group.record {
            line.push_str(&format!("{separator}{label}: {}{shared}", super::field(name)));
        }
        self.lines.push(format!("{}{line}", "\t".repeat(depth + 1)));
        if let Some(id) = group.independent_title.filter(|_| group.record) {
            self.capture_path(start, owner, id);
        }
        Ok(true)
    }
}
