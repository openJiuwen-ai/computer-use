// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Select exact, profitable native ancestor text ranges before serialization.

use super::*;
use crate::facts::FactSnapshot;
use crate::value::{positions, TextValue};

pub(crate) type SlotKey = (NodeId, String);

#[derive(Clone, Debug)]
pub(crate) struct TextSliceField {
    pub id: NodeId,
    pub reference: String,
    pub slot: String,
    pub native_token: String,
    pub native_path: Vec<&'static str>,
    pub scope: NodeId,
    pub capture: [String; 3],
    pub value: TextValue,
    bare: bool,
    input: bool,
    multiline: bool,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum TextSliceMode {
    Same,
    Excerpt,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct SliceFragment {
    pub start: usize,
    pub end: usize,
    pub text: String,
}

#[derive(Clone, Debug)]
pub(crate) struct TextSlicePlan {
    pub source: TextSliceField,
    pub anchor: TextSliceField,
    pub start_utf16: usize,
    pub end_utf16: usize,
    pub estimated_saved_bytes: usize,
    pub mode: TextSliceMode,
    pub fragments: Vec<SliceFragment>,
    contested: bool,
}

impl TextSlicePlan {
    pub(crate) fn statement(&self) -> String {
        use crate::render::{atoms::capitalize_key, quoted};
        if self.source.slot == "name" {
            return format!("same title as window {}", self.anchor.reference);
        }
        let anchor = format!("element {}.{}", self.anchor.reference, capitalize_key(&self.anchor.slot));
        if self.mode == TextSliceMode::Same {
            return format!("same text as {anchor}");
        }
        let fragments = self.fragments.iter().map(|fragment| quoted(&fragment.text)).collect::<Vec<_>>();
        let range = if self.contested {
            format!(", UTF-16 [{}, {})", self.start_utf16, self.end_utf16)
        } else { String::new() };
        format!("excerpt {} [part of {anchor}{range}; captured details: element {}]",
            fragments.join(" … "), self.source.reference)
    }

    pub(crate) fn destination(&self) -> Value {
        let text = |value: &str| Value::text(value.to_owned());
        let path = |field: &TextSliceField| Value::Seq(field.native_path.iter().map(|name| text(name)).collect());
        let fragments = self.fragments.iter().map(|fragment| Value::Map(vec![
            ("start".to_owned(), Value::Int(fragment.start as i64)),
            ("end".to_owned(), Value::Int(fragment.end as i64)),
            ("text".to_owned(), text(&fragment.text)),
        ])).collect();
        Value::Map([
            ("ref", text(&self.source.reference)), ("native", text(&self.source.native_token)),
            ("field", text(&self.source.slot)), ("path", path(&self.source)), ("value", Value::Text(self.source.value.clone())),
            ("anchor", text(&self.anchor.reference)), ("anchorNative", text(&self.anchor.native_token)),
            ("anchorField", text(&self.anchor.slot)), ("anchorPath", path(&self.anchor)),
            ("start", Value::Int(self.start_utf16 as i64)), ("end", Value::Int(self.end_utf16 as i64)),
            ("unit", text("utf16_code_unit")),
            ("scope", Value::Seq(self.source.capture.iter().map(|part| text(part)).collect())),
            ("bare", Value::Bool(self.source.bare)),
            ("mode", text(if self.mode == TextSliceMode::Same { "same" } else { "excerpt" })),
            ("fragments", Value::Seq(fragments)), ("statement", Value::text(self.statement())),
        ].into_iter().map(|(key, value)| (key.to_owned(), value)).collect())
    }
}

#[derive(Default)]
pub(crate) struct TextSliceDocument {
    // These literal matches may fit on one line even when a separate
    // cross-reference would cost more than printing both strings.
    pub parent_matches: HashMap<NodeId, (NodeId, &'static str)>,
    pub placeholder_matches: HashSet<NodeId>,
    pub selected_values: HashSet<String>,
    pub plans: HashMap<SlotKey, TextSlicePlan>,
    pub anchors: HashSet<SlotKey>,
    pub order: Vec<SlotKey>,
}

impl TextSliceDocument {
    pub(crate) fn get(&self, id: NodeId, slot: &str) -> Option<&TextSlicePlan> {
        self.plans.get(&(id, slot.to_owned()))
    }

    pub(crate) fn destinations(&self) -> impl Iterator<Item = Value> + '_ {
        self.order.iter().map(|key| self.plans[key].destination())
    }
}

pub(crate) struct TextSliceRequest<'a> {
    pub projection: &'a Projection,
    pub atoms: &'a AtomPlan,
    pub snapshot: &'a FactSnapshot,
    pub value_fields: Option<&'a Value>,
    pub disclosure: Option<&'a DisclosurePlan>,
    pub excluded_sources: &'a HashSet<NodeId>,
    pub excluded_slots: &'a HashSet<SlotKey>,
}

struct Sources<'a> {
    nodes: &'a [(String, Value)],
    session: &'a str,
    capture: &'a str,
    issues: HashMap<&'a str, Vec<&'a [Value]>>,
    parents: HashMap<NodeId, NodeId>,
}

