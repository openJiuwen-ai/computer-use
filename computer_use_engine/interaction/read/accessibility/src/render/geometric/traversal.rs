// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Heap-owned continuations for the geometric writer.

use std::rc::Rc;

use super::{coverage_lines, nested, reference_set, Atom, BlockId, Context, Fields, Result, Writer};

pub(super) type LayoutContext = Rc<Context>;

type Continuation<'a> = Box<dyn FnOnce(&mut Writer<'a>) -> Result<()> + 'a>;

#[derive(Clone, Copy)]
struct IndexedLeaf<'a> {
    atom: &'a Atom,
    reference: u64,
    index: u64,
    scroll_into_view: bool,
    captioned: bool,
}

impl IndexedLeaf<'_> {
    fn precedes(&self, after: &Self) -> bool {
        self.reference.checked_add(1) == Some(after.reference)
            && self.index.checked_add(1) == Some(after.index)
            && self.atom.parent == after.atom.parent
            && self.atom.role == after.atom.role
            && self.atom.source_description == after.atom.source_description
            && self.atom.actions_unavailable == after.atom.actions_unavailable
            && self.atom.catalogue_notice == after.atom.catalogue_notice
            && self.scroll_into_view == after.scroll_into_view
            && self.captioned == after.captioned
    }
}

pub(super) enum Work<'a> {
    Block {
        id: BlockId,
        depth: usize,
        context: LayoutContext,
        inherited_prefix: bool,
    },
    Declarations {
        id: BlockId,
        depth: usize,
        at: usize,
    },
    Continue(Continuation<'a>),
}

impl<'a> Writer<'a> {
    pub(super) fn schedule(
        &mut self,
        id: BlockId,
        depth: usize,
        context: &LayoutContext,
        inherited_prefix: bool,
    ) {
        self.work.push(Work::Block {
            id,
            depth,
            context: Rc::clone(context),
            inherited_prefix,
        });
    }

    pub(super) fn children(
        &mut self,
        children: &[BlockId],
        depth: usize,
        context: &LayoutContext,
        inherited_prefix: bool,
    ) {
        for &id in children.iter().rev() {
            self.schedule(id, depth, context, inherited_prefix);
        }
    }

    fn reference_only(&self, atom: &Atom, block: BlockId) -> bool {
        // Only collapse an entry that has nothing besides its reference
        // and the prefix shared by the run.
        atom.slots.is_empty()
            && atom.states.iter().all(|label| super::super::atoms::shared_state(label))
            && atom.actions.is_empty()
            && !atom.actions_unavailable
            && atom.declarations.is_empty()
            && !atom.coverage.unexpanded_menu
            && coverage_lines(atom).is_empty()
            && self.options.declarations.get(&block).is_none_or(Vec::is_empty)
            && self.style(atom.id).toggle.is_none()
            && !self.style(atom.id).outside_window
    }

