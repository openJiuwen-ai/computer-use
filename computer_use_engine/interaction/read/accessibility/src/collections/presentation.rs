// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Common structural headers and exact source-backed outline detail slots.

use super::*;

fn numeric(value: &Value) -> Option<f64> {
    match value {
        Value::Bool(value) => Some(u8::from(*value).into()),
        Value::Int(value) => Some(*value as f64),
        Value::BigInt(value) => value.parse().ok(),
        Value::Float(value) => Some(*value),
        _ => None,
    }
}

fn integer_text(value: &Value) -> Option<String> {
    match value {
        Value::Int(value) => Some(value.to_string()),
        Value::BigInt(value) => Some(value.clone()),
        Value::Bool(value) => Some(u8::from(*value).to_string()),
        _ => None,
    }
}

fn values_equal(left: &Value, right: &Value) -> bool {
    match (left, right) {
        (Value::Map(left), Value::Map(right)) => {
            left.len() == right.len()
                && left.iter().all(|(key, value)| {
                    right
                        .iter()
                        .find(|(candidate, _)| candidate == key)
                        .is_some_and(|(_, other)| values_equal(value, other))
                })
        }
        (Value::Seq(left), Value::Seq(right)) => {
            left.len() == right.len() && left.iter().zip(right).all(|(a, b)| values_equal(a, b))
        }
        (Value::Float(left), Value::Float(right)) => left == right,
        (Value::Float(floating), integer) | (integer, Value::Float(floating))
            if integer_text(integer).is_some() =>
        {
            floating.is_finite()
                && floating.fract() == 0.0
                && numeric(integer) == Some(*floating)
                && integer_text(integer).is_some_and(|integer| {
                    integer == format!("{floating:.0}") || integer == "0" && *floating == 0.0
                })
        }
        _ => {
            left == right
                || matches!((integer_text(left), integer_text(right)), (Some(left), Some(right)) if left == right)
        }
    }
}

pub(super) fn typed_equal(left: &Value, right: &Value) -> bool {
    let same_type = std::mem::discriminant(left) == std::mem::discriminant(right)
        || matches!(
            (left, right),
            (Value::Int(_), Value::BigInt(_)) | (Value::BigInt(_), Value::Int(_))
        );
    same_type && values_equal(left, right)
}

fn atom_facts<'a>(atom: &'a Atom, slot: &'a str) -> impl Iterator<Item = &'a AtomFact> + 'a {
    atom.dispositions.iter().filter_map(move |disposition| {
        (disposition.kind == DispositionKind::Inline
            && disposition.slot == slot
            && disposition.target == atom.id)
            .then_some(&disposition.fact)
    })
}

fn facts_match<'a>(
    left: impl Iterator<Item = &'a AtomFact>,
    right: impl Iterator<Item = &'a AtomFact>,
) -> bool {
    let mut left = left;
    let mut right = right;
    loop {
        match (left.next(), right.next()) {
            (None, None) => return true,
            (Some(a), Some(b))
                if a.key.attribute == b.key.attribute && typed_equal(&a.value, &b.value) =>
            {
                ()
            }
            _ => return false,
        }
    }
}

fn slot<'a>(atom: &'a Atom, key: &str) -> Option<&'a Slot> {
    atom.slots.iter().find(|slot| slot.key == key)
}

const CELL_PROPERTIES: &[&str] = &["read-only", "focusable"];
const ROW_POLICIES: &[&str] = &["canSelectMultiple", "selectionRequired"];

