// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Atomic source-backed fields selected before geometric layout or text generation.

use std::collections::{HashMap, HashSet};

use super::super::geometric::{AtomLayoutEvidence, AtomSlot as LayoutSlot};
use super::super::numbering::NodeId;
use super::super::projection::{FactKey, Projection, ProjectionNode};
use super::super::value::Value;
use super::lines::{
    capabilities, defer_compact_action, deferred_operations, embedded, reference_set, role, role_selection,
    secondary_actions, standard_click, state_labels, text_items, value_label, Fields,
};
use super::text::{json, JsonFormat};
use super::{field as scalar_field, quoted, RenderedNode, TextError};

mod finalize;
pub(crate) mod policy;
pub(crate) use finalize::{finalize_atoms, plan_urls, AtomFinalizeOptions, UrlCaption};

type Result<T> = std::result::Result<T, TextError>;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Format {
    Text,
    Literal,
    Number,
    Span,
    Selection,
    References,
    Toggle,
    Unavailable,
    Preview,
}

impl Format {
    pub(crate) fn name(self) -> &'static str {
        match self {
            Self::Text => "text",
            Self::Literal => "literal",
            Self::Number => "number",
            Self::Span => "span",
            Self::Selection => "selection",
            Self::References => "refs",
            Self::Toggle => "toggle",
            Self::Unavailable => "unavailable",
            Self::Preview => "preview",
        }
    }
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum Placement {
    Caption,
    Inline,
    Block,
}

#[derive(Clone, Debug)]
enum Preview {
    Carrier(String, usize),
    EmbeddedUrl(String),
    Url(String),
}

#[derive(Clone, Debug)]
pub(crate) struct AtomFact {
    pub(crate) key: FactKey,
    pub(crate) value: Value,
}

#[derive(Clone, Debug)]
pub(crate) struct Slot {
    pub(crate) key: String,
    pub(crate) label: Option<&'static str>,
    pub(crate) value: Value,
    pub(crate) format: Format,
    pub(crate) placement: Placement,
    pub(crate) facts: Vec<AtomFact>,
    pub(crate) protection: Option<&'static str>,
    pub(super) complete_caption: bool,
    preview: Option<Preview>,
}

impl Slot {
    pub(crate) fn has_preview(&self) -> bool {
        self.preview.is_some()
    }
}

#[derive(Clone, Debug)]
pub(crate) struct Action {
    pub(crate) source: NodeId,
    pub(crate) reference: String,
    pub(crate) name: String,
    pub(crate) label: String,
    pub(crate) ambiguous: bool,
    pub(crate) toolbar_invoke: bool,
    pub(crate) item_invoke: bool,
    pub(crate) catalogue_index: usize,
    pub(crate) record: Value,
}

#[derive(Clone, Debug, Default)]
pub(crate) struct Coverage {
    pub(crate) reason: Option<String>,
    pub(crate) read: Option<i64>,
    pub(crate) total: Option<i64>,
    pub(crate) start: Option<i64>,
    pub(crate) end: Option<i64>,
    pub(crate) next: Option<i64>,
    pub(crate) omissions: Vec<String>,
    pub(crate) unexpanded_menu: bool,
    pub(crate) enumeration_unsupported: bool,
}

impl Coverage {
    pub(crate) fn partial(&self) -> bool {
        self.reason.is_some()
            || self.next.is_some()
            || !self.omissions.is_empty()
            || self
                .read
                .zip(self.total)
                .is_some_and(|(read, total)| read < total && self.end != Some(total))
    }
}

#[derive(Clone, Debug)]
pub(crate) struct Declaration {
    pub(crate) attribute: String,
    pub(crate) value: Value,
    pub(crate) facts: Vec<AtomFact>,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum DispositionKind {
    Inline,
    Equivalent,
    Details,
}

#[derive(Clone, Debug)]
pub(crate) struct Disposition {
    pub(crate) fact: AtomFact,
    pub(crate) target: NodeId,
    pub(crate) slot: String,
    pub(crate) kind: DispositionKind,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum ClaimKind {
    Display,
    Equivalent,
    Shared,
    Continuation,
    TextSelectionSummary,
}

#[derive(Clone, Debug)]
pub(crate) struct Claim {
    pub(crate) fact: FactKey,
    pub(crate) value: Value,
    pub(crate) target: NodeId,
    pub(crate) kind: ClaimKind,
}

#[derive(Clone, Debug)]
pub(crate) struct Atom {
    pub(crate) id: NodeId,
    pub(crate) reference: String,
    pub(crate) parent: Option<NodeId>,
    pub(crate) role: String,
    pub(crate) source_description: bool,
    pub(crate) states: Vec<String>,
    pub(crate) slots: Vec<Slot>,
    pub(crate) actions: Vec<Action>,
    pub(crate) actions_unavailable: bool,
    pub(super) enablement: super::lines::Enablement,
    pub(crate) coverage: Coverage,
    pub(crate) declarations: Vec<Declaration>,
    pub(crate) dispositions: Vec<Disposition>,
    pub(crate) claims: Vec<Claim>,
}

#[derive(Default)]
pub(crate) struct AtomPlan {
    pub(crate) atoms: HashMap<NodeId, Atom>,
    pub(crate) captured_details: bool,
    pub(crate) roots: Vec<NodeId>,
    pub(crate) order: Vec<NodeId>,
    pub(crate) focused: Option<NodeId>,
    pub(crate) selected: Vec<NodeId>,
    pub(crate) shared_index_basis: bool,
    pub(crate) compact_menu: bool,
    repeated_toolbar_press: HashSet<NodeId>,
    folded_captions: HashMap<NodeId, String>,
    pub(crate) source_references: HashMap<NodeId, String>,
    pub(crate) deferred_native_urls: Vec<Value>,
    pub(crate) deferred_native_url_peers: Vec<Value>,
}

pub(crate) struct RoleAlias {
    pub(crate) role: String,
    pub(crate) subrole: Option<String>,
    pub(crate) description: String,
    pub(crate) label: String,
}

#[derive(Default)]
pub(crate) struct AtomOptions<'a> {
    pub(crate) compact: bool,
    pub(crate) windows_compact: bool,
    pub(crate) captured_details: bool,
    pub(crate) focused: Option<NodeId>,
    pub(crate) deferred: Option<&'a HashSet<FactKey>>,
    pub(crate) role_aliases: Option<&'a HashMap<NodeId, RoleAlias>>,
    pub(crate) suppressed_actions: Option<&'a HashSet<(NodeId, usize)>>,
    pub(crate) summarized_selection: Option<&'a HashSet<NodeId>>,
}

fn value_text(text: &str) -> Value {
    Value::Text(text.to_owned())
}

fn one_ref(reference: &str) -> Value {
    Value::Seq(vec![value_text(reference)])
}

fn collection_index(projection: &Projection, node: &ProjectionNode) -> bool {
    let mut seen = HashSet::new();
    let mut next = Some(node.id);
    while let Some(id) = next {
        let Some(node) = projection.node(id).filter(|_| seen.insert(id)) else {
            return true;
        };
        let native = &node.native_fields;
        if matches!(
            role(native),
            "list" | "outline" | "table" | "row" | "cell" | "column" | "menu" | "menuBar" | "menuItem" | "menuBarItem"
        ) || [
            "rowRange",
            "columnRange",
            "rowCount",
            "columnCount",
            "disclosureLevel",
            "disclosedBy",
        ]
        .into_iter()
        .any(|key| native.value(key).is_some())
        {
            return true;
        }
        next = node.parent;
    }
    false
}

struct AtomBuilder<'a> {
    node: &'a ProjectionNode,
    options: &'a AtomOptions<'a>,
    slots: Vec<Slot>,
    dispositions: Vec<Disposition>,
    claims: Vec<Claim>,
}

fn source_facts(node: &ProjectionNode, attribute: &str) -> Vec<AtomFact> {
    if let Some((_, value)) = node.provenance.iter().find(|(key, _)| key == attribute) {
        return value
            .parts
            .iter()
            .flat_map(|part| {
                part.facts.iter().map(|key| AtomFact {
                    key: key.clone(),
                    value: part.value.clone(),
                })
            })
            .collect();
    }
    node.native_fields
        .value(attribute)
        .map(|value| AtomFact {
            key: FactKey {
                source: node.id,
                attribute: attribute.to_owned(),
            },
            value: value.clone(),
        })
        .into_iter()
        .collect()
}

