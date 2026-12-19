// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Emit changed rows with the captions, controls and states needed to interpret them.
use std::borrow::Cow;
use std::collections::{HashMap, HashSet};

use super::lines::Enablement;
use super::{indent, NoteBudget, RecordContext, RenderedNode, RenderedPart, RenderedSection, RenderedSnapshot};
use crate::diff::{visible, DeltaPlan, Mode, ReceiverEnablement, TreeDelta};
use crate::line_layout::{ordered_reference_set, unquoted_positions};

pub(super) fn render(
    snapshot: &RenderedSnapshot,
    delta: &TreeDelta,
    plan: &DeltaPlan,
    depth: usize,
    budget: &mut NoteBudget,
) -> String {
    let hunks = delta.hunks.as_deref().unwrap_or_default();
    let mut output = Vec::new();
    super::append_missing(&mut output, delta, plan);
    if !delta.renumbered.is_empty() {
        let pairs = delta
            .renumbered
            .iter()
            .map(|(a, b)| format!("{a} → {b}"))
            .collect::<Vec<_>>();
        output.push(format!("Updated element IDs: {}", pairs.join(", ")));
    }
    if !delta.unreported_status.is_empty() {
        let ids = super::lines::reference_set(delta.unreported_status.iter().map(String::as_str))
            .unwrap_or_else(|_| delta.unreported_status.join(", "));
        output.push(format!("Item status [elements {ids}]: <unknown>"));
    }
    if !delta.empty_values.is_empty() {
        let kind = if delta.empty_values.len() == 1 { "element" } else { "elements" };
        let ids = ordered_reference_set(&delta.empty_values.iter().map(String::as_str).collect::<Vec<_>>());
        output.push(format!("Value [{kind} {ids}]: \"\""));
    }
    for (state, value) in [
        (ReceiverEnablement::Enabled, "true"), (ReceiverEnablement::Unreported, "<unknown>"),
    ] {
        let members: Vec<_> = delta.enablement_changes.iter().filter_map(|(id, report)| {
            (*report == state).then_some(id.as_str())
        }).collect();
        if !members.is_empty() {
            let ids = ordered_reference_set(&members);
            output.push(format!("Enabled [elements {ids}]: {value}"));
        }
    }
    if !delta.invocation_changes.is_empty() {
        for (added, verb) in [(false, "no longer"), (true, "now")] {
            for command in crate::diff::Invocation::KEYS {
                let members: Vec<_> = delta.invocation_changes.iter().filter_map(|(id, old, new)| {
                    let key = if added { new } else { old };
                    (key.name() == Some(command)).then_some(id.as_str())
                }).collect();
                match members.as_slice() {
                    [] => (),
                    [id] => output.push(format!("Element {id} {verb} lists {command}.")),
                    _ => output.push(format!("Elements {} {verb} list {command}.", ordered_reference_set(&members))),
                }
            }
        }
    }
    let mut left_missing = HashSet::new();
    let mut left_children = Vec::new();
    for field in hunks.iter().flat_map(|hunk| &hunk.withdrawn) {
        // Status is accounted for by its current value or the withdrawal above.
        if field.label == "Item status" { continue; }
        // The stronger completion notice below already supersedes this
        // particular shared availability declaration for every member.
        if field.label == "Action list"
            && field.members.iter().all(|id| delta.action_catalogue_completed.contains(id))
        {
            continue;
        }
        if field.label == "Enabled" {
            left_missing.extend(field.members.iter().map(String::as_str));
            continue;
        }
        if field.label == "Children" {
            left_children.extend(field.members.iter().map(String::as_str));
            continue;
        }
        let ids = super::lines::reference_set(field.members.iter().map(String::as_str))
            .unwrap_or_else(|_| field.members.join(", "));
        output.push(format!("{} [elements {ids}]: {}", field.label, super::SHARED_WITHDRAWAL));
    }
    if !left_children.is_empty() {
        let ids = super::lines::reference_set(left_children.iter().copied()).unwrap_or_else(|_| left_children.join(", "));
        output.push(format!("Children [elements {ids}]: {}", super::SHARED_WITHDRAWAL));
    }
    let rows_start = output.len();
    let mut delivered_cells = HashSet::new();
    let changed_lines = append_rows(&mut output, snapshot, delta, hunks, depth, &mut delivered_cells);
    let inline_records = if delta.action_catalogue_completed.is_empty() {
        HashSet::new()
    } else {
        changed_lines.keys()
            .map(|line| line.trim_start_matches('\t'))
            .filter(|line| line.contains(" | ") || line.ends_with(']'))
            .flat_map(inline_cells)
            .flat_map(|(_, cell)| std::iter::once(cell).chain(super::geometric::inline_parent(cell)))
            .collect()
    };
    let mut required = Vec::new();
    let mut expanded = Vec::new();
    let mut partial = Vec::new();
    let mut coverage = Vec::new();
    let mut completed = Vec::new();
    let mut enabled = Vec::new();
    let mut unmarked = Vec::new();
    let mut changed_actions = Vec::new();
    let mut disabled_actions = Vec::new();
    let mut rejoined = HashSet::new();
    for (id, field) in hunks.iter().flat_map(|h| &h.rejoined) {
        rejoined.insert((id.as_str(), field.as_str()));
    }
    if !rejoined.is_empty() {
        restore_inline_status(&mut output[rows_start..], snapshot, &mut rejoined);
    }
    for part in &snapshot.parts {
        let RenderedPart::Section(section) = part else { continue };
        let retries = delivered_retries(section, &changed_lines);
        for node in &section.nodes {
            let id = &node.reference;
            if delta.changed_icons.contains(id) {
                if let Some((owner, glyph)) = section.decorations.get(id) {
                    output.push(format!("Icon changed on element {owner} (label {id}): {glyph}"));
                }
            }
            if !left_missing.is_empty() && left_missing.remove(id.as_str()) {
                // A missing report that became local, a disabled state or a
                // conflict is already on the changed row. Only a real positive
                // report can account for an otherwise implicit change.
                match node.enablement {
                    Enablement::Implicit => enabled.push(id.as_str()),
                    Enablement::Other => unmarked.push(id.as_str()),
                    Enablement::Missing | Enablement::Explicit => (),
                }
            }
            let changed = delta.coverage_changed.contains(id);
            let recovered = delta.action_catalogue_completed.contains(id);
            if changed { coverage.push(id.as_str()); }
            if recovered { completed.push(id.as_str()); }
            let action_change = delta.action_tail_changed.get(id);
            let tail = action_change.is_some();
            match action_change {
                Some(crate::diff::ActionChange::AdditionalNames) => changed_actions.push(id.as_str()),
                Some(crate::diff::ActionChange::Disabled) => disabled_actions.push(id.as_str()),
                None => (),
            }
            let restored = rejoined.contains(&(id.as_str(), "Item status")) || rejoined.contains(&(id.as_str(), "Help"));
            // A completed catalogue can already be visible beside its control.
            // Retain the notice and any independent hints, details or changes.
            if recovered && !changed && !tail && !restored && node.hints.is_empty()
                && inline_records.contains(node.text.trim_start_matches('\t'))
            {
                continue;
            }
            if changed || recovered || tail || restored {
                let covered = changed && !recovered && !tail && !restored
                    && (emitted_coverage(node, &changed_lines, retries.get(id.as_str()).copied())
                        || !node.partial && node.hints.is_empty() && node.related.is_empty()
                            && delivered_cells.contains(id.as_str()));
                if !covered && (restored || !changed_lines.contains_key(node.text.lines().next().unwrap_or(""))) {
                    let text = format!("~{}", indent(&node.text, depth));
                    if node.hints.is_empty() && !restored {
                        output.push(text);
                        expanded.push(node);
                    } else {
                        // Hints and locally restored fields may only exist in
                        // the independent record. Keep them in either spelling.
                        required.push(text);
                    }
                }
            }
            if !changed && !recovered && !tail && node.partial {
                partial.push(id.as_str());
            }
        }
        // Keep the executable continuation for a window-frame-only read.
        if let Some(line) = section.frame_hint.as_deref() {
            if !changed_lines.contains_key(line) {
                output.push(indent(line, depth));
            }
        }
    }
    if !expanded.is_empty() {
        prefer_current_body(&mut output, rows_start, snapshot, hunks, depth, &expanded);
    }
    output.extend(required);
    for (members, value) in [(enabled, "true"), (unmarked, super::SHARED_WITHDRAWAL)] {
        if !members.is_empty() {
            let ids = super::lines::reference_set(members.iter().copied()).unwrap_or_else(|_| members.join(", "));
            output.push(format!("Enabled [elements {ids}]: {value}"));
        }
    }
    if !coverage.is_empty() {
        let kind = if coverage.len() == 1 { "element" } else { "elements" };
        let refs = ordered_reference_set(&coverage);
        output.push(format!("Collection coverage changed for {kind} {refs} (see captured details)."));
    }
    if !changed_actions.is_empty() {
        let kind = if changed_actions.len() == 1 { "element" } else { "elements" };
        let refs = ordered_reference_set(&changed_actions);
        output.push(format!("Additional action names changed for {kind} {refs} (see captured details)."));
    }
    if !disabled_actions.is_empty() {
        let (what, kind) = if disabled_actions.len() == 1 { ("list", "element") } else { ("lists", "elements") };
        let refs = ordered_reference_set(&disabled_actions);
        output.push(format!("Action {what} changed for disabled {kind} {refs} (see captured details)."));
    }
    match completed.as_slice() {
        [] => (),
        [id] => output.push(format!("Element {id}: Action list complete.")),
        ids => output.push(format!(
            "Elements {}: Action lists complete.", ordered_reference_set(ids)
        )),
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
    if let Some(message) = &delta.note_changes.withdrawal { output.push(indent(message, depth)); }
    let mut body = output.join("\n");
    for line in &delta.note_changes.current {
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

// Positions refer to the original UTF-8 row. A quoted separator belongs
// to a single provider field and cannot establish another control's presence.
fn inline_cells(row: &str) -> impl Iterator<Item = (usize, &str)> {
    let mut start = 0;
    unquoted_positions(row)
        .filter(|&i| row[i..].starts_with(" | "))
        .chain([row.len()])
        .filter_map(move |end| {
            if end < start { return None; }
            let cell = &row[start..end];
            start = end + 3;
            Some((end, cell))
        })
}

// A shared empty status is the only status form that leaves no value
// beside the control. If its exact generated heading occurs in a changed
// row, put that fact back there, keeping every neighbor and its position.
fn restore_inline_status<'a>(
    rows: &mut [String], snapshot: &'a RenderedSnapshot, pending: &mut HashSet<(&'a str, &str)>,
) {
    const STATUS: &str = " Item status: \"\"";
    // The first token indexes candidates only. Check the full generated
    // caption, even if it contains a quoted comma or a cell separator.
    fn lead(text: &str) -> &str {
        text.split_once(' ').map_or(text, |(first, _)| first)
    }
    let mut headings = HashMap::new();
    for part in &snapshot.parts {
        let RenderedPart::Section(section) = part else { continue };
        for node in &section.nodes {
            let id = node.reference.as_str();
            if !pending.contains(&(id, "Item status")) || pending.contains(&(id, "Help")) { continue; }
            let header = node.text.lines().next().unwrap_or("").trim_start_matches('\t');
            if let Some((before, after)) = header.split_once(STATUS) {
                let prefix = before.strip_suffix(',').unwrap_or(before);
                let heading = (id, prefix, before.ends_with(','), after);
                headings.entry(lead(prefix)).and_modify(|slot| *slot = None).or_insert(Some(heading));
            }
        }
    }
    for row in rows {
        if headings.is_empty() { break; }
        let line = row.strip_prefix(['~', '+', ' ']).unwrap_or(row).trim_start_matches('\t');
        let mut insert = Vec::new();
        for (end, cell) in inline_cells(line) {
            let key = lead(cell);
            let Some(&Some((id, prefix, comma, after))) = headings.get(key) else { continue };
            let Some(tail) = cell.trim_end_matches(' ').strip_prefix(prefix) else { continue };
            // Without a caption the status is the first field. Its comma
            // belongs *after* the value only if another field follows.
            let status = if comma {
                if !tail.is_empty() && !tail.starts_with(", ") { continue; }
                ", Item status: \"\""
            } else if tail.is_empty() {
                STATUS
            } else {
                let Some(rest) = after.strip_prefix(',').and_then(|s| s.strip_prefix(tail)) else { continue };
                if !tail.starts_with(' ') || !rest.is_empty() && !rest.starts_with(", ") { continue; }
                " Item status: \"\","
            };
            headings.remove(key);
            pending.remove(&(id, "Item status"));
            insert.push((row.len() - line.len() + end - cell.len() + prefix.len(), status));
        }
        for (pos, status) in insert.into_iter().rev() { row.insert_str(pos, status); }
    }
}

// A record may carry its own calls or the recipients of a range-level
// example. Only count the generated hint for that exact group of cells.
fn delivered_retries<'a>(
    section: &'a RenderedSection, changed_lines: &HashMap<Cow<'_, str>, &str>,
) -> HashMap<&'a str, &'a str> {
    let mut delivered = HashMap::new();
    if changed_lines.is_empty() || section.retry_details.is_empty() {
        return delivered;
    }
    let mut lines = section.text.lines().enumerate().peekable();
    for (index, field) in &section.shared {
        let Some(detail) = section.retry_details.get(index) else { continue };
        while lines.peek().is_some_and(|(i, _)| i < index) { lines.next(); }
        let Some((_, row)) = lines.peek().filter(|(i, _)| i == index) else { continue };
        if changed_lines.contains_key(*row) && field.label == "Children"
            && (row.trim_start_matches('\t') == field.subtree_targets()
                || row.ends_with(&format!("Inspect subtrees: {}", field.subtree_calls())))
        {
            delivered.extend(field.members.iter().map(|id| (id.as_str(), detail.as_str())));
        }
    }
    delivered
}

