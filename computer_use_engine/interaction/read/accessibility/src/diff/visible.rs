// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Compare complete presentation lines, in their final reading order. The
//! detached baseline retains only fingerprints of interface text.
use std::collections::{HashMap, HashSet};
use std::ops::Range;

use super::signature::{hex, sequence, sha256};
use crate::render::{RenderedPart, RenderedSnapshot, SharedField};
use sha2::{Digest, Sha256};

fn rows(part: &RenderedPart) -> std::str::Lines<'_> {
    match part {
        RenderedPart::RootGap(_) => "",
        part => part.text(),
    }.lines()
}

pub(crate) fn delivery_lines<'a>(snapshot: &'a RenderedSnapshot, hunks: &[Hunk]) -> Vec<&'a str> {
    let mut current = Vec::new();
    for part in &snapshot.parts {
        let start = current.len();
        current.extend(rows(part));
        let RenderedPart::Section(section) = part else { continue };
        for fallback in &section.selection_literals {
            let anchor = start + fallback.anchor;
            let hunk = hunks.partition_point(|h| h.current.end <= anchor);
            if !hunks.get(hunk).is_some_and(|h| h.current.contains(&anchor)) {
                current[start + fallback.line] = &fallback.text;
            }
        }
    }
    current
}

pub(crate) fn key(line: &str) -> String {
    hex(sha256(line.as_bytes()))
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct SharedRecord {
    pub line: usize,
    pub field: SharedField,
    pub signature: String,
}

// Bind every group to its place in the original row. A move, reorder,
// insertion or removal needs the whole row, even for identical captions.
fn control_signatures<'a>(
    section: &'a crate::render::RenderedSection, offset: usize, controls: &mut HashMap<&'a str, String>,
) {
    use crate::render::RecordContext;
    let rows: HashMap<_, _> = section.record_fields.iter().filter_map(|(heading, context)| {
        let RecordContext::Controls(row) = context else { return None };
        Some((heading.as_str(), row))
    }).collect();
    if rows.is_empty() { return; }
    for (line, text) in section.text.lines().enumerate() {
        let body = text.trim_start_matches('\t');
        let Some(row) = rows.get(body) else { continue };
        let mut order = Sha256::new();
        order.update(((offset + line) as u64).to_be_bytes());
        order.update(((text.len() - body.len()) as u64).to_be_bytes());
        for (id, _) in &row.cells {
            order.update((id.len() as u64).to_be_bytes());
            order.update(id.as_bytes());
        }
        let order = order.finalize();
        for (id, range) in row.groups() {
            let mut digest = Sha256::new();
            digest.update(order);
            digest.update(body[range].as_bytes());
            controls.insert(id, hex(digest.finalize().into()));
        }
    }
}

fn capture<'a>(
    snapshot: &'a RenderedSnapshot, controls: &mut HashMap<&'a str, String>,
) -> (Vec<String>, Vec<SharedRecord>) {
    let mut fingerprints = Vec::new();
    let mut shared = Vec::new();
    for part in &snapshot.parts {
        let offset = fingerprints.len();
        fingerprints.extend(rows(part).map(key));
        let RenderedPart::Section(section) = part else { continue };
        // Match the final delivered spelling. A row edited after layout
        // falls back to its own exact fingerprint.
        control_signatures(section, offset, controls);
        if !section.comparison_keys.is_empty() {
            for line in &mut fingerprints[offset..] {
                if let Some(plain) = section.comparison_keys.get(line) {
                    line.clone_from(plain);
                }
            }
        }
        if section.shared.is_empty() { continue; }
        // The spelling "same text as element …" can stay stable while the
        // actual selection changes, even alongside another shared field.
        for literal in &section.selection_literals {
            let line = &mut fingerprints[offset + literal.line];
            let mut digest = Sha256::new();
            digest.update(line.as_bytes());
            digest.update(literal.text.as_bytes());
            *line = hex(digest.finalize().into());
        }
        // Context is emitted once per declaration. Keep a single digest of
        // its length-delimited member records, never one digest per alias.
        let nodes: HashMap<_, _> = section.nodes.iter().map(|node| (&node.reference, &node.text)).collect();
        for (line, field) in &section.shared {
            // A record-wide declaration names its table rather than every ID.
            // A change to its exact member set must also change its line key.
            if matches!(field.label.as_str(), "Actions" | "Value") {
                let mut ids: Vec<_> = field.members.iter().collect();
                ids.sort_unstable();
                let mut key = Sha256::new();
                key.update(fingerprints[offset + line].as_bytes());
                for id in ids {
                    key.update((id.len() as u64).to_be_bytes());
                    key.update(id.as_bytes());
                }
                fingerprints[offset + line] = hex(key.finalize().into());
            }
            let mut digest = Sha256::new();
            for member in &field.members {
                let text = nodes.get(member).map_or("", |text| text.as_str());
                digest.update((text.len() as u64).to_be_bytes());
                digest.update(text.as_bytes());
            }
            shared.push(SharedRecord {
                line: offset + line, field: field.clone(), signature: hex(digest.finalize().into()),
            });
        }
    }
    (fingerprints, shared)
}

