// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Decide which native command a label or default click could identify.
//! Use the same predicate for projection, display and source accounting.

use std::{cell::OnceCell, collections::HashMap};

use super::Value;

fn name(action: &Value) -> Option<&str> {
    action.get("name").and_then(Value::as_str)
}

fn description(action: &Value) -> &str {
    action.get("description").and_then(Value::as_str).unwrap_or("")
}

fn menu(action: &Value) -> bool {
    action.get("kind").and_then(Value::as_str) == Some("show_menu")
        && action
            .get("target")
            .is_none_or(|p| p == &Value::Null || p.as_seq().is_some_and(|s| s.is_empty()))
}

fn competing(key: &str, other: &str) -> bool {
    match key {
        "Invoke.Invoke" => matches!(
            other,
            "ExpandCollapse.Expand" | "Toggle.Toggle" | "SelectionItem.Select"
        ),
        "click" | "press" | "activate" => {
            other != key
                && ["click", "press", "activate", "toggle"]
                    .iter()
                    .any(|k| other.eq_ignore_ascii_case(k))
        }
        _ => false,
    }
}

// An entry with no unique value is a conflict. The same key and description
// repeated twice still have one meaning. No keys or descriptions are copied.
type Unique<'a> = HashMap<&'a str, Option<&'a str>>;
fn record<'a>(map: &mut Unique<'a>, key: &'a str, value: &'a str) {
    let entry = map.entry(key).or_insert(Some(value));
    if *entry != Some(value) {
        *entry = None;
    }
}

const DEFAULTS: [&str; 4] = ["Invoke.Invoke", "click", "press", "activate"];

#[derive(Default)]
struct Index<'a> {
    descriptions: Unique<'a>,
    owners: Unique<'a>,
    menu: bool,
    competing: [bool; DEFAULTS.len()],
}

pub(crate) struct CommandContext<'a> {
    actions: &'a [Value],
    index: OnceCell<Box<Index<'a>>>,
}

impl<'a> CommandContext<'a> {
    pub(crate) fn new(actions: &'a [Value]) -> Self {
        Self {
            actions,
            index: OnceCell::new(),
        }
    }

    // Ordinary catalogues need no allocation. A long list can be queried
    // for every action, including descriptions that collide with other keys.
    fn index(&self) -> Option<&Index<'a>> {
        if self.actions.len() <= 8 {
            return None;
        }
        Some(self.index.get_or_init(|| {
            let mut index = Box::<Index>::default();
            for action in self.actions {
                index.menu |= menu(action);
                let Some(key) = name(action) else { continue };
                let label = description(action);
                record(&mut index.descriptions, key, label);
                record(&mut index.owners, key, key);
                if !label.is_empty() {
                    record(&mut index.owners, label, key);
                }
                for (i, default) in DEFAULTS.iter().enumerate() {
                    index.competing[i] |= competing(default, key);
                }
            }
            index
        }))
    }

    pub(crate) fn conflicting_descriptions(&self, action: &Value) -> bool {
        if self.actions.len() < 2 {
            return false;
        }
        let Some(key) = name(action) else {
            return false;
        };
        if let Some(index) = self.index() {
            return index.descriptions.get(key) == Some(&None);
        }
        self.actions.iter().any(|other| {
            !std::ptr::eq(action, other) && name(other) == Some(key) && description(other) != description(action)
        })
    }

    pub(crate) fn ambiguous(&self, key: &str, label: &str) -> bool {
        if let Some(index) = self.index() {
            return index.owners.get(label).is_some_and(|owner| *owner != Some(key));
        }
        self.actions
            .iter()
            .any(|other| name(other) != Some(key) && (name(other) == Some(label) || description(other) == label))
    }

    /// Click can remain available when one of several native commands disappears.
    pub(crate) fn separate_invoke(&self, action: &Value) -> bool {
        if self.actions.len() < 2 {
            return false;
        }
        if self.conflicting_descriptions(action) {
            return true;
        }
        let Some(key) = name(action) else { return false };
        if let Some(index) = self.index() {
            return index.menu || DEFAULTS.iter().zip(index.competing).any(|(k, yes)| *k == key && yes);
        }
        self.actions
            .iter()
            .any(|a| menu(a) || name(a).is_some_and(|other| competing(key, other)))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::facts::{map, text};

    fn action(kind: &str, key: &str, label: &str) -> Value {
        map([("kind", text(kind)), ("name", text(key)), ("description", text(label))])
    }

    #[test]
    fn indexed_and_short_catalogues_agree_on_conflicts_and_competing_gestures() {
        for (primary, secondary, label, separate, ambiguous, conflict) in [
            ("click", "click", "Open", false, false, false),
            ("click", "click", "Close", true, false, true),
            ("click", "press", "Open", true, true, false),
            ("activate", "TOGGLE", "Choice", true, false, false),
            ("AXPress", "AXShowMenu", "Menu", true, false, false),
            ("AXPress", "Open", "Choice", false, true, false),
            ("Invoke.Invoke", "SelectionItem.Select", "Choice", true, false, false),
            ("Invoke.Invoke", "Toggle.Toggle", "Open", true, true, false),
        ] {
            let mut rows = vec![
                action("invoke", primary, "Open"),
                action(
                    if secondary == "AXShowMenu" {
                        "show_menu"
                    } else {
                        "custom"
                    },
                    secondary,
                    label,
                ),
            ];
            for length in [2, 8, 9, 257] {
                rows.resize_with(length, || action("custom", "other", "other"));
                let context = CommandContext::new(&rows);
                assert_eq!(context.separate_invoke(&rows[0]), separate);
                assert_eq!(context.ambiguous(primary, "Open"), ambiguous);
                assert_eq!(context.conflicting_descriptions(&rows[0]), conflict);
                assert_eq!(context.index.get().is_some(), length > 8);
            }
        }
    }
}