impl AtomBuilder<'_> {
    fn mark(&mut self, facts: impl IntoIterator<Item = AtomFact>, slot: &str, target: NodeId, kind: DispositionKind) {
        self.dispositions.extend(facts.into_iter().map(|fact| Disposition {
            fact,
            target,
            slot: slot.to_owned(),
            kind,
        }));
    }

    fn claim(&mut self, node: &ProjectionNode, attribute: &str, target: NodeId, kind: ClaimKind) {
        let Some(value) = node.field(attribute) else { return };
        let sources: Vec<_> = if matches!(attribute, "name" | "description" | "value") {
            node.text_sources
                .iter()
                .filter(|part| part.field == attribute)
                .collect()
        } else {
            Vec::new()
        };
        if sources.is_empty() {
            self.claims.push(Claim {
                fact: FactKey {
                    source: node.id,
                    attribute: attribute.to_owned(),
                },
                value: value.clone(),
                target,
                kind,
            });
        } else {
            self.claims.extend(sources.into_iter().map(|part| Claim {
                fact: part.fact.clone(),
                value: part.text.clone(),
                target,
                kind: ClaimKind::Equivalent,
            }));
        }
    }

    fn defer(&mut self, attribute: &str) -> bool {
        let key = FactKey {
            source: self.node.id,
            attribute: attribute.to_owned(),
        };
        if self.options.captured_details && self.options.deferred.is_some_and(|fields| fields.contains(&key)) {
            self.defer_known(attribute);
            true
        } else {
            false
        }
    }

    fn defer_known(&mut self, attribute: &str) {
        self.mark(
            source_facts(self.node, attribute),
            attribute,
            self.node.id,
            DispositionKind::Details,
        );
    }

    fn equivalent(&mut self, attribute: &str, slot: &str, target: Option<NodeId>) {
        let details = target.is_none()
            && self
                .slots
                .iter()
                .any(|candidate| candidate.key == slot && candidate.preview.is_some());
        let target = target.unwrap_or(self.node.id);
        self.mark(
            source_facts(self.node, attribute),
            slot,
            target,
            if details {
                DispositionKind::Details
            } else {
                DispositionKind::Equivalent
            },
        );
        if !details {
            self.claim(self.node, attribute, target, ClaimKind::Equivalent);
        }
    }

    fn add(
        &mut self,
        key: &str,
        label: Option<&'static str>,
        value: Value,
        format: Format,
        placement: Placement,
        protection: Option<&'static str>,
        attributes: &[&str],
    ) -> Result<()> {
        let attributes = if attributes.is_empty() { &[key] } else { attributes };
        let facts: Vec<_> = attributes
            .iter()
            .flat_map(|attribute| source_facts(self.node, attribute))
            .collect();
        let mut preview = None;
        if self.options.compact && self.options.captured_details && protection.is_none() {
            if let Some(value) = value.as_str() {
                if let Some((header, count)) = embedded(value) {
                    preview = Some(Preview::Carrier(header.to_owned(), count));
                } else if key == "url" {
                    if let Some((scheme, tail)) = value.split_once(':').filter(|(scheme, _)| {
                        scheme.eq_ignore_ascii_case("data") || scheme.eq_ignore_ascii_case("webdoc")
                    }) {
                        let kind: String = if scheme.eq_ignore_ascii_case("data") {
                            tail.split(',').next().unwrap_or_default().chars().take(60).collect()
                        } else {
                            String::new()
                        };
                        preview = Some(Preview::EmbeddedUrl(format!("{scheme}:{kind}")));
                    } else {
                        let head: String = value.chars().take(160).collect();
                        if head.len() < value.len() {
                            preview = Some(Preview::Url(head));
                        }
                    }
                }
            }
        }
        let format = if preview.is_some() { Format::Preview } else { format };
        let placement = if preview.is_some() && placement == Placement::Block {
            Placement::Inline
        } else {
            placement
        };
        self.mark(
            facts.iter().cloned(),
            key,
            self.node.id,
            if preview.is_some() {
                DispositionKind::Details
            } else {
                DispositionKind::Inline
            },
        );
        if preview.is_none() {
            for attribute in attributes {
                self.claim(self.node, attribute, self.node.id, ClaimKind::Display);
            }
        }
        self.slots.push(Slot {
            key: key.to_owned(),
            label,
            value,
            format,
            placement,
            protection,
            complete_caption: false,
            preview,
            facts,
        });
        Ok(())
    }

    fn ordinary(
        &mut self,
        key: &str,
        label: &'static str,
        format: Format,
        protection: Option<&'static str>,
    ) -> Result<()> {
        if let Some(value) = self.node.field(key) {
            self.add(
                key,
                Some(label),
                value.clone(),
                format,
                Placement::Inline,
                protection,
                &[],
            )?;
        }
        Ok(())
    }

    fn nonempty(&mut self, key: &str, label: &'static str) -> Result<()> {
        if self.node.text(key).is_some_and(|value| !value.is_empty()) {
            self.ordinary(key, label, Format::Text, None)?;
        }
        Ok(())
    }
}

fn state_attributes<'a>(node: &'a ProjectionNode, label: &str) -> Vec<&'a str> {
    let attribute = match label {
        "disabled" | "reported disabled" => "enabled",
        "selected" => "selected",
        label if label.starts_with("selection unknown [") => "selectionReport",
        label if label.starts_with("enabled unknown [") => "enabledReport",
        label if label.starts_with("checked unknown [") => "toggleReport",
        label if label.starts_with("busy unknown [") => "busyReport",
        label if label.starts_with("focus flag unknown [") => "focusReport",
        label if label.starts_with("expansion unknown [") => "expansionReport",
        "on" | "off" | "mixed" => "toggleState",
        "busy" => "busy",
        "unsaved" => "unsaved",
        "invalid" => "invalid",
        "read-only" => {
            return ["readOnly", "textReadOnly", "rangeReadOnly"]
                .into_iter()
                .filter(|key| node.field(key).is_some())
                .collect()
        }
        "value read-only" => "readOnly",
        "text read-only" => "textReadOnly",
        "range read-only" => "rangeReadOnly",
        "clickable" => {
            if capabilities(node).is_some() {
                "capabilities"
            } else {
                "pressable"
            }
        }
        "selectable" => {
            return if capabilities(node).is_some() {
                vec!["selectable", "capabilities"]
            } else {
                vec!["selectable"]
            }
        }
        "text-input" | "replace-only" | "replace unavailable" => "capabilities",
        "focusable" => {
            if capabilities(node).is_some() {
                "capabilities"
            } else {
                "focusable"
            }
        }
        "editable" | "reported editable" => "editable",
        "reported selectable" => "selectable",
        "reported focusable" => "focusable",
        "expandable" => "expandable",
        "submenu" => "submenu",
        "expanded" | "collapsed" | "partially expanded" | "leaf" => {
            if node.field("expandCollapseState").is_some() {
                "expandCollapseState"
            } else if node.field("expanded").is_some() {
                "expanded"
            } else {
                "disclosing"
            }
        }
        "reports focus" => "focused",
        "modal" | "non-modal" => "modal",
        "hidden" => return vec!["visible", "showing"],
        label if label.starts_with("heading level ") => "headingLevel",
        label if label.ends_with(" landmark") => "landmarkType",
        _ => return Vec::new(),
    };
    vec![attribute]
}

fn coverage(node: &ProjectionNode) -> Result<Coverage> {
    let read = node.num("childrenRead").unwrap_or(node.native_children.len() as i64);
    let total = node.num("childCount");
    let start = node.num("childrenStart");
    let end = node.num("childrenEnd");
    let reason = node.text("partialReason").or_else(|| {
        (role(node) != "application" && total.is_some_and(|total| read < total)).then_some("children not fully read")
    });
    Ok(Coverage {
        reason: reason.map(str::to_owned),
        read: Some(read),
        total,
        start,
        end,
        next: node.num("nextChildOffset"),
        omissions: text_items(node.seq("childOmissions"))?
            .into_iter()
            .map(str::to_owned)
            .collect(),
        unexpanded_menu: role(node) == "menuBarItem"
            && node.children.is_empty()
            && start == Some(0)
            && end == Some(0)
            && total.is_some_and(|count| count > 0),
        enumeration_unsupported: node.flag("childEnumerationUnsupported"),
    })
}

