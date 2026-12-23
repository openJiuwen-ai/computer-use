// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Resolve public field destinations on the original objects. The ordered
//! request contains indices, static descriptors and source IDs only. It
//! neither formats values nor constructs atoms, slots or copied fact lists.

use std::{
    collections::{HashMap, HashSet},
    ops::Range,
};

use crate::{
    content::{DisplayDemand, MemberMode},
    delivery_budget::DeliveryBudget,
    numbering::NodeId,
    projection::{FactKey, Projection, ProjectionNode},
    render::lines::{
        binary_value, capabilities, carries_value, deferred_operations, embedded, has_display_value, owns_text_value,
        role, standard_click, text_items, value_label, Fields, CONVENTIONAL, TEXT_ROLES,
    },
    value::Value,
};

use super::{
    finalize::{self, UrlPlan},
    AtomFinalizeOptions, AtomOptions, Format, Placement, Result, TextError,
};

type Key = &'static str;

#[derive(Clone, Copy)]
pub(super) enum Payload {
    Native,
    Text(Key),
    Popup(Key),
    Reference,
    ErrorTargets,
    Capability,
    DeferredOperation,
}

#[derive(Clone, Copy)]
pub(super) struct Field {
    pub(super) key: Key,
    pub(super) label: Option<Key>,
    pub(super) payload: Payload,
    pub(super) format: Format,
    pub(super) placement: Placement,
    pub(super) protection: Option<Key>,
}

impl Field {
    pub(super) fn text<'a>(&self, node: &'a ProjectionNode) -> Option<&'a str> {
        match self.payload {
            Payload::Native => node.text(self.key),
            Payload::Text(value) => Some(value),
            _ => None,
        }
    }
}

#[derive(Clone, Copy)]
pub(super) enum Choice {
    Show(Field),
    Equivalent { key: Key, slot: Key, target: Option<NodeId> },
    Details { key: Key, collection: bool },
    SelectionSummary,
    SharedStatus,
}

pub(super) struct Subject {
    pub(super) id: NodeId,
    pub(super) parent: Option<NodeId>,
    pub(super) choices: Range<usize>,
    pub(super) show_value: bool,
}

pub(crate) struct Selection {
    pub(super) subjects: Vec<Subject>,
    pub(super) choices: Vec<Choice>,
    pub(super) demand: DisplayDemand,
    pub(super) urls: UrlPlan,
}

struct Selector<'a> {
    node: &'a ProjectionNode,
    options: &'a AtomOptions<'a>,
    demand: &'a DisplayDemand,
    items: &'a mut Vec<Choice>,
    start: usize,
}

impl Selector<'_> {
    fn defer(&mut self, key: Key) -> bool {
        if self.options.captured_details
            && self
                .options
                .deferred
                .is_some_and(|fields| fields.contains(&FactKey { source: self.node.id, attribute: key.to_owned() }))
        {
            self.defer_known(key);
            true
        } else {
            false
        }
    }

    fn defer_known(&mut self, key: Key) {
        self.items.push(Choice::Details { key, collection: false });
    }

    fn equivalent(&mut self, key: Key, slot: Key, target: Option<NodeId>) {
        self.items.push(Choice::Equivalent { key, slot, target });
    }

    fn add(
        &mut self,
        key: Key,
        label: Option<Key>,
        payload: Payload,
        format: Format,
        placement: Placement,
        protection: Option<Key>,
    ) {
        self.items.push(Choice::Show(Field { key, label, payload, format, placement, protection }));
    }

    fn ordinary(&mut self, key: Key, label: Key, format: Format, protection: Option<Key>) {
        if self.node.field(key).is_none() {
            return;
        }
        if self.demand.collection_details.contains(&(self.node.id, key)) {
            self.items.push(Choice::Details { key, collection: true });
        } else {
            self.add(key, Some(label), Payload::Native, format, Placement::Inline, protection);
        }
    }

    fn nonempty(&mut self, key: Key, label: Key) {
        if self.node.text(key).is_some_and(|value| !value.is_empty()) {
            self.ordinary(key, label, Format::Text, None);
        }
    }

    fn displayed(&self) -> impl Iterator<Item = Field> + '_ {
        self.items[self.start..].iter().filter_map(|item| match item {
            Choice::Show(field) => Some(*field),
            _ => None,
        })
    }
}