// Never discharge an additional recovery hint or another source's
// explanation. Both spellings must cover the same report and receiver.
fn emitted_coverage(
    node: &RenderedNode, changed_lines: &HashMap<Cow<'_, str>, &str>, shared_detail: Option<&str>,
) -> bool {
    let [report, retry] = node.hints.as_slice() else { return false };
    node.partial && (changed_lines.get(retry.as_str()) == Some(&report.as_str())
        || shared_detail.is_some_and(|detail| report.trim_start_matches('\t').strip_prefix("Children: ") == Some(detail)))
        && retry.trim_start_matches('\t') == super::atoms::inspect_subtree(&node.reference)
}

// A reference list is generated by the renderer. Substitution must recover
// the entire old line, including indentation, label and every quoted value.
// Otherwise the changed explanation belongs to all of the current members.
fn description_change(row: &str, hunk: &visible::Hunk) -> Option<String> {
    let edit = hunk.description_edit.as_ref()?;
    let body = row.trim_start_matches('\t');
    let indent = &row[..row.len() - body.len()];
    let prefix = |ids: &str| super::shared_declaration("Action descriptions", ids, "");
    let text = body.strip_prefix(&prefix(&edit.new_ids))?;
    let old = format!("{indent}{}{text}", prefix(&edit.old_ids));
    if visible::key(&old) != *hunk.previous_line.as_ref()? { return None; }
    // A departing member has a separate withdrawal above the diff.
    Some(edit.joined.as_ref().map_or_else(String::new, |id| format!("{indent}{}{text}", prefix(id))))
}