impl CollectionDocument {
    /// An explicit selection policy belongs to the reporting rows. A grid
    /// can have a different policy. A selected row is a separate fact.
    pub(crate) fn share_row_policies(
        &mut self,
        atoms: &AtomPlan,
        evidence: &crate::sharing::SharingEvidence,
        sharing: &crate::sharing::SharingPlan,
    ) {
        for table in self.tables.values_mut() {
            if table.layout != "table" || table.partial || table.rows.len() < 3
                || table.rows.iter().any(|row| row.partial || row.viewport_group.is_some())
            {
                continue;
            }
            let Some(prefix) = &mut table.row_prefix else { continue };
            for &key in ROW_POLICIES {
                let Some(reports) = prefix.member_refs.iter().map(|id| {
                    // Respect any existing scoped declaration. An empty,
                    // contested or incomplete report cannot inherit a value.
                    if sharing.omitted_slots.get(id).is_some_and(|slots| slots.contains(key))
                        || evidence.contested_sources.contains(id)
                    {
                        return None;
                    }
                    let report = slot(atoms.atoms.get(id)?, key)?;
                    let [fact] = report.facts.as_slice() else { return None };
                    (report.protection == Some("state") && report.format == Format::Literal
                        && !report.has_preview() && report.value.as_bool().is_some()
                        && fact.key.source == *id && fact.key.attribute == key && fact.value == report.value
                        && evidence.complete_fields.contains(&fact.key)).then_some(report)
                }).collect::<Option<Vec<_>>>() else { continue };
                let Some(first) = reports.first() else { continue };
                if reports.iter().any(|s| s.label != first.label || s.placement != first.placement
                    || s.value != first.value || !facts_match(s.facts.iter(), first.facts.iter()))
                {
                    continue;
                }
                let mut common = (*first).clone();
                common.facts = reports.into_iter().flat_map(|s| s.facts.iter().cloned()).collect();
                prefix.slots.push(common);
                for member in &mut prefix.members {
                    member.slot_keys.push(key.to_owned());
                }
            }
        }
    }
}

impl CollectionPrefixPlan {
    /// A missing exception can have the exact spelling of a row governed
    /// by the header. Compare which fields depend on it. Changes of a
    /// uniform value alone are described completely by the header itself.
    pub(crate) fn policy_context(&self) -> Option<String> {
        let keys: Vec<_> = self.slots.iter().map(|s| s.key.as_str()).filter(|k| ROW_POLICIES.contains(k)).collect();
        (!keys.is_empty()).then(|| keys.join(","))
    }

    pub(crate) fn shares_cell_properties(&self) -> bool {
        self.states.iter().any(|state| CELL_PROPERTIES.contains(&state.as_str()))
    }

    /// Only coalesce the part established independently for every cell.
    /// Heading identity, row membership and column position stay separate.
    pub(crate) fn same_input_context(&self, other: &Self) -> bool {
        if self.role != other.role || self.source_description != other.source_description
            || self.states != other.states || !self.states.iter().any(|s| s == "read-only")
            || !facts_match(self.role_facts.iter(), other.role_facts.iter())
            || !facts_match(self.state_facts.iter().flatten(), other.state_facts.iter().flatten())
        { return false; }
        let input = |slot: &&Slot| slot.key != "name" && slot.key != "columnRange";
        let mut left = self.slots.iter().filter(input);
        let mut right = other.slots.iter().filter(input);
        let (Some(a), Some(b)) = (left.next(), right.next()) else { return false };
        left.next().is_none() && right.next().is_none()
            && a.key == "inputState" && b.key == a.key && a.format == b.format && a.label == b.label
            && typed_equal(&a.value, &b.value) && facts_match(a.facts.iter(), b.facts.iter())
    }
}

