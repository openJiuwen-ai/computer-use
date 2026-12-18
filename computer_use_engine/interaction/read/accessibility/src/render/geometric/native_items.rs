// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Compact source-backed items without deriving identity or membership from bounds.

use std::collections::HashMap;

use super::{nested, BlockId, Fields, LayoutContext, NodeId, Slot, Writer};

impl Writer<'_> {
    fn displayed_item_text(&self, id: NodeId, slot: &Slot) -> bool {
        slot.complete_caption && self.full_item_text(id, slot)
    }

    pub(super) fn full_item_text(&self, id: NodeId, slot: &Slot) -> bool {
        slot.protection.is_none() && self.displays_full_text(id, slot)
    }

    pub(super) fn displays_full_text(&self, id: NodeId, slot: &Slot) -> bool {
        let style = self.style(id);
        slot.value.as_str().is_some_and(|text| !text.is_empty())
            && !slot.has_preview()
            && self.projection.node(id).and_then(|node| node.field("_partialTextValues"))
                .and_then(|fields| fields.get(&slot.key)).is_none()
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
        // A target can lose or change its own title while the enclosing
        // item stays the same. Equal spelling does not transfer that title.
        // A scroll-into-view report alone does not turn a label into
        // a control. Use the same command distinction as the compact view.
        if member.actions_unavailable
            || !member.actions.is_empty()
            || super::super::lines::standard_click(node)
            || self.atoms.focused == Some(child)
            || node.false_flag("enabled")
            || ["focused", "focusable", "selected", "selectable", "pressable", "editable"]
                .iter().any(|key| node.flag(key))
            || node.seq("actions").iter().any(|action| !super::super::lines::defer_compact_action(action))
        {
            return;
        }
        // Keep local fields together (in particular the combined Name and
        // value). A repeated caption on its own still needs a visible owner
        // and field. Silently dropping it hides a later clear or restore.
        if member.slots.iter().any(|slot| slot.key == "value") {
            return;
        }
        for slot in &member.slots {
            if !self.displayed_item_text(child, slot) {
                continue;
            }
            let Some(source) = anchor.slots.iter().find(|candidate| {
                candidate.value == slot.value && self.displayed_item_text(owner, candidate)
            }) else { continue };
            let suffix = self.caption_links.entry(child).or_default();
            if source.key == slot.key {
                suffix.push_str(&format!(", same {} as {}", slot.key, anchor.reference));
            } else {
                let field = super::super::atoms::capitalize_key(&slot.key);
                let target = super::super::atoms::capitalize_key(&source.key);
                suffix.push_str(&format!(", {field}: same text as element {}.{target}", anchor.reference));
            }
            self.inline_omissions.entry(child).or_default().push(slot.key.clone());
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

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        geometric::{GeometricContext, GeometricPlan},
        projection::Projection,
        render::{
            atoms::{plan_atoms, AtomOptions},
            geometric::{render_geometric, WriterOptions},
            RenderedSection,
        },
        wire::decode_json,
    };

    fn without_geometry(raw: &str, count: usize) -> RenderedSection {
        let refs = (0..count).map(|i| (i.to_string(), NodeId(i))).collect();
        let projection = Projection::prepare(decode_json(raw.as_bytes()).unwrap(), &refs, Default::default()).unwrap();
        let atoms = plan_atoms(
            &projection,
            &AtomOptions {
                compact: true,
                ..Default::default()
            },
        )
        .unwrap();
        let context = GeometricContext {
            projection: &projection,
            geometry: &Default::default(),
            facts: None,
            shapes: None,
        };
        let plan = GeometricPlan::seed(&context, true).unwrap().freeze().unwrap();
        render_geometric(&plan, &projection, &atoms, &WriterOptions::default(), &mut Default::default())
            .unwrap()
            .section
    }

    #[test]
    fn item_caption_and_independent_invocations_stay_with_their_original_refs() {
        let capture = r#"{"ref":"0","role":"row","children":[
          {"ref":"1","role":"cell","name":"Inbox","actions":[{"kind":"invoke","name":"AXPress"}],"children":[
            {"ref":"2","role":"button","name":"Inbox","actions":[{"kind":"invoke","name":"AXPress"}],"children":[]}]},
          {"ref":"3","role":"button","name":"Archive","children":[]}]}"#;
        let section = without_geometry(capture, 4);
        assert_eq!(section.text.matches("Inbox").count(), 2, "{}", section.text);
        for id in ["1", "2"] {
            let line = section
                .text
                .lines()
                .find(|line| line.trim_start().starts_with(id))
                .unwrap();
            assert!(line.contains("Inbox") && line.contains("AXPress"), "{line}");
            let record = section.nodes.iter().find(|node| node.reference == id).unwrap();
            assert!(record.content.contains("Inbox"));
        }
        assert!(section.text.contains("3 button Archive"));
        let distinct = capture.replace(
            r#""role":"button","name":"Inbox""#,
            r#""role":"button","name":"Unread""#,
        );
        assert!(without_geometry(&distinct, 4).text.contains("Unread"));
    }

    #[test]
    fn reported_outline_levels_survive_a_missing_level_and_keep_per_row_records() {
        let raw = r#"{"ref":"0","role":"outline","children":[
          {"ref":"1","role":"row","name":"A","disclosureLevel":2,"children":[]},
          {"ref":"2","role":"row","name":"B","disclosureLevel":3,"children":[]},
          {"ref":"3","role":"row","name":"C","disclosureLevel":2,"children":[]},
          {"ref":"4","role":"row","name":"Unknown","children":[]},
          {"ref":"5","role":"row","name":"Other","disclosureLevel":1,"children":[]}]}"#;
        let section = without_geometry(raw, 6);
        assert!(
            section.text.contains("Outline rows (indent from level 2)"),
            "{}",
            section.text
        );
        assert!(section.text.contains("\n\t\t1 row A\n\t\t\t2 row B\n\t\t3 row C"));
        assert!(section.text.contains("\n\t4 row Unknown") && section.text.contains("Outline level: 1"));
        assert!(section
            .nodes
            .iter()
            .find(|node| node.reference == "2")
            .unwrap()
            .content
            .contains("Outline level: 3"));
    }
}
