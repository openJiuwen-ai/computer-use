// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Build comparison evidence directly from the plans retained for rendering.

use std::collections::{HashMap, HashSet};

use super::{
    anchored_region, compare_rows, covers_selection, pair, sequence, ComparisonEvidence, ComparisonRoot, CurrentTree, Digest,
    DisplayOptions, InvalidPreparedComparison, LayoutOrders, Projection, Result, Scope, Signatures, Value,
};
use crate::{
    accounting::inactive_selection_intervals,
    capture::PreparedCapture,
    collections::CollectionDocument,
    compact::{CompactBranch, CompactRoot},
    content::MemberMode,
    delivery_budget::DeliveryBudget,
    disclosure::groups::GroupKind,
    geometric::{BlockId, GeometricPlan},
    numbering::NodeId,
    render::atoms::{ClaimKind, Placement},
};

fn string(value: &str) -> Value { Value::text(value.to_owned()) }

fn number<T>(value: T) -> Value
where
    T: Copy + ToString,
    i64: TryFrom<T>,
{
    i64::try_from(value).map(Value::Int).unwrap_or_else(|_| Value::BigInt(value.to_string()))
}

fn reference(projection: &Projection, id: NodeId) -> Result<&str> {
    projection.node(id).map(|node| node.reference.as_str())
        .ok_or(InvalidPreparedComparison::Evidence("comparison plan reference"))
}

fn references(projection: &Projection, refs: &[NodeId]) -> Result<Value> {
    Ok(Value::Seq(refs.iter().map(|id| reference(projection, *id).map(string)).collect::<Result<_>>()?))
}

fn optional_reference(projection: &Projection, id: Option<NodeId>) -> Result<Value> {
    id.map(|id| reference(projection, id).map(string)).transpose().map(|value| value.unwrap_or(Value::Null))
}

/// Arena keys belong to the capture that first computed this layout. They
/// are useful for local indexing only. A comparison spans two publications,
/// where identifiers must follow the current binding and survive ordinal
/// changes in another capture. Compute synthetic identities bottom-up once.
fn published_keys(
    interface: &GeometricPlan, projection: &Projection, budget: &mut DeliveryBudget<'_>,
) -> Result<HashMap<BlockId, String>> {
    let mut keys = HashMap::new();
    let mut active = HashSet::new();
    let mut pending: Vec<_> = interface.roots.iter().map(|&id| (id, false)).collect();
    while let Some((id, exiting)) = pending.pop() {
        let block = interface.block(id).ok_or(InvalidPreparedComparison::Evidence("comparison layout block"))?;
        if !exiting {
            budget.step()?;
            if !active.insert(id) { return Err(InvalidPreparedComparison::Evidence("cyclic comparison layout")); }
            pending.push((id, true));
            pending.extend(block.children.iter().map(|&child| (child, false)));
            continue;
        }
        active.remove(&id);
        let key = if let Some(owner) = block.primary_ref {
            format!("element:{}", reference(projection, owner)?)
        } else if block.layout == "logical-records" {
            // Each row has its own signature. A neighbouring row changing
            // membership must not invalidate the entire collection.
            block.layout.to_owned()
        } else {
            let members = block.children.iter().map(|child| keys.get(child).map(String::as_str)
                .ok_or(InvalidPreparedComparison::Evidence("comparison member key"))).collect::<Result<Vec<_>>>()?;
            crate::geometric::synthetic_key(block.kind, block.layout, &members)
        };
        keys.insert(id, key);
    }
    Ok(keys)
}

fn keys(published: &HashMap<BlockId, String>, ids: &[BlockId]) -> Result<Value> {
    Ok(Value::Seq(ids.iter().map(|id| published.get(id).map(|key| string(key))
        .ok_or(InvalidPreparedComparison::Evidence("comparison layout key"))).collect::<Result<_>>()?))
}

