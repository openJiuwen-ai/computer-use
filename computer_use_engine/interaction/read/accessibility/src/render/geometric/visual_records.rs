// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Render independently sourced members of a verified visual record.

use super::{
    append_padded, nested, reference_set, Block, BlockId, LayoutContext, Result, TextError, Writer,
};

impl<'a> Writer<'a> {
    fn record_viewport(&self, id: BlockId) -> Result<Option<String>> {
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

    pub(super) fn write_visual_record(
        &mut self,
        key: BlockId,
        block: &'a Block,
        depth: usize,
        context: LayoutContext,
    ) -> Result<()> {
        let indent = "\t".repeat(depth);
        let first_line = self.lines.len();
        let first_node = self.order.len();
        let heading = if let Some(entry) = block.record_entry_ref {
            format!("{indent}Item [entry {}]:", self.atom(entry)?.reference)
        } else if let Some(owner) = block.primary_ref {
            format!("{indent}Item [element {}]:", self.atom(owner)?.reference)
        } else {
            format!("{indent}Item:")
        };
        // The entry ref names the real source. The stable heading carries the
        // association in diffs even when a row's own content alone changes.
        let context: LayoutContext = nested(&context, &block.key, &heading).into();
        if let Some(entry) = block.record_entry_ref.filter(|entry| Some(*entry) == block.primary_ref) {
            self.remember(entry, depth, &context, None)?;
            let mut lines = self.atom_lines(entry, false, true, None)?.into_iter();
            let first = lines.next().ok_or(TextError::Invalid("visual record entry"))?;
            self.lines.push(format!("{indent}Entry: {first}"));
            append_padded(&mut self.lines, depth + 1, lines);
            self.coverage(entry, depth)?;
        } else if let Some(owner) = block.primary_ref {
            self.remember(owner, depth, &context, None)?;
            let atom = self.atom(owner)?;
            let mut lines = self.atom_lines(owner, false, true, None)?.into_iter();
            let first = lines.next().ok_or(TextError::Invalid("visual record boundary"))?;
            let content = if block.record_entry_ref.is_none() {
                first.strip_prefix(atom.reference.as_str()).and_then(|rest| rest.strip_prefix(' ')).unwrap_or(&first)
            } else {
                &first
            };
            self.lines.push(format!("{heading} {content}"));
            append_padded(&mut self.lines, depth + 1, lines);
            self.coverage(owner, depth)?;
        } else {
            self.lines.push(heading);
        }
        if let Some(note) = self.record_viewport(key)? {
            self.defer(move |writer| {
                writer.lines.push(format!("{indent}\t{note}"));
                Ok(())
            });
        }
        // Child renderers own their text, target identity, and diff context.
        // Join their lines only for a flat item with no trailing disclosures.
        let simple_member = |id| self.ordered_leaf(id).is_some();
        let flat = !block.children.is_empty() && block.children.iter().all(|&id| {
            simple_member(id) || self.plan.block(id).is_some_and(|child| child.layout == "record-row"
                && !child.children.is_empty() && child.children.iter().copied().all(simple_member))
        });
        if self.projection.options.compact && flat && self.lines.len() == first_line + 1
            && block.children.iter().filter(|&&id| self.plan.block(id).is_some_and(|b| b.layout == "record-row")).count() <= 1
        {
            let expected = 1 + block.children.len();
            self.defer(move |writer| {
                let lines = &writer.lines[first_line..];
                if lines.len() != expected { return Ok(()); }
                let targets = &writer.order[first_node..];
                if writer.plan.reading_edges.iter().any(|(a,b)| targets.contains(a) || targets.contains(b)) {
                    return Ok(());
                }
                let line = lines.iter().map(|part| part.trim_start_matches('\t')).collect::<Vec<_>>().join("  ");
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
            atoms: None,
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