/// Toolbars can expose command buttons as checkboxes or other ordinary
/// controls. Their named native invoke is an independently callable route.
fn toolbar_invoke(projection: &Projection, source: &ProjectionNode, action: &Value) -> bool {
    !source.false_flag("enabled") && source.seq("blockedBy").is_empty()
        && action.text("kind") == Some("invoke") && action.text("name") == Some("AXPress")
        && !action.false_flag("available")
        && action.get("target").is_none_or(|target| matches!(target, Value::Null) || target.as_seq().is_some_and(|s| s.is_empty()))
        && source.parent.and_then(|id| projection.node(id)).is_some_and(|parent| {
            role(parent) == "toolbar" && parent.native_children.contains(&source.id)
        })
}

// A cell and its embedded button can both expose an invoke action. Preserve
// both names on their own refs even when click normally implies invocation.
fn item_invoke(projection: &Projection, source: &ProjectionNode, action: &Value) -> bool {
    if action.text("kind") != Some("invoke") || action.text("name").is_none_or(str::is_empty) || action.false_flag("available")
        || action.get("target").is_some_and(|v| *v != Value::Null && !v.as_seq().is_some_and(|s| s.is_empty()))
        || source.false_flag("enabled") || !source.seq("blockedBy").is_empty()
    {
        return false;
    }
    let related = |other: &ProjectionNode| other.scope == source.scope
        && other.seq("actions").iter().any(|a| a.text("kind") == Some("invoke"));
    match role(source) {
        "cell" => source.native_children.iter().filter_map(|id| projection.node(*id))
            .any(|child| child.parent == Some(source.id) && matches!(role(child), "button" | "link") && related(child)),
        "button" | "link" => source.parent.and_then(|id| projection.node(id)).is_some_and(|parent| {
            role(parent) == "cell" && parent.native_children.contains(&source.id) && related(parent)
        }),
        _ => false,
    }
}

pub(crate) fn actions(
    projection: &Projection,
    node: &ProjectionNode,
    options: &AtomOptions<'_>,
    folded: &[NodeId],
) -> Result<Vec<Action>> {
    let mut result = Vec::new();
    for owner in std::iter::once(node.id).chain(folded.iter().copied()) {
        let source = projection.node(owner).ok_or(TextError::Invalid("atom action owner"))?;
        // The disabled state remains next to the ID. Its catalogue stays
        // inspectable, but a self-action is not a current activation route.
        let disabled = options.compact && options.captured_details
            && source.false_flag("enabled") && !super::lines::click_deferred(source);
        let selected = secondary_actions(source);
        for (index, action) in source.seq("actions").iter().enumerate() {
            if disabled && action.seq("target").is_empty() && !action.false_flag("available") {
                continue;
            }
            let named_command = options.compact && toolbar_invoke(projection, source, action);
            let item_invoke = options.compact && item_invoke(projection, source, action);
            if !named_command && !item_invoke
                && !selected.iter().any(|selected| std::ptr::eq(*selected, action)) {
                continue;
            }
            let name = action.text("name").ok_or(TextError::Invalid("atom action name"))?;
            if options.compact
                && (defer_compact_action(action)
                    || options
                        .suppressed_actions
                        .is_some_and(|suppressed| suppressed.contains(&(owner, index))))
            {
                continue;
            }
            let label = if named_command || options.compact && super::lines::sort_command(source, action) {
                name
            } else {
                action.text("description").filter(|label| !label.is_empty()).unwrap_or(name)
            };
            let ambiguous = source.seq("actions").iter().any(|other| {
                other.text("name") != Some(name)
                    && (other.text("name") == Some(label) || other.text("description") == Some(label))
            });
            result.push(Action {
                source: owner,
                reference: source.reference.clone(),
                name: name.to_owned(),
                label: label.to_owned(),
                ambiguous,
                toolbar_invoke: named_command,
                item_invoke,
                catalogue_index: index,
                record: action.clone(),
            });
        }
    }
    Ok(result)
}

fn declarations(projection: &Projection, builder: &mut AtomBuilder<'_>) -> Result<Vec<Declaration>> {
    let mut declarations = Vec::new();
    let node = builder.node;
    for group in node.shared_descriptions.iter().chain(&node.source_roles) {
        let mut facts = Vec::new();
        for key in &group.facts {
            let value = projection
                .node(key.source)
                .and_then(|node| node.native_fields.value(&key.attribute))
                .ok_or(TextError::Invalid("shared atom field source"))?;
            facts.push(AtomFact {
                key: key.clone(),
                value: value.clone(),
            });
        }
        let deferred = builder.options.captured_details
            && facts.iter().all(|fact| {
                builder
                    .options
                    .deferred
                    .is_some_and(|fields| fields.contains(&fact.key))
            });
        builder.mark(
            facts.iter().cloned(),
            &group.attribute,
            node.id,
            if deferred {
                DispositionKind::Details
            } else {
                DispositionKind::Equivalent
            },
        );
        if deferred {
            continue;
        }
        for fact in &facts {
            let source = projection
                .node(fact.key.source)
                .ok_or(TextError::Invalid("shared atom source"))?;
            if let Some(value) = source.native_fields.value(&fact.key.attribute) {
                builder.claims.push(Claim {
                    fact: fact.key.clone(),
                    value: value.clone(),
                    target: node.id,
                    kind: ClaimKind::Shared,
                });
            }
        }
        declarations.push(Declaration {
            attribute: group.attribute.clone(),
            value: value_text(&group.value),
            facts,
        });
    }
    Ok(declarations)
}