fn block_signatures(
    root: &CompactRoot, out: &mut HashMap<String, Digest>, orders: &mut LayoutOrders, budget: &mut DeliveryBudget<'_>,
) -> Result<HashMap<BlockId, String>> {
    enum Visit { Enter(BlockId, Option<NodeId>), Exit(BlockId) }
    let interface = &root.interface;
    let projection = &root.projection;
    let published = published_keys(interface, projection, budget)?;
    let patterns: HashMap<_, _> = interface.geometric_patterns.iter().map(|pattern| (pattern.owner, pattern)).collect();
    let mut path = Vec::new();
    let mut active = HashSet::new();
    let mut pending: Vec<_> = interface.roots.iter().rev().map(|id| Visit::Enter(*id, None)).collect();
    while let Some(visit) = pending.pop() {
        let (id, owner) = match visit {
            Visit::Enter(id, owner) => (id, owner),
            Visit::Exit(id) => {
                path.pop();
                active.remove(&id);
                continue;
            }
        };
        budget.step()?;
        let block = interface.block(id).ok_or(InvalidPreparedComparison::Evidence("comparison layout block"))?;
        if block.primary_ref.is_some_and(|id| root.represented_by_outline_row(id)) {
            pending.extend(block.children.iter().rev().map(|&child| Visit::Enter(child, owner)));
            continue;
        }
        if !active.insert(id) { return Err(InvalidPreparedComparison::Evidence("cyclic comparison layout")); }
        // Order is a local layout fact. Inheriting sibling lists in every
        // descendant's signature would invalidate unrelated records.
        if let (Some(owner), Some(child)) = (owner, block.primary_ref) {
            orders.entry(reference(projection, owner)?.to_owned()).or_default()
                .push(reference(projection, child)?.to_owned());
        }
        let synthetic = block.primary_ref.is_none();
        let anchored = anchored_region(block.kind, synthetic, block.position.as_deref(), block.label_ref.is_some());
        let logical_records = block.layout == "logical-records";
        let member_roles = block.member_roles.iter().map(|(id, role)| Ok(Value::Seq(vec![
            string(reference(projection, *id)?), string(role),
        ]))).collect::<Result<_>>()?;
        let mut parts = vec![
            pair("key", if anchored { Value::Null } else { string(&published[&id]) }),
            pair("kind", string(block.kind)),
            pair("layout", string(block.layout)),
            pair("primary_ref", optional_reference(projection, block.primary_ref)?),
            pair("source_refs", references(projection, &block.source_refs)?),
            pair("children", if synthetic && !anchored && !logical_records { keys(&published, &block.children)? } else { Value::Seq(Vec::new()) }),
            pair("origin", string(block.origin)),
            pair("position", block.position.as_deref().map_or(Value::Null, string)),
            pair("label_ref", optional_reference(projection, block.label_ref)?),
            pair("shared_prefix_ref", optional_reference(projection, block.shared_prefix_ref)?),
            pair("columns", Value::Seq(block.columns.iter().map(|column| string(column)).collect())),
            pair("column_prefix_refs", Value::Seq(block.column_prefix_refs.iter().map(|id| optional_reference(projection, *id)).collect::<Result<_>>()?)),
            pair("region_role", block.region_role.map_or(Value::Null, string)),
            pair("field_target_ref", optional_reference(projection, block.field_target_ref)?),
            pair("member_roles", Value::Seq(member_roles)),
            pair("heading_style", string(block.heading_style)),
            pair("visual_unit", if block.visual_unit { string("control") } else { Value::Null }),
            pair("column_slots", Value::Seq(block.column_slots.iter().map(|slot| slot.map_or(Value::Null, number)).collect())),
            pair("column_alignments", Value::Seq(block.column_alignments.iter().map(|alignment| string(alignment)).collect())),
            pair("record_entry_ref", optional_reference(projection, block.record_entry_ref)?),
        ];
        if !block.column_spans.is_empty() { parts.push(pair("column_spans", crate::geometric::columns::span_value(&block.column_spans))); }
        if let Some(pattern) = patterns.get(&id) {
            parts.extend([
                pair("pattern_kind", string(pattern.kind)),
                pair("pattern_columns", number(pattern.column_count)),
            ]);
            if pattern.kind != "logical-cells" {
                let rows = pattern.rows.iter().map(|row| Ok(Value::Seq(vec![
                    optional_reference(projection, row.reference)?, keys(&published, &row.members)?,
                    Value::Seq(row.slots.iter().map(|slot| slot.map_or(Value::Null, number)).collect()),
                ]))).collect::<Result<_>>()?;
                parts.extend([
                    pair("pattern_rows", Value::Seq(rows)),
                    pair("pattern_remaining", keys(&published, &pattern.remaining_keys)?),
                ]);
            }
        }
        path.push(Signatures::default().value(&Value::Seq(parts)));
        let digest = sequence(&path);
        for id in &block.source_refs {
            out.insert(reference(projection, *id)?.to_owned(), digest);
        }
        pending.push(Visit::Exit(id));
        let owner = block.primary_ref.or(owner);
        pending.extend(block.children.iter().rev().map(|child| Visit::Enter(*child, owner)));
    }
    Ok(published)
}