fn complete(issues: Option<&Vec<&[Value]>>, path: &[&str]) -> bool {
    !issues.is_some_and(|issues| issues.iter().any(|issue| {
        path.iter().zip(issue.iter()).all(|(name, component)| component.as_str() == Some(name))
    }))
}

fn allowed_relation(relation: &Value) -> bool {
    matches!(relation.get("evidence").and_then(Value::as_str).unwrap_or("reported"), "reported" | "verified")
}

fn missing(value: Option<&Value>) -> bool {
    matches!(value, None | Some(Value::Null))
}

fn valid_children(relation: &Value, targets: &[Value], proved: bool) -> bool {
    proved && allowed_relation(relation)
        && relation.get("enumeration").and_then(Value::as_str).unwrap_or("enumerated") == "enumerated"
        && (missing(relation.get("offset")) || relation.get("offset").and_then(Value::as_i64) == Some(0))
        && (missing(relation.get("total")) || relation.get("total").and_then(Value::as_i64) == Some(targets.len() as i64))
        && (missing(relation.get("positions")) || relation.get("positions").and_then(Value::as_seq).is_some_and(|positions| {
            positions.len() == targets.len() && positions.iter().enumerate().all(|(index, item)| item.as_i64() == Some(index as i64))
        }))
        && targets.iter().filter_map(Value::as_str).collect::<HashSet<_>>().len() == targets.len()
}

fn relations(node: &Value) -> &[(String, Value)] {
    node.get("relations").and_then(Value::as_map).unwrap_or_default()
}