fn plan_atom(
    projection: &Projection,
    node: &ProjectionNode,
    parent: Option<&ProjectionNode>,
    options: &AtomOptions<'_>,
    folded: &[NodeId],
) -> Result<Atom> {
    use super::lines::{
        carries_value, has_display_value, has_selection, text_selection_descendants, CONVENTIONAL,
        TEXT_ROLES,
    };
    use DispositionKind::{Details, Inline};
    use Format::{Literal, Number, References, Selection, Span, Text, Unavailable};
    use Placement::{Block, Caption, Inline as InLine};

    let mut builder = AtomBuilder {
        node,
        options,
        slots: Vec::new(),
        dispositions: Vec::new(),
        claims: Vec::new(),
    };
    let raw_role = role(node);
    let (mut role_label, mut source_description, mut attributes) = role_selection(node);
    if let Some(alias) = options
        .role_aliases
        .and_then(|aliases| aliases.get(&node.id))
        .filter(|alias| {
            raw_role == alias.role
                && node.text("subrole") == alias.subrole.as_deref()
                && node.text("roleDescription") == Some(&alias.description)
        })
    {
        if builder.defer("roleDescription") {
            role_label.clone_from(&alias.label);
            source_description = false;
            attributes = &["role", "subrole"];
        }
    }
    let role_facts: Vec<_> = attributes.iter().flat_map(|key| source_facts(node, key)).collect();
    builder.mark(role_facts, "role", node.id, Inline);
    for attribute in attributes {
        builder.claim(node, attribute, node.id, ClaimKind::Display);
    }

    let focused = options.focused == Some(node.id);
    let native = &node.native_fields;
    let show_value = carries_value(native)
        || focused && node.field("value").is_some()
        || has_display_value(native)
            && node.field("value") != node.field("name")
            && node.field("value") != node.field("description");
    let mut value = node.field("value").cloned().unwrap_or(Value::Null);
    let toggle = super::lines::binary_value(node);
    if let Some(state) = toggle {
        value = value_text(state);
    }
    let selected_descendants = focused
        && !has_selection(node)
        && !matches!(raw_role, "application" | "window")
        && !text_selection_descendants(projection, node)?.is_empty();
    let states = state_labels(
        node,
        options.compact,
        focused,
        selected_descendants,
        toggle.is_some(),
        show_value,
    )?;
    for label in &states {
        let attributes = state_attributes(node, label);
        let facts: Vec<_> = attributes.iter().flat_map(|key| source_facts(node, key)).collect();
        builder.mark(facts, &format!("state:{label}"), node.id, Inline);
        for attribute in attributes {
            builder.claim(node, attribute, node.id, ClaimKind::Display);
        }
    }
    if options.compact && show_value && toggle.is_some() {
        builder.equivalent("toggleState", "value", None);
    }
    if node.field("expanded").is_some()
        && node.field("expanded") == node.field("disclosing")
        && states
            .iter()
            .any(|label| matches!(label.as_str(), "expanded" | "collapsed"))
    {
        builder.equivalent("disclosing", "state:disclosure", None);
    }

    if let Some(name) = node.text("name").filter(|name| !name.is_empty()) {
        builder.add("name", None, value_text(name), Text, Caption, None, &[])?;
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
                builder.ordinary(key, label, Literal, Some("state"))?;
            }
        }
    }
    if node.field("errorRelations").is_some() {
        let relations = node.seq("errorRelations");
        let mut targets = Vec::new();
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
                        && positions
                            .iter()
                            .enumerate()
                            .all(|(index, value)| value.as_i64() == Some(index as i64)));
            targets.extend_from_slice(refs);
        }
        if !plain {
            builder.ordinary("errorRelations", "Error relation (unresolved)", Literal, Some("state"))?;
        } else if targets.is_empty() && options.captured_details {
            builder.defer_known("errorRelations");
        } else {
            builder.add(
                "errorRelations",
                Some("Error"),
                Value::Seq(targets),
                References,
                InLine,
                Some("state"),
                &[],
            )?;
        }
    }
    builder.nonempty("spatialPosition", "Position")?;
    if let Some(reference) = node.text("visualLabelRef").filter(|value| !value.is_empty()) {
        builder.add(
            "visualLabelRef",
            Some("Visual label"),
            one_ref(reference),
            References,
            InLine,
            None,
            &[],
        )?;
    }
    for (key, label) in [("rowRange", "Row"), ("columnRange", "Column")] {
        builder.ordinary(key, label, Span, None)?;
    }
    for (key, label) in [
        ("rowCount", "Table rows"),
        ("columnCount", "Table columns"),
        ("selectedChildCount", "Selected children"),
        ("index", "Index (0-based)"),
    ] {
        if key == "index"
            && node.field(key).is_some()
            && options.compact
            && options.captured_details
            && !collection_index(projection, node)
        {
            builder.defer_known(key);
        } else {
            builder.ordinary(key, label, Number, None)?;
        }
    }
    for (key, label) in deferred_operations(node) {
        let enabled = if node.field("enabledReport").is_some() { "enabledReport" } else { "enabled" };
        builder.add(
            key,
            Some(label),
            value_text("deferred"),
            Text,
            InLine,
            None,
            &[enabled, "capabilities"],
        )?;
    }
    if let Some(reference) = node.text("editorOwnerRef").filter(|value| !value.is_empty()) {
        builder.add(
            "editorOwnerRef",
            Some("Editor for"),
            one_ref(reference),
            References,
            InLine,
            None,
            &[],
        )?;
    }
    if node.field("disclosureLevel") != node.field("outlineDepth") {
        builder.ordinary("disclosureLevel", "Outline level", Number, None)?;
    }
    if let Some(reference) = node.text("disclosedBy").filter(|value| !value.is_empty()) {
        builder.add(
            "disclosedBy",
            Some("Parent row"),
            one_ref(reference),
            References,
            InLine,
            None,
            &[],
        )?;
    }
    if node.flag("incompleteDisclosureRelation") {
        builder.add(
            "incompleteDisclosureRelation",
            Some("Parent row"),
            value_text("outside this observation or unavailable"),
            Text,
            InLine,
            None,
            &[],
        )?;
    }
    builder.nonempty("placeholder", "Placeholder")?;
    builder.nonempty("windowRelativeBounds", "Window bounds (x, y, w, h in points)")?;
    let caps = capabilities(node);
    if let Some(caps) = caps.filter(|_| !node.false_flag("enabled") && node.seq("blockedBy").is_empty()) {
        let standard = if options.compact {
            standard_click(node)
        } else {
            CONVENTIONAL.contains(&raw_role)
        };
        if caps.text("click") == Some("unavailable") && (standard || node.flag("selectable")) {
            builder.add(
                "clickState",
                Some("Click"),
                value_text("unavailable"),
                Text,
                InLine,
                None,
                &["capabilities"],
            )?;
        }
        if TEXT_ROLES.contains(&raw_role)
            && caps.text("typeText") == Some("unavailable")
            && caps.text("replaceText") != Some("available")
        {
            builder.add(
                "inputState",
                Some("Input"),
                value_text("unavailable"),
                Text,
                InLine,
                None,
                &["capabilities"],
            )?;
        }
    }
    if focused && node.false_flag("focused") {
        builder.ordinary("focused", "Focus flag", Literal, Some("focus"))?;
    }
    if let Some(description) = node.text("description").filter(|value| !value.is_empty()) {
        if Some(description) == node.text("name") {
            builder.equivalent("description", "name", None);
        } else if !builder.defer("description") {
            builder.nonempty("description", "Description")?;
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
        if options.windows_compact && matches!(attribute, "protected" | "offscreen")
            && node.field(attribute) == Some(&Value::Bool(false))
        {
            builder.defer_known(attribute);
        } else {
            builder.ordinary(attribute, label, format, Some("state"))?;
        }
    }
    builder.ordinary("itemStatus", "Item status", Text, Some("state"))?;
    // A folded caption is still a distinct source of known-empty status.
    // Both the local slot and a later declaration must enumerate its number.
    if node.text("itemStatus") == Some("") {
        for &id in folded {
            let Some(source) = projection.node(id).filter(|source| source.text("itemStatus") == Some("")) else {
                continue;
            };
            let facts = source_facts(source, "itemStatus");
            builder.mark(facts.iter().cloned(), "itemStatus", node.id, DispositionKind::Equivalent);
            builder.claim(source, "itemStatus", node.id, ClaimKind::Shared);
            builder.slots.last_mut().expect("known item status").facts.extend(facts);
        }
    }
    builder.nonempty("fullDescription", "Full description")?;
    for (attribute, label) in [
        ("valueDescription", "Value description"),
        ("rangeDescription", "Range description"),
    ] {
        if node.field(attribute).is_some()
            && !node
                .shared_description_destinations
                .iter()
                .any(|(name, _)| name == attribute)
            && !builder.defer(attribute)
        {
            builder.ordinary(attribute, label, Text, None)?;
        }
    }
    builder.nonempty("localizedLandmarkType", "Landmark")?;

    // A matching title cannot convey the value's independent coverage or continuation.
    let caption = builder.slots.iter().find_map(|slot| {
        (matches!(slot.key.as_str(), "name" | "description") && Some(&slot.value) == node.field("value"))
            .then(|| slot.key.clone())
    }).filter(|_| node.field("_partialTextValues").and_then(|fields| fields.get("value")).is_none());
    let mut value_destination = None;
    let detail_value = builder.defer("value");
    if !detail_value && (show_value || node.field("value").is_some() && caption.is_none()) {
        let natural = options.compact
            && raw_role == "staticText"
            && node.text("name").is_none_or(str::is_empty)
            && node.text("description").is_none_or(str::is_empty)
            && value != Value::Null
            && !super::lines::owns_text_value(node);
        let input = TEXT_ROLES.contains(&raw_role)
            || caps.is_some_and(|caps| {
                caps.text("typeText") == Some("available") || caps.text("replaceText") == Some("available")
            });
        let label = if natural {
            None
        } else {
            Some(value_label(projection, node)?)
        };
        let format = if value == Value::Null { Unavailable } else { Text };
        let placement = if value.as_str().is_some_and(|value| value.contains(['\n', '\r'])) {
            Block
        } else {
            InLine
        };
        builder.add("value", label, value, format, placement, input.then_some("input"), &[])?;
        value_destination = Some("value".to_owned());
    } else if let Some(caption) = caption.filter(|_| !detail_value) {
        builder.equivalent("value", &caption, None);
        value_destination = Some(caption);
    }
    if !node.seq("labelTargets").is_empty() {
        builder.ordinary("labelTargets", "Labels for", References, None)?;
    }
    if node.flag("incompleteLabelRelation") {
        builder.add(
            "incompleteLabelRelation",
            Some("Label relation"),
            value_text("partly outside this observation or unavailable"),
            Text,
            InLine,
            None,
            &[],
        )?;
    }
    if let Some(selection) = node.field("selectionRange").filter(|selection| {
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
            builder.mark(
                source_facts(node, "selectionRange"),
                "selection-summary",
                node.id,
                DispositionKind::Equivalent,
            );
            builder.claim(node, "selectionRange", node.id, ClaimKind::TextSelectionSummary);
        } else {
            builder.add(
                "selectionRange",
                Some("Selection"),
                selection.clone(),
                Selection,
                InLine,
                Some("selection"),
                &[],
            )?;
        }
    }
    builder.ordinary("shortcut", "Shortcut", Text, None)?;
    if let Some(value) = node.text("menuMark") {
        builder.add(
            "menuMark",
            Some("Mark"),
            value_text(if value.is_empty() { "<none>" } else { value }),
            Text,
            InLine,
            None,
            &[],
        )?;
    }
    if node.text("selectedText").is_some() && !builder.defer("selectedText") {
        builder.ordinary("selectedText", "Selected text", Text, Some("selection"))?;
    }
    for (key, label) in [("help", "Help"), ("url", "URL")] {
        let Some(value) = node.text(key).filter(|value| !value.is_empty()) else {
            continue;
        };
        let same = builder.slots.iter().find_map(|slot| {
            let legal =
                matches!(slot.key.as_str(), "name" | "description" | "value") || key == "url" && slot.key == "help";
            (legal && slot.value.as_str() == Some(value)).then(|| slot.key.clone())
        });
        if let Some(slot) = same {
            builder.equivalent(key, &slot, None);
        } else {
            builder.ordinary(key, label, Text, None)?;
        }
    }
    builder.ordinary("documentUrl", "Document", Text, None)?;
    builder.ordinary("documentReports", "Document reports (unresolved)", Literal, None)?;
    if node.text("identifier").is_some_and(|value| !value.is_empty()) {
        if options.compact && options.captured_details {
            builder.mark(source_facts(node, "identifier"), "identifier", node.id, Details);
        } else {
            builder.ordinary("identifier", "ID", Text, None)?;
        }
    }
    if !node.seq("blockedBy").is_empty() {
        if let Some(parent) = parent.filter(|parent| node.seq("blockedBy") == parent.seq("blockedBy")) {
            builder.equivalent("blockedBy", "blockedBy", Some(parent.id));
        } else {
            builder.ordinary("blockedBy", "Blocked by", References, Some("blocked"))?;
        }
    }
    for (attribute, label) in [
        ("documentText", "Document text"),
        ("controlValue", "Control value"),
        ("rangeValue", "Range value"),
    ] {
        if let Some(value) = node.text(attribute) {
            let numeric = text_items(node.seq("_numericValueAliases"))?.contains(&attribute);
            let complete = text_items(node.seq("_completeTextValues"))?;
            if let Some(destination) = value_destination.as_deref().filter(|_| {
                node.field(attribute) == node.field("value")
                    && (numeric && show_value || complete.contains(&attribute) && complete.contains(&"value"))
            }) {
                builder.equivalent(attribute, destination, None);
            } else {
                let placement = if value.contains(['\r', '\n']) { Block } else { InLine };
                builder.add(attribute, Some(label), value_text(value), Text, placement, None, &[])?;
            }
        }
    }
    let declarations = declarations(projection, &mut builder)?;
    let actions = actions(projection, node, options, folded)?;
    Ok(Atom {
        id: node.id,
        reference: node.reference.clone(),
        parent: parent.map(|parent| parent.id),
        role: role_label,
        source_description,
        states,
        slots: builder.slots,
        actions,
        actions_unavailable: node.flag("actionsUnavailable"),
        enablement: super::lines::enablement(node),
        coverage: coverage(node)?,
        declarations,
        dispositions: builder.dispositions,
        claims: builder.claims,
    })
}