// Retain the entire span between the first and last changed groups.
// Explicit gaps keep omitted neighbors distinct from deleted controls.
fn control_excerpt(line: &str, record: Option<&RecordContext>, delta: &TreeDelta) -> Option<String> {
    let RecordContext::Controls(row) = record? else { return None };
    let mut changed = row.groups().filter(|(id, _)| !delta.unchanged_control_groups.contains(*id));
    let (_, first) = changed.next()?;
    if row.cells.len() < 8 && changed.next().is_some() { return None; }
    let start = first.start;
    let end = changed.next_back().map_or(first.end, |(_, range)| range.end);
    let body = line.trim_start_matches('\t');
    let left = if start > 0 { "… | " } else { "" };
    let right = if end < body.len() { " | …" } else { "" };
    if left.len() + end - start + right.len() >= body.len() { return None; }
    let indent = &line[..line.len() - body.len()];
    Some(format!("{indent}{left}{}{right}", &body[start..end]))
}

fn append_rows<'a>(
    output: &mut Vec<String>, snapshot: &'a RenderedSnapshot, delta: &TreeDelta,
    hunks: &[visible::Hunk], depth: usize, delivered_cells: &mut HashSet<&'a str>,
) -> HashMap<Cow<'a, str>, &'a str> {
    let mut changed_lines = HashMap::new();
    if hunks.is_empty() { return changed_lines; }
    let rows = visible::delivery_lines(snapshot, hunks);
    let mut related_headings: HashSet<_> = snapshot
        .parts
        .iter()
        .filter_map(|p| match p {
            RenderedPart::RootHeading(h) => Some(h.as_str()),
            _ => None,
        })
        .collect();
    let exceptions = exception_details(snapshot, hunks);
    let mut table_headers = HashMap::new();
    let mut table_groups = HashSet::new();
    let mut record_fields = HashMap::new();
    let mut index_rows = !delta.coverage_changed.is_empty() || !delta.action_catalogue_completed.is_empty()
        || !delta.action_tail_changed.is_empty();
    for part in &snapshot.parts {
        let RenderedPart::Section(section) = part else { continue };
        index_rows |= section.frame_hint.is_some();
        record_fields.extend(section.record_fields.iter().map(|(row, context)| (row.as_str(), context)));
        for (key, heading) in section.nodes.iter().flat_map(|node| &node.layout) {
            if key.starts_with("table:") || key.starts_with("record-blocks:") {
                let owner = table_headers.entry(heading.as_str()).or_insert(Some(key));
                if *owner != Some(key) { *owner = None; }
            } else if key.starts_with("viewport:") || key.starts_with("outline-level:") {
                table_groups.insert(heading.as_str());
                if key.starts_with("viewport:record:") {
                    related_headings.insert(heading.as_str());
                }
            }
        }
    }
    let mut context = HashSet::new();
    let mut parents = Vec::<(usize, usize)>::new();
    let mut cursor = 0;
    // Keep unmodified fields as context, in display order, even if two
    // changes in the same record were matched as separate hunks.
    let record = |line: usize| {
        if record_fields.is_empty() { return None; }
        record_fields.get(rows[line].trim_start_matches('\t')).copied()
    };
    let changed = |line: usize| {
        let next = hunks.partition_point(|h| h.current.end <= line);
        hunks.get(next).is_some_and(|h| h.current.contains(&line))
    };
    let fields_end = |line: usize| match record(line) {
        Some(RecordContext::Fields(count)) => line + 1 + count,
        // A change to a named row (e.g. an updated ordinal) already
        // identifies the item. Keep all fields for any actual cell edit.
        Some(RecordContext::NamedFields(count)) => {
            let end = line + 1 + count;
            if changed(line) && !(line + 1..end).any(changed) { line + 1 } else { end }
        }
        // A row state can apply to all cells. Include every column when
        // the header changes, otherwise only its identifying first cell.
        Some(RecordContext::Columns { remaining, .. }) => {
            line + if changed(line) { remaining.end } else { remaining.start }
        }
        _ => line + 1,
    };
    let context_line = |i: usize, row: Option<usize>| {
        if let Some(row) = row {
            if let Some(RecordContext::Columns { caption, remaining }) = record(row) {
                if i > row + 1 && i < row + remaining.start {
                    // Unchanged siblings and command lists are unnecessary.
                    // Changed lines still come from the original hunk.
                    return (i == row + 2 + caption.child).then(|| {
                        let padding = rows[i].bytes().take_while(|&b| b == b'\t').count();
                        format!("{}{}", "\t".repeat(depth + padding), caption.text)
                    });
                }
            }
        }
        Some(indent(rows[i], depth))
    };
    let first_cell = |row: usize, output: &mut Vec<String>, context: &mut HashSet<usize>| {
        let Some(RecordContext::FirstCell(caption)) = record(row) else { return };
        // An icon can change independently of the identifying text. Only
        // the hunk containing that specific child delivers its name.
        let start = row + 1;
        if changed(start + 1 + caption.child) { return; }
        if let Some(heading) = rows.get(start).filter(|_| context.insert(start)) {
            output.push(format!(" {} {}", indent(heading, depth), caption.text));
        }
    };
    for (position, hunk) in hunks.iter().enumerate() {
        let first = hunk.current.start;
        while cursor < first {
            remember_parent(&rows, cursor, &mut parents);
            cursor += 1;
        }
        if let Some(line) = rows.get(first).and_then(|row| description_change(row, hunk)) {
            if !line.is_empty() { output.push(format!("~{}", indent(&line, depth))); }
            continue;
        }
        let previous = previous_extent(hunk);
        let block = dense_heading(hunk, previous.as_deref());
        if let Some(message) = previous.filter(|_| block.is_none()) { output.push(message); }
        if hunk.current.is_empty() {
            continue;
        }
        let level = rows[first].bytes().take_while(|b| *b == b'\t').count();
        let ancestors = &parents[..parents.partition_point(|(d, _)| *d < level)];
        let detail_owner = ancestors.last().and_then(|&(_, i)| {
            if hunk.current.len() != 1 || context.contains(&i) { return None; }
            let title = (*exceptions.details.get(rows[first])?)?;
            (exceptions.owner(rows[i], false)?.1 == title).then_some(title)
        });
        let mut anchor = first;
        let mut record_end = first;
        let mut include = |i: usize, parent| {
            if context.insert(i) {
                if let Some(text) = context_line(i, parent) { output.push(format!(" {text}")); }
                first_cell(i, output, &mut context);
            }
        };
        // A detail needs its record and group heading. Identical headings
        // across tables or visual record groups need the enclosing owner.
        if let Some(k) = ancestors.iter().rposition(|(_, i)| table_headers.contains_key(rows[*i])) {
            let heading = ancestors[k].1;
            let owner = table_headers[rows[heading]];
            if k > 0 && owner.is_none() { include(ancestors[k - 1].1, None); }
            include(heading, None);
            // A detail can sit below an intermediate cell label or template
            // control. Keep the direct record under the table or its native
            // viewport/outline group, never the preceding sibling record.
            if owner.is_none_or(|key| !key.ends_with(":remaining")) {
                let mut depth = ancestors[k].0;
                for &(level, line) in &ancestors[k + 1..] {
                    if level != depth + 1 { break; }
                    include(line, None);
                    if !table_groups.contains(rows[line]) {
                        anchor = line;
                        record_end = fields_end(line);
                        for i in line + 1..first.min(record_end) { include(i, Some(line)); }
                        break;
                    }
                    depth = level;
                }
            }
        }
        if let Some(title) = detail_owner {
            output.push(format!(" {}", indent(title, depth)));
        } else if let Some(&(_, i)) = ancestors.last() {
            include(i, None);
        }
        if hunk.moved {
            output.push(format!("Reading order: starting at display line {}.", first + 1));
        }
        let marked = block.is_none();
        if let Some(heading) = block { output.push(heading); }
        for (offset, index) in hunk.current.clone().enumerate() {
            let stop = fields_end(index);
            if stop > record_end { anchor = index; record_end = stop; }
            let current = hunk.previous_line.as_deref()
                .and_then(|old| exceptions.inline_change(rows[index], old)).unwrap_or(rows[index]);
            // Catalogue recovery can use only the cells actually delivered.
            let mut delivered = Cow::Borrowed(current);
            if marked && !hunk.moved && !hunk.moved_away && current == rows[index] {
                if let Some(text) = control_excerpt(current, record(index), delta) {
                    delivered = Cow::Owned(text);
                }
            }
            let mut line = indent(&delivered, depth);
            if marked {
                let marker = if offset < hunk.previous.len() || hunk.moved { '~' } else { '+' };
                line.insert(0, marker);
            }
            output.push(line);
            context.insert(index);
            if index_rows {
                // Only a re-emitted whole record proves the value reached
                // the client. An excerpt or a heading alone is insufficient.
                if !delta.coverage_changed.is_empty() && delivered == rows[index] {
                    if let Some(RecordContext::CellValues(refs)) = record(index) {
                        delivered_cells.extend(refs.iter().map(String::as_str));
                    }
                }
                let previous = if offset == 0 { "" } else { rows[index - 1] };
                changed_lines.insert(delivered, previous);
            }
        }
        // A changed related root or viewport heading needs its subject,
        // even when that record's own text is unchanged.
        let end = hunk.current.end;
        first_cell(end - 1, output, &mut context);
        if related_headings.contains(rows[end - 1])
            && rows.get(end).is_some_and(|row| row.starts_with('\t'))
        {
            let stop = fields_end(end);
            if stop > record_end { anchor = end; record_end = stop; }
        }
        let next = hunks.get(position + 1).map_or(rows.len(), |h| h.current.start);
        for i in end..record_end.min(next) {
            if context.insert(i) {
                if let Some(text) = context_line(i, Some(anchor)) { output.push(format!(" {text}")); }
            }
        }
    }

    for &line in &delta.shared_context {
        if context.insert(line) { output.push(format!(" {}", indent(rows[line], depth))); }
    }
    changed_lines
}