fn capture_sources<'a>(request: &TextSliceRequest<'a>) -> Result<Option<Sources<'a>>> {
    let observation = &request.snapshot.observation;
    let nodes = observation.get("nodes").and_then(Value::as_map).ok_or(SharingError("missing text slice sources"))?;
    let session = observation.get("session").and_then(Value::as_str).ok_or(SharingError("missing text slice session"))?;
    let capture = observation.get("id").and_then(Value::as_str).ok_or(SharingError("missing text slice capture"))?;
    let identifiers: HashMap<_, _> = nodes.iter().enumerate().map(|(index, (token, _))| (token.as_str(), NodeId(index))).collect();
    let mut issues: HashMap<_, Vec<_>> = HashMap::new();
    for issue in observation.get("issues").and_then(Value::as_seq).unwrap_or_default() {
        let Some(path) = issue.get("path").and_then(Value::as_seq) else { continue };
        if path.is_empty() {
            return Ok(None);
        }
        if let [Value::Text(root), Value::Text(token), fields @ ..] = path {
            if root == "nodes" {
                issues.entry(token.as_str()).or_default().push(fields);
            }
        }
    }
    let mut candidates: HashMap<NodeId, HashSet<NodeId>> = HashMap::new();
    let mut unreliable = HashSet::new();
    for (index, (token, node)) in nodes.iter().enumerate() {
        for (key, relation) in relations(node) {
            if relation.get("kind").and_then(Value::as_str) != Some("children") {
                continue;
            }
            let targets = relation.get("targets").and_then(Value::as_seq).unwrap_or_default();
            let valid = valid_children(relation, targets, complete(issues.get(token.as_str()), &["relations", key]));
            for child in targets {
                if let Some(&id) = child.as_str().and_then(|token| identifiers.get(token)) {
                    candidates.entry(id).or_default().insert(NodeId(index));
                    if !valid {
                        unreliable.insert(id);
                    }
                }
            }
        }
    }
    let mut parents = HashMap::new();
    for (&id, candidates) in &candidates {
        let Some(source) = request.projection.node(id) else { continue };
        if candidates.len() != 1 || unreliable.contains(&id) || id == source.scope {
            continue;
        }
        let parent = *candidates.iter().next().unwrap();
        let Some(parent_source) = request.projection.node(parent) else { continue };
        if parent_source.scope != source.scope {
            continue;
        }
        let (token, node) = &nodes[id.0];
        let native_parent = &nodes[parent.0].0;
        let matches_parent = relations(node).iter().all(|(key, relation)| {
            if relation.get("kind").and_then(Value::as_str) != Some("parent") {
                return true;
            }
            complete(issues.get(token.as_str()), &["relations", key])
                && allowed_relation(relation)
                && relation.get("targets").and_then(Value::as_seq).is_some_and(|targets| {
                    matches!(targets, [target] if target.as_str() == Some(native_parent.as_str()))
                })
        });
        if matches_parent {
            parents.insert(id, parent);
        }
    }
    let mut checked = HashSet::new();
    let mut cyclic = HashSet::new();
    for &id in parents.keys() {
        let mut current = id;
        let mut path = Vec::new();
        let mut positions = HashMap::new();
        while !checked.contains(&current) {
            if let Some(position) = positions.insert(current, path.len()) {
                cyclic.extend(path[position..].iter().copied());
                break;
            }
            path.push(current);
            let Some(parent) = parents.get(&current) else { break };
            current = *parent;
        }
        checked.extend(path);
    }
    parents.retain(|id, _| !cyclic.contains(id));
    Ok(Some(Sources { nodes, session, capture, issues, parents }))
}

fn primary_control(request: &TextSliceRequest<'_>, atom: &Atom, native: &Value) -> bool {
    if let Some(fields) = request.value_fields {
        return fields.get(&atom.reference).and_then(Value::as_str) == Some("control_value.value");
    }
    let text = native.get("text").filter(|value| !matches!(value, Value::Null));
    text.is_none_or(|text| text.get("content_field").and_then(Value::as_seq).is_some_and(|path| {
        matches!(path, [group, key] if group.as_str() == Some("control_value") && key.as_str() == Some("value"))
    }))
}