pub(crate) fn plan_atoms(projection: &Projection, options: &AtomOptions<'_>) -> Result<AtomPlan> {
    projection
        .visible_order()
        .map_err(|_| TextError::Invalid("atom projection order"))?;
    let mut folded = HashMap::<NodeId, Vec<_>>::new();
    for (source, owner) in &projection.folded_into {
        folded.entry(*owner).or_default().push(*source);
    }
    let source_references = projection
        .source_order
        .iter()
        .filter_map(|id| projection.node(*id).map(|node| (*id, node.reference.clone())))
        .collect();
    let mut atoms = AtomPlan {
        captured_details: options.captured_details,
        roots: projection.roots.clone(),
        focused: options.focused,
        source_references,
        ..AtomPlan::default()
    };
    let mut toolbar_examples = HashSet::new();
    let mut pending: Vec<_> = projection.roots.iter().rev().map(|root| (*root, None)).collect();
    while let Some((id, parent)) = pending.pop() {
        let node = projection.node(id).ok_or(TextError::Invalid("atom target"))?;
        let atom = plan_atom(
            projection,
            node,
            parent,
            options,
            folded.get(&id).map_or(&[], Vec::as_slice),
        )?;
        // Show the call syntax once per toolbar. Keep each owner's command
        // on its own line, including in a delta or a page of retained details.
        if options.captured_details && atom.actions.iter().any(|a| {
            a.toolbar_invoke && a.source == id && !a.ambiguous && !atom.actions_unavailable
        }) && node.parent.is_some_and(|owner| !toolbar_examples.insert(owner)) {
            atoms.repeated_toolbar_press.insert(id);
        }
        if node.flag("selected") {
            atoms.selected.push(id);
        }
        atoms.order.push(id);
        atoms.atoms.insert(id, atom);
        pending.extend(node.children.iter().rev().map(|id| (*id, Some(node))));
    }
    Ok(atoms)
}

impl AtomPlan {
    pub(crate) fn layout_evidence(&self) -> HashMap<NodeId, AtomLayoutEvidence> {
        self.atoms
            .iter()
            .map(|(id, atom)| {
                (
                    *id,
                    AtomLayoutEvidence {
                        role_label: atom.role.clone(),
                        source_description: atom.source_description.then(|| atom.role.clone()),
                        state_labels: atom.states.clone(),
                        has_actions: !atom.actions.is_empty(),
                        actions_unavailable: atom.actions_unavailable,
                        declarations: !atom.declarations.is_empty(),
                        partial: atom.coverage.partial(),
                        focused: self.focused == Some(*id),
                        slots: atom
                            .slots
                            .iter()
                            .map(|slot| LayoutSlot {
                                key: slot.key.clone(),
                                format: slot.format.name().to_owned(),
                                value: slot.value.clone(),
                                block: slot.placement == Placement::Block,
                                caption: slot.placement == Placement::Caption,
                                protected: slot.protection.is_some(),
                                preview: slot.has_preview(),
                                label: slot.label,
                            })
                            .collect(),
                    },
                )
            })
            .collect()
    }
}

/// Only structural descriptions may be read from a shared prefix. A target's
/// selection, actions, current values and restrictions remain locally visible.
pub(crate) fn shared_state(label: &str) -> bool {
    label == "reports focus" || label.starts_with("heading level ") || label.ends_with(" landmark")
}

impl Atom {
    pub(super) fn selection_evidence(&self) -> Option<&str> {
        self.states.iter().find_map(|state| state.strip_prefix("selection unknown [")?.strip_suffix(']'))
    }

    pub(super) fn rendered_role(&self) -> String {
        role_field(&self.role, self.source_description)
    }
}

pub(super) fn role_field(label: &str, source_description: bool) -> String {
    if source_description && super::lines::role_has_field(label) {
        quoted(label)
    } else {
        field(label)
    }
}

pub(crate) fn field(value: &str) -> String {
    if value.contains(['|', ';', '{', '}']) {
        quoted(value)
    } else {
        scalar_field(value)
    }
}

/// Captions occupy the same line position as the first labeled field.
pub(crate) fn caption_field(value: &str) -> String {
    if value.contains(": ") { quoted(value) } else { field(value) }
}