    fn indexed_leaf(&self, key: BlockId) -> Option<IndexedLeaf<'a>> {
        let outside = self.options.outside_viewport?;
        let block = self.plan.block(key)?;
        let source = block.primary_ref?;
        if !outside.contains(&source)
            || block.layout != "tree"
            || block.source_refs != [source]
            || !block.children.is_empty()
            || self.options.notes_only.contains(&source)
        {
            return None;
        }
        let node = self.projection.node(source)?;
        let actions = node.seq("actions");
        // The compact atom defers this native action. Represent it once for
        // the range and keep the individual action in captured details.
        let scroll_into_view = !actions.is_empty();
        if !node.native_children.is_empty()
            || actions.iter().any(|action| action.get("kind").and_then(|kind| kind.as_str()) != Some("scroll_into_view"))
            || (!scroll_into_view && self.plan.evidence.get(&source)?.independent)
        {
            return None;
        }
        let atom = self.atoms.atoms.get(&source)?;
        let style = self.style(source);
        let (slot, captioned) = match atom.slots.as_slice() {
            [index] => (index, false),
            [caption, index] if caption.key == "name"
                && caption.placement == super::super::atoms::Placement::Caption
                && caption.value.as_str().is_some_and(|value| !value.is_empty())
                && !caption.has_preview() && caption.protection.is_none()
                && style.omit_slots.is_empty() && style.note_slots.is_empty() => (index, true),
            _ => return None,
        };
        if slot.key != "index"
            || atom.states.as_slice() != ["disabled"]
            || !atom.actions.is_empty()
            || !atom.declarations.is_empty()
            || atom.coverage.unexpanded_menu
            || atom.coverage.next.is_some()
            || (!self.options.omit_coverage.contains(&source) && !coverage_lines(atom).is_empty())
            || self.options.declarations.get(&key).is_some_and(|lines| !lines.is_empty())
            || style.toggle.is_some()
            || style.outside_window
        {
            return None;
        }
        Some(IndexedLeaf {
            atom,
            reference: atom.reference.parse().ok()?,
            index: u64::try_from(slot.value.as_i128()?).ok()?,
            scroll_into_view,
            captioned,
        })
    }

    fn write_indexed_run(
        &mut self, run: &'a [BlockId], first: IndexedLeaf<'a>, last: IndexedLeaf<'a>, depth: usize,
        context: &LayoutContext,
    ) {
        let context = Rc::clone(context);
        if first.captioned && first.atom.catalogue_notice {
            self.shared_actions_unavailable.extend(run.iter().filter_map(|&key| self.plan.block(key)?.primary_ref));
        }
        self.defer(move |writer| {
            let role = writer.atom_role(first.atom.id)?;
            let index_label = if writer.atoms.shared_index_basis && !first.captioned {
                "Indices"
            } else { "Indices (0-based)" };
            let actions = if first.atom.catalogue_notice { "; Action list: incomplete" } else { "" };
            let scroll = if first.scroll_into_view { "; Scroll into view reported" } else { "" };
            let heading = format!(
                "{}Elements [{role}]: {}–{}; {index_label} {}–{} respectively{actions}{scroll}",
                "\t".repeat(depth), first.reference, last.reference, first.index, last.index,
            );
            // A changed caption inherits the exact range, base and state
            // through the same immediate heading as the initial display.
            let mut members = first.captioned.then(|| {
                let prefix = super::CollectionMemberPrefix {
                    reference: first.atom.id, state_indices: vec![0], slot_keys: vec!["index".into()],
                };
                (nested(&context, &format!("indexed:{}", first.reference), &heading), prefix)
            });
            writer.lines.push(heading);
            for &key in run {
                let source = writer.block(key)?.primary_ref.expect("indexed leaf source");
                if let Some((members, prefix)) = &mut members {
                    writer.remember(source, depth + 1, members, None)?;
                    prefix.reference = source;
                    let lines = writer.atom_lines_with_prefix(source, false, true, None, Some(prefix), false)?;
                    super::append_padded(&mut writer.lines, depth + 1, lines);
                } else {
                    writer.remember(source, depth, &context, None)?;
                }
            }
            Ok(())
        });
    }

    pub(super) fn ordered_leaf(&self, id: BlockId) -> Option<&'a Atom> {
        let block = self.plan.block(id)?;
        let source = block.primary_ref?;
        if block.layout != "tree"
            || !block.children.is_empty()
            || self.plan.evidence.get(&source).is_none_or(|e| e.boundary || e.hidden)
            || self.options.notes_only.contains(&source)
        {
            return None;
        }
        self.atoms.atoms.get(&source)
    }

    pub(super) fn declare_sibling_reports(&mut self, children: &[BlockId], depth: usize) {
        if children.len() < 3 { return; }
        #[derive(Clone, Copy, Eq, Hash, PartialEq)]
        enum Report<'a> {
            ActionsUnavailable,
            MissingEnablement,
            Selection(&'a str),
        }
        let mut by_parent = std::collections::HashMap::new();
        let mut groups: Vec<(Report, Vec<_>)> = Vec::new();
        for &key in children {
            let Some(block) = self.plan.block(key) else { continue };
            let Some(source) = block.primary_ref else { continue };
            let Some(atom) = self.atoms.atoms.get(&source) else { continue };
            let Some(evidence) = self.plan.evidence.get(&source) else { continue };
            if block.layout != "tree" || block.source_refs != [source]
                || evidence.hidden || self.options.notes_only.contains(&source)
            {
                continue;
            }
            let mut group = |report| {
                let index = *by_parent.entry((atom.parent, evidence.scope, report)).or_insert_with(|| {
                    groups.push((report, Vec::new()));
                    groups.len() - 1
                });
                groups[index].1.push(source);
            };
            if atom.catalogue_notice && atom.actions.is_empty() && !evidence.boundary
                && !self.shared_actions_unavailable.contains(&source)
                && !self.indexed_leaf(key).is_some_and(|leaf| !leaf.captioned)
            {
                group(Report::ActionsUnavailable);
            }
            if atom.enablement == crate::render::lines::Enablement::Missing && !self.shared_missing_enablement.contains(&source) {
                group(Report::MissingEnablement);
            }
            // Only the explanation is shared. Each row still reports its own
            // uncertainty, even if its collection reported a definite flag.
            if self.projection.options.compact && atom.parent.is_some()
                && !self.shared_selection_evidence.contains(&source)
            {
                if let Some(reason) = atom.selection_evidence() {
                    if self.projection.node(source).and_then(|n| n.field("selectionReport")).is_some_and(|r| r.flag("collection")) {
                        group(Report::Selection(reason));
                    }
                }
            }
        }
        groups.retain(|(_, members)| members.len() >= 3);
        if groups.is_empty() { return; }
        for (report, members) in &groups {
            match report {
                Report::ActionsUnavailable => self.shared_actions_unavailable.extend(members),
                Report::MissingEnablement => self.shared_missing_enablement.extend(members),
                Report::Selection(_) => self.shared_selection_evidence.extend(members),
            }
        }
        let indent = "	".repeat(depth);
        self.defer(move |writer| {
            for (report, members) in groups {
                let (label, value) = match report {
                    Report::ActionsUnavailable => ("Action list", "incomplete"),
                    Report::MissingEnablement => ("Enabled", "<unknown>"),
                    Report::Selection(reason) => ("Selection evidence", reason),
                };
                let declaration = super::Declaration::field(writer.atoms, &members, label, value)?;
                writer.lines.push(format!("{indent}{}", declaration.text));
                writer.local_declarations.push(declaration);
            }
            Ok(())
        });
    }

    /// Share a heading when consecutive atomic entries have the same
    /// prefix. The layout and sequence of their source blocks are fixed.
    pub(super) fn write_ordered_children(
        &mut self,
        children: &'a [BlockId],
        depth: usize,
        context: &LayoutContext,
    ) {
        let outlines = self.outline_runs(children);
        let records = self.cell_runs(children);
        let mut end = children.len();
        while end > 0 {
            if let Some(&(start, base)) = outlines.get(&end) {
                self.schedule_outline_run(&children[start..end], base, depth, context);
                end = start;
                continue;
            }
            if let Some(&start) = records.get(&end) {
                let run = &children[start..end];
                self.children(run, depth, context, false);
                self.defer(move |writer| writer.write_cell_reports(run, depth));
                end = start;
                continue;
            }
            let last = children[end - 1];
            if let Some(start) = self.retained_containers(&children[..end], depth, context) {
                end = start;
                continue;
            }
            if let Some(last) = self.indexed_leaf(last) {
                let mut first = last;
                let mut start = end - 1;
                // Paired ranges preserve the exact ref-to-index mapping only
                // when both sequences advance together in the existing order.
                while start > 0 {
                    let Some(previous) = self.indexed_leaf(children[start - 1]) else { break; };
                    if !previous.precedes(&first)
                        || self.plan.evidence[&previous.atom.id].scope != self.plan.evidence[&first.atom.id].scope
                    {
                        break;
                    }
                    first = previous;
                    start -= 1;
                }
                if end - start < 3 {
                    self.children(&children[start..end], depth, context, false);
                } else {
                    self.write_indexed_run(&children[start..end], first, last, depth, context);
                }
                end = start;
                continue;
            }
            let Some(atom) = self.ordered_leaf(last) else {
                self.schedule(last, depth, context, false);
                end -= 1;
                continue;
            };
            if self.local_control_role(atom.id) {
                self.schedule(last, depth, context, false);
                end -= 1;
                continue;
            }
            let reference_only = self.reference_only(atom, last);
            let same = |block| self.ordered_leaf(block).is_some_and(|other| {
                self.indexed_leaf(block).is_none()
                    && atom.role == other.role
                    && atom.states == other.states
                    && atom.source_description == other.source_description
                    && self.plan.evidence[&atom.id].scope == self.plan.evidence[&other.id].scope
                    && reference_only == self.reference_only(other, block)
                    && (!reference_only || atom.parent == other.parent)
            });
            let mut start = end - 1;
            while start > 0 && !outlines.contains_key(&start) && same(children[start - 1]) {
                start -= 1;
            }
            if end - start < 3 {
                self.children(&children[start..end], depth, context, false);
            } else {
                let first = self.block(children[start]).expect("known leaf");
                let prefix = self.shared_role(first.primary_ref.expect("known leaf")).expect("known atom");
                let heading = format!("{}Elements [{prefix}]:", "\t".repeat(depth));
                if reference_only {
                    let run = &children[start..end];
                    let context = Rc::clone(context);
                    self.defer(move |writer| {
                        let mut refs = Vec::with_capacity(run.len());
                        for &key in run {
                            let source = writer.block(key)?.primary_ref.expect("known leaf");
                            writer.remember(source, depth + 1, &context, None)?;
                            refs.push(writer.atom(source)?.reference.as_str());
                        }
                        writer.lines.push(format!("{heading} {}", reference_set(refs.into_iter())?));
                        Ok(())
                    });
                    end = start;
                    continue;
                }
                let key = format!("shared-prefix:{}", first.key);
                let child_context = nested(context, &key, &heading).into();
                self.children(&children[start..end], depth + 1, &child_context, true);
                self.defer(move |writer| {
                    writer.lines.push(heading);
                    Ok(())
                });
            }
            end = start;
        }
        self.declare_sibling_reports(children, depth);
    }

    pub(super) fn defer(&mut self, then: impl FnOnce(&mut Self) -> Result<()> + 'a) {
        self.work.push(Work::Continue(Box::new(then)));
    }

    pub(super) fn capture(
        &mut self,
        id: BlockId,
        depth: usize,
        context: &LayoutContext,
        short: bool,
        then: impl FnOnce(&mut Self, String, Vec<String>) -> Result<()> + 'a,
    ) {
        let start = self.lines.len();
        let previous = self.captured_member;
        self.captured_member = self.plan.block(id).and_then(|block| block.primary_ref);
        self.defer(move |writer| {
            writer.captured_member = previous;
            let (head, trailing) = writer.capture_lines(id, depth, start)?;
            then(writer, head, trailing)
        });
        self.schedule(id, depth, context, short);
    }

    pub(super) fn run(&mut self, budget: &mut super::DeliveryBudget<'_>) -> Result<()> {
        self.children(&self.plan.roots, 0, &Rc::from([]), false);
        while let Some(work) = self.work.pop() {
            budget.step()?;
            let start = (self.order.len(), self.lines.len());
            match work {
                Work::Block {
                    id,
                    depth,
                    context,
                    inherited_prefix,
                } => {
                    if self.flow.enabled {
                        self.defer(move |w| {
                            w.flow.record(start.0..w.order.len(), start.1..w.lines.len());
                            Ok(())
                        });
                    }
                    if self
                        .options
                        .declarations
                        .get(&id)
                        .is_some_and(|lines| !lines.is_empty())
                    {
                        self.work.push(Work::Declarations {
                            id,
                            depth,
                            at: self.lines.len() + 1,
                        });
                    }
                    self.write_block(id, depth, context, inherited_prefix)?;
                }
                Work::Declarations { id, depth, at } => self.declarations(id, depth, Some(at)),
                Work::Continue(then) => then(self)?,
            }
            self.flow.record(start.0..self.order.len(), start.1..self.lines.len());
        }
        Ok(())
    }
}