fn capture_fields(
    request: &TextSliceRequest<'_>, sources: &Sources<'_>, document: &mut TextSliceDocument,
) -> Vec<TextSliceField> {
    let mut fields = Vec::new();
    for &id in &request.atoms.order {
        if request.excluded_sources.contains(&id) {
            continue;
        }
        let (Some(atom), Some(source), Some((token, native))) = (
            request.atoms.atoms.get(&id), request.projection.node(id), sources.nodes.get(id.0),
        ) else { continue };
        let Some(scope) = request.projection.node(source.scope) else { continue };
        for key in ["name", "value"] {
            let (value, path): (_, &[&str]) = if key == "name" {
                (native.get("name"), &["name"])
            } else if primary_control(request, atom, native) {
                (native.get("control_value").and_then(|control| control.get("value")), &["control_value", "value"])
            } else {
                continue;
            };
            let Some(Value::Text(payload)) = value else { continue };
            let value = payload.as_str();
            if value.is_empty() { continue; }
            let Some(slot) = atom.slots.iter().find(|slot| slot.key == key) else { continue };
            if key == "name" && atom.slots.iter().any(|slot| slot.key == "placeholder")
                && native.get("placeholder").and_then(Value::as_str) == Some(value)
                && slot.value.as_str() == Some(value)
                && complete(sources.issues.get(token.as_str()), &["name"])
                && complete(sources.issues.get(token.as_str()), &["placeholder"])
            {
                document.placeholder_matches.insert(id);
            }
            if request.excluded_slots.contains(&(id, key.to_owned()))
                || request.disclosure.is_some_and(|plan| plan.get(id, key).is_some())
            { continue; }
            // A text input is always literal. Its complete value can still explain
            // the same value on a direct display child. Paragraph boundaries are
            // meaningful here, so never infer a range from rendered lines.
            let input = slot.protection == Some("input");
            let multiline = value.contains(['\r', '\n', '\u{2028}', '\u{2029}']);
            let selected = input && slot.label == Some("Value")
                && atom.slots.iter().any(|s| s.key == "selectedText" && s.value.as_str() == Some(value))
                && request.excluded_slots.contains(&(id, "selectedText".to_owned()));
            if !complete(sources.issues.get(token.as_str()), path)
                || slot.value.as_str() != Some(value) || slot.has_preview() || slot.format != Format::Text
                || !matches!(slot.protection, None | Some("input"))
                || (input || multiline) && key != "value" || input && source.children.is_empty() && !selected
                || key == "value" && (source.field("protected") == Some(&Value::Bool(true))
                    || native.get("text").is_some_and(|text| !crate::disclosure::covers_character_count(text, value)))
                || slot.facts.is_empty()
                || slot.facts.iter().any(|fact| {
                    fact.key.source != id || fact.key.attribute != key || fact.value.as_str() != Some(value)
                })
            {
                continue;
            }
            // A declaration may cite its own editor's complete, literal Value.
            // The shared slot was independently checked against selected_text.
            if selected {
                document.selected_values.insert(atom.reference.clone());
                if source.children.is_empty() { continue; }
            }
            fields.push(TextSliceField {
                id, reference: atom.reference.clone(), slot: key.to_owned(), native_token: token.clone(),
                native_path: path.to_vec(), scope: source.scope,
                capture: [sources.session.to_owned(), sources.capture.to_owned(), scope.reference.clone()],
                value: payload.clone(), bare: slot.label.is_none(), input, multiline,
            });
        }
    }
    fields
}

fn quoted_bytes(value: &str) -> usize {
    2 + value.chars().map(|character| match character {
        '"' | '\\' | '\n' | '\r' | '\t' | '\u{8}' | '\u{c}' => 2,
        '\0'..='\u{1f}' | '\u{7f}'..='\u{9f}' | '\u{2028}' | '\u{2029}' => 6,
        _ => character.len_utf8(),
    }).sum::<usize>()
}

pub(super) fn scalar_bytes(value: &str) -> usize {
    let quote = value.is_empty() || value != value.trim_matches(python_space)
        || value.contains([',', '"', '>', '\\', '|', ';', '{', '}'])
        || value.starts_with(['<', '+', '~', '|'])
        || value.contains("(partial:") || value.contains("(showing ")
        || value.starts_with("same text as element ") || value.starts_with("same title as window ")
        || value.chars().any(|character| matches!(character, '\0'..='\u{1f}' | '\u{7f}'..='\u{9f}' | '\u{2028}' | '\u{2029}'));
    if quote { quoted_bytes(value) } else { value.len() }
}

fn replacement_saving(plan: &TextSlicePlan, new_anchor: bool) -> usize {
    let source = &plan.source;
    let anchor = &plan.anchor;
    if source.slot == "name" {
        let extra = if new_anchor { "Name: ".len() } else { 0 };
        return scalar_bytes(&source.value).saturating_sub(plan.statement().len() + extra);
    }
    let reference = if plan.mode == TextSliceMode::Same {
        "same text as element .".len() + anchor.reference.len() + anchor.slot.len()
    } else {
        plan.statement().len()
    };
    let label = if source.bare { "Text: ".len() } else { 0 };
    let anchor_label = if new_anchor && anchor.slot == "name" { "Name: ".len() } else { 0 };
    scalar_bytes(&source.value).saturating_sub(reference + label + anchor_label)
}

fn fragments(value: &str, mut ranges: Vec<(usize, usize)>) -> Vec<SliceFragment> {
    ranges.sort_unstable();
    let mut merged: Vec<(usize, usize)> = Vec::new();
    for (start, end) in ranges {
        if start == end {
            continue;
        }
        if let Some(last) = merged.last_mut().filter(|last| start <= last.1) {
            last.1 = last.1.max(end);
        } else {
            merged.push((start, end));
        }
    }
    let endpoints = merged.iter().flat_map(|&(start, end)| [start, end]);
    let Some(bytes) = positions::locate(value, value.chars().count(), false, endpoints) else { return Vec::new() };
    merged.into_iter().map(|(start, end)| {
        SliceFragment { start, end, text: value[bytes[&start].byte..bytes[&end].byte].to_owned() }
    }).collect()
}