fn viewport_table_layouts(
    projection: &Projection, collections: &CollectionDocument, evidence: &mut ComparisonEvidence,
) -> Result<()> {
    let mut add = |source: NodeId, placement: Value| -> Result<()> {
        let digest = Signatures::default().value(&placement);
        evidence.layouts.entry(reference(projection, source)?.to_owned())
            .and_modify(|previous| *previous = sequence(&[*previous, digest])).or_insert(digest);
        Ok(())
    };
    for table in collections.tables.values().filter(|table| table.layout == "viewport-table") {
        let owner = reference(projection, table.reference)?;
        let headings = table.headings.iter().enumerate().map(|(i,heading)| match heading {
            Some(h) => h.caption(projection).ok_or(InvalidPreparedComparison::Evidence("viewport table heading source")),
            None => Ok(format!("Column {}", i+1)),
        }).collect::<Result<Vec<_>>>()?;
        evidence.viewport_columns.insert(owner.to_owned(), headings.join(" | "));
        let members = table.rows.iter().map(|row| row.reference).chain(table.remaining_refs.iter().copied())
            .map(|id| reference(projection, id).map(str::to_owned)).collect::<Result<Vec<_>>>()?;
        evidence.layout_orders.insert(owner.to_owned(), members);
        for row in &table.rows {
            add(row.reference, Value::Seq(vec![string("viewport-table-row"), string(owner)]))?;
            for cell in &row.cells {
                add(cell.reference, Value::Seq(vec![
                    string("viewport-table-cell"), string(owner), string(reference(projection, row.reference)?),
                    number(cell.column), number(cell.column_span), number(cell.row_span),
                ]))?;
            }
        }
    }
    Ok(())
}

fn collection_fields(root: &CompactRoot, evidence: &mut ComparisonEvidence) -> Result<()> {
    for table in root.collections.tables.values() {
        for detail in &table.detail_fields {
            evidence.collection_details.entry(detail.reference).or_default().insert(detail.key.to_owned());
        }
        for row in &table.rows {
            if let Some(cell) = &row.represented_cell {
                let fields = cell.fields.iter().map(|slot| (slot.key.clone(), slot.value.clone())).collect();
                evidence.row_cell_fields.insert(row.reference, Value::Map(fields));
            }
        }
        for run in &table.outline_level_runs {
            let rows = &table.rows[run.rows.clone()];
            let heading = Value::Seq(vec![
                string(reference(&root.projection, table.reference)?),
                number(run.level),
            ]);
            for row in rows {
                evidence.outline_levels.insert(row.reference, heading.clone());
            }
        }
    }
    Ok(())
}

