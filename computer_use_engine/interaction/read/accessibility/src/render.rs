// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Terminal rendering of captured trees. Identity and comparison remain upstream.

use std::collections::HashSet;

use super::diff::{DeltaPlan, Mode, TreeDelta};

mod visible_delta;
pub(super) mod atoms;
pub(super) mod details;
pub(super) mod fallback;
pub(super) mod geometric;
pub(super) mod lines;
pub(super) mod text;
pub(super) use text::TextError;

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub(super) struct RenderedNode {
    pub(super) reference: String,
    pub(super) parent: Option<String>,
    pub(super) depth: usize,
    pub(super) text: String,
    pub(super) content: String,
    pub(super) hints: Vec<String>,
    pub(super) related: Vec<String>,
    pub(super) partial: bool,
    pub(super) layout: Vec<(String, String)>,
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub(super) struct RenderedSection {
    pub(super) text: String,
    pub(super) nodes: Vec<RenderedNode>,
    pub(super) prefix: String,
    pub(super) suffix: String,
    pub(super) frame_hint: Option<String>,
    pub(super) viewport_notes: Vec<String>,
    pub(super) viewport_root: Option<(String, usize)>,
    pub(super) refresh: bool,
}

#[derive(Debug, PartialEq, Eq)]
pub(super) enum RenderedPart {
    Text(String),
    RootHeading(String),
    RootGap(&'static str),
    Section(RenderedSection),
}

impl RenderedPart {
    pub(super) fn text(&self) -> &str {
        match self {
            Self::Text(text) | Self::RootHeading(text) => text,
            Self::RootGap(gap) => gap,
            Self::Section(section) => &section.text,
        }
    }
}

#[derive(Debug, Default, PartialEq, Eq)]
pub(super) struct RenderedSnapshot {
    pub(super) parts: Vec<RenderedPart>,
    pub(super) model_notes: std::sync::Arc<Vec<(String, String)>>,
    pub(super) details: String,
    pub(super) detail_supplement: Option<String>,
    pub(super) content_directory: Option<(String, String)>,
}

// One budget for an entire compact document, including related roots and windows.
const NOTE_LINES: usize = 3;
pub(crate) const OVERFLOW_NOTE: &str = "Additional captured details";
const NOTE_WIDTH: usize = 160;

#[derive(Default)]
pub(crate) struct NoteBudget(pub(crate) usize);

impl NoteBudget {
    fn append(&mut self, body: &mut String, note: &str, depth: usize) {
        if self.0 > NOTE_LINES { return; }
        if !body.is_empty() && !body.ends_with('\n') { body.push('\n'); }
        if self.0 == NOTE_LINES {
            body.push_str("More in captured details.");
        } else {
            let padding = depth.min(8);
            body.extend(std::iter::repeat_n('\t', padding));
            let mut chars = note.chars().map(|c| if c.is_control() || matches!(c, '\u{2028}' | '\u{2029}') { ' ' } else { c });
            let width = NOTE_WIDTH - padding;
            body.extend(chars.by_ref().take(width - 1));
            if let Some(last) = chars.next() {
                body.push(if chars.next().is_some() { '…' } else { last });
            }
        }
        self.0 += 1;
    }
}

impl RenderedSnapshot {
    // Use exactly the same line/width budget as a complete observation.
    // A change beyond the published excerpt cannot change a model-facing diff.
    pub(crate) fn comparison_notes(&self, depth: usize, used: usize) -> (Vec<(String, String)>, HashSet<String>) {
        let mut notes = Vec::new();
        let mut hidden = HashSet::new();
        let mut budget = NoteBudget(used);
        let mut collect = |key: &str, text: &str, depth| {
            let mut line = String::new();
            if budget.0 >= NOTE_LINES { hidden.insert(key.to_owned()); }
            let overflow = budget.0 == NOTE_LINES;
            budget.append(&mut line, text, depth);
            if overflow {
                notes.push((OVERFLOW_NOTE.into(), line));
            } else if !line.is_empty() {
                notes.push((key.to_owned(), line));
            }
        };
        for (key, text) in self.model_notes.iter() { collect(key, text, depth); }
        for part in &self.parts {
            if let RenderedPart::Section(section) = part {
                let local_depth = section.viewport_root.as_ref().map_or(0, |(_, d)| *d);
                for note in &section.viewport_notes {
                    let key = note.split_once(" (reported geometry)").map_or(note.as_str(), |(owner, _)| owner);
                    collect(key, note, depth + local_depth);
                }
            }
        }
        (notes, hidden)
    }

    fn compact_text(&self, depth: usize, budget: &mut NoteBudget) -> String {
        let mut text = indent(&self.parts.iter().map(RenderedPart::text).collect::<String>(), depth);
        for (_, note) in self.model_notes.iter() { budget.append(&mut text, note, depth); }
        for part in &self.parts {
            if let RenderedPart::Section(section) = part {
                let local_depth = section.viewport_root.as_ref().map_or(0, |(_, d)| *d);
                for note in &section.viewport_notes { budget.append(&mut text, note, depth + local_depth); }
            }
        }
        text
    }

    pub(super) fn text(&self) -> String {
        self.compact_text(0, &mut NoteBudget::default())
    }
}

#[derive(Debug, PartialEq, Eq)]
pub(super) enum DocumentPart {
    Text {
        text: String,
        full_heading: Option<String>,
        detail_hint: bool,
    },
    Tree {
        snapshot: usize,
        indent: usize,
        details: bool,
    },
}

fn python_line_separator(value: char) -> bool {
    matches!(
        value,
        '\n' | '\r' | '\u{b}' | '\u{c}' | '\u{1c}' | '\u{1d}' | '\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}'
    )
}

fn javascript_whitespace(value: char) -> bool {
    matches!(
        value,
        '\t' | '\u{b}'
            | '\u{c}'
            | ' '
            | '\u{a0}'
            | '\u{feff}'
            | '\n'
            | '\r'
            | '\u{2028}'
            | '\u{2029}'
            | '\u{1680}'
            | '\u{2000}'..='\u{200a}' | '\u{202f}' | '\u{205f}' | '\u{3000}'
    )
}

fn physical_lines(text: &str) -> Vec<&str> {
    let mut lines = Vec::new();
    let mut characters = text.char_indices().peekable();
    let mut line_start = 0;
    while let Some((index, value)) = characters.next() {
        if !python_line_separator(value) {
            continue;
        }
        lines.push(&text[line_start..index]);
        line_start = index + value.len_utf8();
        if value == '\r' && characters.peek().is_some_and(|(_, next)| *next == '\n') {
            characters.next();
            line_start += 1;
        }
    }
    if line_start < text.len() {
        lines.push(&text[line_start..]);
    }
    lines
}

pub(super) fn indent(text: &str, depth: usize) -> String {
    if text.is_empty() || depth == 0 {
        return text.to_owned();
    }
    let padding = "\t".repeat(depth);
    let mut output = String::with_capacity(text.len().saturating_add(depth));
    for (index, line) in physical_lines(text).into_iter().enumerate() {
        if index != 0 {
            output.push('\n');
        }
        output.push_str(&padding);
        output.push_str(line);
    }
    output
}

pub(super) fn quoted(text: &str) -> String {
    let mut output = String::with_capacity(text.len().saturating_add(2));
    text::write_quoted(&mut output, text, text::JsonFormat::Literal);
    output
}

pub(super) fn field(text: &str) -> String {
    if text.is_empty()
        || text != text.trim_matches(javascript_whitespace)
        || text.starts_with(['<', '+', '~', '|'])
        || ["[ ]", "[x]", "[-]", "( )", "(*)"].iter().any(|glyph| text.starts_with(glyph))
        || text.strip_prefix('(').and_then(|s| s.split_once(')')).is_some_and(|(words, _)| {
            !words.is_empty() && words.bytes().all(|b| b.is_ascii_lowercase() || matches!(b, b' ' | b'-' | b','))
        })
        || text.contains("(partial:")
        || text.contains("(showing ")
        || text.contains(|value| {
            matches!(value, ',' | '"' | '>' | '\\' | '\0'..='\u{1f}' | '\u{7f}'..='\u{9f}' | '\u{2028}' | '\u{2029}')
        })
    {
        quoted(text)
    } else {
        text.to_owned()
    }
}

fn header(mut text: String, mode: &str) -> String {
    let title = format!("Tree: {mode}");
    let mut start = 0;
    for line in text.split('\n') {
        if line.starts_with("Tree: ") {
            text.replace_range(start..start + line.len(), &title);
            return text;
        }
        start += line.len() + 1;
    }
    if let Some(first_newline) = text.find('\n') {
        text.insert_str(first_newline + 1, &format!("{title}\n"));
    } else if text.is_empty() {
        text.push_str(&title);
    } else {
        text.push('\n');
        text.push_str(&title);
    }
    text
}

fn section_delta(
    section: &RenderedSection,
    delta: &TreeDelta,
    report_scope: bool,
    plan: &DeltaPlan,
    depth: usize,
    budget: &mut NoteBudget,
) -> String {
    let missing = if report_scope { delta.missing.as_slice() } else { &[] };
    let (unobserved, removed): (Vec<_>, Vec<_>) = missing
        .iter()
        .map(String::as_str)
        .partition(|reference| plan.not_observed.contains(*reference) || plan.retained.contains(*reference));
    let mut lines = Vec::new();
    if !section.prefix.is_empty() {
        lines.push(indent(&section.prefix, depth));
    }
    if !removed.is_empty() {
        lines.push(format!("Removed element IDs: {}", removed.join(", ")));
    }
    if !unobserved.is_empty() {
        lines.push(format!("Not observed in this read: {}", unobserved.join(", ")));
    }
    if !delta.reading_changed.is_empty() {
        let mut anchor = None;
        let mut moved = Vec::new();
        let place = |lines: &mut Vec<String>, moved: &mut Vec<&str>, anchor: Option<&str>| {
            if moved.is_empty() { return; }
            let position = anchor.map_or_else(|| "at the start".to_owned(), |id| format!("immediately after {id}"));
            lines.push(indent(&format!("Reading order: {position} [{}].", moved.join(", ")), depth));
            moved.clear();
        };
        for node in &section.nodes {
            if delta.reading_changed.contains(&node.reference) {
                moved.push(node.reference.as_str());
            } else {
                place(&mut lines, &mut moved, anchor);
                anchor = Some(node.reference.as_str());
            }
        }
        place(&mut lines, &mut moved, anchor);
    }
    if report_scope {
        for (owner, columns) in &delta.viewport_columns_changed {
            let detail = match columns {
                Some(columns) => format!("Visible record columns for element {owner}: {columns}"),
                None => format!("Visible record columns for element {owner} are no longer shown."),
            };
            lines.push(indent(&detail, depth));
        }
        for change in &delta.layout_changed {
            let owner = &change.owner;
            if !change.removed.is_empty() {
                let refs = change.removed.join(", ");
                lines.push(indent(&format!("Captured layout order within element {owner}: omit [{refs}]."), depth));
            }
            for (anchor, references) in &change.placements {
                let refs = references.join(", ");
                let position = anchor.as_ref().map_or_else(|| "at the start".to_owned(), |anchor| format!("after {anchor}"));
                lines.push(indent(&format!("Captured layout order within element {owner}: place [{refs}] {position}."), depth));
            }
        }
    }
    let mut layout: &[(String, String)] = &[];
    let mut pending_coverage = Vec::new();
    for node in &section.nodes {
        let changed = delta.change(&node.reference);
        let context = delta.context.contains(&node.reference);
        let expanded = delta.expanded.contains(&node.reference);
        if section.refresh || changed.is_some() || context {
            let common = layout
                .iter()
                .zip(&node.layout)
                .take_while(|((old_key, old_text), (key, text))| {
                    old_key == key && (old_text == text || depth > 0 && indent(old_text, depth) == indent(text, depth))
                })
                .count();
            lines.extend(node.layout[common..].iter().map(|(_, text)| indent(text, depth)));
            layout = &node.layout;
        }
        if section.refresh || changed.is_some() {
            let marker = changed.map_or('~', |change| change.marker());
            lines.push(format!("{marker}{}", indent(&node.text, depth)));
            if delta.action_catalogue_completed.contains(&node.reference) {
                let padding = "\t".repeat(node.depth + depth + 1);
                lines.push(format!("{padding}Element {}: Secondary Actions catalogue is now complete.", node.reference));
            }
            if delta.coverage_changed.contains(&node.reference) {
                let padding = "\t".repeat(node.depth + depth + 1);
                lines.push(format!("{padding}Collection coverage changed (see captured details)."));
            }
        } else if context {
            let text = indent(&node.text, depth);
            let context_text = if expanded {
                &text
            } else {
                text.split('\n').next().unwrap_or("")
            };
            lines.push(format!(" {context_text}"));
        }
        if node.partial && !section.refresh && changed.is_none() && !context {
            pending_coverage.push(node.reference.as_str());
        } else if !section.refresh && changed.is_none() && !expanded {
            for hint in &node.hints {
                let hint = indent(hint, depth);
                if hint.trim_start_matches('\t').starts_with("Omitted: ") {
                    lines.push(format!(
                        "Element {}: {}",
                        node.reference,
                        hint.trim_start_matches(javascript_whitespace)
                    ));
                } else {
                    lines.push(hint);
                }
            }
        }
    }
    if !pending_coverage.is_empty() {
        let refs = lines::reference_set(pending_coverage.iter().copied())
            .unwrap_or_else(|_| pending_coverage.join(", "));
        let captured_only = if plan.mode == Mode::Unchanged { " Only captured contents were compared." } else { "" };
        lines.push(indent(&format!(
            "Child coverage remains incomplete for elements {refs} (see captured details).{captured_only}"
        ), depth));
    }
    if !section.suffix.is_empty() {
        lines.push(indent(&section.suffix, depth));
    }
    let mut body = lines.join("\n");
    if let Some((root, local_depth)) = &section.viewport_root {
        if let Some(notes) = delta.viewport_notes.get(root) {
            for note in notes { budget.append(&mut body, &note.text(), depth + *local_depth); }
        }
    }
    body
}

pub(super) fn tree_part_with_budget(
    snapshot: &RenderedSnapshot, depth: usize, details: bool, plan: Option<&DeltaPlan>, tree_index: usize, budget: &mut NoteBudget,
) -> (String, bool) {
    let mut full = || {
        if details {
            indent(snapshot.detail_supplement.as_deref().unwrap_or(&snapshot.details), depth)
        } else {
            snapshot.compact_text(depth, budget)
        }
    };
    let Some(plan) = plan.filter(|plan| plan.mode != Mode::Full) else {
        return (full(), false);
    };
    match (plan.trees.get(tree_index), details) {
        (Some(None), _) => (format!("Full tree for this scope:\n{}", full()), false),
        (_, true) => (full(), false),
        (None, false) => (format!("Presentation refresh for this scope:\n{}", full()), true),
        (Some(Some(delta)), false) if delta.hunks.is_some() => (visible_delta::render(snapshot, delta, plan, depth, budget), false),
        (Some(Some(delta)), false) => {
            let mut body = String::new();
            let mut refreshed = false;
            let mut report_scope = true;
            let mut heading = None;
            let mut gap = "";
            for part in &snapshot.parts {
                match part {
                    RenderedPart::RootHeading(title) => heading = Some(title),
                    RenderedPart::RootGap(separator) => {
                        if *separator == "\n\n" { heading = None; }
                        if heading.is_none() { gap = separator; }
                    }
                    RenderedPart::Text(text) if text.trim_matches('\n').is_empty() => body.push_str(text),
                    RenderedPart::Text(text) => body.push_str(&indent(text, depth)),
                    RenderedPart::Section(section) => {
                        let content = section_delta(section, delta, report_scope, plan, depth, budget);
                        if !content.is_empty() {
                            if !body.is_empty() { body.push_str(gap); }
                            if let Some(title) = heading.take() {
                                body.push_str(&indent(title, depth));
                                body.push('\n');
                            }
                            body.push_str(&content);
                            gap = "";
                        }
                        report_scope = false;
                        refreshed |= section.refresh;
                    }
                }
            }
            for note in &delta.note_changes { budget.append(&mut body, note, depth); }
            (body, refreshed)
        }
    }
}

pub(super) fn document(
    parts: &[DocumentPart],
    snapshots: &[RenderedSnapshot],
    plan: Option<&DeltaPlan>,
) -> Option<String> {
    let incremental = plan.filter(|plan| plan.mode != Mode::Full);
    let mut body = String::new();
    let mut detail_hint = false;
    let mut refreshed = false;
    let mut tree_index = 0;
    let mut note_budget = NoteBudget::default();
    let mut seen = vec![false; snapshots.len()];
    let mut directories = Vec::new();
    let mut payloads = Vec::new();
    for part in parts {
        match part {
            DocumentPart::Text {
                text,
                full_heading,
                detail_hint: hint,
            } => {
                body.push_str(if incremental.is_none() {
                    full_heading.as_deref().unwrap_or(text)
                } else {
                    text
                });
                detail_hint |= hint;
            }
            DocumentPart::Tree {
                snapshot,
                indent: depth,
                details,
            } => {
                let index = *snapshot;
                let snapshot = snapshots.get(index)?;
                if incremental.is_none() && *details && !seen[index] {
                    seen[index] = true;
                    if let Some((directory, payload)) = &snapshot.content_directory {
                        if !directory.is_empty() {
                            directories.push(directory.as_str());
                            payloads.push(payload.as_str());
                        }
                    }
                }
                let (text, part_refreshed) = tree_part_with_budget(snapshot, *depth, *details, incremental, tree_index, &mut note_budget);
                body.push_str(&text);
                refreshed |= part_refreshed;
                tree_index += 1;
            }
        }
    }
    if detail_hint {
        body.push_str("\nCaptured details available.");
    }
    if let Some(plan) = incremental {
        return Some(header(
            body,
            if refreshed || plan.mode == Mode::Diff {
                "diff"
            } else {
                "unchanged"
            },
        ));
    }
    if !directories.is_empty() {
        directories.extend(payloads);
        directories.push(&body);
        return Some(directories.join("\n\n"));
    }
    Some(body)
}

#[cfg(test)]
mod tests;

#[cfg(test)]
pub(super) fn tree_part(
    snapshot: &RenderedSnapshot, depth: usize, details: bool, plan: Option<&DeltaPlan>, tree_index: usize,
) -> (String, bool) {
    tree_part_with_budget(snapshot, depth, details, plan, tree_index, &mut NoteBudget::default())
}