// A combo box or a row can disclose one thing and open a menu for
// another. Only combine reports describing the same popup control.
fn popup_state(node: &ProjectionNode) -> Option<Key> {
    if !matches!(role(node), "popUpButton" | "menuButton")
        || !node.flag("hasPopup") || node.field("expansionReport").is_some()
    {
        return None;
    }
    let state = node.disclosure_state()?;
    let open = state == "expanded";
    (matches!(state, "expanded" | "collapsed") && ["disclosing", "expanded"].into_iter()
        .filter_map(|key| node.field(key)).all(|v| v.as_bool() == Some(open))).then_some(state)
}

fn select_fields(
    projection: &Projection,
    node: &ProjectionNode,
    parent: Option<&ProjectionNode>,
    options: &AtomOptions<'_>,
    demand: &DisplayDemand,
    items: &mut Vec<Choice>,
    in_collection: bool,
) -> Result<Subject> {
    use Format::{Literal, Number, References, Selection, Span, Text, Unavailable};
    use Placement::{Block, Caption, Inline as InLine};

    let start = items.len();
    let mut builder = Selector { node, options, demand, items, start };
    let raw_role = role(node);
    let focused = options.focused == Some(node.id);
    let native = &node.native_fields;
    let show_value = carries_value(native)
        || focused && node.field("value").is_some()
        || has_display_value(native)
            && node.field("value") != node.field("name")
            && node.field("value") != node.field("description");
    let toggle = binary_value(node);

    if node.text("name").is_some_and(|name| !name.is_empty()) {
        if demand.part_content.contains_key(&node.id) {
            builder.defer_known("name");
        } else {
            builder.add("name", None, Payload::Native, Text, Caption, None);
        }
    }
    for (key, label) in [
        ("readOnly", "Value read-only"),
        ("textReadOnly", "Text read-only"),
        ("rangeReadOnly", "Range read-only"),
        ("unsaved", "Unsaved"),
        ("invalid", "Invalid"),
    ] {
        if let Some(value) = node.field(key).filter(|value| **value != Value::Bool(true)) {
            if *value == Value::Bool(false) && options.captured_details {
                builder.defer_known(key);
            } else {
                builder.ordinary(key, label, Literal, Some("state"));
            }
        }
    }
    if node.field("errorRelations").is_some() {
        let relations = node.seq("errorRelations");
        let mut empty = true;
        let mut plain = true;
        for relation in relations {
            let refs = relation.seq("targets");
            let positions = relation.seq("positions");
            plain &= relation.text("state") == Some("complete")
                && relation.text("certainty") == Some("confirmed")
                && relation.text("enumeration").unwrap_or("enumerated") == "enumerated"
                && relation.num("offset").unwrap_or(0) == 0
                && relation.num("total").unwrap_or(refs.len() as i64) == refs.len() as i64
                && (relation.value("positions").is_none()
                    || positions.len() == refs.len()
                        && positions.iter().enumerate().all(|(index, value)| value.as_i64() == Some(index as i64)));
            empty &= refs.is_empty();
        }
        if !plain {
            builder.ordinary("errorRelations", "Error relation (unresolved)", Literal, Some("state"));
        } else if empty && options.captured_details {
            builder.defer_known("errorRelations");
        } else {
            builder.add("errorRelations", Some("Error"), Payload::ErrorTargets, References, InLine, Some("state"));
        }
    }
    builder.nonempty("spatialPosition", "Position");
    if demand.labelled_in_context.contains(&node.id) {
        builder.equivalent("visualLabelRef", "field-label-context", Some(node.id));
    } else if node.text("visualLabelRef").is_some_and(|value| !value.is_empty()) {
        builder.add("visualLabelRef", Some("Visual label"), Payload::Reference, References, InLine, None);
    }
    for (key, label) in [("rowRange", "Row"), ("columnRange", "Column")] {
        builder.ordinary(key, label, Span, None);
    }
    for (key, label) in [
        ("rowCount", "Table rows"),
        ("columnCount", "Table columns"),
        ("selectedChildCount", "Selected children"),
        ("index", "Index (0-based)"),
    ] {
        if key == "index" && node.field(key).is_some() && options.compact && options.captured_details && !in_collection
        {
            builder.defer_known(key);
        } else {
            builder.ordinary(key, label, Number, None);
        }
    }
    for (key, label) in deferred_operations(node) {
        builder.add(key, Some(label), Payload::DeferredOperation, Text, InLine, None);
    }
    if node.text("editorOwnerRef").is_some_and(|value| !value.is_empty()) {
        builder.add("editorOwnerRef", Some("Editor for"), Payload::Reference, References, InLine, None);
    }
    if node.field("disclosureLevel") != node.field("outlineDepth") {
        builder.ordinary("disclosureLevel", "Outline level", Number, None);
    }
    if node.text("disclosedBy").is_some_and(|value| !value.is_empty()) {
        builder.add("disclosedBy", Some("Parent row"), Payload::Reference, References, InLine, None);
    }
    if node.flag("incompleteDisclosureRelation") {
        builder.add(
            "incompleteDisclosureRelation",
            Some("Parent row"),
            Payload::Text("outside this observation or unavailable"),
            Text,
            InLine,
            None,
        );
    }
    builder.nonempty("placeholder", "Placeholder");
    builder.nonempty("windowRelativeBounds", "Window bounds (x, y, w, h in points)");
    let caps = capabilities(node);
    if let Some(caps) = caps
        .filter(|caps| !caps.flag("observationOnly") && !node.false_flag("enabled") && node.seq("blockedBy").is_empty())
    {
        let standard = if options.compact { standard_click(node) } else { CONVENTIONAL.contains(&raw_role) };
        if caps.text("click") == Some("unavailable") && (standard || node.flag("selectable")) {
            builder.add("clickState", Some("Click"), Payload::Capability, Text, InLine, None);
        }
        if TEXT_ROLES.contains(&raw_role)
            && caps.text("typeText") == Some("unavailable")
            && caps.text("replaceText") != Some("available")
        {
            builder.add("inputState", Some("Input"), Payload::Capability, Text, InLine, None);
        }
    }
    if focused && node.false_flag("focused") {
        builder.ordinary("focused", "Focus flag", Literal, Some("focus"));
    }
    if let Some(description) = node.text("description").filter(|value| !value.is_empty()) {
        if Some(description) == node.text("name") {
            builder.equivalent("description", "name", None);
        } else if !builder.defer("description") {
            builder.nonempty("description", "Description");
        }
    }
    for (attribute, label, format) in [
        ("rangeMinimum", "Minimum", Number),
        ("rangeMaximum", "Maximum", Number),
        ("rangeSmallStep", "Small step", Number),
        ("rangeLargeStep", "Large step", Number),
        ("rangeAllowedValues", "Allowed values", Literal),
        ("hasPopup", "Has popup", Literal),
        ("protected", "Protected", Literal),
        ("offscreen", "Offscreen", Literal),
        ("canSelectMultiple", "Multiple selection", Literal),
        ("selectionRequired", "Selection required", Literal),
    ] {
        if attribute == "hasPopup" && options.compact && options.captured_details {
            if let Some(state) = popup_state(node) {
                builder.add(attribute, Some("Popup"), Payload::Popup(state), Text, InLine, Some("state"));
                continue;
            }
        }
        let inactive_step = matches!(attribute, "rangeSmallStep" | "rangeLargeStep")
            && options.compact && options.captured_details && demand.fixed_ranges.contains(&node.id)
            && node.field(attribute).is_some();
        if inactive_step || options.windows_compact
            && matches!(attribute, "protected" | "offscreen")
            && node.field(attribute) == Some(&Value::Bool(false))
        {
            builder.defer_known(attribute);
        } else {
            builder.ordinary(attribute, label, format, Some("state"));
        }
    }
    builder.ordinary("itemStatus", "Item status", Text, Some("state"));
    // A folded caption is still a distinct source of known-empty status.
    // Both the local slot and a later declaration must enumerate its number.
    if node.text("itemStatus") == Some("") {
        builder.items.push(Choice::SharedStatus);
    }
    builder.nonempty("fullDescription", "Full description");
    let detail_value = builder.defer("value");
    for (attribute, label) in [("valueDescription", "Value description"), ("rangeDescription", "Range description")] {
        if node.field(attribute).is_some()
            && !node.shared_description_destinations.iter().any(|(name, _)| name == attribute)
            && !builder.defer(attribute)
        {
            if !detail_value && show_value && toggle.is_none() && demand.literal_descriptions.contains(&(node.id, attribute)) {
                builder.equivalent(attribute, "value", None);
            } else {
                builder.ordinary(attribute, label, Text, None);
            }
        }
    }
    builder.nonempty("localizedLandmarkType", "Landmark");

    // A matching title cannot convey the value's independent coverage or continuation.
    let caption = builder
        .displayed()
        .find_map(|slot| {
            (matches!(slot.key, "name" | "description") && node.field(slot.key) == node.field("value"))
                .then_some(slot.key)
        })
        .filter(|_| node.field("_partialTextValues").and_then(|fields| fields.get("value")).is_none());
    let mut value_destination = None;
    if !detail_value && (show_value || node.field("value").is_some() && caption.is_none()) {
        let value = node.field("value").unwrap_or(&Value::Null);
        let absent = toggle.is_none() && *value == Value::Null;
        let natural = options.compact
            && raw_role == "staticText"
            && node.text("name").is_none_or(str::is_empty)
            && node.text("description").is_none_or(str::is_empty)
            && !absent
            && !owns_text_value(node);
        let input = TEXT_ROLES.contains(&raw_role)
            || caps.is_some_and(|caps| {
                caps.text("typeText") == Some("available") || caps.text("replaceText") == Some("available")
            });
        let label = if natural { None } else { Some(value_label(projection, node)?) };
        let format = if absent { Unavailable } else { Text };
        let placement = if toggle.is_none() && value.as_str().is_some_and(|value| value.contains(['\n', '\r'])) {
            Block
        } else {
            InLine
        };
        let source = toggle.map_or(Payload::Native, Payload::Text);
        builder.add("value", label, source, format, placement, input.then_some("input"));
        value_destination = Some("value");
    } else if let Some(caption) = caption.filter(|_| !detail_value) {
        builder.equivalent("value", caption, None);
        value_destination = Some(caption);
    }
    if !node.seq("labelTargets").is_empty() {
        builder.ordinary("labelTargets", "Labels for", References, None);
    }
    if node.flag("incompleteLabelRelation") {
        builder.add(
            "incompleteLabelRelation",
            Some("Label relation"),
            Payload::Text("partly outside this observation or unavailable"),
            Text,
            InLine,
            None,
        );
    }
    if node.field("selectionRange").is_some_and(|selection| {
        !options.compact
            || selection.num("location") != Some(0)
            || selection.num("length") != Some(0)
            || TEXT_ROLES.contains(&raw_role)
            || raw_role == "document"
            || caps.is_some_and(|caps| {
                caps.text("typeText") == Some("available") || caps.text("replaceText") == Some("available")
            })
    }) {
        if options.compact && options.summarized_selection.is_some_and(|refs| refs.contains(&node.id)) {
            builder.items.push(Choice::SelectionSummary);
        } else {
            builder.add("selectionRange", Some("Selection"), Payload::Native, Selection, InLine, Some("selection"));
        }
    }
    builder.ordinary("shortcut", "Shortcut", Text, None);
    if let Some(value) = node.text("menuMark") {
        builder.add(
            "menuMark",
            Some("Mark"),
            if value.is_empty() { Payload::Text("<none>") } else { Payload::Native },
            Text,
            InLine,
            None,
        );
    }
    if node.text("selectedText").is_some() && !builder.defer("selectedText") {
        builder.ordinary("selectedText", "Selected text", Text, Some("selection"));
    }
    for (key, label) in [("help", "Help"), ("url", "URL")] {
        let Some(value) = node.text(key).filter(|value| !value.is_empty()) else {
            continue;
        };
        let same = builder.displayed().find_map(|slot| {
            let legal = matches!(slot.key, "name" | "description" | "value") || key == "url" && slot.key == "help";
            (legal && slot.text(node) == Some(value)).then_some(slot.key)
        });
        if let Some(slot) = same {
            builder.equivalent(key, slot, None);
        } else {
            builder.ordinary(key, label, Text, None);
        }
    }
    builder.ordinary("documentUrl", "Document", Text, None);
    builder.ordinary("documentReports", "Document reports (unresolved)", Literal, None);
    if node.text("identifier").is_some_and(|value| !value.is_empty()) {
        if options.compact && options.captured_details {
            builder.defer_known("identifier");
        } else {
            builder.ordinary("identifier", "ID", Text, None);
        }
    }
    if !node.seq("blockedBy").is_empty() {
        if let Some(parent) = parent.filter(|parent| node.seq("blockedBy") == parent.seq("blockedBy")) {
            builder.equivalent("blockedBy", "blockedBy", Some(parent.id));
        } else {
            builder.ordinary("blockedBy", "Blocked by", References, Some("blocked"));
        }
    }
    for (attribute, label) in
        [("documentText", "Document text"), ("controlValue", "Control value"), ("rangeValue", "Range value")]
    {
        if let Some(value) = node.text(attribute) {
            let numeric = text_items(node.seq("_numericValueAliases"))?.contains(&attribute);
            let complete = text_items(node.seq("_completeTextValues"))?;
            if let Some(destination) = value_destination.filter(|_| {
                node.field(attribute) == node.field("value")
                    && (numeric && show_value || complete.contains(&attribute) && complete.contains(&"value"))
            }) {
                builder.equivalent(attribute, destination, None);
            } else {
                let placement = if value.contains(['\r', '\n']) { Block } else { InLine };
                builder.add(attribute, Some(label), Payload::Native, Text, placement, None);
            }
        }
    }
    Ok(Subject { id: node.id, parent: parent.map(|node| node.id), choices: start..items.len(), show_value })
}

