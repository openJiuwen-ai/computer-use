// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Emit changed complete rows with their packed labels, controls and states.
use std::collections::HashSet;

use super::{indent, NoteBudget, RenderedPart, RenderedSnapshot};
use crate::diff::{visible, DeltaPlan, Mode, TreeDelta};

pub(super) fn render(
    snapshot: &RenderedSnapshot,
    delta: &TreeDelta,
    plan: &DeltaPlan,
    depth: usize,
    budget: &mut NoteBudget,
) -> String {
    let rows = visible::lines(snapshot);
    let hunks = delta.hunks.as_deref().unwrap_or_default();
    let mut output = Vec::new();
    let (folded, missing): (Vec<_>, Vec<_>) = delta
        .missing
        .iter()
        .map(String::as_str)
        .partition(|r| plan.retained.contains(*r));
    let (unseen, removed): (Vec<_>, Vec<_>) = missing.into_iter().partition(|r| plan.not_observed.contains(*r));
    if !folded.is_empty() {
        output.push(format!("No longer individually displayed: {}", folded.join(", ")));
    }
    if !removed.is_empty() {
        output.push(format!("Removed element IDs: {}", removed.join(", ")));
    }
    if !unseen.is_empty() {
        output.push(format!("Not observed in this read: {}", unseen.join(", ")));
    }
    if !delta.renumbered.is_empty() {
        let pairs = delta
            .renumbered
            .iter()
            .map(|(a, b)| format!("{a} → {b}"))
            .collect::<Vec<_>>();
        output.push(format!("Updated element IDs: {}", pairs.join(", ")));
    }
    let related_headings: HashSet<_> = snapshot
        .parts
        .iter()
        .filter_map(|p| match p {
            RenderedPart::RootHeading(h) => Some(h.as_str()),
            _ => None,
        })
        .collect();
    let mut changed_lines = HashSet::new();
    let mut context = HashSet::new();
    let mut parents = Vec::<(usize, usize)>::new();
    let mut cursor = 0;
    for hunk in hunks {
        let first = hunk.current.start;
        while cursor < first {
            remember_parent(&rows, cursor, &mut parents);
            cursor += 1;
        }
        if hunk.previous.len() > hunk.current.len() && !hunk.moved_away {
            let start = hunk.previous.start + 1;
            let end = hunk.previous.end;
            let range = if start == end {
                start.to_string()
            } else {
                format!("{start}–{end}")
            };
            let label = if hunk.current.is_empty() {
                "no longer at this position"
            } else {
                "replaced below"
            };
            output.push(format!("Previous tree body lines {range}: {label}."));
        }
        if hunk.current.is_empty() {
            continue;
        }
        let level = rows[first].bytes().take_while(|b| *b == b'\t').count();
        if let Some(&(_, i)) = parents.iter().rev().find(|(d, _)| *d < level) {
            if context.insert(i) && !changed_lines.contains(&rows[i]) {
                output.push(format!(" {}", indent(rows[i], depth)));
            }
        }
        if hunk.moved {
            output.push(format!("Reading order: starting at display line {}.", first + 1));
        }
        for (offset, index) in hunk.current.clone().enumerate() {
            let marker = if offset < hunk.previous.len() || hunk.moved {
                '~'
            } else {
                '+'
            };
            output.push(format!("{marker}{}", indent(rows[index], depth)));
            changed_lines.insert(rows[index]);
        }
        // A changed related-root heading needs its subject, even when the
        // subject's own text is unchanged.
        let end = hunk.current.end;
        if related_headings.contains(rows[end - 1])
            && rows.get(end).is_some_and(|row| row.starts_with('\t'))
            && context.insert(end)
        {
            output.push(format!(" {}", indent(rows[end], depth)));
        }
    }

    let mut partial = Vec::new();
    for part in &snapshot.parts {
        let RenderedPart::Section(section) = part else { continue };
        for node in &section.nodes {
            let id = &node.reference;
            if delta.coverage_changed.contains(id) || delta.action_catalogue_completed.contains(id) {
                if !changed_lines.contains(node.text.lines().next().unwrap_or("")) {
                    output.push(format!("~{}", indent(&node.text, depth)));
                }
                if delta.coverage_changed.contains(id) {
                    output.push(format!(
                        "Collection coverage changed for element {id} (see captured details)."
                    ));
                }
                if delta.action_catalogue_completed.contains(id) {
                    output.push(format!("Element {id}: Secondary Actions catalogue is now complete."));
                }
            } else if node.partial {
                partial.push(id.as_str());
            }
        }
        // Keep the executable continuation for a window-frame-only read.
        if let Some(line) = section.frame_hint.as_deref() {
            if !changed_lines.contains(line) {
                output.push(indent(line, depth));
            }
        }
    }
    if !partial.is_empty() {
        let refs = super::lines::reference_set(partial.iter().copied()).unwrap_or_else(|_| partial.join(", "));
        let tail = if plan.mode == Mode::Unchanged {
            " Only captured contents were compared."
        } else {
            ""
        };
        output.push(format!(
            "Child coverage remains incomplete for elements {refs} (see captured details).{tail}"
        ));
    }
    let mut body = output.join("\n");
    for line in &delta.note_changes {
        // The comparison stores the same indented/abbreviated line as full.
        // Preserve that spelling; also share the outer document's note limit.
        if budget.0 > super::NOTE_LINES {
            break;
        }
        if !body.is_empty() {
            body.push('\n');
        }
        body.push_str(if budget.0 == super::NOTE_LINES {
            "More in captured details."
        } else {
            line
        });
        budget.0 += 1;
    }
    body
}

fn remember_parent(rows: &[&str], i: usize, parents: &mut Vec<(usize, usize)>) {
    let level = rows[i].bytes().take_while(|b| *b == b'\t').count();
    while parents.last().is_some_and(|(d, _)| *d >= level) {
        parents.pop();
    }
    parents.push((level, i));
}
