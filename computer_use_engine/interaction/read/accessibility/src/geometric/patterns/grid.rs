// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use std::collections::{HashMap, HashSet};

use super::super::{
    alignment::{analyze, LayoutItem},
    block_key,
    columns::project_columns,
    source_partition,
    Block, BlockId, GeometricContext, GeometricPlan, Result,
};
use super::{source, PatternPlan, PatternRow};
use crate::numbering::NodeId;

pub(super) fn select(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    owner: BlockId,
    block: &Block,
) -> Result<Option<PatternPlan>> {
    let Some(owner_ref) = block.primary_ref else {
        return Ok(None);
    };
    if block.children.len() < 4 {
        return Ok(None);
    }
    let mut chains = HashMap::new();
    let mut boxes = HashMap::new();
    let mut runs = Vec::new();
    let mut current = Vec::new();
    for &key in &block.children {
        if let (Some(chain), Some(bounds)) = (
            source::inline_chain(plan, context, key).filter(|_| {
                // The eventual visual row requires a common source partition.
                // An unresolved item breaks this run, not the whole collection.
                plan.block(key).and_then(|block| block.primary_ref)
                    .and_then(|id| source_partition(plan, context, id)).is_some()
            }),
            source::item_box(plan, context, key),
        ) {
            chains.insert(key, chain);
            boxes.insert(key, bounds);
            current.push(key);
        } else if !current.is_empty() {
            runs.push(std::mem::take(&mut current));
        }
    }
    if !current.is_empty() {
        runs.push(current);
    }
    let mut combined = PatternPlan::new(
        owner,
        owner_ref,
        block,
        "grid",
        &["native-collection-items", "repeated-geometric-rows-and-columns"],
    );
    let mut selected = HashSet::new();
    for members in runs {
        let Some(local) = segment(plan, context, owner, owner_ref, &members, &boxes)? else {
            continue;
        };
        let start = combined.rows.len();
        combined.column_count = combined.column_count.max(local.alignments.len());
        if combined.grid_segments.is_empty() {
            combined.column_alignments.clone_from(&local.alignments);
        }
        combined.wrapper_chains.extend(
            members
                .iter()
                .filter_map(|k| chains.remove(k))
                .filter(|path| path.len() > 1),
        );
        selected.extend(members);
        combined.rows.extend(local.rows);
        combined
            .grid_segments
            .push((start..combined.rows.len(), local.alignments));
    }
    if combined.rows.is_empty() {
        return Ok(None);
    }
    combined.remaining_keys = block
        .children
        .iter()
        .filter(|k| !selected.contains(k))
        .copied()
        .collect();
    Ok(Some(combined))
}

struct MeasuredGrid {
    rows: Vec<PatternRow>,
    alignments: Vec<&'static str>,
}

fn segment(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    owner: BlockId,
    owner_ref: NodeId,
    members: &[BlockId],
    boxes: &HashMap<BlockId, &crate::geometry::Box>,
) -> Result<Option<MeasuredGrid>> {
    if members.len() < 4
        || members
            .iter()
            .any(|member| boxes[member].space != boxes[&members[0]].space)
    {
        return Ok(None);
    }
    let mut references = HashMap::new();
    let scope = context.projection.node(owner_ref).map(|node| node.scope);
    for member in members {
        for reference in source::source_keys(plan, *member) {
            if context.projection.node(reference).map(|node| node.scope) != scope
                || references.insert(reference, *member).is_some()
            {
                return Ok(None);
            }
        }
    }
    let items: Vec<_> = members
        .iter()
        .map(|key| LayoutItem {
            key: *key,
            bounds: boxes[key].clone(),
        })
        .collect();
    let Some(alignment) = analyze(&items) else {
        return Ok(None);
    };
    let Some(columns) = project_columns(&alignment, Some(context.projection)) else {
        return Ok(None);
    };
    if columns.rows.len() < 2
        || columns.alignments.len() < 2
        || columns.rows.iter().filter(|row| row.members.len() >= 2).count() < 2
    {
        return Ok(None);
    }
    let rows = columns
        .rows
        .into_iter()
        .map(|row| {
            Ok(PatternRow {
                key: block_key(plan, "pattern-grid-row", owner, &row.members)?,
                reference: None,
                members: row.members,
                slots: row.slots,
                spans: row.spans,
            })
        })
        .collect::<Result<_>>()?;
    Ok(Some(MeasuredGrid {
        rows,
        alignments: columns.alignments,
    }))
}
