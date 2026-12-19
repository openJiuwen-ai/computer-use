// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Structured observation comparison before terminal rendering.

use std::{collections::{HashMap, HashSet}, sync::Arc};

use super::{compact::ViewportNote, value::Value};

#[path = "diff/signature.rs"]
mod signature;
pub(crate) mod visible;
mod invocation;
pub(crate) use invocation::Invocation;

#[path = "diff/prepared.rs"]
mod prepared;

pub(crate) use prepared::{prepare_compact_comparison, prepare_comparison_tree, InvalidPreparedComparison, PreparedRoot};
pub(crate) use signature::{python_is_printable, python_str_repr, sha256, Signatures};

pub(crate) type Scope = Vec<Option<String>>;
pub(crate) type RootContexts = HashMap<String, Vec<(String, String)>>;
pub(crate) type Bindings = HashMap<String, String>;
pub(crate) type LayoutOrders = HashMap<String, Vec<String>>;

/// A clickable label need not show positive enablement or the absence of
/// a report. Only its transition needs a notice. Disabled, conflicting or
/// partial reports are explicit in the current observation.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum ReceiverEnablement {
    Enabled,
    Unreported,
    Explicit,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct ComparisonNode {
    pub reference: String,
    pub parent: Option<String>,
    pub depth: i64,
    pub signature: String,
    pub content: String,
    pub coverage: Option<String>,
    pub action_catalogue_complete: Option<bool>,
    pub receiver_enablement: Option<ReceiverEnablement>,
    pub implicit_invocation: Option<Invocation>,
}

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub(crate) struct DisplayOptions {
    pub compact: bool,
    pub public_api: bool,
    pub details: bool,
}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub(crate) struct ComparisonTree {
    pub scope: Scope,
    pub nodes: Vec<ComparisonNode>,
    pub options: DisplayOptions,
    pub root_contexts: RootContexts,
    pub versions: HashMap<String, Option<String>>,
    pub layout_orders: LayoutOrders,
    pub viewport_columns: HashMap<String, String>,
    pub viewport_notes: HashMap<String, Vec<ViewportNote>>,
    pub reading_predecessors: HashMap<String, Option<String>>,
    pub model_notes: Arc<Vec<(String, String)>>,
    pub visible_lines: Option<Vec<String>>,
    pub shared: Vec<visible::SharedRecord>,
    /// Inline item status owners. Shared sources are already indexed above.
    pub local_status: Vec<String>,
    pub failed: bool,
}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub(crate) struct ComparisonDocument {
    pub trees: Vec<Arc<ComparisonTree>>,
}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub(crate) struct ContextNode {
    pub anonymous_group_or_cell: bool,
    pub static_text_or_heading: bool,
    pub label_targets: Vec<String>,
    pub context_refs: Vec<String>,
    pub related: Vec<String>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) struct InvalidContext(pub &'static str);

impl ContextNode {
    /// Extract only the evidence consumed by diff planning. The caller passes
    /// the same final field rows that supply the structural signatures.
    pub(crate) fn from_fields(fields: &[(String, Value)]) -> Result<Self, InvalidContext> {
        let get = |name: &str| fields.iter().find(|(key, _)| key == name).map(|(_, value)| value);
        let references = |name: &'static str| -> Result<Vec<String>, InvalidContext> {
            let Some(items) = get(name) else { return Ok(Vec::new()); };
            let items = items.as_seq().ok_or(InvalidContext(name))?;
            items.iter().map(|value| value.as_str().map(str::to_owned).ok_or(InvalidContext(name))).collect()
        };
        let role = get("role").and_then(Value::as_str);
        Ok(Self {
            anonymous_group_or_cell: matches!(role, Some("group" | "cell"))
                && !truth(get("name")) && !truth(get("description")),
            static_text_or_heading: matches!(role, Some("staticText" | "heading")),
            label_targets: references("labelTargets")?,
            context_refs: references("_contextRefs")?,
            related: references("related")?,
        })
    }
}