pub(crate) fn slot_value(slot: &Slot) -> Result<String> {
    if slot.format == Format::Preview {
        let preview = slot
            .preview
            .as_ref()
            .ok_or(TextError::Invalid("prepared preview lacks captured ranges"))?;
        return Ok(match preview {
            Preview::Carrier(head, count) => format!("{} [embedded data, {count} encoded chars]", field(head)),
            Preview::EmbeddedUrl(head) => format!("{} [embedded]", field(head)),
            Preview::Url(head) => format!("{}… [URL shortened]", field(head)),
        });
    }
    if slot.format == Format::Unavailable {
        return Ok("<unavailable>".to_owned());
    }
    if matches!(slot.format, Format::Span | Format::Selection) && slot.value.as_map().is_some() {
        let start = slot
            .value
            .num("location")
            .ok_or(TextError::Invalid("slot span location"))?;
        let count = slot.value.num("length").ok_or(TextError::Invalid("slot span length"))?;
        return Ok(match slot.format {
            Format::Selection => format!("{start}:{count}"),
            _ if count == 0 => format!("{start}:0 (0-based)"),
            _ if count == 1 => (start + 1).to_string(),
            _ => format!("{}–{}", start + 1, start + count),
        });
    }
    if slot.format == Format::References {
        let values = slot.value.as_seq().ok_or(TextError::Invalid("slot references"))?;
        return Ok(text_items(values)?.join(", "));
    }
    if slot.format == Format::Toggle {
        match &slot.value {
            Value::Bool(true) => return Ok("on".to_owned()),
            Value::Bool(false) => return Ok("off".to_owned()),
            Value::Text(value) if matches!(value.as_str(), "true" | "1") => return Ok("on".to_owned()),
            Value::Text(value) if matches!(value.as_str(), "false" | "0") => return Ok("off".to_owned()),
            _ => {}
        }
    }
    if matches!(slot.format, Format::Literal | Format::Number) {
        return json(&slot.value, JsonFormat::Literal);
    }
    match slot.value.as_str() {
        Some(value) if slot.placement == Placement::Caption => Ok(caption_field(value)),
        Some(value) => Ok(field(value)),
        None => json(&slot.value, JsonFormat::Literal),
    }
}

#[derive(Clone, Copy, Default)]
pub(crate) struct AtomStyle<'a> {
    pub(crate) short: bool,
    pub(crate) prefix_member: bool,
    pub(crate) omit_states: bool,
    pub(crate) states_to_remove: &'a [usize],
    pub(crate) glyph: Option<&'a str>,
    pub(crate) outside_window: bool,
    pub(crate) shared_index_basis: bool,
    pub(crate) slots: Option<&'a [Slot]>,
    pub(crate) omit_slots: &'a [String],
    pub(crate) omit_actions: &'a [usize],
    pub(crate) action_display: ActionDisplay,
    pub(crate) shared_actions_unavailable: bool,
    pub(crate) shared_missing_enablement: bool,
    pub(crate) shared_selection_evidence: bool,
    pub(crate) column_header_group: bool,
    pub(crate) role_first: bool,
    pub(crate) note_omit_actions: &'a [usize],
    pub(crate) note_slots: &'a [String],
    pub(crate) note_actions: &'a [usize],
    pub(crate) block_slots: &'a [String],
    pub(crate) packed_shared_slots: Option<&'a [String]>,
    pub(crate) toggle_slot: Option<&'a str>,
    pub(crate) visual_row: &'a [String],
    pub(crate) value_overrides: Option<&'a HashMap<String, String>>,
    pub(crate) label_overrides: Option<&'a HashMap<String, String>>,
    pub(crate) include_native_notes: bool,
}

#[derive(Clone, Copy, Default, Eq, PartialEq)]
pub(crate) enum ActionDisplay {
    #[default]
    Summary,
    SharedDescriptions,
    LocalException,
}

pub(crate) fn standard_ax_command(action: &Action) -> bool {
    matches!((action.name.as_str(), action.record.text("kind")),
        ("AXShowMenu", Some("show_menu")) | ("AXPress", Some("invoke"))
        | ("AXConfirm", Some("confirm")) | ("AXCancel", Some("cancel"))
        | ("AXRaise", Some("raise")) | ("AXIncrement", Some("increment"))
        | ("AXDecrement", Some("decrement"))
    )
}

pub(crate) const MENU_HINT: &str = "+menu means this element lists AXShowMenu.";

// Only abbreviate the exact command the compact view would spell AXShowMenu.
// A foreign command, ambiguous catalogue, target path or availability note
// needs the full spelling. The local mark never implies enabled or open.
fn plain_menu(atom: &Atom) -> bool {
    let [command] = atom.actions.as_slice() else { return false };
    command.source == atom.id && command.reference == atom.reference
        && !atom.actions_unavailable && !command.ambiguous
        && command.name == "AXShowMenu" && command.record.text("kind") == Some("show_menu")
        && !command.record.false_flag("available") && command.record.seq("target").is_empty()
}

/// Only the plain command on its own element can use the local menu mark.
/// A command moved into a note must leave its state beside its own element.
pub(super) fn inline_menu(atom: &Atom, style: &AtomStyle<'_>, atoms: &AtomPlan) -> Option<(&'static str, bool)> {
    if !atoms.compact_menu || !plain_menu(atom)
        || style.note_actions.contains(&atom.actions[0].catalogue_index)
        || style.omit_actions.contains(&atom.actions[0].catalogue_index)
    {
        return None;
    }
    let collapsed = atom.states == ["collapsed"] && !style.omit_states && style.states_to_remove.is_empty();
    Some((if collapsed { "+menu collapsed" } else { "+menu" }, collapsed))
}

fn action_spelling(action: &Action, compact: bool, shared_description: bool) -> String {
    let key_only = shared_description || compact && standard_ax_command(action) && !action.ambiguous;
    // Some custom keys are multi-line records whose first field already
    // spells the entire description. Keep the quoted, callable name intact.
    // The name marker distinguishes this case from an undescribed key.
    let embedded = compact && !key_only && !action.ambiguous && action.record.text("kind") == Some("custom")
        && action.name.split_once('\n').and_then(|(first, _)| first.split_once(':'))
            .is_some_and(|(key, value)| !key.is_empty() && value == action.label);
    let mut text = if embedded {
        format!("[name: {}]", quoted(&action.name))
    } else {
        field(if key_only { &action.name } else { &action.label })
    };
    if !key_only && !embedded && (action.ambiguous || action.label != action.name) {
        text.push_str(&format!(" [name: {}]", quoted(&action.name)));
    }
    if action.record.get("available").and_then(Value::as_bool) == Some(false) {
        text.push_str(" (unavailable)");
    }
    if let Some(path) = action.record.get("target").and_then(Value::as_seq) {
        let parts = path.iter().filter_map(Value::as_str).collect::<Vec<_>>();
        if !parts.is_empty() { text.push_str(&format!(" ({})", parts.join("."))); }
    }
    text
}

// Native command keys come from the finite provider vocabulary. Keep their
// exact spellings (including aliases) on the owner even when arbitrary
// custom keys follow. Targeted actions and extra descriptions keep the
// ordinary summary budget. action_spelling retains availability notes.
fn direct_native_key(action: &Action) -> bool {
    !action.ambiguous && action.record.seq("target").is_empty()
        && (standard_ax_command(action) || action.name == action.label
            && matches!(action.record.text("kind"), Some("invoke" | "toggle" | "select" | "add_to_selection"
                | "remove_from_selection" | "expand" | "collapse" | "close" | "show_menu" | "scroll")))
}

