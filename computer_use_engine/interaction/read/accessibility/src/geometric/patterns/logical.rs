// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Flat native tables can report exact cell extents without native row elements.

use std::collections::{BTreeMap, BTreeSet, HashSet};

use super::{source, BlockId, GeometricContext, GeometricPlan, PatternPlan, PatternRow, Result};
use crate::geometric::{evidence::original_parent, role, Block, GeometryError, NodeId};

struct Cell {
    key: BlockId,
    row: usize,
    column: usize,
    row_span: usize,
    column_span: usize,
    placeable: bool,
}

fn cell(plan: &GeometricPlan, context: &GeometricContext<'_>, owner: NodeId, key: BlockId) -> Option<Cell> {
    let block = plan.block(key)?;
    let id = block.primary_ref?;
    let node = context.projection.node(id)?;
    if role(node) != "cell" || node.scope != context.projection.node(owner)?.scope
        || original_parent(plan, id) != (Some(owner), true)
        || plan.native.reported_tables.get(&id).is_some_and(|table| *table != Some(owner))
    {
        return None;
    }
    let (row, row_span) = source::cell_extent(node, "rowRange")?;
    let (column, column_span) = source::cell_extent(node, "columnRange")?;
    // A cell may expose the text and image as independently actionable
    // child cells. Only group a single level of native leaves reporting
    // the same unit position, never infer ownership from their bounds.
    let same_position = |key: &BlockId| {
        let child = plan.block(*key)?;
        let source = child.primary_ref?;
        let item = context.projection.node(source)?;
        (child.layout == "tree" && child.children.is_empty() && child.source_refs == [source]
            && role(item) == "cell" && item.scope == node.scope
            && original_parent(plan, source) == (Some(id), true)
            && plan.native.reported_tables.get(&source).is_none_or(|table| *table == Some(owner))
            && source::cell_extent(item, "rowRange") == Some((row, 1))
            && source::cell_extent(item, "columnRange") == Some((column, 1)))
            .then_some(())
    };
    Some(Cell {
        key, row, column, row_span, column_span,
        placeable: block.source_refs == [id] && (block.children.is_empty()
            || row_span == 1 && column_span == 1 && block.layout == "tree"
                && block.children.iter().all(|key| same_position(key).is_some())),
    })
}

fn header(plan: &GeometricPlan, context: &GeometricContext<'_>, key: BlockId) -> bool {
    plan.block(key).and_then(|block| block.primary_ref).and_then(|id| context.projection.node(id))
        .is_some_and(|node| role(node) == "columnHeader")
}

