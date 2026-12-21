// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Optional offline evidence from the actual prepared roots. Fields here are
//! normalized presentation facts, not raw provider property indexes. Keep
//! references instead of copying text, and flatten layout to avoid recursion.

use std::collections::{BTreeMap, HashSet};

use super::{map, text};
use crate::{
    compact::{CompactRoot, CompactSnapshot},
    content::MemberMode,
    numbering::NodeId,
    projection::ElisionKind,
    render::atoms::DispositionKind,
    value::Value,
};

pub(in crate::ffi) fn presentation(snapshot: &CompactSnapshot) -> Value {
    let trace = snapshot.prepared_capture().options.trace;
    Value::Seq(
        snapshot
            .roots
            .iter()
            .map(|branch| branch.projected().map(|root| root_evidence(root, trace)).unwrap_or(Value::Null))
            .collect(),
    )
}

/// Use the same field ledger that produced the numbered tree. Only export
/// addresses and choices, never a second copy of provider or document values.
pub(in crate::ffi) fn normalization(snapshot: &CompactSnapshot) -> Value {
    let capture = snapshot.prepared_capture();
    let field = |entry: &Value, name: &str| entry.get(name).cloned().unwrap_or(Value::Null);
    let fields = crate::ffi::records(&capture.semantic, "fields")
        .iter()
        .map(|row| {
            let entry = row.get("value").unwrap_or(&Value::Null);
            let attributes = entry
                .get("field")
                .and_then(Value::as_str)
                .into_iter()
                .chain(
                    crate::ffi::records(entry, "projections")
                        .iter()
                        .filter_map(|part| part.get("field").and_then(Value::as_str)),
                )
                .map(text)
                .collect();
            map([
                ("ref", field(row, "ref")),
                ("key", field(row, "key")),
                ("node", field(entry, "node")),
                ("path", field(entry, "path")),
                ("representation", field(entry, "representation")),
                ("attributes", Value::Seq(attributes)),
            ])
        })
        .collect();
    map([
        (
            "sources",
            field(&capture.capture.snapshot.metadata, "field_sources"),
        ),
        ("inputs", field(&capture.capture.snapshot.metadata, "provider_inputs")),
        ("fields", Value::Seq(fields)),
    ])
}