fn readable_signatures(
    root: &CompactRoot, published: &HashMap<BlockId, String>, out: &mut HashMap<String, Value>,
    budget: &mut DeliveryBudget<'_>,
) -> Result<()> {
    let mut by_source = HashMap::<_, Vec<_>>::new();
    for (index, (key, heading)) in root.readable.headings.iter().enumerate() {
        let name = published.get(key).ok_or(InvalidPreparedComparison::Evidence("heading key"))?;
        for &source in std::iter::once(&heading.reference).chain(&heading.sources) {
            let entries = by_source.entry(source).or_default();
            if !entries.last().is_some_and(|(_, previous)| *previous == index) {
                entries.push((name, index));
            }
        }
    }
    for (id, style) in &root.readable.nodes {
        budget.step()?;
        let projection = &root.projection;
        let style = Value::Seq(vec![
            Value::Seq(style.note_slots.iter().map(|key| string(key)).collect()),
            Value::Seq(style.block_slots.iter().map(|key| string(key)).collect()),
            Value::Seq(style.note_actions.iter().copied().map(number).collect()),
            style.toggle_slot.map_or(Value::Null, string),
            style.toggle.map_or(Value::Null, |toggle| string(toggle.literal())),
            Value::Bool(style.notes_only),
            references(projection, &style.visual_row)?,
        ]);
        let headings = by_source.get(id).into_iter().flatten().map(|&(key, index)| {
            let heading = &root.readable.headings[index].1;
            Ok(Value::Seq(vec![
                string(key),
                string(reference(projection, heading.reference)?),
                heading.caption.as_ref().map_or(Value::Null, |slot| Value::Seq(vec![string(&slot.key), slot.value.clone()])),
                references(projection, &heading.sources)?,
                heading.shared_index.map_or(Value::Null, number),
                Value::Bool(heading.transparent),
            ]))
        }).collect::<Result<_>>()?;
        out.insert(reference(projection, *id)?.to_owned(), Value::Seq(vec![style, Value::Seq(headings)]));
    }
    Ok(())
}

fn group_signatures(root: &CompactRoot, out: &mut HashMap<String, Value>, budget: &mut DeliveryBudget<'_>) -> Result<()> {
    let projection = &root.projection;
    for group in &root.groups.groups {
        budget.step()?;
        let fragments = group.head.iter().chain(&group.tail).map(|part| Ok(Value::Seq(vec![
            string(reference(projection, part.source.source)?), string(&part.source.attribute),
            number(part.start), number(part.end),
        ]))).collect::<Result<_>>()?;
        let outline = group.outline.iter().map(|entry| Ok(Value::Seq(vec![
            string(reference(projection, entry.source)?), string(&entry.slot.key),
        ]))).collect::<Result<_>>()?;
        let mut signature = vec![
            string(match group.kind { GroupKind::Content => "content", GroupKind::Records => "records", GroupKind::Background => "background" }),
            references(projection, &group.projected_refs)?,
            group.captured_records.map_or(Value::Null, number),
            Value::Seq(fragments), Value::Seq(outline),
        ];
        if let Some(background) = &group.background {
            let states = background.state_facts.iter().map(|(source, key, value)| Ok(Value::Seq(vec![
                string(reference(projection, *source)?), string(key), value.clone(),
            ]))).collect::<Result<_>>()?;
            signature.extend([
                number(background.window_ref),
                Value::Seq(background.blockers.iter().copied().map(number).collect()),
                Value::Bool(background.directory_complete),
                references(projection, &background.important_refs)?,
                references(projection, &background.uncertain_refs)?,
                references(projection, &background.nested_windows)?,
                Value::Seq(states),
            ]);
        } else if group.kind == GroupKind::Background {
            return Err(InvalidPreparedComparison::Evidence("background comparison facts"));
        }
        let signature = Value::Seq(signature);
        for id in &group.projected_refs {
            out.insert(reference(projection, *id)?.to_owned(), signature.clone());
        }
    }
    Ok(())
}

fn field_signatures(root: &CompactRoot, out: &mut HashMap<String, Value>, budget: &mut DeliveryBudget<'_>) -> Result<()> {
    for field in &root.fields.fields {
        budget.step()?;
        let target = reference(&root.projection, field.target)?;
        let slots = field.slots.iter().map(|slot| Value::Seq(vec![
            string(&slot.key), slot.label.map_or(Value::Null, string), slot.value.clone(), string(slot.format.name()),
            string(match slot.placement { Placement::Caption => "caption", Placement::Inline => "inline", Placement::Block => "block" }),
        ])).collect();
        out.insert(target.to_owned(), Value::Seq(slots));
        for member in &field.members {
            budget.step()?;
            let mode = match member.mode {
                MemberMode::Complete => "complete",
                MemberMode::ActionSource => "action-source",
                MemberMode::Composed => "composed",
                MemberMode::CaptionReference => "caption-reference",
                MemberMode::DisplayText => "display-text",
                MemberMode::Decoration => "decoration",
                MemberMode::RepeatedCaption => "repeated-caption",
                MemberMode::EmptyOffscreen => "empty-offscreen",
                MemberMode::Template => "template",
                MemberMode::ContextTitle => "context-title",
            };
            let slots = member.consumed_slots.iter().map(|slot| string(slot)).collect();
            out.insert(reference(&root.projection, member.source)?.to_owned(), Value::Seq(vec![
                string(target), string(mode), Value::Seq(slots),
            ]));
        }
    }
    Ok(())
}