fn truth(value: Option<&Value>) -> bool {
    match value {
        None | Some(Value::Null) => false,
        Some(Value::Bool(value)) => *value,
        Some(Value::Int(value)) => *value != 0,
        Some(Value::BigInt(value)) => value != "0",
        Some(Value::Float(value)) => *value != 0.0,
        Some(Value::Text(value)) => !value.is_empty(),
        Some(Value::Bytes(value)) => !value.is_empty(),
        Some(Value::Seq(value)) => !value.is_empty(),
        Some(Value::Map(value)) => !value.is_empty(),
    }
}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub(crate) struct DisplayRoot {
    pub reference: String,
    pub members: Vec<String>,
}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub(crate) struct CurrentTree {
    /// Currently captured notes omitted by the document-wide excerpt budget.
    pub hidden_notes: HashSet<String>,
    pub comparison: Arc<ComparisonTree>,
    /// One context row per comparison node, in the same display order.
    pub context: Vec<ContextNode>,
    pub roots: Vec<DisplayRoot>,
}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub(crate) struct Coverage {
    pub parents: HashMap<String, Option<String>>,
    pub complete: HashSet<String>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) struct InvalidCoverage(pub &'static str);

fn coverage_text<'a>(row: &'a Value, key: &'static str) -> Result<&'a str, InvalidCoverage> {
    row.get(key).and_then(Value::as_str).ok_or(InvalidCoverage(key))
}

fn coverage_sequence<'a>(row: &'a Value, key: &'static str) -> Result<&'a [Value], InvalidCoverage> {
    row.get(key).and_then(Value::as_seq).ok_or(InvalidCoverage(key))
}

fn equals_count(value: &Value, count: usize) -> bool {
    match value {
        Value::Bool(value) => usize::from(*value) == count,
        Value::Int(value) => usize::try_from(*value) == Ok(count),
        Value::BigInt(value) => value.parse::<usize>() == Ok(count),
        Value::Float(value) => *value == count as f64,
        _ => false,
    }
}

/// Collect containment and confirmed child coverage from each original
/// semantic forest and its capture-wide fact index, in document tree order.
pub(crate) fn document_coverage<'a>(
    trees: impl IntoIterator<Item = (&'a Value, &'a Value)>,
) -> Result<Coverage, InvalidCoverage> {
    let mut coverage = Coverage::default();
    for (semantic, facts) in trees {
        let roots = coverage_sequence(semantic, "roots")?;
        let mut pending: Vec<(&Value, Option<&str>)> = roots.iter().map(|root| (root, None)).collect();
        while let Some((node, parent)) = pending.pop() {
            let reference = coverage_text(node, "ref")?;
            coverage.parents.insert(reference.to_owned(), parent.map(str::to_owned));
            pending.extend(coverage_sequence(node, "children")?.iter().map(|child| (child, Some(reference))));
        }
        let refs = semantic.get("refs").and_then(Value::as_map).ok_or(InvalidCoverage("refs"))?;
        let mut aliases = HashMap::with_capacity(refs.len());
        for (reference, native) in refs {
            let native = native.as_str().ok_or(InvalidCoverage("native reference"))?;
            aliases.insert(native, reference);
        }
        let mut children = HashMap::<&str, Option<&Value>>::new();
        for relation in coverage_sequence(facts, "relations")? {
            if coverage_text(relation, "kind")? == "children" && coverage_text(relation, "certainty")? == "confirmed" {
                let source = coverage_text(relation, "source")?;
                children.entry(source).and_modify(|prior| *prior = None).or_insert(Some(relation));
            }
        }
        let unread = facts.get("unread").and_then(Value::as_seq).unwrap_or_default().iter()
            .map(|value| value.as_str().ok_or(InvalidCoverage("unread")))
            .collect::<Result<HashSet<_>, _>>()?;
        for (source, relation) in children {
            let (Some(relation), Some(reference)) = (relation, aliases.get(source)) else { continue; };
            let targets = coverage_sequence(relation, "targets")?;
            if coverage_text(relation, "state")? == "complete"
                && relation.get("offset").is_none_or(|offset| equals_count(offset, 0))
                && relation.get("total").is_none_or(|total| equals_count(total, targets.len()))
                && targets.iter().all(|target| target.as_str().is_some_and(|target| !unread.contains(target)))
            {
                coverage.complete.insert((*reference).clone());
            }
        }
    }
    Ok(coverage)
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Change {
    Added,
    Modified,
}

impl Change {
    pub(crate) fn marker(self) -> char {
        match self {
            Self::Added => '+',
            Self::Modified => '~',
        }
    }
}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub(crate) struct LayoutOrderChange {
    pub owner: String,
    pub removed: Vec<String>,
    /// Each run is placed after a retained anchor, or at the start of the scope.
    pub placements: Vec<(Option<String>, Vec<String>)>,
}

impl LayoutOrderChange {
    fn between(owner: &str, before: &[String], after: &[String]) -> Self {
        let ranks: HashMap<_, _> = before.iter().enumerate().map(|(index, reference)| (reference, index)).collect();
        let mut parents = vec![None; after.len()];
        let mut tails = Vec::<(usize, usize)>::new();
        for (index, reference) in after.iter().enumerate() {
            let Some(&rank) = ranks.get(reference) else { continue };
            let length = tails.partition_point(|(tail, _)| *tail < rank);
            parents[index] = length.checked_sub(1).map(|previous| tails[previous].1);
            if length == tails.len() {
                tails.push((rank, index));
            } else {
                tails[length] = (rank, index);
            }
        }
        // A longest subsequence retains as many stable anchors as possible.
        // Moving the remaining runs after those anchors reconstructs the scope.
        let mut retained = vec![false; after.len()];
        let mut tail = tails.last().map(|(_, index)| *index);
        while let Some(index) = tail {
            retained[index] = true;
            tail = parents[index];
        }
        let mut begin = 0;
        let mut placements = Vec::new();
        for end in (0..after.len()).filter(|&index| retained[index]).chain([after.len()]) {
            if begin < end {
                let anchor = begin.checked_sub(1).map(|index| after[index].clone());
                placements.push((anchor, after[begin..end].to_vec()));
            }
            begin = end + 1;
        }
        let current: HashSet<_> = after.iter().collect();
        let removed = before.iter().filter(|reference| !current.contains(reference)).cloned().collect();
        Self { owner: owner.to_owned(), removed, placements }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum ActionChange {
    AdditionalNames,
    Disabled,
}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub(crate) struct TreeDelta {
    changes: Vec<(String, Change)>,
    by_ref: HashMap<String, Change>,
    pub hunks: Option<Vec<visible::Hunk>>,
    pub shared_context: Vec<usize>,
    pub unchanged_control_groups: HashSet<String>,
    pub unreported_status: Vec<String>,
    pub renumbered: Vec<(String, String)>,
    pub missing: Vec<String>,
    pub context: HashSet<String>,
    pub expanded: HashSet<String>,
    pub coverage_changed: HashSet<String>,
    pub layout_changed: Vec<LayoutOrderChange>,
    pub viewport_columns_changed: Vec<(String, Option<String>)>,
    pub viewport_notes: HashMap<String, Vec<ViewportChange>>,
    pub reading_changed: HashSet<String>,
    pub note_changes: NoteChanges,
    pub action_catalogue_completed: HashSet<String>,
    pub action_tail_changed: HashMap<String, ActionChange>,
    pub changed_icons: HashSet<String>,
    pub empty_values: Vec<String>,
    pub enablement_changes: Vec<(String, ReceiverEnablement)>,
    pub invocation_changes: Vec<(String, Invocation, Invocation)>,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) enum ViewportChange {
    Updated(ViewportNote),
    Removed(ViewportNote),
}

impl ViewportChange {
    pub(crate) fn text(&self) -> String {
        match self {
            Self::Updated(note) => note.text(),
            Self::Removed(note) => note.removed_text(),
        }
    }
}

impl TreeDelta {
    pub(crate) fn new(
        changes: Vec<(String, Change)>,
        missing: Vec<String>,
        context: HashSet<String>,
        expanded: HashSet<String>,
    ) -> Self {
        let by_ref = changes.iter().cloned().collect();
        Self { changes, by_ref, missing, context, expanded, ..Self::default() }
    }

    pub(crate) fn changes(&self) -> &[(String, Change)] {
        &self.changes
    }

    pub(crate) fn change(&self, reference: &str) -> Option<Change> {
        self.by_ref.get(reference).copied()
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Mode {
    Full,
    Diff,
    Unchanged,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Reason {
    InitialObservation,
    NoStructuredBaseline,
    NewOrReplacedNativeScope,
    ComparedNativeScopes,
}

impl Reason {
    pub(crate) fn as_str(self) -> &'static str {
        match self {
            Self::InitialObservation => "initial-observation",
            Self::NoStructuredBaseline => "no-structured-baseline",
            Self::NewOrReplacedNativeScope => "new-or-replaced-native-scope",
            Self::ComparedNativeScopes => "compared-native-scopes",
        }
    }
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct DeltaPlan {
    pub mode: Mode,
    pub trees: Vec<Option<TreeDelta>>,
    pub not_observed: HashSet<String>,
    pub retained: HashSet<String>,
    pub reason: Reason,
}

impl DeltaPlan {
    pub(crate) fn full(reason: Reason) -> Self {
        Self {
            mode: Mode::Full,
            trees: Vec::new(),
            not_observed: HashSet::new(),
            retained: HashSet::new(),
            reason,
        }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) struct ContextRowMismatch {
    pub tree: usize,
    pub nodes: usize,
    pub rows: usize,
}

type NodeIndex<'a> = HashMap<&'a str, usize>;

fn index_nodes<'a>(tree: &'a ComparisonTree, bindings: &Bindings) -> Option<NodeIndex<'a>> {
    let mut seen = NodeIndex::with_capacity(tree.nodes.len());
    for (index, node) in tree.nodes.iter().enumerate() {
        if !bindings.contains_key(node.reference.as_str()) {
            return None;
        }
        if let Some(parent) = &node.parent {
            let previous = *seen.get(parent.as_str())?;
            if tree.nodes[previous].depth.checked_add(1) != Some(node.depth) {
                return None;
            }
        }
        if seen.insert(node.reference.as_str(), index).is_some() {
            return None;
        }
    }
    Some(seen)
}

struct OrderedChanges<'a> {
    entries: Vec<(&'a str, Change)>,
    index: HashMap<&'a str, usize>,
}

impl<'a> OrderedChanges<'a> {
    fn new() -> Self {
        Self { entries: Vec::new(), index: HashMap::new() }
    }

    fn insert(&mut self, reference: &'a str, change: Change) {
        let slot = self.index.entry(reference).or_insert(self.entries.len());
        if *slot == self.entries.len() {
            self.entries.push((reference, change));
        } else {
            self.entries[*slot].1 = change;
        }
    }
}

struct WorkingDelta<'a> {
    display: &'a CurrentTree,
    new: NodeIndex<'a>,
    changes: OrderedChanges<'a>,
    hunks: Option<Vec<visible::Hunk>>,
    shared_context: Vec<usize>,
    unchanged_control_groups: HashSet<String>,
    unreported_status: Vec<String>,
    renumbered: Vec<(String, String)>,
    missing: Vec<&'a str>,
    context: HashSet<&'a str>,
    expanded: HashSet<&'a str>,
    coverage_changed: HashSet<&'a str>,
    layout_changed: Vec<LayoutOrderChange>,
    viewport_columns_changed: Vec<(String, Option<String>)>,
    viewport_notes: HashMap<String, Vec<ViewportChange>>,
    reading_changed: HashSet<String>,
    note_changes: NoteChanges,
    action_catalogue_completed: HashSet<&'a str>,
    action_tail_changed: HashMap<&'a str, ActionChange>,
    changed_icons: HashSet<&'a str>,
    empty_values: Vec<&'a str>,
    enablement_changes: Vec<(&'a str, ReceiverEnablement)>,
    invocation_changes: Vec<(&'a str, Invocation, Invocation)>,
}

impl WorkingDelta<'_> {
    fn has_changes(&self) -> bool {
        self.hunks.as_ref().is_some_and(|h| !h.is_empty()) || !self.renumbered.is_empty() || !self.changes.entries.is_empty() || !self.missing.is_empty() ||
            !self.layout_changed.is_empty() || !self.viewport_columns_changed.is_empty() || !self.viewport_notes.is_empty() || !self.note_changes.is_empty() || !self.reading_changed.is_empty()
    }

    fn finish(self) -> TreeDelta {
        let mut delta = TreeDelta::new(
            self.changes.entries.into_iter().map(|(reference, change)| (reference.to_owned(), change)).collect(),
            self.missing.into_iter().map(str::to_owned).collect(),
            self.context.into_iter().map(str::to_owned).collect(),
            self.expanded.into_iter().map(str::to_owned).collect(),
        );
        delta.coverage_changed = self.coverage_changed.into_iter().map(str::to_owned).collect();
        delta.hunks = self.hunks;
        delta.shared_context = self.shared_context;
        delta.unchanged_control_groups = self.unchanged_control_groups;
        delta.unreported_status = self.unreported_status;
        delta.renumbered = self.renumbered;
        delta.layout_changed = self.layout_changed;
        delta.viewport_columns_changed = self.viewport_columns_changed;
        delta.viewport_notes = self.viewport_notes;
        delta.note_changes = self.note_changes;
        delta.reading_changed = self.reading_changed;
        delta.action_catalogue_completed = self.action_catalogue_completed.into_iter().map(str::to_owned).collect();
        delta.action_tail_changed = self.action_tail_changed.into_iter().map(|(id, kind)| (id.to_owned(), kind)).collect();
        delta.changed_icons = self.changed_icons.into_iter().map(str::to_owned).collect();
        delta.empty_values = self.empty_values.into_iter().map(str::to_owned).collect();
        delta.enablement_changes = self.enablement_changes.into_iter().map(|(id, state)| (id.to_owned(), state)).collect();
        delta.invocation_changes = self.invocation_changes.into_iter().map(|(id, old, new)| (id.to_owned(), old, new)).collect();
        delta
    }
}

#[cfg(test)]
#[path = "diff/tests.rs"]
mod tests;

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub(crate) struct NoteChanges {
    pub current: Vec<String>,
    pub withdrawal: Option<String>,
}

impl NoteChanges {
    pub fn len(&self) -> usize { self.current.len() + usize::from(self.withdrawal.is_some()) }
    fn is_empty(&self) -> bool { self.len() == 0 }
}

fn compare_model_notes(before: &[(String, String)], display: &CurrentTree) -> NoteChanges {
    let after = display.comparison.model_notes.as_slice();
    if before == after { return NoteChanges::default(); }
    let previous: HashMap<_, _> = before.iter().map(|(key, text)| (key, text)).collect();
    let current: HashSet<_> = after.iter().map(|(key, _)| key).collect();
    let changed = after.iter()
        .filter(|(key, text)| previous.get(key) != Some(&text))
        .map(|(_, text)| text.clone()).collect();
    // A withdrawn note is evidence about the previous reply. It is not
    // recoverable from current captured details, so do not put it in a slot
    // needed by a new note. Never infer withdrawal from a hidden current key.
    let removed: Vec<_> = before.iter()
        .filter(|(key, _)| {
            key != crate::render::OVERFLOW_NOTE && !current.contains(key) && !display.hidden_notes.contains(key)
        })
        .map(|(key, _)| key.as_str()).collect();
    NoteChanges {
        current: changed,
        withdrawal: (!removed.is_empty()).then(|| format!("{}: no longer reported.", removed.join(", "))),
    }
}

fn compare_viewport_notes(
    before: &ComparisonTree, after: &ComparisonTree, visible: &NodeIndex<'_>,
) -> HashMap<String, Vec<ViewportChange>> {
    let mut changes = HashMap::new();
    for (root, current) in &after.viewport_notes {
        let previous = before.viewport_notes.get(root).map_or(&[][..], Vec::as_slice);
        if previous == current {
            continue;
        }
        let previous_by_owner: HashMap<_, _> = previous.iter().map(|note| (note.owner.as_str(), note)).collect();
        let current_owners: HashSet<_> = current.iter().map(|note| note.owner.as_str()).collect();
        let updates: Vec<_> = current.iter()
            .filter(|note| previous_by_owner.get(note.owner.as_str()).copied() != Some(note))
            .cloned().map(ViewportChange::Updated)
            .chain(previous.iter().filter(|note| {
                let owner = note.owner.as_str();
                visible.contains_key(owner) && !current_owners.contains(owner)
            }).cloned().map(ViewportChange::Removed))
            .collect();
        if !updates.is_empty() {
            changes.insert(root.clone(), updates);
        }
    }
    changes
}

fn compare<'a>(
    before: &'a ComparisonTree,
    display: &'a CurrentTree,
    old: NodeIndex<'a>,
    new: NodeIndex<'a>,
) -> WorkingDelta<'a> {
    let after = &display.comparison;
    let viewport_notes = compare_viewport_notes(before, after, &new);
    let mut changes = OrderedChanges::new();
    let mut context = HashSet::new();
    let mut expanded = HashSet::new();
    let mut coverage_changed = HashSet::new();
    let mut layout_changed = Vec::new();
    let mut viewport_columns_changed = Vec::new();
    let mut action_catalogue_completed = HashSet::new();
    let kind = |reference: &str| {
        if old.contains_key(reference) { Change::Modified } else { Change::Added }
    };
    for node in &after.nodes {
        let previous = old.get(node.reference.as_str()).map(|index| &before.nodes[*index]);
        if previous != Some(node) {
            changes.insert(&node.reference, kind(&node.reference));
            if previous.is_some_and(|previous| previous.coverage != node.coverage) {
                coverage_changed.insert(node.reference.as_str());
            }
            if node.action_catalogue_complete == Some(true)
                && previous.is_some_and(|previous| previous.action_catalogue_complete == Some(false))
            {
                action_catalogue_completed.insert(node.reference.as_str());
            }
        }
        if previous.is_some() {
            let reference = node.reference.as_str();
            let previous_order = before.layout_orders.get(reference).map(Vec::as_slice).unwrap_or_default();
            let current_order = after.layout_orders.get(reference).map(Vec::as_slice).unwrap_or_default();
            if previous_order != current_order {
                layout_changed.push(LayoutOrderChange::between(reference, previous_order, current_order));
            }
            let current_columns = after.viewport_columns.get(reference);
            if before.viewport_columns.get(reference) != current_columns {
                viewport_columns_changed.push((reference.to_owned(), current_columns.cloned()));
            }
        }
    }
    let missing: Vec<_> = before.nodes.iter().map(|node| node.reference.as_str())
        .filter(|reference| !new.contains_key(reference)).collect();

    for root in &display.roots {
        let previous_version = before.versions.get(&root.reference).and_then(Option::as_ref);
        let current_version = after.versions.get(&root.reference).and_then(Option::as_ref);
        if before.options != after.options || previous_version != current_version {
            for reference in root.members.iter().filter(|reference| new.contains_key(reference.as_str())) {
                changes.insert(reference, kind(reference));
            }
        }
        let previous = before.root_contexts.get(&root.reference);
        let current = after.root_contexts.get(&root.reference);
        if previous != current {
            for reference in &root.members {
                if new.get(reference.as_str()).is_some_and(|index| after.nodes[*index].parent.is_none()) {
                    changes.insert(reference, kind(reference));
                }
            }
            for (owner, _) in previous.into_iter().chain(current).flatten() {
                if new.contains_key(owner.as_str()) {
                    context.insert(owner.as_str());
                }
            }
        }
    }

    let old_order = before.nodes.iter().map(|node| node.reference.as_str()).filter(|id| new.contains_key(id));
    let new_order = after.nodes.iter().map(|node| node.reference.as_str()).filter(|id| old.contains_key(id));
    for (before_ref, after_ref) in old_order.zip(new_order) {
        if before_ref != after_ref {
            changes.insert(before_ref, Change::Modified);
            changes.insert(after_ref, Change::Modified);
        }
    }

    let mut children: Vec<Vec<&str>> = vec![Vec::new(); after.nodes.len()];
    for node in &after.nodes {
        if let Some(parent) = &node.parent {
            children[new[parent.as_str()]].push(&node.reference);
        }
    }
    let mut pending = Vec::new();
    for (reference, _) in &changes.entries {
        let current = new[reference];
        if let Some(previous) = old.get(reference) {
            if after.nodes[current].parent.is_some() && before.nodes[*previous].content != after.nodes[current].content {
                pending.extend(children[current].iter().copied());
                while let Some(child) = pending.pop() {
                    context.insert(child);
                    expanded.insert(child);
                    pending.extend(children[new[child]].iter().copied());
                }
            }
        }
    }
    let ancestors: Vec<_> = changes.entries.iter().map(|(id, _)| *id).chain(context.iter().copied()).collect();
    for reference in ancestors {
        let mut parent = after.nodes[new[reference]].parent.as_deref();
        while let Some(reference) = parent {
            context.insert(reference);
            parent = after.nodes[new[reference]].parent.as_deref();
        }
    }
    for reference in &missing {
        let mut parent = before.nodes[old[reference]].parent.as_deref();
        while let Some(reference) = parent {
            if new.contains_key(reference) {
                context.insert(reference);
            }
            parent = before.nodes[old[reference]].parent.as_deref();
        }
    }
    WorkingDelta {
        display, new, changes, missing, context, expanded, coverage_changed, layout_changed,
        unchanged_control_groups: HashSet::new(),
        hunks: None, shared_context: Vec::new(), unreported_status: Vec::new(), renumbered: Vec::new(),
        viewport_columns_changed, viewport_notes, action_catalogue_completed, action_tail_changed: Default::default(),
        changed_icons: Default::default(),
        empty_values: Vec::new(), enablement_changes: Vec::new(), invocation_changes: Vec::new(),
        reading_changed: before.reading_predecessors.keys().chain(after.reading_predecessors.keys())
            .filter(|id| before.reading_predecessors.get(*id) != after.reading_predecessors.get(*id))
            .cloned().collect(),
        note_changes: compare_model_notes(&before.model_notes, display),
    }
}

fn unique_binding_owners(bindings: &Bindings) -> HashMap<&str, Option<&str>> {
    let mut owners = HashMap::new();
    for (id, target) in bindings {
        if !target.is_empty() {
            owners.entry(target.as_str()).and_modify(|owner| *owner = None).or_insert(Some(id.as_str()));
        }
    }
    owners
}

// Physical rows own presentation. Object evidence only supplements information
// that text cannot convey (binding lifetime and collection coverage).
fn compare_visible<'a>(
    before: &'a ComparisonTree, display: &'a CurrentTree, old: NodeIndex<'a>, new: NodeIndex<'a>,
    lines: (&[String], &[String]), refs: (&Bindings, &Bindings),
) -> WorkingDelta<'a> {
    let after = &display.comparison;
    let mut changes = OrderedChanges::new();
    let mut coverage_changed = HashSet::new();
    let mut action_catalogue_completed = HashSet::new();
    let mut action_tail_changed = HashMap::new();
    let mut unchanged_control_groups = HashSet::new();
    let mut changed_icons = HashSet::new();
    let mut empty_values = Vec::new();
    let mut enablement_changes = Vec::new();
    let mut invocation_changes = Vec::new();
    let (previous_refs, current_refs) = refs;
    // A display alias belongs to a native binding for the session. Match only
    // unique bindings in this scope, including after restoring a detached baseline.
    let mut originals = None;
    let mut renumbered = Vec::new();
    let mut paired = HashSet::new();
    let mut context = HashSet::new();
    let mut note_changes = compare_model_notes(&before.model_notes, display);
    let folded = visible::declaration_only(&before.shared, &old);
    let members = visible::declaration_only(&after.shared, &new);
    let displayed = after.nodes.iter().map(|node| (node.reference.as_str(), Some(node)));
    for (id, node) in displayed.chain(members.into_iter().map(|id| (id, None))) {
        if let (Some(index), Some(node)) = (old.get(id), node) {
            let prior = &before.nodes[*index];
            // A rebound alias has already forced a fresh scope. Only a
            // matching visible digest proves this group can be left out.
            if !node.content.is_empty() && prior.content == node.content {
                unchanged_control_groups.insert(id.to_owned());
            }
            if node.content.starts_with("icon:") && prior.content.starts_with("icon:") && prior.content != node.content {
                changes.insert(id, Change::Modified);
                changed_icons.insert(id);
            }
            if let (Some(old), Some(current)) = (prior.receiver_enablement, node.receiver_enablement) {
                if old != current && current != ReceiverEnablement::Explicit
                    && previous_refs.get(id).is_some_and(|target| Some(target) == current_refs.get(id))
                {
                    changes.insert(id, Change::Modified);
                    enablement_changes.push((id, current));
                }
            }
            if let (Some(old), Some(now)) = (prior.implicit_invocation, node.implicit_invocation) {
                if old != now && previous_refs.get(id).is_some_and(|target| Some(target) == current_refs.get(id)) {
                    changes.insert(id, Change::Modified);
                    invocation_changes.push((id, old, now));
                }
            }
            if node.content.starts_with("empty:") && !prior.content.starts_with("empty:") {
                changes.insert(id, Change::Modified);
                empty_values.push(id);
            }
            if prior.coverage != node.coverage {
                changes.insert(id, Change::Modified);
                coverage_changed.insert(id);
            }
            let (old_tail, old_keys) = visible::action_parts(&prior.signature);
            let (new_tail, new_keys) = visible::action_parts(&node.signature);
            if old_keys != new_keys {
                note_changes.current.push(format!("Action mapping changed for element {id} (see read_details)."));
            }
            if let Some(kind) = visible::action_change(old_tail, new_tail)
                .filter(|_| previous_refs.get(id).is_some_and(|binding| Some(binding) == current_refs.get(id)))
            {
                changes.insert(id, Change::Modified);
                action_tail_changed.insert(id, kind);
            }
            if prior.action_catalogue_complete == Some(false) && node.action_catalogue_complete == Some(true) {
                changes.insert(id, Change::Modified);
                action_catalogue_completed.insert(id);
            }
        } else if !previous_refs.contains_key(id) {
            let Some(target) = current_refs.get(id).map(String::as_str) else { continue; };
            let (prior, current, extra) = originals.get_or_insert_with(|| {
                (unique_binding_owners(previous_refs), unique_binding_owners(current_refs),
                    folded.iter().copied().collect::<HashSet<_>>())
            });
            if let Some(Some(previous)) = prior.get(target) {
                if current.get(target) == Some(&Some(id)) && (old.contains_key(previous) || extra.contains(previous))
                    && !current_refs.contains_key(*previous)
                {
                    paired.insert(*previous);
                    renumbered.push(((*previous).to_owned(), id.to_owned()));
                }
            }
        }
    }
    let mut missing: Vec<_> = before.nodes.iter().map(|n| n.reference.as_str())
        .filter(|id| !new.contains_key(id) && !paired.contains(id)).collect();
    let mut hunks = visible::between(lines.0, lines.1);
    let shared_context = visible::declaration_changes(&mut hunks, before, &after.shared, refs);
    for id in &missing {
        let mut parent = before.nodes[old[id]].parent.as_deref();
        while let Some(p) = parent {
            if new.contains_key(p) { context.insert(p); break; }
            parent = before.nodes[old[p]].parent.as_deref();
        }
    }
    missing.extend(folded.into_iter().filter(|id| {
        previous_refs.contains_key(*id) && !current_refs.contains_key(*id) && !paired.contains(id)
    }));
    WorkingDelta {
        display, viewport_notes: compare_viewport_notes(before, after, &new), new, changes, missing,
        context, expanded: Default::default(), coverage_changed, action_catalogue_completed, action_tail_changed,
        unreported_status: if hunks.is_empty() {
            Vec::new()
        } else {
            visible::unreported_status(before, after, current_refs)
        },
        hunks: Some(hunks), shared_context, unchanged_control_groups, changed_icons, empty_values, renumbered,
        enablement_changes, invocation_changes,
        reading_changed: Default::default(),
        note_changes,
        layout_changed: Vec::new(), viewport_columns_changed: Vec::new(),
    }
}

fn relationships<'a>(tree: &WorkingDelta<'a>) -> Vec<Vec<&'a str>> {
    let nodes = &tree.display.comparison.nodes;
    let facts = &tree.display.context;
    let mut edges: Vec<Vec<&str>> = facts.iter().map(|row| {
        row.label_targets.iter().chain(&row.context_refs).chain(&row.related).map(String::as_str).collect()
    }).collect();
    let mut children = vec![Vec::new(); nodes.len()];
    for (index, node) in nodes.iter().enumerate() {
        if let Some(parent) = &node.parent {
            children[tree.new[parent.as_str()]].push(index);
        }
        for target in &facts[index].label_targets {
            if let Some(target) = tree.new.get(target.as_str()) {
                edges[*target].push(&node.reference);
            }
        }
    }
    for (index, members) in children.into_iter().enumerate() {
        if facts[index].anonymous_group_or_cell && members.len() > 1
            && members.iter().any(|member| facts[*member].static_text_or_heading)
        {
            edges[index].extend(members.iter().map(|member| nodes[*member].reference.as_str()));
        }
    }
    for outgoing in &mut edges {
        let mut seen = HashSet::new();
        outgoing.retain(|reference| seen.insert(*reference));
    }
    edges
}