fn root_evidence(root: &CompactRoot, trace: bool) -> Value {
    let projection = &root.projection;
    let reference = |id: NodeId| {
        projection
            .node(id)
            .map_or(Value::Null, |node| text(&node.reference))
    };
    let refs = |ids: &[NodeId]| Value::Seq(ids.iter().copied().map(reference).collect());
    let stages = if trace {
        Value::Seq(
            projection
                .stages
                .iter()
                .map(|stage| {
                    map([
                        ("name", text(stage.name)),
                        ("calls", Value::Int(stage.calls as i64)),
                        ("changes", Value::Int(stage.changes as i64)),
                        (
                            "affected",
                            Value::Seq(stage.affected_refs.iter().map(|item| text(item)).collect()),
                        ),
                    ])
                })
                .collect(),
        )
    } else {
        Value::Null
    };
    // After projection, a complete single-column outline may show a row
    // in place of a passive cell and repeated wrappers. Keep direct edges,
    // but follow the final row for earlier folds into any of those members.
    let outline: BTreeMap<_, _> = root.collections.outline_representatives().collect();
    let final_refs = |ids: &[NodeId]| {
        if outline.is_empty() {
            return refs(ids);
        }
        let mut seen = HashSet::new();
        let owners = ids.iter().map(|id| *outline.get(id).unwrap_or(id));
        Value::Seq(owners.filter(|id| seen.insert(*id)).map(reference).collect())
    };
    let mut elisions: Vec<_> = projection
        .elisions
        .iter()
        .map(|item| {
            map([
                ("source", reference(item.source)),
                ("rule", text(item.rule)),
                (
                    "kind",
                    text(match item.kind {
                        ElisionKind::Fold => "fold",
                        ElisionKind::Splice => "splice",
                        ElisionKind::Empty => "empty",
                    }),
                ),
                ("destinations", refs(&item.destinations)),
                (
                    "resolved",
                    item.resolved().map_or(Value::Null, final_refs),
                ),
                (
                    "evidence",
                    Value::Seq(
                        item.evidence
                            .iter()
                            .map(|fact| {
                                map([
                                    ("source", reference(fact.source)),
                                    ("attribute", text(&fact.attribute)),
                                ])
                            })
                            .collect(),
                    ),
                ),
            ])
        })
        .collect();
    for (member, row) in outline {
        elisions.push(map([
            ("source", reference(member)),
            ("rule", text("select_row_representatives")),
            ("kind", text("fold")),
            ("destinations", refs(&[row])),
            ("resolved", refs(&[row])),
            (
                "evidence",
                Value::Seq(vec![map([("source", reference(member)), ("attribute", text("children"))])]),
            ),
        ]));
    }
    // Trace the final destination when a field consumes a member. The
    // member's provisional dispositions are no longer independent claims.
    let composed: HashSet<_> = root.fields.fields.iter().flat_map(|field| &field.members)
        .filter(|member| root.atoms.demand.inline.contains_key(&member.source))
        .map(|member| member.source).collect();
    let fields = root
        .atoms
        .order
        .iter()
        .filter_map(|id| root.atoms.atoms.get(id))
        .flat_map(|atom| &atom.dispositions)
        .filter(|row| !composed.contains(&row.fact.key.source))
        .chain(root.fields.fields.iter().flat_map(|field| &field.dispositions)
            .filter(|row| composed.contains(&row.fact.key.source)))
        .map(|row| {
            map([
                ("source", reference(row.fact.key.source)),
                ("attribute", text(&row.fact.key.attribute)),
                ("target", reference(row.target)),
                ("slot", text(&row.slot)),
                (
                    "kind",
                    text(match row.kind {
                        DispositionKind::Inline => "inline",
                        DispositionKind::Equivalent => "equivalent",
                        DispositionKind::Details => "details",
                    }),
                ),
            ])
        })
        .collect();
    let mut layout = Vec::new();
    let mut pending: Vec<_> = root.interface.roots.iter().rev().copied().collect();
    let mut seen = HashSet::new();
    while let Some(id) = pending.pop() {
        if !seen.insert(id) {
            continue;
        }
        let Some(block) = root.interface.block(id) else {
            continue;
        };
        pending.extend(block.children.iter().rev().copied());
        layout.push(map([
            ("index", Value::Int(id.0 as i64)),
            ("kind", text(block.kind)),
            ("origin", text(block.origin)),
            ("layout", text(block.layout)),
            ("primary", block.primary_ref.map_or(Value::Null, reference)),
            ("members", refs(&block.source_refs)),
            (
                "children",
                Value::Seq(
                    block
                        .children
                        .iter()
                        .map(|child| Value::Int(child.0 as i64))
                        .collect(),
                ),
            ),
        ]));
    }
    let sources = projection.source_order.iter().filter_map(|&id| {
        let anchor = projection.anchor(id)?;
        let node = projection.node(id)?;
        Some(map([
            ("source", reference(id)),
            ("parent", node.parent.map_or(Value::Null, reference)),
            ("scope", reference(node.scope)),
            ("region", reference(anchor.region)),
            ("positional", Value::Bool(anchor.positional)),
            ("text", Value::Bool(anchor.text)),
            ("independent", Value::Bool(anchor.independent)),
            ("boundary", Value::Bool(anchor.boundary)),
        ]))
    }).collect();
    let links = &projection.sources.labels;
    let edges = links.edges.iter().map(|edge| {
        map([
            ("label", reference(edge.label)),
            ("target", reference(edge.target)),
            ("from_title", Value::Bool(edge.from_title)),
            ("from_label", Value::Bool(edge.from_label)),
            ("complete", Value::Bool(edge.complete)),
            ("local", Value::Bool(edge.local)),
            ("same_region", Value::Bool(edge.same_region)),
            ("position", text(edge.position.name())),
            ("shared", Value::Bool(!links.exclusive(edge.label, edge.target))),
            ("separate", Value::Bool(links.separate.contains(&edge.label))),
        ])
    }).collect();
    let labels = root.fields.fields.iter().flat_map(|field| {
        field.members.iter().filter_map(move |member| {
            let kind = match member.mode {
                MemberMode::Decoration => "decoration",
                MemberMode::RepeatedCaption => "repeated-caption",
                MemberMode::EmptyOffscreen => "empty-offscreen",
                MemberMode::Template => "template",
                MemberMode::ContextTitle => "context-title",
                MemberMode::DisplayText => "display-text",
                MemberMode::CaptionReference => "caption-reference",
                _ => return None,
            };
            Some(map([
                ("source", reference(member.source)),
                ("owner", reference(field.target)),
                ("kind", text(kind)),
            ]))
        })
    }).collect();
    // Candidate membership and selected plans are distinct. A later excerpt
    // may not deliver a declaration. Delivery is measured on the final text.
    let records = root.interface.footprints.records.iter().map(|(key, ids)| {
        let menus = root.sharing.by_block.get(key).into_iter().flat_map(|sharing| &sharing.actions)
            .filter(|g| matches!(g.actions.as_slice(), [a] if crate::render::atoms::plain_menu(a)))
            .map(|group| refs(&group.refs)).collect();
        map([
            ("owner", reference(ids[0])),
            ("members", refs(ids)),
            ("menus", Value::Seq(menus)),
        ])
    }).collect();
    let enclosures = root.interface.footprints.enclosures.iter().map(|unit| {
        let selected = root.fields.layers.get(&unit.block);
        map([
            ("owner", reference(unit.owner)),
            ("members", refs(&unit.layers)),
            ("adjacent_text", Value::Bool(unit.adjacent_text)),
            ("previous_row", root.interface.footprints.previous_rows.get(&unit.owner).copied().map_or(Value::Null, reference)),
            ("grouped", Value::Bool(selected.is_some())),
            ("titles", selected.map_or(Value::Null, |g| refs(&g.titles))),
        ])
    }).collect();
    map([
        ("root", reference(projection.root)),
        ("records", Value::Seq(records)),
        ("enclosures", Value::Seq(enclosures)),
        ("sources", Value::Seq(sources)),
        ("label_edges", Value::Seq(edges)),
        ("url_peers", if trace {
            Value::Seq(root.atoms.deferred_native_url_peers.iter().map(|peers| refs(peers)).collect())
        } else { Value::Null }),
        ("labels", Value::Seq(labels)),
        ("stages", stages),
        ("elisions", Value::Seq(elisions)),
        ("fields", Value::Seq(fields)),
        ("layout", Value::Seq(layout)),
    ])
}
