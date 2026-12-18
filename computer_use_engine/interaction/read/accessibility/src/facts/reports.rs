// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Fixed-size facts for layout and display decisions. The capture owns all
//! values, commands, target paths and status details. A report only describes
//! the source. It never authorizes or rejects an input operation.

use std::collections::HashMap;
use std::sync::Arc;

use super::{map, text, FactSnapshot, Value};
use crate::{geometry::SpatialStatus, numbering::NodeId};

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub(crate) enum Flag {
    #[default]
    Unknown,
    Yes,
    No,
    Conflict,
}

impl Flag {
    fn label(self) -> &'static str {
        match self {
            Self::Unknown => "unknown",
            Self::Yes => "true",
            Self::No => "false",
            Self::Conflict => "conflict",
        }
    }
}

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub(crate) enum Catalogue {
    Complete,
    Partial,
    Unsupported,
    Absent,
    Error,
    Timeout,
    NotRead,
    Conflict,
    #[default]
    Unavailable,
}

impl Catalogue {
    fn from_state(state: Option<&str>) -> Self {
        match state {
            Some("complete") => Self::Complete,
            Some("partial") => Self::Partial,
            Some("unsupported") => Self::Unsupported,
            Some("absent") => Self::Absent,
            Some("error") => Self::Error,
            Some("timeout") => Self::Timeout,
            Some("not_read") => Self::NotRead,
            _ => Self::Unavailable,
        }
    }

    fn label(self) -> &'static str {
        match self {
            Self::Complete => "complete",
            Self::Partial => "partial",
            Self::Unsupported => "unsupported",
            Self::Absent => "absent",
            Self::Error => "error",
            Self::Timeout => "timeout",
            Self::NotRead => "not_read",
            Self::Conflict => "conflict",
            Self::Unavailable => "unavailable",
        }
    }
}

#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct SourceReport {
    pub(crate) observed: bool,
    pub(crate) control: Flag,
    pub(crate) content: Flag,
    pub(crate) catalogue: Catalogue,
    pub(crate) direct_commands: u32,
    pub(crate) path_commands: u32,
    pub(crate) positioning: u32,
    pub(crate) interaction: bool,
    pub(crate) read_only_caption: bool,
}

impl SourceReport {
    pub(crate) fn non_content(self) -> bool {
        self.control == Flag::No && self.content == Flag::No
    }

    pub(crate) fn passive(self) -> bool {
        self.observed && self.catalogue == Catalogue::Complete && !self.interaction
    }

    pub(crate) fn diagnostic(&self, area: Option<&SpatialStatus>) -> Value {
        let mut data = map([
            ("observed", Value::Bool(self.observed)),
            ("control", text(self.control.label())),
            ("content", text(self.content.label())),
            ("catalogue", text(self.catalogue.label())),
            ("direct_commands", Value::Int(self.direct_commands.into())),
            ("path_commands", Value::Int(self.path_commands.into())),
            ("positioning", Value::Int(self.positioning.into())),
            ("interaction", Value::Bool(self.interaction)),
            ("read_only_caption", Value::Bool(self.read_only_caption)),
        ]);
        if let Some(area) = area {
            super::set(&mut data, "shape", text(format!("{:?}", area.shape)));
            super::set(&mut data, "conversion", text(format!("{:?}", area.conversion)));
            super::set(&mut data, "visibility", text(format!("{:?}", area.visibility)));
            super::set(&mut data, "inherited", Value::Bool(area.inherited));
        }
        data
    }
}

fn items<'a>(node: &'a Value, key: &str) -> &'a [Value] {
    node.get(key).and_then(Value::as_seq).unwrap_or_default()
}