fn edge_ranges(value: &str) -> Vec<(usize, usize)> {
    let mut used = 0;
    let head = value.chars().take_while(|character| {
        used += character.len_utf8();
        used <= 36
    }).count();
    let mut used = 0;
    let tail = value.chars().rev().take_while(|character| {
        used += character.len_utf8();
        used <= 24
    }).count();
    let length = value.chars().count();
    vec![(0, head), (length - tail, length)]
}

fn difference_range(position: usize, length: usize) -> (usize, usize) {
    (position.saturating_sub(12), length.min(position + 24))
}

fn matching_excerpt<'a>(text: &'a str, parts: &[SliceFragment]) -> Option<&'a str> {
    let (first, others) = parts.split_first()?;
    let candidate = &text[text.find(&first.text)?..];
    let mut remaining = &candidate[first.text.len()..];
    for part in others {
        remaining = remaining.split_once(&part.text)?.1;
    }
    Some(candidate)
}

// The complete child can occur exactly once while its visible excerpts also
// describe a different record in the same anchor, even with only one child.
fn excerpt(value: &str, anchor: &str, start: usize) -> Option<(Vec<SliceFragment>, bool)> {
    let mut ranges = edge_ranges(value);
    let mut parts = fragments(value, ranges.clone());
    if parts.len() < 2 { return None; }
    let end = start + value.len();
    let outside = [&anchor[..start], &anchor[end..]];
    // Match original UTF-8 edges, including alternatives that overlap the
    // current span. An overlapping or nested candidate has no separate
    // record to compare against on that side. Keep the literal instead.
    let first = &parts[0].text;
    let last = &parts.last()?.text;
    let earlier = anchor[..start + first.len()].find(first) != Some(start);
    let later = anchor[end - last.len()..].rfind(last) != Some(0);
    for (other, contested) in outside.into_iter().zip([earlier, later]) {
        if !contested { continue; }
        let candidate = matching_excerpt(other, &parts)?;
        let length = value.chars().count();
        let prefix = value.chars().zip(candidate.chars()).take_while(|(a, b)| a == b).count();
        let ending = &candidate[..candidate.rfind(last)? + last.len()];
        let suffix = value.chars().rev().zip(ending.chars().rev()).take_while(|(a, b)| a == b).count();
        ranges.push(difference_range(prefix, length));
        ranges.push(difference_range(length.saturating_sub(suffix + 1), length));
    }
    if ranges.len() > 2 {
        parts = fragments(value, ranges);
        if parts.len() < 2 || outside.iter().any(|other| matching_excerpt(other, &parts).is_some()) {
            return None;
        }
    }
    // The visible differences from a separate record may still coincide
    // for two nested spans. The validated anchor interval distinguishes them.
    Some((parts, earlier || later))
}

fn fragment_signature(plan: &TextSlicePlan) -> Vec<String> {
    plan.fragments.iter().map(|fragment| fragment.text.clone()).collect()
}

// In lexical order, the common prefix of two values is the minimum
// adjacent prefix between them. Keep the distinct running minima on each
// side. This visits every *different* boundary the pairwise rule needed,
// including a proper prefix and duplicates, with two scans after sorting.
// Per value the number of positions is bounded by its character count + 1.
fn difference_positions<'a>(
    indexes: &mut [usize], text: impl Fn(usize) -> &'a str, mut emit: impl FnMut(usize, usize),
) -> usize {
    indexes.sort_unstable_by_key(|&i| text(i));
    let mut active = Vec::new();
    let mut checks = 0;
    for _ in 0..2 {
        active.clear();
        for pair in indexes.windows(2) {
            let (first, second) = (text(pair[0]), text(pair[1]));
            checks += 1;
            if first != second {
                let difference = first.chars().zip(second.chars()).take_while(|(a, b)| a == b).count();
                while active.last().is_some_and(|&end| end >= difference) { active.pop(); }
                active.push(difference);
            }
            for &at in &active { emit(pair[1], at); }
        }
        indexes.reverse();
    }
    checks
}