fn shared_prefix(
    atoms: &AtomPlan,
    refs: Vec<NodeId>,
    structural: &[&str],
    share_state: impl Fn(&str) -> bool,
    column_title: Option<&str>,
) -> Option<CollectionPrefixPlan> {
    if refs.len() < 2 || refs.iter().collect::<HashSet<_>>().len() != refs.len() {
        return None;
    }
    let atoms = refs
        .iter()
        .map(|reference| atoms.atoms.get(reference))
        .collect::<Option<Vec<_>>>()?;
    let first = atoms[0];
    if atoms[1..].iter().any(|atom| {
        atom.role != first.role
            || atom.source_description != first.source_description
            || !facts_match(atom_facts(first, "role"), atom_facts(atom, "role"))
    }) {
        return None;
    }
    let mut role_facts = Vec::new();
    for atom in &atoms {
        role_facts.extend(atom_facts(atom, "role").cloned());
    }
    let mut indices = vec![Vec::new(); atoms.len()];
    let mut states = Vec::new();
    let mut state_facts = Vec::new();
    for (first_index, label) in first.states.iter().enumerate() {
        if !share_state(label) {
            continue;
        }
        let tag = format!("state:{label}");
        let mut selected = vec![first_index];
        for (position, atom) in atoms.iter().enumerate().skip(1) {
            let Some(index) = atom.states.iter().enumerate().find_map(|(index, state)| {
                (state == label
                    && !indices[position].contains(&index)
                    && facts_match(atom_facts(atom, &tag), atom_facts(first, &tag)))
                .then_some(index)
            }) else {
                break;
            };
            selected.push(index);
        }
        if selected.len() != atoms.len() {
            continue;
        }
        states.push(label.clone());
        let mut facts = Vec::new();
        for (atom, (indices, index)) in atoms.iter().zip(indices.iter_mut().zip(selected)) {
            indices.push(index);
            facts.extend(atom_facts(atom, &tag).cloned());
        }
        state_facts.push(facts);
    }
    let mut slots = Vec::new();
    for key in structural {
        let Some(candidates) = atoms
            .iter()
            .map(|atom| {
                slot(atom, key).filter(|slot| {
                    !slot.has_preview()
                        && slot.protection.is_none()
                        && match *key {
                            // Native heading identity and cell membership
                            // were checked independently in columns().
                            "name" => column_title.is_some_and(|title| !title.trim().is_empty()
                                && slot.value.as_str() == Some(title)) && slot.complete_caption
                                && slot.format == Format::Text && slot.label.is_none(),
                            "inputState" => states.iter().any(|state| state == "read-only")
                                && slot.label == Some("Input") && slot.value.as_str() == Some("unavailable"),
                            _ => matches!(slot.format, Format::Span | Format::Number),
                        }
                })
            })
            .collect::<Option<Vec<_>>>()
        else {
            continue;
        };
        let first = candidates[0];
        if candidates[1..].iter().any(|slot| {
            slot.label != first.label
                || slot.format != first.format
                || slot.placement != first.placement
                || !typed_equal(&slot.value, &first.value)
                || !facts_match(slot.facts.iter(), first.facts.iter())
        }) {
            continue;
        }
        let mut shared = first.clone();
        shared.facts = candidates
            .iter()
            .flat_map(|slot| slot.facts.iter().cloned())
            .collect();
        slots.push(shared);
    }
    let slot_keys: Vec<_> = slots.iter().map(|slot| slot.key.clone()).collect();
    let members = refs
        .iter()
        .copied()
        .zip(indices)
        .map(|(reference, state_indices)| CollectionMemberPrefix {
            reference,
            state_indices,
            slot_keys: slot_keys.clone(),
        })
        .collect();
    Some(CollectionPrefixPlan {
        member_refs: refs,
        role: first.role.clone(),
        source_description: first.source_description,
        role_facts,
        states,
        state_facts,
        slots,
        members,
    })
}

pub(super) fn passive_cell_chain(
    source: &Source<'_>,
    reference: NodeId,
    descendants: &[NodeId],
) -> Vec<NodeId> {
    let rejected = Vec::new();
    if !(1..=3).contains(&descendants.len()) {
        return rejected;
    }
    let mut previous = reference;
    for &child in descendants {
        let (Some(member), Some(native), Some(parent)) = (
            source.projected(child),
            source.native_node(child),
            source.node(previous),
        ) else {
            return rejected;
        };
        if parent.children != [child]
            || !matches!(text(native, "role"), Some("static_text" | "image"))
            || !representation::passive_target(source, child)
            || member.partial_children()
            || ["name", "description", "value", "help", "placeholder"].iter().any(|key| {
                member.field(key).and_then(Value::as_str).is_some_and(|value| {
                    value.len() > 1280 || value.contains(['\r', '\n'])
                })
            })
        {
            return rejected;
        }
        previous = child;
    }
    if source
        .node(previous)
        .is_none_or(|node| !node.children.is_empty())
    {
        return rejected;
    }
    std::iter::once(reference)
        .chain(descendants.iter().copied())
        .collect()
}

fn header_column(source: &Source<'_>, token: &str) -> Option<usize> {
    let header = source.original_node(token)?;
    let structure = header.get("structure")?;
    let field = if structure.get("column_index").is_some() {
        "column_index"
    } else if text(header, "role") == Some("column") {
        "index"
    } else {
        return None;
    };
    if source.overlapping_token(token, &["structure", field], false)
        || nonnegative(structure.get("column_span")).is_some_and(|span| span != 1)
    {
        return None;
    }
    nonnegative(structure.get(field))
}

