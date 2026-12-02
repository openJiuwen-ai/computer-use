// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Compact source-backed items without deriving identity or membership from bounds.

use std::collections::HashMap;

use super::{nested, BlockId, Fields, LayoutContext, NodeId, Slot, Writer};

impl Writer<'_> {
    fn displayed_item_text(&self, id: NodeId, slot: &Slot) -> bool {
        let style = self.style(id);
        matches!(slot.key.as_str(), "name" | "description")
            && slot.value.as_str().is_some_and(|text| !text.is_empty())
            && !slot.has_preview()
            && slot.protection.is_none()
            && !style.note_slots.contains(&slot.key)
            && !style.omit_slots.contains(&slot.key)
            && !self
                .inline_omissions
                .get(&id)
                .is_some_and(|keys| keys.contains(&slot.key))
            && !style
                .value_overrides
                .is_some_and(|values| values.contains_key(&slot.key))
            && self
                .options
                .disclosure
                .and_then(|plan| plan.get(id, &slot.key))
                .is_none()
            && self.options.slices.and_then(|plan| plan.get(id, &slot.key)).is_none()
    }

    pub(super) fn inherit_item_caption(&mut self, owner: NodeId, child: NodeId) {
        let (Some(parent), Some(node)) = (self.projection.node(owner), self.projection.node(child)) else {
            return;
        };
        if node.parent != Some(owner)
            || node.scope != parent.scope
            || self.options.notes_only.contains(&owner)
            || !(node.text("role") == Some("staticText")
                || parent.native_children.as_slice() == [child] && matches!(parent.text("role"), Some("row" | "cell")))
        {
            return;
        }
        let (Some(anchor), Some(member)) = (self.atoms.atoms.get(&owner), self.atoms.atoms.get(&child)) else {
            return;
        };
        for slot in &member.slots {
            if self.displayed_item_text(child, slot)
                && anchor
                    .slots
                    .iter()
                    .any(|candidate| candidate.value == slot.value && self.displayed_item_text(owner, candidate))
            {
                self.inline_omissions.entry(child).or_default().push(slot.key.clone());
            }
        }
    }
}

impl<'a> Writer<'a> {
    fn outline_row(&self, key: BlockId) -> Option<(NodeId, NodeId, usize)> {
        let block = self.plan.block(key)?;
        let id = block.primary_ref?;
        let node = self.projection.node(id)?;
        if !matches!(block.layout, "tree" | "record-path")
            || node.text("role") != Some("row")
            || self.options.notes_only.contains(&id)
            || block.source_refs.as_slice() != [id]
        {
            return None;
        }
        let slot = self
            .atoms
            .atoms
            .get(&id)?
            .slots
            .iter()
            .find(|slot| slot.key == "disclosureLevel")?;
        let level = node.native_fields.num("disclosureLevel")?;
        (slot.value.as_i64() == Some(level)).then_some((node.parent?, node.scope, usize::try_from(level).ok()?))
    }

    pub(super) fn outline_runs(&self, children: &[BlockId]) -> HashMap<usize, (usize, usize)> {
        let mut result = HashMap::new();
        if children.len() < 3 {
            return result;
        }
        let mut start = 0;
        while start < children.len() {
            let Some((parent, scope, first)) = self.outline_row(children[start]) else {
                start += 1;
                continue;
            };
            let mut min = first;
            let mut max = first;
            let mut end = start + 1;
            while end < children.len() {
                let Some((p, s, level)) = self.outline_row(children[end]) else {
                    break;
                };
                if p != parent || s != scope {
                    break;
                }
                min = min.min(level);
                max = max.max(level);
                end += 1;
            }
            // A pathological provider level must not allocate unbounded padding.
            if end - start >= 3 && max - min < end - start {
                result.insert(end, (start, min));
            }
            start = end;
        }
        result
    }

    pub(super) fn schedule_outline_run(&mut self, run: &[BlockId], base: usize, depth: usize, context: &LayoutContext) {
        let heading = format!("{}Outline rows (indent from level {base}):", "\t".repeat(depth));
        let key = format!("outline-rows:{}", self.plan.block(run[0]).unwrap().key);
        let context: LayoutContext = nested(context, &key, &heading).into();
        for &key in run.iter().rev() {
            let (_, _, level) = self.outline_row(key).expect("validated native outline row");
            let id = self.plan.block(key).unwrap().primary_ref.unwrap();
            self.inline_omissions
                .entry(id)
                .or_default()
                .push("disclosureLevel".to_owned());
            self.schedule(key, depth + 1 + (level - base), &context, false);
        }
        self.defer(move |writer| {
            writer.lines.push(heading);
            Ok(())
        });
    }
}
