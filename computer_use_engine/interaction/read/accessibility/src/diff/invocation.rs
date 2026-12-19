// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! A button can keep its role, caption and click route when its default
//! command changes. Compare the observed spelling independently of those.

use crate::{
    facts::reports::{Catalogue, SourceReport},
    projection::ProjectionNode,
    value::Value,
};

/// Stable detached codes. Zero indicates a complete list with no default
/// invoke. An unknown list or an explicit command has no comparison code.
/// Never store provider text or infer a command from the platform or role.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) struct Invocation(u8);

impl Invocation {
    pub(crate) const KEYS: [&'static str; 6] =
        ["AXPress", "Invoke.Invoke", "click", "press", "activate", "ACTION_CLICK"];

    pub(crate) fn capture(node: &ProjectionNode, report: &SourceReport) -> Option<Self> {
        if !report.observed
            || report.catalogue != Catalogue::Complete
            || node.field("enabled").and_then(Value::as_bool) == Some(false)
        {
            return None;
        }
        let mut result = Self(0);
        if report.direct_commands == 0 {
            return Some(result);
        }
        let (_, values) = node.native_fields.iter().find(|(key, _)| key == "actions")?;
        for action in values.as_seq()? {
            if action.get("kind").and_then(Value::as_str) != Some("invoke") {
                continue;
            }
            if action.get("available").and_then(Value::as_bool) == Some(false)
                || action
                    .get("target")
                    .and_then(Value::as_seq)
                    .is_some_and(|path| !path.is_empty())
            {
                return None;
            }
            let key = action.get("name")?.as_str()?;
            let code = Self(Self::KEYS.iter().position(|name| *name == key)? as u8 + 1);
            if result.0 != 0 && result != code {
                return None;
            }
            result = code;
        }
        Some(result)
    }

    pub(crate) fn encode(self) -> char {
        char::from(b'0' + self.0)
    }

    pub(crate) fn decode(byte: u8) -> Option<Self> {
        let index = byte.checked_sub(b'0')?;
        (usize::from(index) <= Self::KEYS.len()).then_some(Self(index))
    }

    pub(crate) fn name(self) -> Option<&'static str> {
        Self::KEYS.get(usize::from(self.0).checked_sub(1)?).copied()
    }
}