fn distinguish(plans: &mut [TextSlicePlan], projection: &Projection) -> HashSet<usize> {
    let mut collisions = HashMap::new();
    let mut groups = Vec::new();
    for (index, plan) in plans.iter().enumerate() {
        if plan.mode == TextSliceMode::Excerpt {
            let key = (plan.anchor.id, plan.anchor.slot.clone(), fragment_signature(plan));
            grouped(&mut collisions, &mut groups, key, index);
        }
    }
    let mut rejected = HashSet::new();
    for mut indexes in groups {
        if indexes.len() < 2 { continue; }
        projection.work.maximum(projection.root, "slice_collision_max", indexes.len());
        let mut ranges = HashMap::new();
        let checks = difference_positions(&mut indexes, |index| plans[index].source.value.as_str(), |index, at| {
            let (length, parts) = ranges.entry(index).or_insert_with(|| {
                let plan = &plans[index];
                let parts: Vec<_> = plan.fragments.iter().map(|part| (part.start, part.end)).collect();
                (plan.source.value.chars().count(), parts)
            });
            parts.push(difference_range(at, *length));
        });
        projection.work.count(projection.root, "slice_prefix_checks", checks);
        if ranges.is_empty() { continue; } // all entries were identical
        let mut signatures = HashMap::new();
        for &index in &indexes {
            let plan = &mut plans[index];
            plan.fragments = fragments(&plan.source.value, ranges.remove(&index).unwrap().1);
            signatures.entry(fragment_signature(plan)).or_insert_with(HashSet::new).insert(plan.source.value.clone());
        }
        for index in indexes {
            if signatures[&fragment_signature(&plans[index])].len() > 1 {
                rejected.insert(index);
            }
        }
    }
    rejected
}

fn key(field: &TextSliceField) -> SlotKey { (field.id, field.slot.clone()) }

fn unique_start(anchor: &str, child: &str) -> Option<usize> {
    let start = anchor.find(child)?;
    let next = start + anchor[start..].chars().next()?.len_utf8();
    (!anchor[next..].contains(child)).then_some(start)
}

// Full-size native frames can repeat one window name. Only a literal,
// complete title qualifies. Never infer aliases from similar tab names,
// from excerpts, or across an intervening region. Bound the walk for
// arbitrarily deep providers, including the later validation walk.
fn window_title(source: &TextSliceField, sources: &Sources<'_>, projection: &Projection) -> bool {
    if source.id == source.scope || source.value.len() < 48 || source.input || source.multiline
        || projection.options.subtree.is_some() || !projection.options.share_descriptions
        || !projection.options.public_api || !projection.options.compact
        || projection.node(source.scope).and_then(|n| n.field("role")).and_then(Value::as_str) != Some("window")
    { return false; }
    let mut id = source.id;
    for _ in 0..8 {
        let Some(node) = projection.node(id) else { return false };
        let Some(anchor) = projection.anchor(id) else { return false };
        let Some(&parent) = sources.parents.get(&id) else { return false };
        let role = node.field("role").and_then(Value::as_str);
        if !anchor.fills_parent || !anchor.visible_path || node.parent != Some(parent)
            || anchor.in_collection || anchor.in_structure && !(role == Some("webArea") && node.only_root_level())
            || !(role == Some("group") && !anchor.boundary || role == Some("webArea") && id == source.id)
            || node.field("name").and_then(Value::as_str).is_some_and(|s| !s.is_empty() && s != source.value.as_str())
        { return false; }
        if parent == source.scope { return true; }
        id = parent;
    }
    false
}

fn profitable(plan: &TextSlicePlan, saving: usize) -> bool {
    // A literal title refers directly to its visible window heading.
    // Excerpts and text elsewhere still need the larger recovery margin.
    saving >= if plan.source.slot == "name" { 48 } else { 64 }
}