pub(super) fn select(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    owner: BlockId,
    block: &Block,
) -> Option<PatternPlan> {
    let reference = block.primary_ref?;
    let node = context.projection.node(reference)?;
    if role(node) != "table" {
        return None;
    }
    let limit = |field: &str| {
        node.field(field)
            .and_then(|value| usize::try_from(value.as_i64()?).ok())
    };
    let row_limit = limit("rowCount");
    let column_limit = limit("columnCount");
    let mut by_row = BTreeMap::<_, Vec<_>>::new();
    for &key in &block.children {
        if let Some(cell) = cell(plan, context, reference, key) {
            by_row.entry(cell.row).or_default().push(cell);
        }
    }
    // A spanning cell owns its full native rectangle even if a display
    // wrapper prevents inlining. Only genuinely intersecting claims conflict.
    let mut conflicts = HashSet::new();
    let mut active: Vec<&Cell> = Vec::new();
    for (&row, cells) in &by_row {
        active.retain(|c| c.row as u128 + c.row_span as u128 > row as u128);
        for cell in cells {
            for &other in &active {
                if (cell.column as u128) < other.column as u128 + other.column_span as u128
                    && (other.column as u128) < cell.column as u128 + cell.column_span as u128
                {
                    conflicts.extend([cell.key, other.key]);
                }
            }
            active.push(cell);
        }
    }
    by_row.retain(|_, cells| {
        cells.retain(|c| {
            c.placeable
                && !conflicts.contains(&c.key)
                && row_limit.is_none_or(|n| c.row as u128 + c.row_span as u128 <= n as u128)
                && column_limit.is_none_or(|n| c.column as u128 + c.column_span as u128 <= n as u128)
        });
        cells.sort_unstable_by_key(|c| c.column);
        !cells.is_empty()
    });
    let columns: Vec<_> = by_row
        .values()
        .flatten()
        .map(|cell| cell.column)
        .collect::<BTreeSet<_>>()
        .into_iter()
        .collect();
    if by_row.len() < 2 || columns.len() < 2 {
        return None;
    }

    let ordered: Vec<_> = by_row.values().flatten().map(|cell| cell.key).collect();
    let selected: HashSet<_> = ordered.iter().copied().collect();
    let remaining: Vec<_> = block
        .children
        .iter()
        .copied()
        .filter(|key| !selected.contains(key))
        .collect();
    let mut pattern = PatternPlan::new(
        owner,
        reference,
        block,
        "logical-cells",
        &["direct-native-table-membership", "native-row-and-column-extents"],
    );
    pattern.rows = by_row
        .into_iter()
        .map(|(row, cells)| PatternRow {
            key: format!("{}:logical-row:{row}", block.key),
            reference: None,
            spans: Vec::new(),
            members: cells.iter().map(|cell| cell.key).collect(),
            slots: cells
                .into_iter()
                .map(|cell| columns.binary_search(&cell.column).ok())
                .collect(),
        })
        .collect();
    pattern.remaining_keys = remaining;
    pattern.column_alignments = Vec::new();
    pattern.column_count = columns.len();
    pattern.logical_columns = columns;
    Some(pattern)
}

pub(super) fn apply(plan: &mut GeometricPlan, context: &GeometricContext<'_>, owner: &Block, pattern: &PatternPlan) -> Result<Vec<BlockId>> {
    let children = pattern.rows.iter().map(|row| {
        let mut block = Block::new(row.key.clone(), "record", None, row.members.clone());
        block.column_slots.clone_from(&row.slots);
        plan.insert(block)
    }).collect();
    let mut records = Block::new(format!("{}:logical-cells", owner.key), "collection", None, children);
    records.layout = "logical-records";
    records.columns = pattern.logical_columns.iter().map(|column| format!("Column {}", *column as u128 + 1)).collect();
    records.column_prefix_refs = vec![None; pattern.column_count];
    let records = plan.insert(records);
    let mut headers = Vec::new();
    let mut rest = Vec::new();
    for &child in &pattern.remaining_keys {
        if plan.block(child).is_none() { return Err(GeometryError::MissingBlock(child)); }
        if header(plan, context, child) {
            headers.push(child);
        } else {
            rest.push(child);
        }
    }
    headers.push(records);
    headers.extend(rest);
    Ok(headers)
}

pub(super) fn valid(plan: &GeometricPlan, context: &GeometricContext<'_>, owner: &Block, pattern: &PatternPlan) -> bool {
    let mut original = owner.clone();
    original.children.clone_from(&pattern.input_keys);
    let Some(expected) = select(plan, context, pattern.owner, &original) else { return false; };
    let mut records = owner.children.iter().filter_map(|&id| plan.block(id)).filter(|block| block.layout == "logical-records");
    expected.rows == pattern.rows && expected.logical_columns == pattern.logical_columns
        && records.next().is_some_and(|record| {
            record.columns.iter().zip(&pattern.logical_columns).all(|(label, column)| *label == format!("Column {}", *column as u128 + 1))
                && record.columns.len() == pattern.column_count && record.children.len() == pattern.rows.len()
                && record.children.iter().zip(&pattern.rows).all(|(&id, row)| {
                    plan.block(id).is_some_and(|block| block.key == row.key && block.primary_ref.is_none()
                        && block.children == row.members && block.column_slots == row.slots)
                })
        }) && records.next().is_none()
}