/// The table identifies possible headers. A column index or a cell's own
/// header relation establishes which column a header describes.
fn reported_column_headers<'a>(
    source: &Source<'a>,
    table: NodeId,
    cells: impl IntoIterator<Item = (NodeId, usize)>,
) -> HashMap<usize, Option<&'a str>> {
    let mut headers = HashMap::new();
    let mut record = |column, token| {
        headers.entry(column).and_modify(|prior| {
            if *prior != token { *prior = None; }
        }).or_insert(token);
    };
    let membership = source.relation_targets(table, "column_headers", false)
        .map(|targets| targets.iter().filter_map(Value::as_str).collect::<HashSet<_>>());
    let mut origins = HashMap::new();
    let mut origin = |token: &'a str| *origins.entry(token).or_insert_with(|| {
        let owner = source.aliases.get(token).and_then(|&id| source.table_owner(id, table));
        (owner != Some(false), header_column(source, token))
    });

    // Resolve conflicting positions before publishing either claim. A
    // misplaced header must not displace a different, corroborated heading.
    let mut disputed = HashSet::new();
    for (id, column) in cells {
        if let Some(targets) = source.relation_targets(id, "column_headers", false) {
            match targets {
                [] => {}
                [header] => {
                    let Some(token) = header.as_str() else {
                        record(column, None);
                        continue;
                    };
                    let (owned, position) = origin(token);
                    if !owned || position.is_some_and(|index| index != column) {
                        disputed.insert(token);
                        record(column, None);
                    } else {
                        let member = membership.as_ref().is_none_or(|members| members.contains(token));
                        record(column, member.then_some(token));
                    }
                }
                _ => record(column, None),
            }
        }
    }
    for token in membership.into_iter().flatten() {
        if let (true, Some(index)) = origin(token) {
            if !disputed.contains(token) { record(index, Some(token)); }
        }
    }
    headers
}

/// Only attach a public number when the header is a captured member of the
/// same table. A label from a different projection remains text only.
fn captured_header(source: &Source<'_>, table: NodeId, token: &str) -> Option<TableHeading> {
    let reference = *source.aliases.get(token)?;
    let scope = source.scope(table)?;
    source.projected(reference)?;
    if reference == table || matches!(role(source.node(reference)?), "cell" | "row") { return None; }
    let mut id = reference;
    while id != table {
        if source.scope(id) != Some(scope) { return None; }
        let parent = source.node(id)?.parent?;
        if !source.member(id, parent)
            || parent != table && matches!(role(source.node(parent)?), "row" | "cell" | "table" | "grid" | "outline")
        {
            return None;
        }
        id = parent;
    }
    let (label_source, label) = viewport::header_text(source, reference)?;
    Some(TableHeading { reference, label_source, label })
}

pub(super) fn flat_records(
    source: &Source<'_>,
    owner: NodeId,
    records: &crate::geometric::Block,
) -> Option<FlatRecords> {
    let mut columns = vec![None; records.columns.len()];
    let mut cells = Vec::new();
    for &row in &records.children {
        let row = source.interface.block(row)?;
        for (&key, &slot) in row.children.iter().zip(&row.column_slots) {
            let id = source.interface.block(key)?.primary_ref?;
            let range = source.node(id)?.field("columnRange")?;
            let column = nonnegative(range.get("location"))?;
            *columns.get_mut(slot?)? = Some(column);
            if number_equal(range.get("length"), 1) { cells.push((id, column)); }
        }
    }
    let declared = reported_column_headers(source, owner, cells);
    let headings = columns.into_iter().map(|column| {
        captured_header(source, owner, declared.get(&column?)?.as_ref()?)
    }).collect();
    let row_count = source.count(owner, "row_count");
    Some(FlatRecords { owner, headings, row_count, visible: viewport::reported(source, owner) })
}