fn related_context<'a>(deltas: &mut [Option<WorkingDelta<'a>>]) {
    // Rows are borrowed from the immutable current document, not the sets we extend.
    let mut locations = HashMap::<&str, Option<usize>>::new();
    let mut edges = Vec::with_capacity(deltas.len());
    let mut pending = Vec::new();
    for (index, delta) in deltas.iter().enumerate() {
        let Some(delta) = delta else {
            edges.push(Vec::new());
            continue;
        };
        if delta.hunks.is_some() { edges.push(Vec::new()); continue; }
        for reference in delta.new.keys() {
            locations.entry(reference).and_modify(|value| *value = None).or_insert(Some(index));
        }
        pending.extend(delta.changes.entries.iter().map(|(reference, _)| (index, *reference)));
        pending.extend(delta.context.iter().map(|reference| (index, *reference)));
        edges.push(relationships(delta));
    }
    let mut visited = HashSet::new();
    while let Some((index, reference)) = pending.pop() {
        if !visited.insert((index, reference)) {
            continue;
        }
        let row = deltas[index].as_ref().expect("only compatible trees seed context").new[reference];
        for related in &edges[index][row] {
            let local = deltas[index].as_ref().expect("compatible tree").new.contains_key(related);
            let Some(target) = (if local { Some(index) } else { locations.get(related).copied().flatten() }) else {
                continue;
            };
            let delta = deltas[target].as_mut().expect("location belongs to a compatible tree");
            let mut ancestor = Some(*related);
            while let Some(reference) = ancestor {
                if delta.context.insert(reference) {
                    pending.push((target, reference));
                }
                ancestor = delta.display.comparison.nodes[delta.new[reference]].parent.as_deref();
            }
        }
    }
}