// Transient comparison evidence, never part of a stored baseline.
// The renderer must still prove that the explanation is unchanged.
#[derive(Clone, Debug, PartialEq, Eq)]
pub(crate) struct DescriptionEdit {
    pub old_ids: String,
    pub new_ids: String,
    pub joined: Option<String>,
}

// Visible text already covers the English keys. Retain only a fingerprint of
// the translations, so a new command behind the same key is observable too.
pub(super) fn action_parts(signature: &str) -> (&str, &str) {
    signature.split_once("/keys:").unwrap_or((signature, ""))
}

fn action_signature(node: &ProjectionNode, report: &SourceReport, compact: bool, omitted: Option<&[u8; 32]>) -> String {
    let mut signature = catalogue_signature(node, report, compact, omitted);
    let Some(actions) = node.field("actions") else { return signature };

    let keys = crate::action_keys::aliases(crate::action_keys::items(actions));
    if keys.is_empty() { return signature; }
    let mut bindings: Vec<_> = keys.into_iter().map(|(raw, label)| {
        sequence(&[sha256(label.as_bytes()), sha256(raw.as_bytes())])
    }).collect();
    bindings.sort_unstable();
    signature.push_str("/keys:");
    signature.push_str(&hex(sequence(&bindings)));
    signature
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub(crate) struct Hunk {
    pub current: Range<usize>,
    pub previous: Range<usize>,
    pub moved_away: bool,
    pub moved: bool,
    pub withdrawn: Vec<SharedField>,
    pub rejoined: Vec<(String, String)>,
    pub previous_line: Option<String>,
    pub description_edit: Option<Box<DescriptionEdit>>,
}

// Pair occurrences in order, then keep a longest increasing subsequence.
// Linear space and O(n log n) time even for repeated table headings.
fn anchors(before: &[String], after: &[String]) -> Vec<(usize, usize)> {
    // Resolve ties from the shorter side. Inserting a repeated notice and
    // removing it again should keep the same neighboring rows as anchors.
    let swapped = before.len() > after.len();
    let (before, after) = if swapped { (after, before) } else { (before, after) };
    let pair = |i, j| if swapped { (j, i) } else { (i, j) };
    // If every line on the shorter side is still present in order, this is
    // a pure insertion or deletion. Numbering equal occurrences separately
    // can manufacture moves when new copies surround unchanged records.
    if before.len() < after.len() {
        let mut rows = after.iter().enumerate();
        let retained: Option<Vec<_>> = before.iter().enumerate().map(|(i, line)| {
            rows.find(|(_, other)| *other == line).map(|(j, _)| pair(i, j))
        }).collect();
        if let Some(all) = retained { return all; }
    }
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
        result.push(pair(i, j));
        cursor = prev;
    }
    result.reverse();
    result
}

fn unmatched(before: &[String], after: &[String]) -> (Range<usize>, Range<usize>) {
    let prefix = before.iter().zip(after).take_while(|(a, b)| a == b).count();
    let tail = before[prefix..]
        .iter()
        .rev()
        .zip(after[prefix..].iter().rev())
        .take_while(|(a, b)| a == b)
        .count();
    (prefix..before.len() - tail, prefix..after.len() - tail)
}

pub(crate) fn between(before: &[String], after: &[String]) -> Vec<Hunk> {
    let (left, right) = unmatched(before, after);
    if left.is_empty() && right.is_empty() { return Vec::new(); }
    let prefix = left.start;
    let (old, new) = (&before[left], &after[right]);
    let anchors = anchors(old, new);
    let mut gaps = Vec::new();
    let (mut a, mut b) = (0, 0);
    for (i, j) in anchors.into_iter().chain([(old.len(), new.len())]) {
        if a != i || b != j {
            // A duplicate can be paired with the wrong occurrence globally.
            // Equal lines at the same edge of this gap did not move.
            let (left, right) = unmatched(&old[a..i], &new[b..j]);
            if !left.is_empty() || !right.is_empty() {
                gaps.push((a + left.start..a + left.end, b + right.start..b + right.end));
            }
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
            withdrawn: Vec::new(),
            rejoined: Vec::new(),
            previous_line: None,
            description_edit: None,
            moved_away: !a.is_empty() && a.clone().all(|i| moved_from.contains(&i)),
            previous: a.start + prefix..a.end + prefix,
            current: b.start + prefix..b.end + prefix,
        })
        .collect()
}

