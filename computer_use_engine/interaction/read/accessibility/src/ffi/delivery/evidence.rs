// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Optional offline evidence from the actual prepared roots. Fields here are
//! normalized presentation facts, not raw provider property indexes. Keep
//! references instead of copying text, and flatten layout to avoid recursion.

use std::collections::{BTreeMap, HashMap, HashSet};

use super::{map, text};
use crate::{
    compact::{CompactRoot, CompactSnapshot},
    numbering::NodeId,
    projection::ElisionKind,
    render::atoms::DispositionKind,
    value::Value,
};

pub(in crate::ffi) fn presentation(snapshot: &CompactSnapshot) -> Value {
    Value::Seq(
        snapshot
            .roots
            .iter()
            .map(|branch| branch.projected().map(root_evidence).unwrap_or(Value::Null))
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

fn root_evidence(root: &CompactRoot) -> Value {
    let projection = &root.projection;
    let reference = |id: NodeId| {
        projection
            .node(id)
            .map_or(Value::Null, |node| text(&node.reference))
    };
    let refs = |ids: &[NodeId]| Value::Seq(ids.iter().copied().map(reference).collect());
    let stages = if projection.options.trace {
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
    let resolved: HashMap<_, _> = projection
        .resolved_elisions
        .iter()
        .map(|(source, destinations)| (*source, destinations.as_slice()))
        .collect();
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
                    resolved
                        .get(&item.source)
                        .map_or(Value::Null, |ids| final_refs(ids)),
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
    let fields = root
        .atoms
        .order
        .iter()
        .filter_map(|id| root.atoms.atoms.get(id))
        .flat_map(|atom| &atom.dispositions)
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
    map([
        ("root", reference(projection.root)),
        ("stages", stages),
        ("elisions", Value::Seq(elisions)),
        ("fields", Value::Seq(fields)),
        ("layout", Value::Seq(layout)),
    ])
}
