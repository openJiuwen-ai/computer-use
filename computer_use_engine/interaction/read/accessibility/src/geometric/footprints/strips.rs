// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! A continuous row or column of separate one-control toolbars. This
//! is a display relationship, never a shared focus or action endpoint.

use super::{exact_parent, role, BlockId, DeliveryBudget, GeometricContext, GeometricPlan, HashMap, NodeId, Result};
use crate::geometry::Box;

type Pair = (NodeId, NodeId);

struct Item<'a> {
    pair: Pair,
    parent: NodeId,
    role: &'a str,
    bounds: &'a Box,
}

fn item<'a>(
    context: &'a GeometricContext<'_>,
    plan: &GeometricPlan,
    fitted: &HashMap<NodeId, NodeId>,
    key: BlockId,
) -> Option<Item<'a>> {
    let block = plan.block(key)?;
    let bar = block.primary_ref?;
    let &control = fitted.get(&bar)?;
    let node = context.projection.node(bar)?;
    let parent = node.parent?;
    let bounds = context.geometry.get(&bar)?;
    let child = context.projection.node(control)?;
    let &[only] = block.children.as_slice() else {
        return None;
    };
    let inner = plan.block(only)?;
    if block.kind != "region"
        || block.region_role != Some("toolbar")
        || block.position.is_some()
        || inner.primary_ref != Some(control)
        || inner.kind != "control"
        || !inner.children.is_empty()
        || !child.native_children.is_empty()
        || !exact_parent(plan, bar, parent)
        || !plan.same_scope(&[parent, bar], context)
        || !context.geometry.get(&parent)?.contains_caption(bounds)
    {
        return None;
    }
    Some(Item {
        pair: (bar, control),
        parent,
        role: role(child),
        bounds,
    })
}

fn continues(first: &Item<'_>, last: &Item<'_>, next: &Item<'_>) -> bool {
    let (a, b, c) = (first.bounds, last.bounds, next.bounds);
    if first.parent != next.parent
        || first.role != next.role
        || !a.comparable(c)
        || (c.width - a.width).abs() > 0.1 * a.width
        || (c.height - a.height).abs() > 0.1 * a.height
    {
        return false;
    }
    // Measure the cross-axis against the first item to prevent drift.
    // On the reading axis require separate targets in either direction.
    let step = |start: f64, last: f64, current: f64, length: f64| {
        let gap = (current - last).abs() / length;
        (0.975..=1.5).contains(&gap) && (last - start) * (current - last) >= 0.0
    };
    let (x, y) = a.center();
    let (u, v) = b.center();
    let (w, z) = c.center();
    ((x - w).abs().max((x - u).abs()) <= 0.1 * a.width && step(y, v, z, (b.height + c.height) / 2.0))
        || ((y - z).abs().max((y - v).abs()) <= 0.1 * a.height && step(x, u, w, (b.width + c.width) / 2.0))
}

pub(super) fn collect(
    plan: &GeometricPlan,
    context: &GeometricContext<'_>,
    fitted: &[Pair],
    budget: &mut DeliveryBudget<'_>,
) -> Result<Vec<Vec<Pair>>> {
    let mut out = Vec::new();
    if fitted.len() < 3 {
        return Ok(out);
    }
    let mut bars = HashMap::new();
    for &(id, child) in fitted {
        budget.step()?;
        if context.projection.node(id).is_some_and(|node| role(node) == "toolbar") {
            bars.insert(id, child);
        }
    }
    if bars.len() < 3 {
        return Ok(out);
    }
    // The shared native parent may itself be a source-only wrapper.
    // Check continuity in the final display order, including intervening
    // unrelated blocks, rather than grouping by native parent alone.
    let mut run: Vec<Item<'_>> = Vec::new();
    for key in plan.active_ids() {
        budget.step()?;
        let Some(block) = plan.block(key).filter(|b| b.children.len() >= 3) else {
            continue;
        };
        for next in block
            .children
            .iter()
            .map(|&id| item(context, plan, &bars, id))
            .chain([None])
        {
            budget.step()?;
            if let Some(last) = run.last() {
                if next.as_ref().is_none_or(|item| !continues(&run[0], last, item)) {
                    if run.len() >= 3 {
                        out.push(run.iter().map(|row| row.pair).collect());
                    }
                    run.clear();
                }
            }
            run.extend(next);
        }
    }
    Ok(out)
}
