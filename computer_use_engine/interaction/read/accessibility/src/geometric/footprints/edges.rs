// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! A viewport can collapse several records to its first or last scanline.
//! Keep their original positions in the tree. Only membership of an
//! individual record can be recovered from its neighbours.

use super::{aligned, exact_parent, role, DeliveryBudget, GeometricContext, GeometricPlan, HashSet, NodeId, Result};
use crate::geometry::Box;

pub(super) fn extent<'a>(context: &'a GeometricContext<'_>, id: NodeId) -> Option<&'a Box> {
    context
        .geometry
        .get(&id)
        .or_else(|| context.projection.sources.segments.get(id))
}

// A caption may be optional. The ordered pairs of controls and their
// content roles distinguish templates without comparing any user text.
fn parts<'a>(
    plan: &GeometricPlan,
    context: &'a GeometricContext<'_>,
    parent: NodeId,
    id: NodeId,
) -> Option<Vec<(&'a str, &'a str)>> {
    let row = context.projection.node(id)?;
    if role(row) != "group"
        || row.parent != Some(parent)
        || !exact_parent(plan, id, parent)
        || !plan.same_scope(&[parent, id], context)
        || !context.projection.anchor(id)?.visible_path
        || plan.evidence.get(&id)?.incomplete
        || row.children != row.native_children
    {
        return None;
    }
    let mut fields = Vec::new();
    for &child in &row.children {
        let node = context.projection.node(child)?;
        if node.parent != Some(id) || !exact_parent(plan, child, id) {
            return None;
        }
        match (role(node), node.native_children.as_slice()) {
            ("staticText", []) => continue,
            (kind @ ("link" | "group" | "image"), [leaf]) => {
                fields.push((kind, role(context.projection.node(*leaf)?)));
            }
            _ => return None,
        }
    }
    (fields.len() >= 2).then_some(fields)
}

/// Use two adjacent, independently measured rows at the same end.
/// Stop at the first exception. No cascaded inference from another sliver.
fn extend(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    owner: NodeId,
    rows: &[NodeId],
    measured: &HashSet<NodeId>,
    recovered: &mut Vec<NodeId>,
    trailing: bool,
    budget: &mut DeliveryBudget<'_>,
) -> Result<()> {
    let Some(frame) = context.geometry.get(&owner) else {
        return Ok(());
    };
    let row = |i: usize| if trailing { rows[rows.len() - 1 - i] } else { rows[i] };
    if measured.contains(&row(0)) {
        return Ok(());
    }
    let mut start = 1;
    while start + 1 < rows.len() && !measured.contains(&row(start)) {
        budget.step()?;
        start += 1;
    }
    if start + 1 >= rows.len() {
        return Ok(());
    }
    let (first, next) = (row(start), row(start + 1));
    if !measured.contains(&next) || !aligned(plan, context, &[first, next], 0.025) {
        return Ok(());
    }
    let a = &context.geometry[&first];
    let b = &context.geometry[&next];
    let edge = |r: &Box| if trailing { r.bottom() } else { r.y };
    let unit = a.height.min(b.height);
    if !a.comparable(frame)
        || (edge(a) - edge(frame)).abs() > unit * 0.1
        || (a.y < b.y) == trailing
        || a.width < a.height
        || b.width < b.height
    {
        return Ok(());
    }
    let signature = |id, budget: &mut DeliveryBudget<'_>| -> Result<_> {
        if let Some(node) = context.projection.node(id) {
            budget.batch(node.children.len())?;
        }
        Ok(parts(plan, context, owner, id))
    };
    let Some(template) = signature(first, budget)? else {
        return Ok(());
    };
    if signature(next, budget)?.as_ref() != Some(&template) {
        return Ok(());
    }
    for i in (0..start).rev() {
        budget.step()?;
        let id = row(i);
        let Some(span) = extent(context, id) else { break };
        if !a.comparable(span)
            || span.height > unit * 0.125
            || (edge(span) - edge(frame)).abs() > unit * 0.0625
            || (span.x - a.x).abs() > a.width * 0.025
            || (span.right() - a.right()).abs() > a.width * 0.025
            || signature(id, budget)?.as_ref() != Some(&template)
        {
            break;
        }
        recovered.push(id);
    }
    Ok(())
}

pub(super) fn recover(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    measured: &mut HashSet<NodeId>,
    budget: &mut DeliveryBudget<'_>,
) -> Result<()> {
    let mut seen = HashSet::new();
    let mut recovered = Vec::new();
    for &row in measured.iter() {
        budget.step()?;
        let Some(owner) = context.projection.node(row).and_then(|n| n.parent) else {
            continue;
        };
        if !seen.insert(owner) {
            continue;
        }
        let Some(parent) = context.projection.node(owner) else {
            continue;
        };
        let rows = &parent.native_children;
        budget.batch(rows.len())?;
        if rows.len() < 3 || rows != &parent.children {
            continue;
        }
        for trailing in [false, true] {
            extend(plan, context, owner, rows, measured, &mut recovered, trailing, budget)?;
        }
    }
    context
        .projection
        .work
        .count(context.projection.root, "edge_records", recovered.len());
    measured.extend(recovered);
    Ok(())
}
