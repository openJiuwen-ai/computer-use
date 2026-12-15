// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Compare complete presentation lines, in their final reading order. The
//! detached baseline retains only fingerprints of interface text.
use std::collections::{HashMap, HashSet};
use std::ops::Range;

use super::signature::{hex, sequence, sha256};
use crate::render::{RenderedPart, RenderedSnapshot};

pub(crate) fn lines(snapshot: &RenderedSnapshot) -> Vec<&str> {
    snapshot
        .parts
        .iter()
        .flat_map(|part| {
            match part {
                RenderedPart::RootGap(_) => "",
                part => part.text(),
            }
            .lines()
        })
        .collect()
}

fn key(line: &str) -> String {
    hex(sha256(line.as_bytes()))
}

pub(crate) fn capture(snapshot: &RenderedSnapshot) -> Vec<String> {
    lines(snapshot).into_iter().map(key).collect()
}

// Visible text already covers the English keys. Retain only a fingerprint of
// the translations, so a new command behind the same key is observable too.
fn action_signature(actions: &Value) -> String {
    let keys = crate::action_keys::aliases(crate::action_keys::items(actions));
    if keys.is_empty() { return String::new(); }
    let mut bindings: Vec<_> = keys.into_iter().map(|(raw, label)| {
        sequence(&[sha256(label.as_bytes()), sha256(raw.as_bytes())])
    }).collect();
    bindings.sort_unstable();
    hex(sequence(&bindings))
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub(crate) struct Hunk {
    pub current: Range<usize>,
    pub previous: Range<usize>,
    pub moved_away: bool,
    pub moved: bool,
}

// Pair occurrences in order, then keep a longest increasing subsequence.
// Linear space and O(n log n) time even for repeated table headings.
fn anchors(before: &[String], after: &[String]) -> Vec<(usize, usize)> {
    let mut positions = HashMap::<&str, Vec<usize>>::new();
    for (i, line) in before.iter().enumerate().rev() {
        positions.entry(line).or_default().push(i);
    }
    let mut tails: Vec<(usize, usize)> = Vec::new();
    let mut links = Vec::new();
    for (j, line) in after.iter().enumerate() {
        let Some(i) = positions.get_mut(line.as_str()).and_then(Vec::pop) else {
            continue;
        };
        let slot = tails.partition_point(|(rank, _)| *rank < i);
        let prev = slot.checked_sub(1).map(|k| tails[k].1);
        links.push((i, j, prev));
        let entry = (i, links.len() - 1);
        if slot == tails.len() {
            tails.push(entry);
        } else {
            tails[slot] = entry;
        }
    }
    let mut result = Vec::with_capacity(tails.len());
    let mut cursor = tails.last().map(|p| p.1);
    while let Some(k) = cursor {
        let (i, j, prev) = links[k];
        result.push((i, j));
        cursor = prev;
    }
    result.reverse();
    result
}

pub(crate) fn between(before: &[String], after: &[String]) -> Vec<Hunk> {
    if before == after {
        return Vec::new();
    }
    let prefix = before.iter().zip(after).take_while(|(a, b)| a == b).count();
    let tail = before[prefix..]
        .iter()
        .rev()
        .zip(after[prefix..].iter().rev())
        .take_while(|(a, b)| a == b)
        .count();
    let (old, new) = (&before[prefix..before.len() - tail], &after[prefix..after.len() - tail]);
    let anchors = anchors(old, new);
    let mut gaps = Vec::new();
    let (mut a, mut b) = (0, 0);
    for (i, j) in anchors.into_iter().chain([(old.len(), new.len())]) {
        if a != i || b != j {
            gaps.push((a..i, b..j));
        }
        (a, b) = (i + 1, j + 1);
    }
    let mut old_occurrences = HashMap::<&str, Vec<usize>>::new();
    for (a, _) in &gaps {
        for i in a.clone() {
            old_occurrences.entry(&old[i]).or_default().push(i);
        }
    }
    let mut moved_from = HashSet::new();
    let mut moved_to = HashSet::new();
    for (_, b) in &gaps {
        for j in b.clone() {
            if let Some(i) = old_occurrences.get_mut(new[j].as_str()).and_then(Vec::pop) {
                moved_from.insert(i);
                moved_to.insert(j);
            }
        }
    }
    gaps.into_iter()
        .map(|(a, b)| Hunk {
            moved: b.clone().any(|j| moved_to.contains(&j)),
            moved_away: !a.is_empty() && a.clone().all(|i| moved_from.contains(&i)),
            previous: a.start + prefix..a.end + prefix,
            current: b.start + prefix..b.end + prefix,
        })
        .collect()
}

use crate::{
    capture::PreparedCapture,
    delivery_budget::DeliveryBudget,
    diff::{ComparisonNode, ComparisonTree, CurrentTree, DisplayOptions, InvalidPreparedComparison, Scope, Signatures},
    value::Value,
};

pub(crate) fn prepare(
    captured: &PreparedCapture,
    scope: Scope,
    indent: i64,
    snapshot: &RenderedSnapshot,
    used_note_lines: usize,
    budget: &mut DeliveryBudget<'_>,
) -> Result<CurrentTree, InvalidPreparedComparison> {
    let facts = &captured.capture.snapshot.facts;
    let mut relation_coverage = super::prepared::relation_coverage(facts);
    let (notes, hidden_notes) = snapshot.comparison_notes(indent.try_into().unwrap_or(0), used_note_lines);
    let mut tree = ComparisonTree {
        scope,
        options: DisplayOptions {
            compact: captured.options.compact,
            public_api: captured.options.public_api,
            details: false,
        },
        visible_lines: Some(capture(snapshot)),
        model_notes: notes.into(),
        ..Default::default()
    };
    let mut seen = HashSet::new();
    let mut sections = snapshot.parts.iter().filter_map(|part| match part {
        RenderedPart::Section(section) => Some(section),
        _ => None,
    });
    for branch in &captured.branches {
        let section = sections
            .next()
            .ok_or(InvalidPreparedComparison::Evidence("missing rendered section"))?;
        let projection = branch
            .projection
            .as_deref()
            .ok()
            .ok_or(InvalidPreparedComparison::Evidence("missing projection"))?;

        for printed in &section.nodes {
            budget.step()?;
            let reference = &printed.reference;
            if !seen.insert(reference) {
                continue;
            }
            let node = projection
                .by_reference(reference)
                .ok_or(InvalidPreparedComparison::Evidence(
                    "rendered reference outside projection",
                ))?;
            let token = &captured.capture.tokens()[node.id.0];
            let mut fields = node
                .fields
                .iter()
                .filter(|(k, _)| super::signature::is_coverage_field(k))
                .cloned()
                .collect::<Vec<_>>();
            if let Some(relations) = relation_coverage.remove(token.as_str()) {
                fields.push(("_relationCoverage".into(), Value::Seq(relations)));
            }
            let (_, _, coverage) = Signatures::default().capture(&fields);
            tree.nodes.push(ComparisonNode {
                reference: reference.clone(),
                depth: indent,
                parent: None,
                signature: node.field("actions").map(action_signature).unwrap_or_default(),
                content: String::new(),
                action_catalogue_complete: node
                    .field("actions")
                    .map(|_| !super::truth(node.field("actionsUnavailable"))),
                coverage,
            });
        }
    }
    // Keep an independent containment index for removal/partial coverage.
    // Its traversal order never participates in visible line comparison.
    let mut by_ref = tree
        .nodes
        .drain(..)
        .map(|n| (n.reference.clone(), n))
        .collect::<HashMap<_, _>>();
    let mut stack = captured
        .semantic
        .get("roots")
        .and_then(Value::as_seq)
        .unwrap_or_default()
        .iter()
        .rev()
        .map(|node| (node, None, indent))
        .collect::<Vec<_>>();
    while let Some((node, parent, depth)) = stack.pop() {
        budget.step()?;
        let reference = node.get("ref").and_then(Value::as_str);
        let mut next = (parent, depth);
        if let Some(mut record) = reference.and_then(|r| by_ref.remove(r)) {
            record.parent = parent.map(str::to_owned);
            record.depth = depth;
            next = (reference, depth + 1);
            tree.nodes.push(record);
        }
        if let Some(children) = node.get("children").and_then(Value::as_seq) {
            stack.extend(children.iter().rev().map(|n| (n, next.0, next.1)));
        }
    }
    if !by_ref.is_empty() {
        return Err(InvalidPreparedComparison::Evidence(
            "rendered reference outside semantic forest",
        ));
    }
    Ok(CurrentTree {
        comparison: tree.into(),
        hidden_notes,
        ..Default::default()
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hunks_reconstruct_the_entire_current_sequence_even_with_duplicate_headings() {
        // Exhaust every pair of sequences up to length four, including empty
        // windows, rotations, mixed insert/delete, and repeated identical rows.
        let mut samples = vec![Vec::new()];
        for len in 1..=4 {
            for mask in 0..3usize.pow(len) {
                let rows = (0..len).map(|i| (mask / 3usize.pow(i) % 3).to_string()).collect();
                samples.push(rows);
            }
        }
        for before in &samples {
            for after in &samples {
                let mut replay = before.clone();
                let hunks = between(before, after);
                assert_eq!(hunks.is_empty(), before == after);
                for h in hunks.into_iter().rev() {
                    replay.splice(h.previous, after[h.current].iter().cloned());
                }
                assert_eq!(&replay, after);
            }
        }
    }
}