// Propagate collection membership once as we descend. Looking up the
// entire parent chain for every Index field is quadratic on deep outlines.
fn collection(node: &ProjectionNode) -> bool {
    let fields = &node.native_fields;
    matches!(
        role(fields),
        "list" | "outline" | "table" | "row" | "cell" | "column" | "menu" | "menuBar" | "menuItem" | "menuBarItem"
    ) || ["rowRange", "columnRange", "rowCount", "columnCount", "disclosureLevel", "disclosedBy"]
        .iter()
        .any(|key| fields.value(key).is_some())
}

/// Sharing a wrapper's name keeps its ID and commands. Redirect equivalent
/// uses of the exact same caption as well (e.g. a matching description).
fn share_title(
    projection: &Projection,
    subject: &Subject,
    items: &mut [Choice],
    attribute: Key,
    target: NodeId,
    options: &AtomOptions<'_>,
    context: &AtomFinalizeOptions<'_>,
) {
    let (Some(wrapper), Some(control)) = (projection.node(subject.id), projection.node(target))
    else {
        return;
    };
    for (node, key) in [(wrapper, attribute), (control, "name")] {
        let Some(name) = node.text(key).filter(|name| !name.is_empty()) else { return };
        if options.compact && options.captured_details && embedded(name).is_some()
            || context.disclosure.is_some_and(|plan| plan.get(node.id, key).is_some())
        {
            return;
        }
    }
    for item in &mut items[subject.choices.clone()] {
        match *item {
            Choice::Show(Field { key, .. }) if key == attribute => {
                *item = Choice::Equivalent { key, slot: "name", target: Some(target) };
            }
            Choice::Equivalent { key, slot, target: None } if slot == attribute => {
                *item = Choice::Equivalent { key, slot: "name", target: Some(target) };
            }
            _ => {}
        }
    }
}

