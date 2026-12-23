// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Recover the presentation of records when only ordered membership, native
//! headings and repeated bands are available. Positions here are local layout
//! slots, never native indices or evidence that a row can receive an action.

use super::*;
use crate::geometry::headings::{correspondence, discover, MeasuredRow};

impl Source<'_> {
    fn in_band(&self, child: NodeId, parent: NodeId) -> bool {
        self.member(child, parent) && self.interface.evidence.get(&child).is_some_and(|item| !item.hidden)
    }

    fn agrees(&self, id: NodeId, kind: &str, expected: &[NodeId]) -> bool {
        if let Some(targets) = self.relation_targets(id, kind, false) {
            return targets
                .iter()
                .map(|t| t.as_str().and_then(|s| self.aliases.get(s)))
                .eq(expected.iter().map(Some));
        }
        !self
            .native_node(id)
            .and_then(|node| node.get("relations"))
            .and_then(Value::as_map)
            .is_some_and(|edges| {
                edges.iter().any(|(_, edge)| {
                    text(edge, "kind") == Some(kind)
                        && (!items(edge.get("targets")).is_empty() || number_equal(edge.get("total"), 0))
                })
            })
    }

    pub(super) fn header(&self, id: NodeId) -> bool {
        self.native_node(id).is_some_and(|item| {
            self.clean(id, &["role"])
                && (matches!(text(item, "role"), Some("column_header" | "header_item"))
                    || text(item, "role") == Some("group")
                        && text(item, "role_detail") == Some("header")
                        && self.clean(id, &["role_detail"]))
        })
    }
}

// A column's cells may be reported as rows, not children. Do not
// manufacture cell ownership or replace native header declarations. A
// complete strip of sort buttons matching the table's own indexed columns
// only identifies the purpose of their original container.
pub(super) fn sort_headers(
    source: &Source<'_>, plan: &TablePlan, geometry: &Geometry,
) -> Option<(NodeId, HeaderCoverage)> {
    let width = plan.column_indices.len();
    if width < 2 || plan.remaining_refs.len() <= width || plan.headings.iter().any(Option::is_some)
        || plan.column_count.is_some_and(|count| count != width)
        || !plan.column_indices.iter().copied().eq(0..width)
    {
        return None;
    }
    let table = plan.reference;
    let mut columns = Vec::new();
    for &id in &plan.remaining_refs {
        if text(source.native_node(id)?, "role") != Some("column") { continue; }
        if !source.member(id, table) || !source.clean(id, &["role"])
            || source.count(id, "index") != Some(columns.len())
        {
            return None;
        }
        // A column's optional member report may contradict otherwise
        // plausible indices. Compare only positions the row also identifies.
        if let Some(members) = source.relation(id, "rows", false) {
            for row in &plan.rows {
                if let (Some(i), Some(cell)) = (row.displayed_index(), row.column(columns.len())) {
                    if members.get(i).is_some_and(|&item| item != cell.reference) { return None; }
                }
            }
        }
        columns.push(id);
    }
    if columns.len() != width || !source.agrees(table, "columns", &columns) { return None; }
    let mut groups = plan.remaining_refs.iter().copied().filter(|&group| {
        let Some(owner) = source.node(group) else { return false };
        let buttons = &owner.children;
        if buttons.len() != width || role(owner) != "group" || !source.in_band(group, table)
            || !source.clean(group, &["role"])
            || source.relation(group, "children", false).as_deref() != Some(buttons)
            || !source.agrees(table, "column_headers", buttons)
        {
            return false;
        }
        // A zero-height group need not have bounds of its own.
        let Some(first) = geometry.get(&buttons[0]) else { return false };
        let mut right = f64::NEG_INFINITY;
        for (&button, column) in buttons.iter().zip(&columns) {
            let Some(item) = source.node(button) else { return false };
            let (Some(bounds), Some(band)) = (geometry.get(&button), geometry.get(column)) else { return false };
            if role(item) != "button" || item.field("subrole").and_then(Value::as_str) != Some("sort")
                || !source.clean(button, &["role"]) || !source.clean(button, &["role_detail"])
                || !source.in_band(button, group) || band.x < right || !band.contains(bounds)
                || !crate::geometry::headings::same_band(first, bounds)
            {
                return false;
            }
            right = band.right();
        }
        true
    });
    let group = groups.next()?;
    if groups.next().is_some() { return None; }
    // A verified sort band permits naming a numbered column. Removing
    // repeated coordinates additionally requires a complete, measured
    // intersection of the row and column for every displayed field.
    let aligned = plan.layout == "table" && !plan.partial && plan.rows.len() >= 2
        && plan.column_labels.iter().all(Option::is_none)
        && plan.rows.iter().all(|row| {
            let Some(bounds) = geometry.get(&row.reference) else { return false; };
            !row.partial && row.cells.len() == width
                && row.cells.iter().zip(&columns).enumerate().all(|(i, (cell, column))| {
                    let Some(rect) = geometry.get(&cell.reference) else { return false; };
                    cell.column == i && !cell.partial && cell.column_span == 1 && cell.row_span == 1
                        && bounds.contains(rect) && geometry.get(column).is_some_and(|band| band.contains(rect))
                })
        });
    Some((group, if aligned { HeaderCoverage::ColumnsAndCells } else { HeaderCoverage::Columns }))
}