#[derive(Default)]
struct Exceptions<'a, 'b> {
    details: HashMap<&'a str, Option<&'a str>>,
    headings: HashMap<&'a str, Option<(&'a str, &'b str)>>,
}

impl<'a, 'b> Exceptions<'a, 'b> {
    // A sibling can itself use shared fields, giving it a shorter heading.
    // Allow those only with independent proof that all siblings are unchanged.
    fn owner(&self, row: &str, verify_siblings: bool) -> Option<(usize, &'a str, &'b str)> {
        if !row.contains(" | ") { return None; }
        let mut owner = None;
        let body = row.trim_start_matches('\t');
        let mut offset = row.len() - body.len();
        for cell in body.split(" | ") {
            match self.headings.get(cell) {
                Some(&Some((title, label))) if owner.is_none() => owner = Some((offset, title, label)),
                Some(None) => {}
                None if verify_siblings => {}
                _ => return None,
            }
            offset += cell.len() + " | ".len();
        }
        owner
    }

    // A separator in provider text is not proof of a field or a sibling.
    // Keep the complete new control, and omit its neighbors only if removing
    // that one inline field reconstructs the entire delivered row byte for byte.
    fn inline_change(&self, row: &str, previous: &str) -> Option<&'a str> {
        let (offset, heading, label) = self.owner(row, true)?;
        let member = heading.trim_start_matches('\t');
        let prefix = format!(", {label}: ");
        let start = member.find(&prefix)?;
        let value = start + prefix.len();
        let end = member[value..].find(", ").map_or(member.len(), |i| value + i);
        let mut original = row.to_owned();
        original.replace_range(offset + start..offset + end, "");
        (visible::key(&original) == previous).then_some(heading)
    }
}

