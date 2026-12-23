// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Preserve linear record ownership paths in the display structure.

use super::{
    role,
    structure::confirmed_children,
    GeometricContext, GeometricPlan, GeometryError, NodeId, Result,
};

fn reference<'a>(context: &'a GeometricContext<'_>, id: NodeId) -> &'a str {
    &context.projection.node(id).expect("retained layout source").reference
}

pub(super) fn plan_record_members(plan: &mut GeometricPlan, context: &GeometricContext<'_>) -> Result<()> {
    if !plan.enabled {
        return Ok(());
    }
    let mut pending: Vec<_> = plan
        .active_ids()
        .filter_map(|id| plan.block(id))
        .filter(|block| block.layout == "record-blocks")
        .flat_map(|block| block.children.iter().copied())
        .collect();
    let native = std::sync::Arc::clone(&plan.native);
    let relation_index = &native.children;
    // Native row membership can be confirmed locally even when additional
    // columns or auxiliary children preclude a whole-table presentation.
    if let Some(atoms) = context.shapes {
        let chain_edge = |key, left_role, right_roles: &[&str]| {
            let block = plan.block(key)?;
            let id = block.primary_ref?;
            let node = context.projection.node(id)?;
            let [child] = block.children.as_slice() else { return None };
            let target = plan.block(*child)?.primary_ref?;
            let child_node = context.projection.node(target)?;
            (block.layout == "tree" && block.source_refs == [id] && role(node) == left_role
                && node.children == [target] && child_node.parent == Some(id)
                && right_roles.contains(&role(child_node)) && !atoms.get(&id)?.partial
                && !atoms.get(&target)?.partial && plan.same_scope(&[id, target], context)
                && confirmed_children(&plan.native.relations, relation_index, id, &[target])).then_some(*child)
        };
        let chains: Vec<_> = plan.active_ids().filter_map(|row| {
            let cell = chain_edge(row, "row", &["cell"])?;
            let button = chain_edge(cell, "cell", &["button", "link"])?;
            let end = plan.block(button)?;
            (end.layout == "tree" && end.children.is_empty()).then_some((row, cell))
        }).collect();
        for (row, cell) in chains {
            plan.block_mut(row).unwrap().layout = "record-path";
            plan.block_mut(cell).unwrap().layout = "record-path";
        }
    }
    let mut order = Vec::new();
    while let Some(key) = pending.pop() {
        order.push(key);
        pending.extend(
            plan.block(key)
                .ok_or(GeometryError::MissingBlock(key))?
                .children
                .iter()
                .rev()
                .copied(),
        );
    }
    for key in order.into_iter().rev() {
        let updated = plan.block(key).unwrap();
        let Some(id) = updated.primary_ref else {
            continue;
        };
        let node = context
            .projection
            .node(id)
            .ok_or(GeometryError::Invalid("missing record source"))?;
        if updated.layout != "tree"
            || matches!(updated.kind, "window" | "field" | "table" | "region" | "record")
            || role(node) != "group"
            || updated.children.len() != 1
        {
            continue;
        }
        let child = plan
            .block(updated.children[0])
            .ok_or(GeometryError::MissingBlock(updated.children[0]))?;
        let Some(target) = child.primary_ref else {
            continue;
        };
        if matches!(child.kind, "window" | "region" | "field" | "record" | "table")
            || !matches!(child.layout, "tree" | "record-path")
            || node.children != [target]
            || context
                .projection
                .node(target)
                .is_none_or(|node| node.parent != Some(id))
            || !confirmed_children(&plan.native.relations, relation_index, id, &[target])
            || !plan.same_scope(&[id, target], context)
        {
            continue;
        }
        plan.block_mut(key).unwrap().layout = "record-path";
        plan.decisions.push(format!(
            "record-path:{}>{}",
            reference(context, id),
            reference(context, target)
        ));
    }
    Ok(())
}