use crate::{
    capture::PreparedCapture,
    delivery_budget::DeliveryBudget,
    diff::{
        ComparisonNode, ComparisonTree, CurrentTree, DisplayOptions, InvalidPreparedComparison, ReceiverEnablement,
        Scope, Signatures,
    },
    facts::reports::SourceReport,
    projection::ProjectionNode,
    render::lines::Enablement,
    value::Value,
};

// A folded member may have no standalone row and still be named in a
// declaration. Preserve the original order, once per delivered alias.
pub(super) fn declaration_only<'a>(
    fields: &'a [SharedRecord], nodes: &super::NodeIndex<'_>,
) -> Vec<&'a str> {
    let mut seen = HashSet::new();
    fields.iter().flat_map(|record| &record.field.members).map(String::as_str)
        .filter(|id| !nodes.contains_key(id) && seen.insert(*id)).collect()
}

// Only source membership survives in a detached baseline. A local field and
// a declaration are two spellings of the same fact. Neither moving between
// them nor losing a target means that a surviving control has an empty value.
pub(super) fn unreported_status(
    before: &ComparisonTree, after: &ComparisonTree, current: &super::Bindings,
) -> Vec<String> {
    fn reported(tree: &ComparisonTree) -> impl Iterator<Item = &String> {
        tree.local_status.iter().chain(tree.shared.iter()
            .filter(|record| record.field.label == "Item status")
            .flat_map(|record| &record.field.members))
    }
    let mut previous = reported(before).peekable();
    if previous.peek().is_none() { return Vec::new(); }
    let latest: HashSet<_> = reported(after).collect();
    previous.filter(|id| current.contains_key(id.as_str()) && !latest.contains(id)).cloned().collect()
}

// Only a single surviving member can leave or join this declaration.
// A withdrawal has its own notice. Keep the full list on a split, merge,
// movement or any change in more than one identifier.
fn description_edit(
    prior: &SharedField, current: &SharedField, hunk: &Hunk, refs: (&super::Bindings, &super::Bindings),
) -> Option<DescriptionEdit> {
    if prior.label != "Action descriptions" || current.label != prior.label { return None; }
    let (old, new) = (&prior.members, &current.members);
    let joining = new.len() > old.len();
    let (smaller, larger) = if joining { (old, new) } else { (new, old) };
    if smaller.len() + 1 != larger.len() { return None; }
    let kept: HashSet<_> = smaller.iter().collect();
    let mut extra = larger.iter().filter(|id| !kept.contains(id));
    let id = extra.next()?;
    if extra.next().is_some() || refs.0.get(id)? != refs.1.get(id)? { return None; }
    if !joining && !hunk.withdrawn.iter().any(|field| {
        field.label == prior.label && field.members == std::slice::from_ref(id)
    }) {
        return None;
    }
    let spell = |ids: &[String]| crate::render::lines::reference_set(ids.iter().map(String::as_str)).ok();
    Some(DescriptionEdit { old_ids: spell(old)?, new_ids: spell(new)?, joined: joining.then(|| id.clone()) })
}