fn choose(
    fields: Vec<TextSliceField>, sources: &Sources<'_>, projection: &Projection, result: &mut TextSliceDocument,
) {
    let lookup: HashMap<_, _> = fields.iter().map(|field| (key(field), field)).collect();
    let mut selected = Vec::new();
    let mut used = HashSet::new();
    let mut anchors = HashSet::new();
    for source in &fields {
        let source_key = key(source);
        if source.input || anchors.contains(&source_key) {
            continue;
        }
        let direct = sources.parents.get(&source.id).copied();
        let title = source.slot == "name";
        if title && !window_title(source, sources, projection) { continue; }
        let mut current = if title { Some(source.scope) } else { direct };
        let mut seen = HashSet::from([source.id]);
        while let Some(parent) = current.filter(|id| seen.insert(*id)) {
            if !projection.node(parent).is_some_and(|node| node.scope == source.scope) {
                break;
            }
            let mut found = false;
            for slot in ["value", "name"] {
                let anchor_key = (parent, slot.to_owned());
                let Some(anchor) = lookup.get(&anchor_key) else { continue };
                if title && (slot != "name" || source.value != anchor.value) { continue; }
                if used.contains(&anchor_key) || slot == "value" && anchor.bare {
                    continue;
                }
                let whole = anchor.input || anchor.multiline || source.multiline;
                if whole && (slot != "value" || sources.parents.get(&source.id) != Some(&parent)) {
                    continue;
                }
                let (mode, start_utf16, fragments, contested) = if source.value == anchor.value {
                    if !title && direct == Some(parent) {
                        result.parent_matches.entry(source.id).or_insert((parent, slot));
                    }
                    (TextSliceMode::Same, 0, Vec::new(), false)
                } else {
                    if whole { continue; }
                    let Some(position) = unique_start(&anchor.value, &source.value) else { continue };
                    let Some((parts, contested)) = excerpt(&source.value, &anchor.value, position) else { continue };
                    (TextSliceMode::Excerpt, anchor.value[..position].encode_utf16().count(), parts, contested)
                };
                let end_utf16 = start_utf16 + source.value.encode_utf16().count();
                let mut plan = TextSlicePlan {
                    source: source.clone(), anchor: (**anchor).clone(), start_utf16, end_utf16,
                    estimated_saved_bytes: 0, mode, fragments, contested,
                };
                let saving = replacement_saving(&plan, !anchors.contains(&anchor_key));
                if !profitable(&plan, saving) {
                    continue;
                }
                plan.estimated_saved_bytes = saving;
                selected.push(plan);
                used.insert(source_key.clone());
                anchors.insert(anchor_key);
                found = true;
                break;
            }
            if title || found { break; }
            current = sources.parents.get(&parent).copied();
        }
    }
    let rejected = distinguish(&mut selected, projection);
    for (index, mut plan) in selected.into_iter().enumerate() {
        if rejected.contains(&index) {
            continue;
        }
        let anchor = key(&plan.anchor);
        let saving = replacement_saving(&plan, !result.anchors.contains(&anchor));
        if profitable(&plan, saving) {
            plan.estimated_saved_bytes = saving;
            let source = key(&plan.source);
            result.anchors.insert(anchor);
            result.order.push(source.clone());
            result.plans.insert(source, plan);
        }
    }
}