pub(crate) fn collect(snapshot: &FactSnapshot, ids: &HashMap<String, NodeId>) -> Arc<[SourceReport]> {
    let nodes = snapshot.observation.get("nodes").and_then(Value::as_map).unwrap_or_default();
    let mut reports = vec![SourceReport::default(); nodes.len()];
    for row in items(&snapshot.facts, "nodes") {
        if let Some(id) = row.get("node").and_then(Value::as_str).and_then(|token| ids.get(token)) {
            reports[id.0].observed = row.get("observed").and_then(Value::as_bool) == Some(true);
        }
    }
    let windows = snapshot.observation.get("backend").and_then(Value::as_str) == Some("windows");
    for row in items(&snapshot.query, "nodes") {
        let Some(id) = row.get("node").and_then(Value::as_str).and_then(|token| ids.get(token)) else { continue };
        let report = &mut reports[id.0];
        report.catalogue = Catalogue::from_state(row.get("actions").and_then(|a| a.get("state")).and_then(Value::as_str));
        if windows {
            let flag = |key| {
                if row.get("fieldStatus").and_then(|s| s.get(key)).is_some() { return Flag::Unknown; }
                match row.get("values").and_then(|v| v.get(key)).and_then(Value::as_bool) {
                    Some(true) => Flag::Yes,
                    Some(false) => Flag::No,
                    None => Flag::Unknown,
                }
            };
            report.control = flag("IsControlElement");
            report.content = flag("IsContentElement");
            let values = row.get("values");
            let plain = |key| values.and_then(|v| v.get(key));
            let status = row.get("fieldStatus");
            let name = plain("Name").and_then(Value::as_str);
            report.read_only_caption = report.non_content()
                && name.is_some_and(|name| !name.is_empty())
                && plain("Text.DocumentRange").and_then(Value::as_str) == name
                && flag("Text.IsReadOnly") == Flag::Yes
                && flag("IsKeyboardFocusable") == Flag::No
                && flag("HasKeyboardFocus") == Flag::No
                && plain("Text.SupportedTextSelection").is_some_and(|selection| {
                    selection.as_i64() == Some(0) || selection.as_str() == Some("None")
                })
                && ["Name", "Text.DocumentRange", "Text.SupportedTextSelection"].iter()
                    .all(|key| status.and_then(|s| s.get(key)).is_none());
        }
        let node = &nodes[id.0].1;
        if report.read_only_caption {
            report.read_only_caption = node.get("states").and_then(|s| s.get("virtualized")) != Some(&Value::Bool(true))
                && items(node, "supplements").iter().all(|item| {
                match item.get("key").and_then(Value::as_str) {
                    Some("windows.is_control_element" | "windows.is_content_element" | "collection.detail"
                        | "observation_scope" | "text.selections.coverage" | "text.embedded.coverage"
                        | "provider.windows.patterns" | "provider.windows.Text.SupportedTextSelection") => true,
                    Some("required_for_form") => item.get("value").and_then(Value::as_bool) == Some(false),
                    _ => false,
                }
            }) && node.get("text").is_some_and(|t| items(t, "selections").is_empty() && items(t, "embedded").is_empty());
        }
        for action in items(node, "actions") {
            let declared = action.get("key").is_some() || action.get("reported_key").is_some();
            let path = !items(action, "target").is_empty();
            if declared {
                if path { report.path_commands += 1; } else { report.direct_commands += 1; }
            }
            if !path && action.get("kind").and_then(Value::as_str) == Some("scroll_into_view") {
                report.positioning += 1;
            } else if declared || action.get("available").and_then(Value::as_bool) != Some(false) {
                // Even disabled declared commands distinguish receivers. A generated
                // negative capability (for example focus=false) adds no command.
                report.interaction = true;
                if !declared && path { report.path_commands += 1; }
            }
        }
    }
    for (token, disputes) in snapshot.metadata.get("disputed_states").and_then(Value::as_map).unwrap_or_default() {
        let Some(id) = ids.get(token) else { continue };
        for name in disputes.as_seq().unwrap_or_default().iter().filter_map(Value::as_str) {
            reports[id.0].read_only_caption = false;
            match name {
                "windows.is_control_element" => reports[id.0].control = Flag::Conflict,
                "windows.is_content_element" => reports[id.0].content = Flag::Conflict,
                "actions" => reports[id.0].catalogue = Catalogue::Conflict,
                _ => {}
            }
        }
    }
    reports.into()
}