// A deleted declaration must identify the affected field and surviving
// members. A value change, relocation or regrouping that keeps a member in a
// current declaration for the same field does not withdraw its declaration.
pub(super) fn declaration_changes(
    hunks: &mut [Hunk], before: &ComparisonTree, new: &[SharedRecord], refs: (&super::Bindings, &super::Bindings),
) -> Vec<usize> {
    let (previous, current) = refs;
    let old = &before.shared;
    if old.is_empty() || hunks.is_empty() { return Vec::new(); }
    let mut touched = HashSet::new();
    let mut covered = HashMap::new();
    for record in new {
        let gap = hunks.partition_point(|h| h.current.end <= record.line);
        let changed = hunks.get(gap).is_some_and(|h| h.current.contains(&record.line));
        for id in &record.field.members {
            covered.insert((&record.field.label, id), false);
            if changed { touched.insert(id); }
        }
    }
    let mut stable = HashMap::new();
    for record in old {
        let field = &record.field;
        for id in &field.members {
            if let Some(shared_before) = covered.get_mut(&(&field.label, id)) { *shared_before = true; }
        }
        let gap = hunks.partition_point(|h| h.previous.end <= record.line);
        let Some(hunk) = hunks.get_mut(gap).filter(|h| h.previous.contains(&record.line)) else {
            stable.insert((&field.label, &field.members), &record.signature);
            continue;
        };
        touched.extend(&field.members);
        let members: Vec<_> = field.members.iter()
            .filter(|id| current.contains_key(id.as_str()) && !covered.contains_key(&(&field.label, *id)))
            .cloned().collect();
        if !members.is_empty() {
            hunk.withdrawn.push(SharedField { label: field.label.clone(), members });
        }
        if field.label == "Action descriptions" && !hunk.moved && !hunk.moved_away
            && hunk.previous.len() == 1 && hunk.current.len() == 1
        {
            if let Ok(i) = new.binary_search_by_key(&hunk.current.start, |item| item.line) {
                hunk.description_edit = description_edit(field, &new[i].field, hunk, refs).map(Box::new);
            }
        }
    }
    // An exception returning to the group otherwise looks like a vanished
    // detail or a row of buttons with no value. Reattach the current fact to
    // that one binding. Never expand an entire new group or infer a caption.
    for record in new {
        let field = &record.field;
        if !matches!(field.label.as_str(), "Item status" | "Help") || field.members.len() < 2 { continue; }
        let gap = hunks.partition_point(|h| h.current.end <= record.line);
        let Some(hunk) = hunks.get_mut(gap).filter(|h| h.current.contains(&record.line)) else { continue; };
        let mut additions = field.members.iter().filter(|id| !covered[&(&field.label, *id)]);
        if let (Some(id), None) = (additions.next(), additions.next()) {
            if previous.get(id).is_some_and(|old| Some(old) == current.get(id)) {
                hunk.rejoined.push((id.clone(), field.label.clone()));
            }
        }
    }
    // A newly local field can be in a different hunk from its declaration.
    // Retain the evidence for an exact single-row replacement only.
    if hunks.iter().any(|h| h.description_edit.is_some() || h.withdrawn.iter().any(|field| field.members.len() == 1)) {
        for h in hunks.iter_mut() {
            if h.previous.len() == 1 && h.current.len() == 1 && !h.moved && !h.moved_away {
                h.previous_line = before.visible_lines.as_ref().and_then(|lines| lines.get(h.previous.start)).cloned();
            }
        }
    }
    // A changed declaration already names its members. Only supplement an
    // unchanged one when it helps interpret an independently changed row.
    new.iter().filter_map(|record| {
        let field = &record.field;
        // A description explains keys still printed on each member. A
        // changed member value needs those keys, not the unchanged glossary.
        // Declarations that carry the commands themselves still give context.
        if field.label == "Action descriptions" { return None; }
        let previous = *stable.get(&(&field.label, &field.members))?;
        (previous != &record.signature && field.members.iter().any(|id| !touched.contains(id)))
            .then_some(record.line)
    }).collect()
}

// A clickable label or an interactive cell need not be a conventional
// control. Reuse the source's interaction evidence, which excludes plain
// positioning actions. Explicit, conflicting and partial states have text.
fn receiver_enablement(
    node: &ProjectionNode,
    displayed: Enablement,
    report: &SourceReport,
) -> Option<ReceiverEnablement> {
    if displayed != Enablement::Other || !report.observed || !report.interaction {
        return None;
    }
    if node.field("enabledReport").is_some() {
        return Some(ReceiverEnablement::Explicit);
    }
    match node.field("enabled") {
        Some(Value::Bool(false)) => Some(ReceiverEnablement::Explicit),
        Some(Value::Bool(true)) => Some(ReceiverEnablement::Enabled),
        None => Some(ReceiverEnablement::Unreported),
        _ => None,
    }
}

const DISABLED_CATALOGUE: &str = "disabled:";