fn action_summary(
    mut group: Vec<&Action>, partial: bool, captured_details: bool, display: ActionDisplay,
    omitted: Option<&mut super::OmittedActionKeys>,
) -> String {
    // Keep a stable, short list per owner. read_details retains the captured
    // catalogue, including the exact key for every omitted command.
    group.sort_by(|a, b| {
        let rank = |a: &Action| (a.record.false_flag("available"), a.record.text("kind") == Some("custom"));
        rank(a).cmp(&rank(b)).then_with(|| a.name.cmp(&b.name)).then_with(|| a.label.cmp(&b.label))
            .then_with(|| a.record.seq("target").iter().filter_map(Value::as_str)
                .cmp(b.record.seq("target").iter().filter_map(Value::as_str)))
    });
    group.dedup_by(|later, earlier| later.record == earlier.record);
    let limit = if !captured_details || display != ActionDisplay::Summary {
        group.len()
    } else if partial || group.len() <= 2 {
        2
    } else {
        // The two ordinary entries keep their places. A description earlier
        // in name order must not hide a later, directly usable native key.
        // Keep both the displayed and omitted lists in stable order.
        let tail = &mut group[2..];
        tail.sort_by_key(|action| !direct_native_key(action));
        2 + tail.partition_point(|action| direct_native_key(action))
    };
    let (shown, rest) = group.split_at(limit.min(group.len()));
    let mut visible: Vec<_> = shown.iter().map(|a| {
        action_spelling(a, captured_details, display == ActionDisplay::SharedDescriptions)
    }).collect();
    if !rest.is_empty() {
        let complete = !partial && rest.iter().all(|a| a.record.get("available").and_then(Value::as_bool) != Some(false));
        let count = match (complete, rest.len()) {
            (false, _) => "more action details".to_owned(),
            (true, 1) => "1 more action".to_owned(),
            (true, n) => format!("{n} more actions"),
        };
        let tail = format!("{count} (details: element {})", rest[0].reference);
        // Every spelling includes its command key. Avoid formatting long
        // catalogues, then compare the actual names, labels and targets
        // with the hint they replace. A partial catalogue still needs it.
        if complete && rest.iter().map(|action| action.name.len()).sum::<usize>() < tail.len() {
            let expanded = rest.iter().map(|action| action_spelling(action, captured_details, false))
                .collect::<Vec<_>>().join(", ");
            if expanded.len() < tail.len() {
                visible.push(expanded);
                return visible.join(", ");
            }
        }
        // Only a delivered count with an explicit details destination stands
        // for the remaining keys. Ignore undisplayed descriptions, evidence
        // and provider order. Never retain the previous command names.
        if let Some(output) = omitted.filter(|_| complete) {
            use sha2::{Digest, Sha256};
            let mut digest = Sha256::new();
            for action in rest {
                digest.update((action.name.len() as u64).to_be_bytes());
                digest.update(action.name.as_bytes());
            }
            *output = Some(Box::new(digest.finalize().into()));
        }
        visible.push(tail);
    }
    visible.join(", ")
}

pub(crate) fn action_description_cost(actions: &[Action], display: ActionDisplay) -> usize {
    action_summary(actions.iter().collect(), false, true, display, None).chars().count()
}

pub(crate) fn action_descriptions(actions: &[Action]) -> String {
    actions.iter().filter(|action| action.name != action.label).map(|action| {
        format!("{} [name: {}]", field(&action.label), quoted(&action.name))
    }).collect::<Vec<_>>().join(", ")
}

fn atom_value(slot: &Slot, style: &AtomStyle<'_>) -> Result<(String, bool)> {
    if let Some(value) = style.value_overrides.and_then(|values| values.get(&slot.key)) {
        return Ok((value.clone(), true));
    }
    Ok((slot_value(slot)?, false))
}

pub(crate) fn atom_notes(
    atom: &Atom,
    style: &AtomStyle<'_>,
    include_owner: bool,
) -> Result<Option<String>> {
    let mut fields = Vec::new();
    for slot in atom.slots.iter().filter(|slot| {
        style.note_slots.contains(&slot.key) && !style.omit_slots.contains(&slot.key)
    }) {
        let label = slot.label.map_or_else(|| capitalize_key(&slot.key), str::to_owned);
        fields.push(format!("{label}: {}", atom_value(slot, style)?.0));
    }
    let actions: Vec<_> = atom
        .actions
        .iter()
        .filter(|action| {
            style.note_actions.contains(&action.catalogue_index)
                && !style.note_omit_actions.contains(&action.catalogue_index)
        })
        .map(|action| action_spelling(action, true, false))
        .collect();
    if !actions.is_empty() {
        fields.push(format!("Secondary Actions: {}", actions.join(", ")));
    }
    if fields.is_empty() {
        return Ok(None);
    }
    let prefix = if include_owner {
        format!("{} {}: ", atom.reference, atom.rendered_role())
    } else {
        String::new()
    };
    Ok(Some(prefix + &fields.join(", ")))
}

pub(crate) fn capitalize_key(key: &str) -> String {
    let mut chars = key.chars();
    chars
        .next()
        .into_iter()
        .flat_map(char::to_uppercase)
        .chain(chars.flat_map(char::to_lowercase))
        .collect()
}

fn source_numbers(atoms: &AtomPlan, facts: &[AtomFact]) -> Result<String> {
    let owners = facts
        .iter()
        .map(|fact| {
            atoms
                .atoms
                .get(&fact.key.source)
                .map(|source| source.reference.as_str())
                .or_else(|| atoms.source_references.get(&fact.key.source).map(String::as_str))
                .ok_or(TextError::Invalid("declaration source reference"))
        })
        .collect::<Result<Vec<_>>>()?;
    reference_set(owners.into_iter())
}

pub(super) fn atom_prefix(atom: &Atom, style: &AtomStyle<'_>, collapsed: bool) -> String {
    let mut prefix = if style.role_first && style.glyph.is_none() {
        format!("{} [element {}]", atom.rendered_role(), atom.reference)
    } else {
        let mut lead = atom.reference.clone();
        if let Some(glyph) = style.glyph { lead.push_str(&format!(" {glyph}")); }
        if !style.short && !style.prefix_member {
            lead.push(' ');
            lead.push_str(&atom.rendered_role());
        }
        lead
    };
    if style.column_header_group { prefix.push_str(" (column headers)"); }
    if !style.omit_states && !collapsed {
        let states: Vec<_> = atom
            .states
            .iter()
            .enumerate()
            .filter(|(index, label)| !style.states_to_remove.contains(index) && (!style.short || !shared_state(label)))
            .map(|(_, label)| {
                if style.shared_selection_evidence && label.starts_with("selection unknown [") {
                    "selection unknown"
                } else {
                    label.as_str()
                }
            })
            .collect();
        if !states.is_empty() {
            prefix.push_str(&format!(" ({})", states.join(", ")));
        }
    }
    if style.outside_window {
        prefix.push_str(" (bounds outside observed window)");
    }
    prefix
}