pub(super) fn columns(plan: &mut TablePlan, source: &Source<'_>) {
    let indices: BTreeSet<_> = plan
        .rows
        .iter()
        .flat_map(|row| row.cells.iter().map(|cell| cell.column))
        .collect();
    let declared = reported_column_headers(source, plan.reference, plan.rows.iter().flat_map(|row| &row.cells)
        .filter(|cell| cell.column_span == 1).map(|cell| (cell.reference, cell.column)));
    if plan.layout == "table" && !declared.is_empty() {
        let mut headings: Vec<_> = indices.iter().map(|index| {
            captured_header(source, plan.reference, declared.get(index)?.as_ref()?)
        }).collect();
        let consumed: HashSet<_> = plan.consumed_refs.iter().copied().collect();
        for heading in &mut headings {
            if heading.as_ref().is_some_and(|h| consumed.contains(&h.reference) || consumed.contains(&h.label_source)) {
                *heading = None;
            }
        }
        if headings.iter().any(Option::is_some) { plan.headings = headings; }
    }
    let mut labels = Vec::new();
    for (slot, &index) in indices.iter().enumerate() {
        let mut names = plan
            .columns
            .iter()
            .filter(|column| column.index == index)
            .filter_map(|column| {
                let name = text(source.native_node(column.reference)?, "name")
                    .filter(|name| !name.is_empty())?;
                source.clean(column.reference, &["name"]).then_some(name)
            });
        let name = names
            .next()
            .filter(|_| names.next().is_none())
            .map(str::to_owned);
        let label = match declared.get(&index) {
            Some(token) => {
                // A header in another projection retains its own public reference
                // there. An overlapping button cannot borrow that reference here.
                if let Some(heading) = plan.headings.get_mut(slot) {
                    if heading.as_ref().and_then(|h| source.original_tokens.get(&h.reference)) != token.as_ref() {
                        *heading = None;
                    }
                }
                token.and_then(|token| {
                    if source.overlapping_token(token, &["name"], false) { return None; }
                    let name = text(source.original_node(token)?, "name")?;
                    (!name.trim().is_empty() && !name.contains(['\n', '\r'])).then(|| name.to_owned())
                })
            }
            None => name,
        };
        labels.push(label);
    }
    plan.column_indices = indices.into_iter().collect();
    plan.column_labels = labels;
}

pub(super) fn share_prefixes(plan: &mut TablePlan, atoms: &AtomPlan) {
    // Validate the compact spelling of missing rows against all actual
    // state and command exceptions. The structural plan keeps every row.
    plan.unread_row_indices.retain(|id, _| {
        atoms.atoms.get(id).is_some_and(|atom| {
            matches!(atom.slots.as_slice(), [slot] if slot.key == "index")
                && atom.states.is_empty() && atom.actions.is_empty() && !atom.actions_unavailable
                && !atom.coverage.unexpanded_menu && atom.declarations.is_empty()
        })
    });
    let indices = &plan.column_indices;
    if plan.columns_described_locally() {
        plan.column_prefixes.resize_with(indices.len(), || None);
        return;
    }
    // A changing property in a spanning outline belongs to its target.
    // Moving a common state into the header would leave the exceptional
    // cell unchanged in a diff and rewrite every unaffected sibling.
    let share_states = plan.leading_refs.is_empty();
    let share_row_state = |state: &str| share_states && crate::render::atoms::shared_state(state);
    let share_column_properties = share_states && plan.layout == "table" && indices.len() > 1;
    let mut prefixes = Vec::new();
    for (position, &index) in indices.iter().enumerate() {
        let cells: Vec<_> = plan
            .rows
            .iter()
            .filter_map(|row| row.column(index))
            .collect();
        let prefix = if cells.len() == plan.rows.len()
            && cells
                .iter()
                .all(|cell| cell.row_span == 1 && cell.column_span == 1)
        {
            shared_prefix(
                atoms,
                cells.iter().map(|cell| cell.reference).collect(),
                &["columnRange", "name", "inputState"],
                |state| share_row_state(state) || share_column_properties && CELL_PROPERTIES.contains(&state),
                plan.headings.get(position).and_then(|h| h.as_ref()).filter(|_| share_column_properties)
                    .map(|h| h.label.as_str()),
            )
        } else {
            None
        };
        prefixes.push(prefix);
    }
    plan.column_prefixes = prefixes;
    plan.row_prefix = shared_prefix(
        atoms,
        plan.rows.iter().map(|row| row.reference).collect(),
        &["disclosureLevel"],
        share_row_state,
        None,
    );
    if plan.layout != "outline" { return; }
    let deferred: HashSet<_> = plan.detail_fields
        .iter()
        .map(|item| (item.reference, item.key))
        .collect();
    for prefix in std::iter::once(&mut plan.row_prefix)
        .chain(&mut plan.column_prefixes)
        .flatten()
    {
        prefix.slots.retain(|slot| {
            !prefix
                .member_refs
                .iter()
                .all(|id| deferred.contains(&(*id, slot.key.as_str())))
        });
        let keys: Vec<_> = prefix.slots.iter().map(|slot| slot.key.clone()).collect();
        for member in &mut prefix.members {
            member.slot_keys.clone_from(&keys);
        }
    }
}

fn number(value: usize) -> Value {
    i64::try_from(value)
        .map(Value::Int)
        .unwrap_or_else(|_| Value::BigInt(value.to_string()))
}