pub(super) fn select(
    source: &Source<'_>,
    table: NodeId,
    geometry: &Geometry,
) -> Option<(Vec<TableRowPlan>, Vec<Option<TableHeading>>)> {
    let (&titles, candidates) = source.node(table)?.children.split_first()?;
    let headers = &source.node(titles)?.children;
    if headers.len() < 2
        || candidates.len() < 2
        || !source.in_band(titles, table)
        || !source.children_match(titles, false)
        || !source.agrees(table, "column_headers", headers)
    {
        return None;
    }
    let top = geometry.get(&titles)?;
    let strip: Vec<_> = headers
        .iter()
        .map(|&id| {
            let bounds = geometry.get(&id)?;
            (source.header(id) && source.in_band(id, titles) && top.contains(bounds)).then_some((id, bounds))
        })
        .collect::<Option<_>>()?;

    let mut measured = Vec::new();
    let mut records = Vec::new();
    let mut previous_band = (0, top);
    for (index, &row) in candidates.iter().enumerate() {
        let node = source.node(row)?;
        let Some(bounds) = geometry.get(&row) else { continue };
        if !matches!(
            text(source.native_node(row)?, "role"),
            None | Some("unknown" | "row" | "group")
        ) || !source.in_band(row, table)
            || !source.children_match(row, false)
            || node.children.len() != headers.len()
        {
            continue;
        }
        // A strip over previously captured data is a floating control, even
        // if two later rows happen to line up underneath it.
        if !bounds.comparable(top) {
            continue;
        }
        if bounds.y < top.bottom() {
            return None;
        }
        // Preserve intervening unread rows, but do not bridge disjoint
        // regions merely because the same column positions recur far away.
        let (previous, band) = previous_band;
        let separation = (index + 1 - previous) as f64 * band.height.max(bounds.height);
        if bounds.y - band.bottom() > separation {
            break;
        }
        previous_band = (index + 1, bounds);
        let cells = node
            .children
            .iter()
            .zip(headers)
            .enumerate()
            .map(|(column, (&id, &header))| {
                if !source.in_band(id, row)
                    || source.header(id)
                    || has_extent(source.native_node(id)?)
                    || !source.agrees(id, "column_headers", &[header])
                    || !source.agrees(id, "table", &[table])
                {
                    return None;
                }
                cell(
                    source,
                    id,
                    row,
                    CellExtent {
                        row: records.len(),
                        column,
                        row_span: 1,
                        column_span: 1,
                    },
                )
            })
            .collect::<Option<Vec<_>>>();
        let Some(record) = cells.and_then(|cells| record(source, row, cells, Vec::new())) else {
            continue;
        };
        if record.partial || !compact_cells(source, std::slice::from_ref(&record)) {
            continue;
        }
        let cells: Vec<_> = node.children.iter().map(|id| geometry.get(id)).collect();
        if cells.iter().any(Option::is_none) {
            continue;
        }
        measured.push(MeasuredRow { bounds, cells });
        records.push(record);
    }
    let first_bottom = measured.first()?.bounds.bottom();
    let agreed = discover(&strip, &measured, first_bottom)?;
    if !agreed
        .iter()
        .map(|entry| entry.map(|(id, _)| id))
        .eq(headers.iter().copied().map(Some))
    {
        return None;
    }
    let mut rows = Vec::new();
    let mut previous: Option<&crate::geometry::Box> = None;
    for (row, measurement) in records.into_iter().zip(measured) {
        if !correspondence(&measurement, &agreed) {
            continue;
        }
        // Adjacent rectangles can share a pixel where the provider rounded
        // fractional coordinates outwards. Stacked rows need distinct bands.
        let bounds = measurement.bounds;
        if previous.is_some_and(|prev| prev.y >= bounds.y || prev.vertical_overlap(bounds) > 0.05) {
            return None;
        }
        previous = Some(bounds);
        rows.push(row);
    }
    if rows.len() < 2 {
        return None;
    }
    let headings: Vec<_> = headers
        .iter()
        .map(|&reference| {
            if source.table_owner(reference, table) == Some(false) {
                return Some(None);
            }
            let (label_source, label) = viewport::header_text(source, reference)?;
            Some(Some(TableHeading {
                reference,
                label_source,
                label,
            }))
        })
        .collect::<Option<_>>()?;
    headings.iter().any(Option::is_some).then_some((rows, headings))
}