pub(crate) fn confirms_removal(previous: Option<&Coverage>, current: Option<&Coverage>, reference: &str) -> bool {
    let (Some(previous), Some(current)) = (previous, current) else { return false; };
    if current.parents.contains_key(reference) {
        return false;
    }
    let mut child = reference;
    // Captured containment is acyclic. A malformed detached baseline cannot
    // prove removal or keep the delivery planner walking forever.
    for _ in 0..previous.parents.len() {
        let Some(parent) = previous.parents.get(child).and_then(Option::as_deref) else { return false; };
        if current.parents.contains_key(parent) {
            return current.complete.contains(parent);
        }
        child = parent;
    }
    false
}

pub(crate) fn unconfirmed_missing(
    previous_refs: &Bindings,
    current_refs: &Bindings,
    previous_coverage: Option<&Coverage>,
    current_coverage: Option<&Coverage>,
) -> HashSet<String> {
    previous_refs.keys().filter(|reference| {
        !current_refs.contains_key(reference.as_str()) && !confirms_removal(previous_coverage, current_coverage, reference)
    }).cloned().collect()
}

pub(crate) fn plan_document_diff(
    before: Option<&ComparisonDocument>,
    after: Option<&[CurrentTree]>,
    previous_refs: &Bindings,
    current_refs: &Bindings,
    not_observed: &HashSet<String>,
) -> Result<DeltaPlan, ContextRowMismatch> {
    let (Some(before), Some(after)) = (before, after) else {
        return Ok(DeltaPlan::full(Reason::NoStructuredBaseline));
    };
    plan_document_diff_trees(
        &before.trees.iter().map(Arc::as_ref).collect::<Vec<_>>(), &after.iter().collect::<Vec<_>>(),
        previous_refs, current_refs, not_observed,
    )
}