// A detail below a packed row must have exactly one independent owner.
// Table cells still need the complete record and its columns.
fn exception_details<'a, 'b>(
    snapshot: &'a RenderedSnapshot, hunks: &'b [visible::Hunk],
) -> Exceptions<'a, 'b> {
    let labels: HashMap<_, _> = hunks.iter().flat_map(|h| &h.withdrawn)
        .filter_map(|field| match field.members.as_slice() {
            [id] => Some((id, field.label.as_str())),
            _ => None,
        }).collect();
    let mut records = Exceptions::default();
    if labels.is_empty() { return records; }
    for part in &snapshot.parts {
        let RenderedPart::Section(section) = part else { continue };
        for node in &section.nodes {
            let mut lines = node.text.lines();
            let Some(text) = lines.next() else { continue; };
            let title = labels.get(&node.reference)
                .filter(|_| !node.layout.iter().any(|(key, _)| key.starts_with("table:")))
                .map(|&label| (text, label));
            records.headings.entry(text.trim_start_matches('\t')).and_modify(|old| *old = None).or_insert(title);
            let title = title.map(|(heading, _)| heading);
            for line in lines {
                records.details.entry(line).and_modify(|known| *known = None).or_insert(title);
            }
        }
    }
    records
}

fn line_range(range: &std::ops::Range<usize>) -> String {
    if range.len() == 1 { range.end.to_string() } else { format!("{}–{}", range.start + 1, range.end) }
}