/// Compare facts still available through details. Repeating the same
/// report or changing its order does not change the set of commands.
/// Even the empty set needs a fingerprint to detect the first addition.
fn catalogue_signature(
    node: &ProjectionNode, report: &SourceReport, compact: bool, omitted: Option<&[u8; 32]>,
) -> String {
    use crate::render::lines::{disabled_catalogue, suppressed_self_command};

    if !compact || !report.observed || report.catalogue != crate::facts::reports::Catalogue::Complete
        || !disabled_catalogue(node)
    {
        return omitted.map_or_else(String::new, |digest| hex(*digest));
    }
    let mut commands = std::collections::BTreeSet::new();
    for action in node.field("actions").and_then(Value::as_seq).unwrap_or_default() {
        if suppressed_self_command(action) {
            commands.insert(["name", "kind", "description"].map(|key| {
                action.get(key).and_then(Value::as_str).unwrap_or_default()
            }));
        }
    }
    let mut digest = Sha256::new();
    digest.update([u8::from(omitted.is_some())]);
    if let Some(tail) = omitted {
        digest.update(tail);
    }
    for entry in commands.into_iter().flatten() {
        digest.update((entry.len() as u64).to_be_bytes());
        digest.update(entry.as_bytes());
    }
    format!("{DISABLED_CATALOGUE}{}", hex(digest.finalize().into()))
}

pub(super) fn action_change(prior: &str, current: &str) -> Option<super::ActionChange> {
    if prior == current || prior.is_empty() || current.is_empty() {
        return None;
    }
    match (prior.starts_with(DISABLED_CATALOGUE), current.starts_with(DISABLED_CATALOGUE)) {
        (true, true) => Some(super::ActionChange::Disabled),
        (false, false) => Some(super::ActionChange::AdditionalNames),
        // A change in display policy does not demonstrate a change in commands.
        _ => None,
    }
}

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
    let mut controls = HashMap::new();
    let (fingerprints, shared) = capture(snapshot, &mut controls);
    let mut tree = ComparisonTree {
        scope,
        options: DisplayOptions {
            compact: captured.options.compact,
            public_api: captured.options.public_api,
            details: false,
        },
        visible_lines: Some(fingerprints),
        shared,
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

        tree.local_status.extend_from_slice(&section.local_status);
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
                receiver_enablement: receiver_enablement(
                    node, printed.enablement, &captured.capture.reports[node.id.0],
                ),
                implicit_invocation: if printed.implicit_invocation && captured.options.compact {
                    super::Invocation::capture(node, &captured.capture.reports[node.id.0])
                } else { None },
                depth: indent,
                parent: None,
                // Keep the addressable command tail separate from the
                // optional proof that a visible row member has not changed.
                signature: action_signature(node, &captured.capture.reports[node.id.0],
                    captured.options.compact, printed.omitted_action_keys.as_deref()),
                // Keep a tag for facts without a line of their own. It is
                // part of the detached proof, never the old value itself.
                content: match section.decorations.get(reference) {
                    Some((owner, glyph)) => format!("icon:{}", key(&format!("{owner}/{glyph}"))),
                    None if section.empty_values.contains(reference) => {
                        format!("empty:{}", controls.remove(reference.as_str()).unwrap_or_default())
                    }
                    None => controls.remove(reference.as_str()).unwrap_or_default(),
                },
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
    fn repeated_notices_stay_with_their_original_rows() {
        let old = ["A", "notice", "read A", "B", "notice", "read B", "old"].map(str::to_owned);
        let new = ["Z", "notice", "read Z", "A", "notice", "read A", "B", "notice", "read B", "new"].map(str::to_owned);
        for hunks in [between(&old, &new), between(&new, &old)] {
            assert_eq!(hunks.len(), 2, "{hunks:?}");
            assert!(hunks.iter().all(|h| !h.moved && !h.moved_away));
        }
        let swapped = ["B", "notice", "read B", "A", "notice", "read A", "old"].map(str::to_owned);
        assert!(between(&old, &swapped).iter().any(|h| h.moved));
    }

    #[test]
    fn a_duplicate_insertion_keeps_the_original_occurrence() {
        let old = ["notice".to_owned()];
        let new = ["start", "notice", "notice", "end"].map(str::to_owned);
        for hunks in [between(&old, &new), between(&new, &old)] {
            assert!(hunks.iter().all(|h| !h.moved && !h.moved_away));
        }
    }

    #[test]
    fn repeated_detail_lines_inserted_on_both_sides_cannot_reorder_the_middle() {
        let old = ["A", "B", "B"].map(str::to_owned);
        let new = ["B", "A", "B", "B", "A"].map(str::to_owned);
        let additions = between(&old, &new);
        assert!(additions.iter().all(|h| h.previous.is_empty() && !h.moved));
        let removals = between(&new, &old);
        assert!(removals.iter().all(|h| h.current.is_empty() && !h.moved_away));
    }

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
