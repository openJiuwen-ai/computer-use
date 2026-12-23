// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Bounded layout classification over the source projection. No rendered
//! strings, formatted slots, public numbers, disclosure or role aliases.

use std::collections::HashMap;

use super::{field_text, seq, truth, NodeId, Projection, ProjectionNode, Value};

#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct LayoutShape {
    pub(crate) has_actions: bool,
    pub(crate) actions_unavailable: bool,
    pub(crate) declarations: bool,
    pub(crate) partial: bool,
    pub(crate) focused: bool,
    pub(crate) state: bool,
    pub(crate) words: bool,
    pub(crate) multiline: bool,
    pub(crate) row_break: bool,
    pub(crate) complex: bool,
    pub(crate) preview: bool,
    pub(crate) sole_text: Option<&'static str>,
}

impl LayoutShape {
    fn observe_text(&mut self, s: &str) {
        // Long sources already disqualify a one-line caption. Do not scan
        // a complete editor or build text previews for a layout decision.
        if s.len() > 4800 || s.chars().nth(1200).is_some() {
            self.words = true;
            self.preview = true;
            self.complex = true;
            self.row_break = true;
            self.multiline = true;
            return;
        }
        self.words |= !s.trim().is_empty();
        self.multiline |= s.contains(['\r', '\n']);
        self.complex |= self.multiline || s.chars().nth(160).is_some();
        self.row_break |= self.multiline || s.contains(['\t', '|']);
    }

    #[cfg(test)]
    pub(crate) fn sample(text: Option<&str>) -> Self {
        let mut result = Self::default();
        if let Some(text) = text {
            result.observe_text(text);
            result.sole_text = Some("name");
        }
        result
    }

    fn capture(node: &ProjectionNode, projection: &Projection) -> Self {
        let flag = |key| truth(node.field(key));
        let mut facts = Self {
            has_actions: seq(node.field("actions")).iter().any(|a| {
                a.get("kind").and_then(Value::as_str) != Some("scroll_into_view")
            }),
            actions_unavailable: flag("actionsUnavailable"),
            declarations: !node.shared_descriptions.is_empty() || !node.source_roles.is_empty(),
            partial: node.partial_children(),
            focused: projection.options.focused == Some(node.id) || flag("focused"),
            state: node.field("enabled") == Some(&Value::Bool(false)) || node.disclosure_state().is_some()
                || ["selected", "editable", "readOnly", "textReadOnly", "rangeReadOnly", "busy", "invalid",
                    "unsaved", "focusable", "pressable", "selectable", "modal", "headingLevel", "landmarkType"]
                    .iter().any(|key| flag(key)),
            ..Default::default()
        };
        let mut first = None;
        let mut single = true;
        for key in ["name", "description", "value", "help", "placeholder", "controlValue", "documentText",
            "fullDescription", "valueDescription", "rangeDescription", "selectedText", "url", "documentUrl"]
        {
            let Some(value) = node.field(key) else { continue };
            let Some(s) = value.as_str() else {
                if !matches!(value, Value::Null) { single = false; }
                continue;
            };
            if s.is_empty() { continue; }
            facts.observe_text(s);
            if !matches!(key, "name" | "description" | "value") { single = false; }
            match first {
                None => first = Some((key, s)),
                Some((_, original)) if original != s => single = false,
                _ => {}
            }
        }
        if single && !facts.preview && !facts.row_break && facts.words
            && !["shortcut", "menuMark", "errorRelations", "selectionRange", "visualLabelRef", "editorOwnerRef",
                "rangeValue", "rowRange", "columnRange", "toggleState", "valueExpected"].iter().any(|key| flag(key))
        {
            facts.sole_text = first.map(|(key, _)| key);
        }
        facts
    }

    pub(crate) fn single_text<'a>(&self, node: &'a ProjectionNode) -> Option<&'a str> {
        field_text(node, self.sole_text?)
    }
}

pub(crate) fn layout_inputs(projection: &Projection) -> HashMap<NodeId, LayoutShape> {
    projection.source_order.iter().filter_map(|&id| {
        let node = projection.node(id)?;
        Some((id, LayoutShape::capture(node, projection)))
    }).collect()
}