/// A long title borrowed verbatim by multiple controls is still independently
/// visible on its label, including the target list. Keep short titles local.
/// A partial observation, local caption or another source invalidates sharing.
fn shared_label(
    projection: &Projection,
    node: &ProjectionNode,
    demand: &DisplayDemand,
    context: &AtomFinalizeOptions<'_>,
) -> Option<NodeId> {
    let [id] = projection.sources.labels.by_target.get(&node.id)?.as_slice() else { return None };
    if !context.public_api || !context.compact || !context.share_descriptions || context.subtree
        || projection.sources.labels.by_label.get(id)?.len() < 2
        || !demand.full(*id) || !context.interface?.ref_locations.contains_key(id)
        || node.native_fields.text("name").is_some_and(|value| !value.is_empty())
    {
        return None;
    }
    let label = projection.node(*id)?;
    let title = label.text("name")?;
    if node.text("titleRef")? != label.reference || role(label) != "staticText"
        || title.chars().nth(crate::render::NOTE_WIDTH).is_none()
        || label.native_fields.text("name")? != title || node.text("name")? != title
        || label.flag("incompleteLabelRelation") || node.flag("incompleteLabelRelation")
        || projection.anchor(*id)?.region != projection.anchor(node.id)?.region
        || node.field("blockedBy") != label.field("blockedBy")
        || !finalize::complete_field(projection, *id, "name", context.evidence)
        || embedded(title).is_some()
        || context.disclosure.is_some_and(|plan| plan.get(*id, "name").is_some() || plan.get(node.id, "name").is_some())
    {
        return None;
    }
    let mut names = node.text_sources.iter().filter(|part| part.field == "name");
    let part = names.next()?;
    (part.fact.source == *id && part.fact.attribute == "name" && names.next().is_none()).then_some(*id)
}