fn previous_extent(hunk: &visible::Hunk) -> Option<String> {
    if hunk.previous.len() <= hunk.current.len() || hunk.moved_away
        || hunk.previous.len() == hunk.withdrawn.len()
    {
        return None;
    }
    let range = line_range(&hunk.previous);
    let label = if hunk.current.is_empty() { "no longer at this position" } else { "replaced below" };
    Some(format!("Previous tree body lines {range}: {label}."))
}

// The rows themselves are identical in both spellings. Compare only the
// extra bytes: one marker per row plus any prior extent, or a single heading.
// Never merge a move, or conflate added and changed rows in a mixed block.
fn dense_heading(hunk: &visible::Hunk, previous: Option<&str>) -> Option<String> {
    let count = hunk.current.len();
    let cost = count + previous.map_or(0, |line| line.len() + 1);
    if count < 3 || cost <= "Added lines 1–3:\n".len() { return None; }
    let heading = change_summary(hunk)?;
    (heading.len() + 2 < cost).then(|| format!("{heading}:"))
}

fn change_summary(hunk: &visible::Hunk) -> Option<String> {
    if hunk.moved || hunk.moved_away || hunk.current.is_empty()
        || (!hunk.previous.is_empty() && hunk.current.len() > hunk.previous.len())
    {
        return None;
    }
    let range = line_range(&hunk.current);
    let line = if hunk.current.len() == 1 { "line" } else { "lines" };
    Some(if hunk.previous.is_empty() {
        format!("Added {line} {range}")
    } else if hunk.previous == hunk.current {
        format!("Changed {line} {range}")
    } else {
        let verb = if hunk.current.len() == 1 { "replaces" } else { "replace" };
        format!("Current {line} {range} {verb} {}", line_range(&hunk.previous))
    })
}

