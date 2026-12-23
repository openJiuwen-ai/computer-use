// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Original document flow is a property of native ancestry. Computing it
//! in every layout candidate repeatedly scanned all siblings of a wide root.

use super::{field, Anchor, Projection, Value};
use crate::projection::truthy;

#[derive(Clone, Copy, Default)]
struct Summary<'a> {
    role: Option<&'a str>,
    prose: bool,
}

pub(super) fn index(projection: &Projection, anchors: &mut [Anchor]) {
    let mut summary = vec![Summary::default(); anchors.len()];
    let mut visits = 0;
    for (i, node) in projection.nodes.iter().enumerate().rev() {
        visits += 1;
        let fields = &node.native_fields;
        let role = field(fields, "role").and_then(Value::as_str);
        if let [child] = node.native_children.as_slice() {
            if matches!(role, Some("group" | "webArea"))
                && !["actions", "selected", "editable"].iter().any(|name| field(fields, name).is_some_and(truthy))
            {
                visits += 1;
                summary[i] = summary[projection.indexes[child]];
                continue;
            }
        }
        let mut headings = 0;
        let mut body = false;
        if node.native_children.len() >= 3 {
            for child in &node.native_children {
                visits += 1;
                match summary[projection.indexes[child]].role {
                    Some("heading") => headings += 1,
                    Some("staticText" | "paragraph" | "list" | "code") => body = true,
                    Some("group") | None => (),
                    _ => { body = false; break; }
                }
            }
        }
        summary[i] = Summary { role, prose: headings >= 2 && body };
    }
    // Only the original owner can introduce a document or a window boundary.
    // A transparent group's child can supply prose, but cannot move its scope.
    for (i, node) in projection.nodes.iter().enumerate() {
        visits += 1;
        let role = field(&node.native_fields, "role").and_then(Value::as_str);
        anchors[i].document_flow = match role {
            None => false,
            Some("document") => true,
            _ if summary[i].prose => true,
            Some("window" | "sheet") => false,
            _ => node.parent.is_some_and(|parent| anchors[projection.indexes[&parent]].document_flow),
        };
    }
    projection.work.count(projection.root, "document_flow_visits", visits);
}