// Only exact, local, separately recoverable facts may be represented by
// a row header. Store their identity, never a copy of the formatted slot.
fn detail_field(
    source: &Source<'_>, reference: NodeId, key: &'static str, value: &Value,
) -> Option<CollectionDetailField> {
    let node = source.projected(reference)?;
    if key == "disclosureLevel" && node.field(key) == node.field("outlineDepth") { return None; }
    if !typed_equal(node.field(key)?, value) { return None; }
    if let Some((_, provenance)) = node.provenance.iter().find(|(field, _)| field == key) {
        if provenance.parts.is_empty() || provenance.parts.iter().any(|part| {
            part.facts.is_empty() || !typed_equal(&part.value, value)
                || part.facts.iter().any(|fact| fact.source != reference || fact.attribute != key)
        }) { return None; }
    } else {
        let (_, original) = node.native_fields.iter().find(|(field, _)| field == key)?;
        if !typed_equal(original, value) { return None; }
    }
    Some(CollectionDetailField { reference, key })
}

pub(super) fn defer_matching_row_extents(plan: &mut TablePlan, source: &Source<'_>) {
    for row in &plan.rows {
        let Some(index) = row.displayed_index().filter(|index| {
            match source.projected(row.reference).and_then(|node| node.field("index")) {
                Some(value) => row.index.is_some() && number_equal(Some(value), *index),
                None => row.index.is_none(),
            }
        }) else { continue };
        for cell in row.cells.iter().filter(|cell| cell.row == index && cell.row_span == 1) {
            let Some(range) = source.projected(cell.reference).and_then(|node| node.field("rowRange"))
                else { continue };
            if range.as_map().is_some_and(|values| values.len() == 2)
                && number_equal(range.get("location"), index) && number_equal(range.get("length"), 1)
            {
                plan.detail_fields.extend(detail_field(source, cell.reference, "rowRange", range));
            }
        }
    }
}

fn outline_levels(plan: &mut TablePlan, source: &Source<'_>) -> Vec<Option<(usize, CollectionDetailField)>> {
    let mut levels: Vec<_> = plan.rows.iter().map(|row| {
        let level = row.outline_level?;
        let field = detail_field(source, row.reference, "disclosureLevel", &number(level))?;
        Some((level, field))
    }).collect();
    let same_level = |left: &Option<(usize, CollectionDetailField)>, right: &Option<(usize, CollectionDetailField)>| {
        matches!((left, right), (Some((left, _)), Some((right, _))) if left == right)
    };
    if levels.first().is_some_and(|first| levels.iter().all(|candidate| same_level(first, candidate))) {
        return levels;
    }
    // A missing level or an unconfirmed source ends the current run.
    let mut start = 0;
    for run in levels.chunk_by_mut(same_level) {
        let end = start + run.len();
        match run {
            [only] => *only = None,
            [Some((level, _)), ..] => plan.outline_level_runs.push(OutlineLevelRun { rows: start..end, level: *level }),
            _ => {}
        }
        start = end;
    }
    levels
}

pub(super) fn select_outline_layout(plan: &mut TablePlan, source: &Source<'_>) {
    if plan.kind != "outline" || plan.layout != "table" || !plan.has_complete_outline_records() || plan.column_indices != [0]
        || !matches!(plan.column_count, None | Some(1)) || plan.rows.iter().any(|row| {
            !matches!(row.cells.as_slice(), [cell] if cell.row_span == 1 && cell.column_span == 1)
        }) { return; }
    let levels = outline_levels(plan, source);
    let mut fields = Vec::new();
    for (row, level) in plan.rows.iter().zip(levels) {
        if let Some(index) = row.index {
            fields.extend(detail_field(source, row.reference, "index", &number(index)));
        }
        fields.extend(level.map(|(_, field)| field));
        let cell = &row.cells[0];
        for (key, location, length) in [
            ("rowRange", cell.row, cell.row_span),
            ("columnRange", cell.column, cell.column_span),
        ] {
            let Some(range) = source.projected(cell.reference).and_then(|node| node.field(key))
            else {
                continue;
            };
            if range.as_map().is_some_and(|map| map.len() == 2)
                && number_equal(range.get("location"), location)
                && number_equal(range.get("length"), length)
            {
                fields.extend(detail_field(source, cell.reference, key, range));
            }
        }
    }
    if fields.is_empty() {
        return;
    }
    plan.layout = "outline";
    plan.detail_fields = fields;
}