// When many catalogues recover at once, expanding packed members back
// into their standalone records can dwarf the current body. Compare just
// the interchangeable rows. Removed aliases, retired fields, new coverage,
// required hints and note changes stay outside both candidates.
fn prefer_current_body(
    output: &mut Vec<String>, start: usize, snapshot: &RenderedSnapshot, hunks: &[visible::Hunk],
    depth: usize, records: &[&RenderedNode],
) {
    let [RenderedPart::Section(section)] = snapshot.parts.as_slice() else { return };
    let cost = |lines: &[String]| lines.iter().map(|s| s.len() + 1).sum::<usize>();
    let expanded = cost(&output[start..]);
    if section.text.is_empty() || section.text.len() >= expanded { return; }
    let mut candidate = Vec::new();
    for hunk in hunks {
        if hunk.moved || hunk.moved_away { return; }
        if hunk.current.is_empty() {
            candidate.extend(previous_extent(hunk));
        } else if let Some(summary) = change_summary(hunk) {
            candidate.push(format!("{summary}."));
        } else {
            return;
        }
    }
    candidate.push("Current tree body:".to_owned());
    candidate.push(indent(&section.text, depth));
    if cost(&candidate) < expanded && contains_records(section, records) {
        output.truncate(start);
        output.extend(candidate);
    }
}

