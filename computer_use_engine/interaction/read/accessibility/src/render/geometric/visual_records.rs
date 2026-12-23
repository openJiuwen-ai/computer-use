// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Render independently sourced members of a verified visual record.

use super::{
    append_padded, nested, reference_set, Block, BlockId, LayoutContext, NodeId, Result, TextError, Writer,
};

const OUTSIDE_RECORDS: &str = "viewport:record:outside:";

impl<'a> Writer<'a> {
    pub(super) fn write_record_members(&mut self, block: &Block, depth: usize, context: &LayoutContext) {
        let inherited = block.shared_prefix_ref.is_some();
        let Some(outside) = self.options.outside_viewport.filter(|set| {
            self.projection.options.compact && !set.is_empty()
        }) else {
            self.children(&block.children, depth, context, inherited);
            return;
        };
        // Keep the original order. A viewport heading covers only adjacent
        // records whose boundary and independent members all report outside.
        let plan = self.plan;
        let edge = self.options.intersects_viewport;
        let outside_only = |source: &_| outside.contains(source) && edge.is_none_or(|set| !set.contains(source));
        let wholly_outside = |id: &BlockId| {
            plan.block(*id).is_some_and(|b| b.layout == "visual-record"
                && b.primary_ref.as_ref().is_some_and(outside_only))
                && plan.block_sources(*id).iter().all(outside_only)
        };
        // Work is scheduled in reverse. Queue each heading after its run
        // so that it renders before those rows and remains in delta context.
        let mut remaining = block.children.iter().copied().rev().peekable();
        while let Some(id) = remaining.next() {
            if !wholly_outside(&id) {
                self.schedule(id, depth, context, inherited);
                continue;
            }
            let heading = format!("{}Outside viewport (reported bounds):", "\t".repeat(depth));
            let key = format!("{OUTSIDE_RECORDS}{}:{}", block.key, id.0);
            let group = nested(context, &key, &heading).into();
            self.schedule(id, depth + 1, &group, inherited);
            while let Some(next) = remaining.next_if(wholly_outside) {
                self.schedule(next, depth + 1, &group, inherited);
            }
            self.defer(move |writer| {
                writer.lines.push(heading);
                Ok(())
            });
        }
    }

    fn record_viewport(&self, id: BlockId, parent: &LayoutContext) -> Result<Option<String>> {
        if parent.last().is_some_and(|(key, _)| key.starts_with(OUTSIDE_RECORDS)) {
            return Ok(None);
        }
        let outside = self.options.outside_viewport.filter(|refs| !refs.is_empty());
        let edge = self.options.intersects_viewport.filter(|refs| !refs.is_empty());
        if outside.is_none() && edge.is_none() {
            return Ok(None);
        }
        let sources = self.plan.block_sources(id);
        let mut facts = Vec::new();
        for (label, set) in [("outside", outside), ("crosses edge", edge)] {
            if let Some(set) = set {
                let refs = reference_set(
                    sources.iter()
                        .filter(|source| set.contains(source))
                        .filter_map(|source| self.atoms.source_references.get(source).map(String::as_str)),
                )?;
                if !refs.is_empty() {
                    facts.push(format!("{label} {refs}"));
                }
            }
        }
        Ok((!facts.is_empty()).then(|| format!("Viewport (reported bounds): {}", facts.join(". "))))
    }

    // A row can lift a caption from its own control. A retained wrapper
    // can also have its children promoted, including whole nested controls.
    // Name each displaced link once in both the record and its diff heading.
    fn record_parents(&self, block: &Block) -> String {
        let mut links = Vec::new();
        let mut displaced = |id| {
            let Some(&parent) = self.plan.projected_parents.get(&id) else { return };
            if Some(parent) == block.primary_ref { return; }
            if let Some(link) = self.displaced_link(parent, id) { links.push(link); }
        };
        for child in block.children.iter().filter_map(|&key| self.plan.block(key)) {
            if child.layout == "record-row" {
                child.children.iter().filter_map(|&key| self.plan.block(key)?.primary_ref).for_each(&mut displaced);
            } else if child.layout == "source-only" {
                if let Some(group) = child.primary_ref.and_then(|id| self.projection.node(id)) {
                    group.children.iter().copied().for_each(&mut displaced);
                }
            }
        }
        // A caption can be displaced by both operations. Group by displayed
        // reference so provider storage order cannot create a false change.
        links.sort_unstable();
        links.dedup();
        let mut parents = String::new();
        for group in links.chunk_by(|left, right| left.0 == right.0) {
            let (parent, member) = group[0];
            if group.len() == 1 {
                parents.push_str(&format!(" [{member} within element {parent}]"));
            } else {
                let members = group.iter().map(|&(_, id)| id);
                let refs = reference_set(members.clone()).unwrap_or_else(|_| members.collect::<Vec<_>>().join(", "));
                parents.push_str(&format!(" [elements {refs} within element {parent}]"));
            }
        }
        parents
    }