pub(crate) fn plan_document_diff_trees(
    before: &[&ComparisonTree],
    after: &[&CurrentTree],
    previous_refs: &Bindings,
    current_refs: &Bindings,
    not_observed: &HashSet<String>,
) -> Result<DeltaPlan, ContextRowMismatch> {
    if before.is_empty() {
        return Ok(DeltaPlan::full(Reason::InitialObservation));
    }
    let mut by_scope = HashMap::<&Scope, Option<&ComparisonTree>>::new();
    for &tree in before {
        by_scope.entry(&tree.scope).and_modify(|prior| *prior = None).or_insert(Some(tree));
    }
    let mut deltas = Vec::with_capacity(after.len());
    for (tree, display) in after.iter().enumerate() {
        let comparison = &display.comparison;
        let Some(old) = by_scope.get(&comparison.scope).copied().flatten() else {
            deltas.push(None);
            continue;
        };
        let (Some(previous), Some(current)) = (index_nodes(old, previous_refs), index_nodes(comparison, current_refs)) else {
            deltas.push(None);
            continue;
        };
        let rebound = |id: &str| previous_refs.get(id).zip(current_refs.get(id)).is_some_and(|(a, b)| a != b);
        if previous.keys().any(|id| current.contains_key(id) && rebound(id))
            || old.shared.iter().chain(&comparison.shared).flat_map(|record| &record.field.members).any(|id| rebound(id))
        {
            deltas.push(None);
            continue;
        }
        if comparison.visible_lines.is_none() && comparison.nodes.len() != display.context.len() {
            return Err(ContextRowMismatch { tree, nodes: comparison.nodes.len(), rows: display.context.len() });
        }
        match (&old.visible_lines, &comparison.visible_lines) {
            (Some(left), Some(right)) if old.options == comparison.options && !old.nodes.first()
                .zip(comparison.nodes.first()).is_some_and(|(a, b)| a.depth != b.depth) => {
                deltas.push(Some(compare_visible(
                    old, display, previous, current, (left, right), (previous_refs, current_refs),
                )));
            }
            (None, None) => deltas.push(Some(compare(old, display, previous, current))),
            _ => deltas.push(None),
        }
    }
    if deltas.iter().all(Option::is_none) {
        return Ok(DeltaPlan::full(Reason::NewOrReplacedNativeScope));
    }
    related_context(&mut deltas);
    let changed = deltas.iter().any(|delta| delta.as_ref().is_none_or(WorkingDelta::has_changes));
    Ok(DeltaPlan {
        mode: if changed { Mode::Diff } else { Mode::Unchanged },
        trees: deltas.into_iter().map(|delta| delta.map(WorkingDelta::finish)).collect(),
        not_observed: not_observed.clone(),
        retained: current_refs.keys().cloned().collect(),
        reason: Reason::ComparedNativeScopes,
    })
}