pub(crate) fn select(
    projection: &Projection,
    options: &AtomOptions<'_>,
    mut demand: DisplayDemand,
    context: &AtomFinalizeOptions<'_>,
    budget: &mut DeliveryBudget<'_>,
) -> Result<Selection> {
    let mut wrappers = HashMap::new();
    if context.compact && context.public_api && context.share_descriptions && !context.subtree {
        if let Some(interface) = context.interface.filter(|interface| interface.enabled) {
            for id in interface.active_ids() {
                let block = interface.block(id).ok_or(TextError::Invalid("compound block"))?;
                if let Some(target) = block.field_target_ref.filter(|id| {
                    block.layout == "compound-control" && demand.full(*id) && interface.ref_locations.contains_key(id)
                }) {
                    if let Some(wrapper) = projection.node(target).and_then(|node| node.parent) {
                        wrappers.insert(wrapper, target);
                    }
                }
            }
        }
    }

    let count = context.interface.map_or(projection.roots.len(), |p| p.target_refs.len());
    let mut subjects = Vec::with_capacity(count);
    let mut choices = Vec::with_capacity(count);
    let mut candidates = Vec::new();
    let mut seen = HashSet::with_capacity(count);
    let mut pending: Vec<_> = projection.roots.iter().rev().map(|root| (*root, None, false)).collect();
    while let Some((id, parent, ancestor_collection)) = pending.pop() {
        budget.step()?;
        let node = projection.node(id).ok_or(TextError::Invalid("display target"))?;
        if !seen.insert(id) {
            return Err(TextError::Invalid("duplicate display target"));
        }
        if !demand.full(id) {
            if !node.children.is_empty() {
                let owner = demand.inline[&id];
                if owner.mode != MemberMode::Template || !node.children.iter().all(|child| {
                    demand.inline.get(child).is_some_and(|source| source.owner == owner.owner)
                }) {
                    return Err(TextError::Invalid("unaccounted children of an inline source"));
                }
                pending.extend(node.children.iter().rev().map(|id| (*id, Some(node), ancestor_collection)));
            }
            continue;
        }
        let in_collection = ancestor_collection || collection(node);
        let mut subject = select_fields(projection, node, parent, options, &demand, &mut choices, in_collection)?;
        if let Some((attribute, target)) = demand.fitted.get(&id).and_then(|item| item.shared_field()) {
            share_title(projection, &subject, &mut choices, attribute, target, options, context);
        } else if let Some(&target) = wrappers.get(&id) {
            if context.evidence.is_some_and(|e| projection.node(target).is_some_and(|child| {
                projection.wrapper_title(node, child, e)
            })) {
                share_title(projection, &subject, &mut choices, "name", target, options, context);
            }
        } else if let Some(label) = shared_label(projection, node, &demand, context) {
            let fields = &mut choices[subject.choices.clone()];
            if !fields.iter().any(|item| matches!(item, Choice::Equivalent { slot: "name", .. })) {
                if let Some(item) = fields.iter_mut().find(|item| matches!(item, Choice::Show(Field { key: "name", .. }))) {
                    *item = Choice::Show(Field {
                        key: "titleRef", label: Some("Labeled by"), payload: Payload::Reference,
                        format: Format::References, placement: Placement::Inline, protection: None,
                    });
                    choices.push(Choice::Equivalent { key: "name", slot: "name", target: Some(label) });
                    subject.choices.end = choices.len();
                }
            }
        }
        if options.compact
            && choices[subject.choices.clone()]
                .iter()
                .any(|choice| matches!(choice, Choice::Show(Field { key: "url", .. })))
        {
            candidates.push(id);
        }
        subjects.push(subject);
        pending.extend(node.children.iter().rev().map(|id| (*id, Some(node), in_collection)));
    }
    let urls = if candidates.is_empty() {
        UrlPlan::default()
    } else {
        let plan = finalize::select_urls(projection, context, options, &subjects, &choices, &candidates)?;
        if !plan.selected.is_empty() {
            let deferred: HashSet<_> = plan.selected.iter().copied().collect();
            for item in &subjects {
                if !deferred.contains(&item.id) {
                    continue;
                }
                for choice in &mut choices[item.choices.clone()] {
                    if matches!(choice, Choice::Show(Field { key: "url", .. })) {
                        *choice = Choice::Details { key: "url", collection: false };
                    }
                }
            }
        }
        projection.work.count(projection.root, "deferred_urls", plan.selected.len());
        plan
    };
    if projection.work.enabled() {
        let local = subjects.iter().flat_map(|item| {
            let owner = item.id;
            std::iter::once((owner, owner, None)).chain(choices[item.choices.clone()].iter().filter_map(
                move |choice| match choice {
                    Choice::Show(field) => Some((owner, owner, Some(field.key))),
                    _ => None,
                },
            ))
        });
        let inline = projection.source_order.iter().filter_map(|id| {
            let source = demand.inline.get(id)?;
            (source.mode == MemberMode::DisplayText).then_some((source.owner, *id, Some("field-display")))
        });
        demand.audit = projection.work.selection(projection.root, local.chain(inline));
    }
    Ok(Selection { subjects, choices, demand, urls })
}