    // Adjacent static text and stand-alone buttons need distinct leads.
    // One geometric row can stay intact inside a simple record. Multiple
    // rows, named entries and controls keep their existing boundaries.
    fn flat_record(&self, block: &Block, plain: bool) -> Option<Vec<NodeId>> {
        if !self.projection.options.compact || block.children.is_empty() { return None; }
        let (mut row_seen, mut caption) = (false, false);
        let mut buttons = Vec::new();
        for key in &block.children {
            let child = self.plan.block(*key)?;
            let horizontal = child.layout == "record-row";
            let members = if horizontal {
                if row_seen || child.children.is_empty() { return None; }
                row_seen = true;
                &child.children[..]
            } else {
                std::slice::from_ref(key)
            };
            for &member in members {
                let id = self.ordered_leaf(member)?.id;
                if plain {
                    match crate::geometric::role(self.projection.node(id)?) {
                        "staticText" => caption = true,
                        "button" if !horizontal => buttons.push(id),
                        _ => {}
                    }
                }
            }
        }
        if !caption { buttons.clear(); }
        Some(buttons)
    }

    pub(super) fn write_visual_record(
        &mut self,
        key: BlockId,
        block: &'a Block,
        depth: usize,
        context: LayoutContext,
    ) -> Result<()> {
        // A trailing viewport note drops out of a status-only delta. Give
        // mixed bounds the same explicit ancestry as whole outside runs.
        let (depth, context) = if let Some(note) = self.record_viewport(key, &context)? {
            let heading = format!("{}{note}", "\t".repeat(depth));
            let context = nested(&context, &format!("viewport:record:{}", block.key), &heading).into();
            self.lines.push(heading);
            (depth + 1, context)
        } else {
            (depth, context)
        };
        let indent = "\t".repeat(depth);
        let first_line = self.lines.len();
        let first_node = self.order.len();
        let owner = block.primary_ref.map(|id| self.atom(id)).transpose()?;
        let mut lines = block.primary_ref.map(|id| self.atom_lines(id, false, true, None))
            .transpose()?.unwrap_or_default().into_iter();
        // A plain group already has a complete numbered heading. Keep the
        // rendered line (including any bounds note) and the full member IDs.
        let plain = self.projection.options.compact && block.record_entry_ref.is_none()
            && !block.children.is_empty() && owner.is_some_and(|atom| {
                !atom.source_description && atom.slots.is_empty() && atom.states.is_empty()
                    && atom.actions.is_empty() && !atom.actions_unavailable && !atom.coverage.partial()
                    && !self.local_control_role(atom.id)
            });
        let parents = self.record_parents(block);
        let heading = if let Some(entry) = block.record_entry_ref {
            format!("{indent}Item [entry {}]{parents}:", self.atom(entry)?.reference)
        } else if plain {
            let first = lines.next().ok_or(TextError::Invalid("visual record boundary"))?;
            format!("{indent}{first}{parents}:")
        } else if let Some(atom) = owner {
            format!("{indent}Item [element {}]{parents}:", atom.reference)
        } else {
            format!("{indent}Item{parents}:")
        };
        // The entry ref names the real source. The stable heading carries the
        // association in diffs even when a row's own content alone changes.
        let context: LayoutContext = nested(&context, &block.key, &heading).into();
        if let Some(atom) = owner {
            self.remember(atom.id, depth, &context, None)?;
            if plain {
                self.lines.push(heading);
            } else {
                let first = lines.next().ok_or(TextError::Invalid("visual record boundary"))?;
                if block.record_entry_ref == Some(atom.id) {
                    self.lines.push(format!("{indent}Entry{parents}: {first}"));
                } else {
                    let content = if block.record_entry_ref.is_none() {
                        first.strip_prefix(atom.reference.as_str()).and_then(|rest| rest.strip_prefix(' ')).unwrap_or(&first)
                    } else {
                        &first
                    };
                    self.lines.push(format!("{heading} {content}"));
                }
            }
            append_padded(&mut self.lines, depth + 1, lines);
            self.coverage(atom.id, depth)?;
        } else {
            self.lines.push(heading);
        }
        // Child renderers own their text, target identity, and diff context.
        // Join their lines only for a flat item with no trailing disclosures.
        if let Some(buttons) = self.flat_record(block, plain).filter(|_| self.lines.len() == first_line + 1) {
            let mixed = !buttons.is_empty();
            self.record_buttons.extend(buttons);
            let expected = 1 + block.children.len();
            self.defer(move |writer| {
                let lines = &writer.lines[first_line..];
                if lines.len() != expected { return Ok(()); }
                let targets = &writer.order[first_node..];
                if targets.iter().any(|id| writer.reading_endpoints.contains(id)) {
                    return Ok(());
                }
                let mut line = lines[0].trim_start_matches('\t').to_owned();
                if mixed {
                    writer.record_fields.push((line, super::RecordContext::Fields(expected - 1)));
                    return Ok(());
                }
                for (i, part) in lines[1..].iter().enumerate() {
                    // Keep | for one visual row. Atom fields quote semicolons,
                    // so literal text cannot impersonate another member.
                    line.push_str(if plain && i == 0 { " " } else { "; " });
                    line.push_str(part.trim_start_matches('\t'));
                }
                if super::width::width(&line) <= super::width::RECORD_COLUMNS {
                    writer.flow.edit(first_line..writer.lines.len(), 1);
                    writer.lines.truncate(first_line);
                    writer.lines.push(format!("{}{line}", "\t".repeat(depth)));
                }
                Ok(())
            });
        }
        self.write_ordered_children(&block.children, depth + 1, &context);
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use crate::{
        geometric::{Block, GeometricContext, GeometricPlan},
        geometry::Geometry,
        numbering::NodeId,
        projection::{Projection, ProjectionOptions},
        render::{
            atoms::{plan_atoms, AtomOptions},
            geometric::{render_geometric, WriterOptions},
        },
        wire::decode_json,
    };

    #[test]
    fn visual_records_show_native_entry_row_and_independent_actions() {
        let original = decode_json(br#"{
            "ref":"0", "role":"window", "children":[
                {"ref":"1", "role":"group", "pressable":true,"children":[
                    {"ref":"2", "role":"staticText", "name":"North Audit", "children":[]},
                    {"ref":"3", "role":"staticText", "name":"09:00", "children":[]},
                    {"ref":"4", "role":"button", "name":"More", "children":[]}
                ]},
                {"ref":"5", "role":"group", "pressable":true,"children":[
                    {"ref":"6", "role":"staticText", "name":"South Audit", "children":[]},
                    {"ref":"7", "role":"staticText", "name":"10:00", "children":[]},
                    {"ref":"8", "role":"button", "name":"More", "children":[]}
                ]},
                {"ref":"9", "role":"button", "name":"Archive", "children":[]},
                {"ref":"10", "role":"group", "name":"Unassigned", "children":[]}
            ]
        }"#)
        .unwrap();
        let aliases = (0..=10).map(|id| (id.to_string(), NodeId(id))).collect();
        let projection = Projection::prepare(original, &aliases,
            ProjectionOptions { compact: true, ..ProjectionOptions::default() }).unwrap();
        let context = GeometricContext {
            projection: &projection,
            geometry: &Geometry::new(),
            facts: None,
            shapes: None,
        };
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        let mut records = Vec::new();
        for entry in [1, 5] {
            let record = plan.source_block(NodeId(entry)).unwrap();
            let children = plan.block(record).unwrap().children.clone();
            let mut row = Block::new(
                format!("test-record-row:{entry}"),
                "content",
                None,
                children[..2].to_vec(),
            );
            row.layout = "record-row";
            let row = plan.insert(row);
            let block = plan.block_mut(record).unwrap();
            block.kind = "record";
            block.layout = "visual-record";
            block.record_entry_ref = Some(NodeId(if entry == 1 { 1 } else { 8 }));
            block.children = vec![row, children[2]];
            records.push(record);
        }
        let no_entry = plan.source_block(NodeId(10)).unwrap();
        let block = plan.block_mut(no_entry).unwrap();
        block.kind = "record";
        block.layout = "visual-record";
        records.push(no_entry);
        let mut collection = Block::new("test-records".into(), "collection", None, records);
        collection.layout = "record-blocks";
        let collection = plan.insert(collection);
        let other = plan.source_block(NodeId(9)).unwrap();
        let root = plan.roots[0];
        plan.block_mut(root).unwrap().children = vec![collection, other];

        let atoms = plan_atoms(&projection, &AtomOptions::default()).unwrap();
        let outside = [NodeId(4)].into_iter().collect();
        let edge = [NodeId(2)].into_iter().collect();
        let options = WriterOptions {
            outside_viewport: Some(&outside),
            intersects_viewport: Some(&edge),
            ..Default::default()
        };
        let section = render_geometric(&plan, &projection, &atoms, &options, &mut Default::default()).unwrap().section;
        let body = section.text;
        assert_eq!(section.nodes.len(), 11);
        assert!(body.contains("Entry: 1 container"), "{body}");
        assert!(body.contains("Item [entry 8]:"), "{body}");
        assert!(body.lines().any(|line| line.contains("Entry: 1 container") && line.contains("4 button More")), "{body}");
        assert!(body.contains("Item [element 10]: container Unassigned"), "{body}");
        assert!(!body.lines().any(|line| line.trim_start().starts_with("10 container")), "{body}");
        assert!(
            body.lines().any(|line| line.contains("North Audit | 3 ") && line.contains("09:00")),
            "{body}",
        );
        assert!(
            body.contains("4 button More") && body.contains("8 button More") && body.contains("9 button Archive"),
            "{body}",
        );
        assert!(body.contains("Viewport (reported bounds): outside 4. crosses edge 2"), "{body}");
        let member = section.nodes.iter().find(|node| node.reference == "6").unwrap();
        assert!(member.layout.iter().any(|(_, heading)| heading.contains("Item [entry 8]")));
    }
}