// Cost alone cannot prove that the compact body contains a newly available
// command. Only accept exact generated standalone headings, or rows made
// entirely of those headings. Detail lines require a matching declaration
// for the same alias. No element identity is inferred from a caption.
fn contains_records(section: &RenderedSection, records: &[&RenderedNode]) -> bool {
    let rows: Vec<_> = section.text.lines().map(|s| s.trim_start_matches('\t')).collect();
    fn heading(node: &RenderedNode) -> &str {
        node.text.lines().next().unwrap_or("").trim_start_matches('\t')
    }
    let known: HashSet<_> = section.nodes.iter().map(heading).collect();
    let mut present = HashSet::new();
    for &row in &rows {
        if known.contains(row) {
            present.insert(row);
        } else if row.contains(" | ") && inline_cells(row).all(|(_, part)| known.contains(part)) {
            present.extend(inline_cells(row).map(|(_, cell)| cell));
        }
    }
    let mut local: HashMap<String, HashSet<&str>> = HashMap::new();
    for (index, field) in &section.shared {
        let Ok(ids) = super::lines::reference_set(field.members.iter().map(String::as_str)) else { continue };
        let prefix = super::shared_declaration(&field.label, &ids, "");
        if let Some(value) = rows[*index].strip_prefix(&prefix) {
            local.entry(format!("{}: {value}", field.label)).or_default()
                .extend(field.members.iter().map(String::as_str));
        }
    }
    records.iter().all(|node| {
        present.contains(heading(node)) && node.text.lines().skip(1).all(|line| {
            local.get(line.trim_start_matches('\t')).is_some_and(|ids| ids.contains(node.reference.as_str()))
        })
    })
}

fn remember_parent(rows: &[&str], i: usize, parents: &mut Vec<(usize, usize)>) {
    let level = rows[i].bytes().take_while(|b| *b == b'\t').count();
    while parents.last().is_some_and(|(d, _)| *d >= level) {
        parents.pop();
    }
    parents.push((level, i));
}