fn validate(document: &TextSliceDocument, sources: &Sources<'_>) -> Result<()> {
    let mut anchors = HashSet::new();
    let mut visible: HashMap<_, HashSet<_>> = HashMap::new();
    for source in &document.order {
        let plan = &document.plans[source];
        let anchor = key(&plan.anchor);
        if *source != key(&plan.source) || document.plans.contains_key(&anchor) || plan.source.scope != plan.anchor.scope {
            return Err(SharingError("text slice must preserve a literal same-scope anchor"));
        }
        let mut current = sources.parents.get(&plan.source.id).copied();
        let mut seen = HashSet::from([plan.source.id]);
        while let Some(parent) = current.filter(|id| *id != plan.anchor.id && seen.insert(*id)) {
            current = sources.parents.get(&parent).copied();
        }
        if current != Some(plan.anchor.id) {
            return Err(SharingError("text slice anchor is outside the original source path"));
        }
        if plan.mode == TextSliceMode::Same {
            // Avoid materializing and decoding a second full document merely
            // to prove that the range covers the already equal original.
            if plan.source.value != plan.anchor.value || !plan.fragments.is_empty()
                || plan.start_utf16 != 0 || plan.end_utf16 != plan.anchor.value.encode_utf16().count()
            {
                return Err(SharingError("same text reuse requires equal complete values"));
            }
        } else {
            let span = positions::locate(&plan.anchor.value, 0, true, [plan.start_utf16, plan.end_utf16]);
            if plan.start_utf16 >= plan.end_utf16 || span.is_none_or(|bytes| {
                plan.anchor.value[bytes[&plan.start_utf16].byte..bytes[&plan.end_utf16].byte] != *plan.source.value
            })
            {
                return Err(SharingError("text slice range does not restore the original scalar"));
            }
            let mut previous = None;
            let length = plan.source.value.chars().count();
            let endpoints = plan.fragments.iter().flat_map(|part| [part.start, part.end]);
            let bytes = positions::locate(&plan.source.value, length, false, endpoints)
                .ok_or(SharingError("invalid original source spans"))?;
            for fragment in &plan.fragments {
                if fragment.start >= fragment.end || previous.is_some_and(|end| fragment.start <= end)
                    || plan.source.value[bytes[&fragment.start].byte..bytes[&fragment.end].byte] != fragment.text
                {
                    return Err(SharingError("text excerpts must preserve ordered original source spans"));
                }
                previous = Some(fragment.end);
            }
            if plan.fragments.len() < 2 || plan.fragments[0].start != 0 || previous != Some(length) {
                return Err(SharingError("partial text reuse requires distinct first and last excerpts"));
            }
            visible.entry((anchor.clone(), fragment_signature(plan))).or_default().insert(plan.source.value.as_str());
        }
        let saving = replacement_saving(plan, !anchors.contains(&anchor));
        if !profitable(plan, saving) || saving != plan.estimated_saved_bytes {
            return Err(SharingError("text reuse must include actual recovery and excerpt costs"));
        }
        anchors.insert(anchor);
    }
    if anchors != document.anchors || visible.values().any(|values| values.len() > 1) {
        return Err(SharingError("text reuse requires exact anchors and distinguishable excerpts"));
    }
    Ok(())
}

pub(crate) fn plan_text_slices(request: TextSliceRequest<'_>) -> Result<TextSliceDocument> {
    let Some(sources) = capture_sources(&request)? else { return Ok(TextSliceDocument::default()) };
    let mut document = TextSliceDocument::default();
    let fields = capture_fields(&request, &sources, &mut document);
    choose(fields, &sources, request.projection, &mut document);
    validate(&document, &sources)?;
    Ok(document)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(strings: &[&str]) {
        let mut order: Vec<_> = (0..strings.len()).rev().collect();
        let mut actual = vec![HashSet::new(); strings.len()];
        let checks = difference_positions(&mut order, |i| strings[i], |i, at| { actual[i].insert(at); });
        assert_eq!(checks, 2 * strings.len().saturating_sub(1));
        for (i, current) in strings.iter().enumerate() {
            let expected = strings.iter().filter(|&other| current != other).map(|other| {
                current.chars().zip(other.chars()).take_while(|(a, b)| a == b).count()
            }).collect::<HashSet<_>>();
            assert_eq!(actual[i], expected, "{strings:?}");
        }
    }

    #[test]
    fn ordered_prefixes_restore_every_pairwise_difference_without_expanding_pairs() {
        let values = ["", "空", "空a", "空aa", "空ab", "空🧑", "空🧑‍💻", "é", "e\u{301}", "אב"];
        for mask in 0..1 << values.len() {
            let set: Vec<_> = values.iter().enumerate().filter(|(i, _)| mask & (1 << i) != 0)
                .flat_map(|(_, &text)| [text, text]).collect();
            check(&set);
        }
        let pressure: Vec<_> = (0..1024).map(|i| format!("同一标题🧑{i}")).collect();
        let mut indexes: Vec<_> = (0..pressure.len()).collect();
        let mut boundaries = 0;
        let checks = difference_positions(&mut indexes, |i| &pressure[i], |_, _| boundaries += 1);
        assert_eq!(checks, 2046);
        assert!(boundaries <= 8 * pressure.len());
    }
}