pub(crate) fn prepare_compact_comparison(
    scope: Scope,
    options: DisplayOptions,
    indent: i64,
    capture: &PreparedCapture,
    roots: &[CompactBranch],
    budget: &mut DeliveryBudget<'_>,
) -> Result<CurrentTree> {
    if roots.len() != capture.branches.len() {
        return Err(InvalidPreparedComparison::Evidence("comparison root inventory"));
    }
    let snapshot = &capture.capture.snapshot;
    let use_inactive = roots.iter().filter_map(CompactBranch::projected).any(|root| {
        let options = &root.projection.options;
        options.compact && options.public_api && options.share_descriptions
    });
    let inactive = use_inactive.then(|| inactive_selection_intervals(snapshot, &capture.semantic, capture.capture.tokens()))
        .transpose().map_err(|_| InvalidPreparedComparison::Evidence("comparison selection summary"))?;
    let mut evidence = ComparisonEvidence::default();
    let invalid = || InvalidPreparedComparison::Evidence("comparison root inventory");
    let members = capture.branches.iter().map(|branch| branch.member_refs().map_err(|_| invalid()))
        .collect::<Result<Vec<_>>>()?;
    let mut comparison_roots = Vec::with_capacity(roots.len());
    for ((root, original), members) in roots.iter().zip(&capture.branches).zip(&members) {
        let reference_id = original.reference().ok_or_else(invalid)?;
        let projected = root.projected();
        comparison_roots.push(ComparisonRoot {
            reference: reference_id, members, projection: projected.map(|root| root.projection.as_ref()),
            compact: projected,
        });
        let version = projected.map(|_| "geometric-4".to_owned());
        evidence.versions.insert(reference_id.to_owned(), version);
        let Some(root) = projected else { continue };
        let projection = &root.projection;
        let published = block_signatures(root, &mut evidence.layouts, &mut evidence.layout_orders, budget)?;
        viewport_table_layouts(projection, &root.collections, &mut evidence)?;
        collection_fields(root, &mut evidence)?;
        readable_signatures(root, &published, &mut evidence.readable_layouts, budget)?;
        group_signatures(root, &mut evidence.group_layouts, budget)?;
        field_signatures(root, &mut evidence.field_layouts, budget)?;
        evidence.viewport_notes.insert(reference_id.to_owned(), root.viewport_notes.clone());
        for &id in &root.outside_window_fields {
            evidence.outside.insert(reference(projection, id)?.to_owned());
        }
        let options = &projection.options;
        if options.compact && options.public_api && options.share_descriptions {
            let inactive = inactive.as_ref().expect("inactive proof requested for compact root");
            for atom in root.atoms.atoms.values() {
                budget.step()?;
                if let Some(interval) = inactive.get(&atom.reference) {
                    if atom.claims.iter().any(|claim| {
                        claim.kind == ClaimKind::TextSelectionSummary && claim.fact.attribute == "selectionRange"
                            && claim.fact.source == atom.id && claim.target == atom.id && covers_selection(interval, &claim.value)
                    }) {
                        evidence.selected.insert(atom.reference.clone());
                    }
                }
            }
        }
    }
    compare_rows(scope, options, indent, &capture.semantic, &snapshot.facts, &comparison_roots, evidence, inactive.as_ref(), budget)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        capture::{FailedPreparation, ReadCapture},
        collections::tests::{run_with_geometry, viewport_fixture},
        compact::CompactSnapshot,
        diff::{plan_document_diff, ComparisonDocument, Mode},
        geometric::GeometricContext,
        numbering::SessionAliases,
        projection::ProjectionOptions,
        render::fallback::{FailureStage, PresentationFailure},
        wire::decode_json,
    };

    fn sibling_fixture() -> CompactSnapshot {
        let raw = decode_json(br#"{"kind":"observation","session":"driver","platform":"macos","roots":["window"],
        "nodes":[{"id":"window","source":"macos.ax","kind":"element","nativeType":"AXUIElement","properties":[
          {"key":["macos.ax","AXRole"],"value":{"nativeType":"CFString","data":"AXWindow"}},
          {"key":["macos.ax","AXChildren"],"value":{"nativeType":"CFArray","data":{"items":[
            {"nativeType":"AXUIElement","data":{"ref":"a"}},{"nativeType":"AXUIElement","data":{"ref":"b"}}
          ]}},"read":{"complete":true,"details":[["relation",{"nativeType":"provider","data":true}],
            ["certainty",{"nativeType":"provider","data":"confirmed"}],
            ["state",{"nativeType":"provider","data":"complete"}]]}}]},
          {"id":"a","source":"macos.ax","kind":"element","nativeType":"AXUIElement","properties":[
            {"key":["macos.ax","AXRole"],"value":{"nativeType":"CFString","data":"AXButton"}},
            {"key":["macos.ax","AXTitle"],"value":{"nativeType":"CFString","data":"First"}}]},
          {"id":"b","source":"macos.ax","kind":"element","nativeType":"AXUIElement","properties":[
            {"key":["macos.ax","AXRole"],"value":{"nativeType":"CFString","data":"AXButton"}},
            {"key":["macos.ax","AXTitle"],"value":{"nativeType":"CFString","data":"Second"}}]}],
        "read":{"intervalNs":[1,2],"details":[["surface",{"nativeType":"CFString","data":"window-surface"}],
          ["observation_id",{"nativeType":"CFString","data":"capture"}]]}}"#).unwrap();
        let capture = ReadCapture::from_wire_value(&raw, Some("window".to_owned()), Vec::new()).unwrap();
        let mut session = SessionAliases::new("driver".to_owned());
        let aliases = capture.initial_aliases(&mut session).unwrap();
        let prepared = capture.prepare(&aliases, ProjectionOptions {
            compact: true, public_api: true, defer_visual_composition: true, ..Default::default()
        }).unwrap();
        CompactSnapshot::prepare(prepared, None, 0, None).unwrap()
    }

    #[test]
    fn a_change_of_action_availability_or_target_is_in_the_delivered_row() {
        use crate::render::atoms::Action;
        fn frame(available: bool, target: &str) -> (CurrentTree, crate::render::RenderedSnapshot) {
            let mut compact = sibling_fixture();
            let CompactBranch::Projected(root) = &mut compact.roots[0] else { unreachable!() };
            let id = NodeId(1);
            let atom = root.atoms.atoms.get_mut(&id).unwrap();
            atom.actions = vec![Action {
                source: id, reference: atom.reference.clone(), name: "Apply".into(), label: "Apply".into(),
                ambiguous: false, toolbar_invoke: false, item_invoke: false, description_alias: false, catalogue_index: 0,
                record: Value::Map(vec![
                    ("name".into(), string("Apply")), ("kind".into(), string("custom")),
                    ("available".into(), Value::Bool(available)), ("target".into(), Value::Seq(vec![string(target)])),
                ]),
            }];
            let mut budget = Default::default();
            let body = compact.render(&mut budget).unwrap().body;
            let current = compact.delivered_comparison(vec![], 0, &body, 0, &mut budget).unwrap();
            (current, body)
        }
        let (original, old_body) = frame(true, "name");
        let refs = original.comparison.nodes.iter().map(|n| (n.reference.clone(), format!("native-{}", n.reference))).collect();
        let baseline = ComparisonDocument { trees: vec![original.comparison] };
        for (available, target) in [(false, "name"), (true, "value")] {
            let (current, body) = frame(available, target);
            let plan = plan_document_diff(Some(&baseline), Some(&[current]), &refs, &refs, &HashSet::new()).unwrap();
            let text = body.text();
            let row = text.lines().find(|s| s.contains("Apply")).unwrap();
            assert!(!old_body.text().lines().any(|s| s == row));
            assert_eq!(plan.mode, Mode::Diff);
            assert!(crate::render::tree_part(&body, 0, false, Some(&plan), 0).0.lines()
                .any(|s| s.strip_prefix('~') == Some(row)));
        }
    }

    #[test]
    fn finalized_sibling_order_changes_are_visible_without_source_changes() {
        let options = DisplayOptions { compact: true, public_api: true, details: false };
        let mut compact = sibling_fixture();
        let before = compact.comparison(vec![], options, 0, &mut Default::default()).unwrap();
        let CompactBranch::Projected(root) = &mut compact.roots[0] else { panic!("fixture loses projection"); };
        let root_id = root.interface.roots[0];
        let children = &mut std::sync::Arc::make_mut(&mut root.interface).block_mut(root_id).unwrap().children;
        assert_eq!(children.len(), 2);
        children.swap(0, 1);
        let after = compact.comparison(vec![], options, 0, &mut Default::default()).unwrap();
        assert_eq!(before.comparison.nodes, after.comparison.nodes);
        let baseline = ComparisonDocument { trees: vec![before.comparison] };
        let refs = HashMap::from_iter(after.comparison.nodes.iter().map(|node| {
            (node.reference.clone(), format!("native-{}", node.reference))
        }));
        let delta = plan_document_diff(Some(&baseline), Some(&[after]), &refs, &refs, &HashSet::new()).unwrap();
        assert_eq!(delta.mode, Mode::Diff);
        let tree = delta.trees[0].as_ref().unwrap();
        assert!(tree.changes().is_empty());
        assert_eq!(tree.layout_changed.len(), 1);
        assert_eq!(tree.layout_changed[0].owner, "0");
        assert_eq!(tree.layout_changed[0].placements, [(None, vec!["2".to_owned()])]);
    }

    #[test]
    fn entry_changes_invalidate_only_the_visual_record() {
        let options = DisplayOptions { compact: true, public_api: true, details: false };
        let mut compact = sibling_fixture();
        let CompactBranch::Projected(root) = &mut compact.roots[0] else { panic!("fixture loses projection"); };
        let record_id = root.interface.block(root.interface.roots[0]).unwrap().children[0];
        let record = std::sync::Arc::make_mut(&mut root.interface).block_mut(record_id).unwrap();
        record.layout = "visual-record";
        record.record_entry_ref = record.primary_ref;
        let before = compact.comparison(vec![], options, 0, &mut Default::default()).unwrap();
        let CompactBranch::Projected(root) = &mut compact.roots[0] else { unreachable!(); };
        std::sync::Arc::make_mut(&mut root.interface).block_mut(record_id).unwrap().record_entry_ref = None;
        let after = compact.comparison(vec![], options, 0, &mut Default::default()).unwrap();
        let refs = HashMap::from_iter(after.comparison.nodes.iter().map(|node| {
            (node.reference.clone(), format!("native-{}", node.reference))
        }));
        let baseline = ComparisonDocument { trees: vec![before.comparison] };
        let delta = plan_document_diff(Some(&baseline), Some(&[after]), &refs, &refs, &HashSet::new()).unwrap();
        let tree = delta.trees[0].as_ref().unwrap();
        assert_eq!(tree.changes(), &[("1".to_owned(), crate::diff::Change::Modified)]);
        assert!(tree.layout_changed.is_empty());
    }

    #[test]
    fn viewport_table_tracks_partition_even_when_order_stays_the_same() {
        let (projection, facts, mut geometry) = viewport_fixture(false);
        let original = run_with_geometry(&projection, &facts, &geometry);
        let mut before = ComparisonEvidence::default();
        viewport_table_layouts(&projection, &original, &mut before).unwrap();

        geometry.get_mut(&NodeId(0)).unwrap().height = 120.;
        let mut updated = run_with_geometry(&projection, &facts, &geometry);
        let mut after = ComparisonEvidence::default();
        viewport_table_layouts(&projection, &updated, &mut after).unwrap();
        assert_eq!(before.layout_orders, after.layout_orders);
        assert_eq!(before.viewport_columns, after.viewport_columns);
        let changed: HashSet<_> = after.layouts.iter().filter(|(reference, digest)| {
            before.layouts.get(reference.as_str()) != Some(*digest)
        }).map(|(reference, _)| reference.as_str()).collect();
        assert_eq!(changed, HashSet::from(["12", "13", "14"]));

        updated.tables.get_mut(&NodeId(1)).unwrap().headings[0].as_mut().unwrap().label = "Filename".to_owned();
        let mut renamed = ComparisonEvidence::default();
        viewport_table_layouts(&projection, &updated, &mut renamed).unwrap();
        assert_eq!(renamed.layouts, after.layouts);
        assert_eq!(renamed.viewport_columns["1"], "Filename [element 2, label 3] | Size [element 4, label 5]");
        assert_eq!(renamed.layout_orders, after.layout_orders);
    }

    #[test]
    fn compact_comparison_reuses_the_exact_typed_block_paths() {
        let raw = decode_json(br#"{"kind":"observation","session":"driver","platform":"macos","roots":["window"],
        "nodes":[{"id":"window","source":"macos.ax","kind":"element","nativeType":"AXUIElement","properties":[
          {"key":["macos.ax","AXRole"],"value":{"nativeType":"CFString","data":"AXWindow"}},
          {"key":["macos.ax","AXTitle"],"value":{"nativeType":"CFString","data":"Comparison fixture"}}]}],
        "read":{"intervalNs":[1,2],"details":[["surface",{"nativeType":"CFString","data":"window-surface"}],
          ["observation_id",{"nativeType":"CFString","data":"capture"}]]}}"#).unwrap();
        let capture = ReadCapture::from_wire_value(&raw, Some("window".to_owned()), Vec::new()).unwrap();
        let mut reader = SessionAliases::new("driver".to_owned());
        let aliases = capture.initial_aliases(&mut reader).unwrap();
        let prepared = capture.prepare(&aliases, ProjectionOptions {
            compact: true, public_api: true, defer_visual_composition: true, ..Default::default()
        }).unwrap();
        let mut compact = CompactSnapshot::prepare(prepared, None, 0, None).unwrap();
        let root = compact.roots[0].projected().unwrap();
        let geometry = capture.geometry();
        let context = GeometricContext {
            projection: &root.projection, geometry: &geometry, facts: Some(&capture.snapshot), shapes: None,
        };
        let interface = root.interface.to_value(&context).unwrap();
        let mut from_records = HashMap::new();
        super::super::layout_signatures(&interface, &mut from_records).unwrap();
        let mut from_typed = HashMap::new();
        block_signatures(root, &mut from_typed, &mut LayoutOrders::new(), &mut Default::default()).unwrap();
        assert_eq!(from_typed, from_records);

        let options = DisplayOptions { compact: true, public_api: true, details: false };
        let current = compact.comparison(vec![Some("window-surface".to_owned())], options, 2, &mut Default::default()).unwrap();
        assert_eq!(current.comparison.nodes.len(), 1);
        assert_eq!(current.comparison.nodes[0].depth, 2);
        assert_eq!(current.roots[0].members, ["0"]);
        let fields = root.projection.node(root.projection.root).unwrap().fields.clone();
        let expected = Signatures::default().capture_with_layout(&fields, from_records.get("0").copied());
        assert_eq!(current.comparison.nodes[0].signature, expected.0);
        assert_eq!(current.comparison.nodes[0].content, expected.1);

        assert!(!current.comparison.failed);
        compact.roots[0] = CompactBranch::Uncompressed(FailedPreparation {
            references: vec!["0".to_owned()],
            failure: PresentationFailure {
                error: "ValueError",
                detail: "original projection contract".to_owned(),
                stage: FailureStage::Preparation,
            },
        });
        let fallback = compact.comparison(vec![Some("window-surface".to_owned())], options, 2, &mut Default::default()).unwrap();
        assert!(fallback.comparison.failed);
        assert_eq!(fallback.comparison.versions.get("0"), Some(&None));
        assert_eq!(fallback.roots[0].members, ["0"]);
        assert_eq!(fallback.comparison.nodes[0].depth, 2);
        assert_eq!(fallback.comparison.nodes[0].parent, None);
        assert_ne!(fallback.comparison.nodes[0].signature, expected.0);
    }
}
