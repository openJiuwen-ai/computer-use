// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use super::*;

use crate::geometric::{alignment::{analyze, LayoutItem}, BlockId};

pub(crate) fn atomic_rows(
    projection: &Projection,
    children: &[NodeId],
    geometry: &Geometry,
    minimum_rows: usize,
) -> Result<Vec<Vec<NodeId>>> {
    if minimum_rows == 0 || children.len() < minimum_rows * 2 {
        return Ok(Vec::new());
    }
    let mut items = Vec::new();
    let mut seen = HashSet::new();
    for (position, &id) in children.iter().enumerate() {
        let node = projection.display_node(id)?;
        if !complete_visible(&node.fields, &node.children)?
            || logical_structure(&node.fields)
            || !node.children.is_empty()
            || !seen.insert(id)
        {
            return Ok(Vec::new());
        }
        let Some(bounds) = geometry.get(&id) else {
            return Ok(Vec::new());
        };
        items.push(LayoutItem {
            key: BlockId(position),
            bounds: bounds.clone(),
        });
    }
    let Some(layout) = analyze(&items) else {
        return Ok(Vec::new());
    };
    let rows = &layout.rows;
    if rows.len() < minimum_rows
        || rows
            .iter()
            .any(|row| row.members.len() < 2 || row.members.len() != rows[0].members.len())
        || rows.windows(2).any(|pair| pair[0].bounds.bottom() > pair[1].bounds.y)
    {
        return Ok(Vec::new());
    }
    for row in rows {
        let roles: Vec<_> = row
            .members
            .iter()
            .map(|key| projection.display_node(children[key.0]).map(|n| role(&n.fields)))
            .collect::<Result<_>>()?;
        if !roles.iter().any(|role| matches!(*role, "staticText" | "heading"))
            || !roles.into_iter().any(contained_caption)
        {
            return Ok(Vec::new());
        }
    }
    if rows.len() > 1
        && (0..rows[0].members.len()).any(|column| {
            !layout
                .anchors
                .iter()
                .any(|anchor| rows.iter().all(|row| anchor.members.contains(&row.members[column])))
        })
    {
        return Ok(Vec::new());
    }
    Ok(rows
        .iter()
        .map(|row| row.members.iter().map(|key| children[key.0]).collect())
        .collect())
}

fn repeated_rows(projection: &Projection, children: &[NodeId], geometry: &Geometry) -> Result<Vec<Vec<NodeId>>> {
    for &id in children {
        let role = role(&projection.display_node(id)?.fields);
        if !contained_caption(role) && !matches!(role, "staticText" | "heading" | "image") {
            return Ok(Vec::new());
        }
    }
    atomic_rows(projection, children, geometry, 2)
}

pub(super) fn group_rows(projection: &mut Projection, geometry: &Geometry) -> Result<()> {
    let mut pending: Vec<_> = projection.roots.iter().rev().copied().collect();
    while let Some(id) = pending.pop() {
        let parent = projection.display_node(id)?;
        let mut accepted = available_region(parent)? && visible_source_path(projection, id)?
            && !native_path_matches(projection, id, logical_structure)?;
        if accepted {
            for &child in &parent.children {
                let child = projection.display_node(child)?;
                if child.scope != parent.scope || !same_blocking(parent, child)? {
                    accepted = false;
                    break;
                }
            }
        }
        let mut groups = if accepted { repeated_rows(projection, &parent.children, geometry)? } else { Vec::new() };
        if !groups.is_empty() {
            let mut partitions = HashMap::new();
            for &child in &parent.children {
                partitions.insert(child, source_region(projection, id, child)?);
            }
            if partitions.values().any(Option::is_none) || groups.iter().any(|group| {
                group.iter().any(|child| partitions[child] != partitions[&group[0]])
            }) {
                groups.clear();
            }
        }
        if !groups.is_empty() {
            let mut layout = Vec::new();
            for group in &groups {
                let members = group.iter().map(|&member| reference(projection, member)).collect::<Result<Vec<_>>>()?;
                layout.push(Value::Map(vec![
                    ("kind".to_owned(), Value::Text("row".to_owned())),
                    ("members".to_owned(), Value::Seq(members)),
                ]));
            }
            let layout = Value::Seq(layout);
            annotate(projection, id, "layoutGroups", layout.clone())?;
            projection.node_mut(id)?.children = groups.iter().flatten().copied().collect();
            for group in groups {
                let mut captions = Vec::new();
                for &member in &group {
                    let node = projection.display_node(member)?;
                    if matches!(role(&node.fields), "staticText" | "heading") {
                        captions.push(Value::Text(node.reference.clone()));
                    }
                }
                for member in group {
                    add_context(projection, member, &captions)?;
                }
            }
            event(projection, id, "spatial-rows", [("groups", layout)])?;
        }
        pending.extend(projection.display_node(id)?.children.iter().rev().copied());
    }
    Ok(())
}