pub(crate) fn atom_lines(
    atom: &Atom, style: &AtomStyle<'_>, atoms: &AtomPlan, mut omitted: Option<&mut super::OmittedActionKeys>,
) -> Result<Vec<String>> {
    let menu = inline_menu(atom, style, atoms);
    let mut prefix = atom_prefix(atom, style, menu.is_some_and(|(_, collapsed)| collapsed));
    let mut captions = Vec::new();
    let mut inline = Vec::new();
    let mut blocks = Vec::new();
    for slot in style.slots.unwrap_or(&atom.slots) {
        if style.note_slots.contains(&slot.key)
            || style.omit_slots.contains(&slot.key)
            || style.toggle_slot == Some(&slot.key)
        {
            continue;
        }
        let (value, overridden) = atom_value(slot, style)?;
        let mut label = if slot.key == "index" && style.shared_index_basis {
            Some("Index")
        } else {
            slot.label
        }
        .map(str::to_owned);
        if slot.key == "itemStatus" && slot.facts.len() > 1 {
            label = Some(format!("Item status [elements {}]", source_numbers(atoms, &slot.facts)?));
        }
        if slot.key == "description" && !style.visual_row.is_empty() {
            let row = reference_set(style.visual_row.iter().map(String::as_str))?;
            label = Some(format!(
                "{} [element {}; same visual row {row}]",
                label.as_deref().unwrap_or("Description"),
                atom.reference
            ));
        }
        if let Some(replacement) = style.label_overrides.and_then(|labels| labels.get(&slot.key)) {
            label = Some(replacement.clone());
        }
        // Only headings are joined across cells. A separate detail must keep
        // the same owner in the row and the independent recovery record.
        let block = style.block_slots.contains(&slot.key);
        let owned_block = (block || slot.placement == Placement::Block)
            && style.packed_shared_slots.is_some_and(|shared| !shared.contains(&slot.key));
        if owned_block && (slot.key != "description" || style.visual_row.is_empty()) {
            label = Some(format!("{} {}", atom.reference, label.as_deref().unwrap_or("Value")));
        }
        let text = label
            .as_deref()
            .map_or_else(|| value.clone(), |label| format!("{label}: {value}"));
        if slot.placement != Placement::Block && block {
            blocks.push(text);
        } else {
            match slot.placement {
                Placement::Caption => captions.push(text),
                Placement::Inline => inline.push(text),
                Placement::Block => {
                    if let Some(original) = slot.value.as_str().filter(|_| !overridden && slot.preview.is_none()) {
                        blocks.push(format!("{}:", label.as_deref().unwrap_or("Value")));
                        // A one-paragraph diff keeps its immediate parent.
                        let indent = if owned_block { "\t" } else { "" };
                        blocks.extend(
                            original
                                .replace("\r\n", "\n")
                                .replace('\r', "\n")
                                .split('\n')
                                .map(|paragraph| format!("{indent}| {}", field(paragraph))),
                        );
                    } else {
                        blocks.push(text);
                    }
                }
            }
        }
    }
    if !captions.is_empty() {
        prefix.push(' ');
        prefix.push_str(&captions.join(" "));
    }
    let mut actions: Vec<(&str, Vec<&Action>)> = Vec::new();
    for action in &atom.actions {
        if style.note_actions.contains(&action.catalogue_index) || style.omit_actions.contains(&action.catalogue_index)
        {
            continue;
        }
        // Keep a short command in the action slot. Placing it before the
        // caption changes the apparent name of otherwise ordinary controls.
        if let Some((mark, _)) = menu {
            inline.push(mark.to_owned());
            continue;
        }
        if action.toolbar_invoke && action.reference == atom.reference {
            inline.push(if atoms.repeated_toolbar_press.contains(&atom.id) {
                format!("Activate: {}", action.name)
            } else {
                format!("Activate: perform_action({})", super::quoted(&action.name))
            });
            continue;
        }
        if action.item_invoke && action.reference == atom.reference {
            inline.push(field(&action.name));
            continue;
        }
        if let Some((_, group)) = actions
            .iter_mut()
            .find(|(owner, _)| *owner == action.reference.as_str())
        {
            group.push(action);
        } else {
            actions.push((&action.reference, vec![action]));
        }
    }
    for (owner, actions) in actions {
        // A local AX pair ending in AXShowMenu keeps both exact keys.
        // Literal captions with commas are quoted. Longer lists can absorb
        // a leading caption, and a bare AXPress may be a cell invoke.
        if atoms.captured_details && owner == atom.reference && !atom.actions_unavailable
            && actions.len() == 2 && atom.actions.len() == 2
            && (actions[0].name == "AXShowMenu") != (actions[1].name == "AXShowMenu")
            && actions.iter().all(|a| a.source == atom.id && standard_ax_command(a)
                && !a.ambiguous && !a.record.false_flag("available") && a.record.seq("target").is_empty())
        {
            inline.push(action_summary(actions, false, true, style.action_display, None));
            continue;
        }
        let label = if owner == atom.reference {
            if atoms.captured_details && actions.iter().any(|a| standard_ax_command(a)) {
                "Actions".to_owned()
            } else {
                "Secondary Actions".to_owned()
            }
        } else {
            format!("Secondary Actions [element {owner}]")
        };
        let partial = atoms.atoms.get(&actions[0].source).is_none_or(|source| source.actions_unavailable);
        let direct = omitted.as_deref_mut().filter(|_| owner == atom.reference);
        let summary = action_summary(actions, partial, atoms.captured_details, style.action_display, direct);
        inline.push(format!("{label}: {summary}"));
    }
    if atom.actions_unavailable && !style.shared_actions_unavailable {
        inline.push("Action list: incomplete".to_owned());
    }
    if atom.enablement == super::lines::Enablement::Missing && !style.shared_missing_enablement {
        inline.push(super::lines::MISSING_ENABLEMENT.to_owned());
    }
    if !inline.is_empty() {
        prefix.push_str(if captions.is_empty() { " " } else { ", " });
        prefix.push_str(&inline.join(", "));
    }
    if let Some(caption) = atoms.folded_captions.get(&atom.id) {
        prefix.push_str(caption);
    }
    for declaration in &atom.declarations {
        let owners = source_numbers(atoms, &declaration.facts)?;
        let label = match declaration.attribute.as_str() {
            "valueDescription" => "Value description",
            "rangeDescription" => "Range description",
            "roleDescription" => "Native role description",
            "role" => "Native role",
            "description" => "Description",
            label => label,
        };
        blocks.push(format!(
            "{label} [elements {owners}]: {}",
            json(&declaration.value, JsonFormat::Literal)?
        ));
    }
    if style.include_native_notes {
        if let Some(note) = atom_notes(atom, style, false)? {
            blocks.push(format!("Native: {note}"));
        }
    }
    let mut lines = vec![prefix];
    lines.extend(blocks.into_iter().map(|block| format!("\t{block}")));
    Ok(lines)
}

pub(super) fn inspect_subtree(reference: &str) -> String {
    format!("Inspect subtree: app.element({reference}).read()")
}

pub(crate) fn coverage_lines(atom: &Atom) -> Vec<String> {
    let coverage = &atom.coverage;
    if coverage.unexpanded_menu {
        return Vec::new();
    }
    let mut lines = Vec::new();
    if let Some((start, total)) = coverage.start.zip(coverage.total) {
        let read = coverage.read.map_or_else(|| "?".to_owned(), |read| read.to_string());
        let mut count = format!("{read}/{total} read");
        if start != 0 {
            count.push_str(&format!(", offset {start}"));
        }
        if coverage.next.is_some() {
            count.push_str("; partial; cursor below");
        } else if coverage.end == Some(total) {
            if coverage.read.is_some_and(|read| read < total - start) {
                count.push_str("; partial; unavailable native slots");
            }
            count.push_str("; end of direct children");
        } else {
            count.push_str("; partial; read()");
        }
        lines.push(format!("Children: {count}"));
    } else if coverage.partial() {
        let mut count = match (coverage.read, coverage.total) {
            (Some(read), Some(total)) => format!("{read}/{total} read"),
            (_, Some(total)) => format!("total {total}"),
            _ => "total unknown".to_owned(),
        };
        if let Some(reason) = &coverage.reason {
            count.push_str(&format!("; partial: {}", field(reason)));
        }
        if coverage.next.is_some() {
            count.push_str("; cursor below");
        }
        lines.push(format!("Children: {count}"));
        if coverage.next.is_none() && !coverage.enumeration_unsupported {
            lines.push(inspect_subtree(&atom.reference));
        }
    }
    lines.extend(
        coverage
            .omissions
            .iter()
            .map(|omission| format!("Omitted: {}", field(omission))),
    );
    lines
}

pub(crate) fn remember(
    atom: &Atom,
    atoms: &AtomPlan,
    depth: usize,
    context: &[(String, String)],
    style: &AtomStyle<'_>,
    related: Vec<String>,
    recovery: &[String],
    local_summary: bool,
) -> Result<RenderedNode> {
    let indent = "\t".repeat(depth);
    let mut omitted_action_keys = None;
    let own = atom_lines(atom, style, atoms, local_summary.then_some(&mut omitted_action_keys))?;
    let mut no_state = AtomStyle {
        omit_states: true,
        ..*style
    };
    no_state.include_native_notes = false;
    let content = atom_lines(atom, &no_state, atoms, None)?
        .into_iter()
        .next()
        .ok_or(TextError::Invalid("atom content"))?;
    let coverage: Vec<_> = coverage_lines(atom)
        .into_iter()
        .map(|line| format!("{indent}\t{line}"))
        .collect();
    let text = own
        .iter()
        .map(|line| format!("{indent}{line}"))
        .chain(coverage.iter().cloned())
        .collect::<Vec<_>>()
        .join("\n");
    let hints = coverage
        .into_iter()
        .chain(recovery.iter().map(|hint| format!("{indent}\t{hint}")))
        .collect();
    Ok(RenderedNode {
        reference: atom.reference.clone(),
        parent: atom.parent.and_then(|id| atoms.source_references.get(&id).cloned()),
        depth,
        text,
        content: format!("{indent}{content}"),
        hints,
        related,
        partial: atom.coverage.partial() && !atom.coverage.unexpanded_menu,
        layout: context.to_vec(),
        omitted_action_keys,
        enablement: atom.enablement,
    })
}
