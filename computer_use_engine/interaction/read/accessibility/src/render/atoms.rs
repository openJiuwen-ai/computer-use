// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Build the selected display fields after layout and before text generation.

use std::collections::{HashMap, HashSet};

use super::super::numbering::NodeId;
use super::super::projection::{FactKey, Projection, ProjectionNode};
use super::super::value::Value;
use super::lines::{
    capabilities, defer_compact_action, embedded, reference_set, role, role_selection,
    secondary_actions, state_labels, text_items, Fields,
};
use super::text::{json, JsonFormat};
use super::{field as scalar_field, quoted, RenderedNode, TextError};

mod demand;
mod finalize;
pub(crate) use demand::select as select_fields;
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
    usage: crate::work::Usage,
    pub(crate) key: String,
    pub(crate) label: Option<&'static str>,
    pub(crate) value: Value,
    pub(crate) format: Format,
    pub(crate) placement: Placement,
    pub(crate) facts: Vec<AtomFact>,
    pub(crate) protection: Option<&'static str>,
    pub(crate) complete_caption: bool,
    preview: Option<Preview>,
}

impl Slot {
    pub(crate) fn display_caption(
        key: String, value: Value, facts: Vec<AtomFact>, usage: crate::work::Usage,
    ) -> Self {
        Self { usage, key, label: None, value, format: Format::Text, placement: Placement::Caption, facts,
            protection: None, complete_caption: true, preview: None }
    }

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
    pub(crate) description_alias: bool,
    pub(crate) catalogue_index: usize,
    pub(crate) record: Value,
}

#[derive(Clone, Debug, Default)]
pub(crate) struct Coverage {
    pub(crate) observation_only: bool,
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
    usage: crate::work::Usage,
    pub(crate) id: NodeId,
    pub(crate) reference: String,
    pub(crate) parent: Option<NodeId>,
    pub(crate) role: String,
    pub(crate) source_description: bool,
    pub(crate) states: Vec<String>,
    pub(crate) slots: Vec<Slot>,
    pub(crate) actions: Vec<Action>,
    /// Completeness governs grouping. An observation-level warning can
    /// cover the notice without making the underlying catalogue complete.
    pub(crate) actions_unavailable: bool,
    pub(super) catalogue_notice: bool,
    pub(super) enablement: super::lines::Enablement,
    pub(crate) coverage: Coverage,
    pub(crate) declarations: Vec<Declaration>,
    pub(crate) dispositions: Vec<Disposition>,
    pub(crate) claims: Vec<Claim>,
}

#[derive(Default)]
pub(crate) struct AtomPlan {
    pub(crate) demand: crate::content::DisplayDemand,
    pub(crate) atoms: HashMap<NodeId, Atom>,
    pub(crate) captured_details: bool,
    pub(crate) roots: Vec<NodeId>,
    pub(crate) order: Vec<NodeId>,
    pub(crate) focused: Option<NodeId>,
    pub(crate) selected: Vec<NodeId>,
    pub(crate) shared_index_basis: bool,
    repeated_toolbar_press: HashSet<NodeId>,
    folded_captions: HashMap<NodeId, String>,
    pub(crate) source_references: HashMap<NodeId, String>,
    pub(crate) deferred_native_urls: Vec<Value>,
    pub(crate) deferred_native_url_peers: Vec<Vec<NodeId>>,
}

impl AtomPlan {
    pub(crate) fn covers(&self, targets: &[NodeId]) -> bool {
        self.order.len() == self.atoms.len()
            && targets.iter().all(|id| self.source_references.contains_key(id))
            && targets.iter().copied().filter(|&id| self.demand.full(id)).eq(self.order.iter().copied())
            && self.order.iter().all(|id| self.atoms.contains_key(id))
    }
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
    Value::text(text.to_owned())
}

fn one_ref(reference: &str) -> Value {
    Value::Seq(vec![value_text(reference)])
}

struct AtomBuilder<'a> {
    projection: &'a Projection,
    node: &'a ProjectionNode,
    options: &'a AtomOptions<'a>,
    demand: &'a crate::content::DisplayDemand,
    slots: Vec<Slot>,
    dispositions: Vec<Disposition>,
    claims: Vec<Claim>,
}

pub(crate) fn source_facts(node: &ProjectionNode, attribute: &str) -> Vec<AtomFact> {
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
        key: &'static str,
        label: Option<&'static str>,
        value: Value,
        format: Format,
        placement: Placement,
        protection: Option<&'static str>,
        attributes: &[&str],
    ) -> Result<()> {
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
            usage: self.projection.work.slot(self.demand.audit, self.projection.root, self.node.id, self.node.id, key),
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

    fn materialize(&mut self, choice: demand::Choice, folded: &[NodeId]) -> Result<()> {
        use demand::{Choice, Field, Payload};

        let node = self.node;
        match choice {
            Choice::Show(Field { key, label, format, placement, protection, payload }) => {
                let value = match payload {
                    Payload::Native => node.field(key).cloned().unwrap_or(Value::Null),
                    Payload::Text(text) | Payload::Popup(text) => value_text(text),
                    Payload::Reference => one_ref(node.text(key).ok_or(TextError::Invalid("selected reference"))?),
                    Payload::ErrorTargets => Value::Seq(node.seq("errorRelations").iter()
                        .flat_map(|relation| relation.seq("targets").iter().cloned()).collect()),
                    Payload::DeferredOperation => value_text("deferred"),
                    Payload::Capability => value_text("unavailable"),
                };
                let enabled = if node.field("enabledReport").is_some() { "enabledReport" } else { "enabled" };
                let mut popup;
                let fields: &[&str] = match payload {
                    Payload::DeferredOperation => &[enabled, "capabilities"],
                    Payload::Capability => &["capabilities"],
                    Payload::Popup(state) => {
                        popup = state_attributes(node, state);
                        popup.push(key);
                        &popup
                    }
                    _ => &[key],
                };
                self.add(key, label, value, format, placement, protection, fields)?;
            }
            Choice::Equivalent { key, slot, target } => self.equivalent(key, slot, target),
            Choice::Details { key, collection } => {
                self.defer_known(key);
                if collection { self.claim(node, key, node.id, ClaimKind::Display); }
            }
            Choice::SelectionSummary => {
                self.mark(source_facts(node, "selectionRange"), "selection-summary", node.id, DispositionKind::Equivalent);
                self.claim(node, "selectionRange", node.id, ClaimKind::TextSelectionSummary);
            }
            Choice::SharedStatus => {
                for &id in folded {
                    let Some(source) = self.projection.node(id).filter(|source| source.text("itemStatus") == Some("")) else {
                        continue;
                    };
                    let facts = source_facts(source, "itemStatus");
                    self.mark(facts.iter().cloned(), "itemStatus", node.id, DispositionKind::Equivalent);
                    self.claim(source, "itemStatus", node.id, ClaimKind::Shared);
                    self.slots.last_mut().filter(|item| item.key == "itemStatus")
                        .ok_or(TextError::Invalid("missing selected status"))?.facts.extend(facts);
                }
            }
        }
        Ok(())
    }
}

fn state_attributes<'a>(node: &'a ProjectionNode, label: &str) -> Vec<&'a str> {
    let attribute = match label {
        "enabled" | "disabled" | "reported disabled" => "enabled",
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
        "text-input" | super::lines::TEXT_REPLACEMENT | super::lines::TYPING_UNAVAILABLE
            | "replace unavailable" => "capabilities",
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
        "accessibility focus" => "accessibilityFocused",
        "virtualized" => "virtualized",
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
        observation_only: super::lines::observation_only(node),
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
    distinguish_invoke: &HashSet<NodeId>,
) -> Result<Vec<Action>> {
    let mut result = Vec::new();
    for owner in std::iter::once(node.id).chain(folded.iter().copied()) {
        let source = projection.node(owner).ok_or(TextError::Invalid("atom action owner"))?;
        // The disabled state remains next to the ID. Its catalogue stays
        // inspectable, but a self-action is not a current activation route.
        let disabled = options.compact && options.captured_details && super::lines::disabled_catalogue(source);
        let catalogue = source.seq("actions");
        let commands = crate::facts::provider::CommandContext::new(catalogue);
        let keys = crate::action_keys::aliases(catalogue);
        let mut selected = secondary_actions(source, &commands).into_iter().peekable();
        for (index, action) in catalogue.iter().enumerate() {
            // A filtered subsequence in source order. Consume each occurrence
            // exactly once, including disabled, deferred and identical entries.
            let secondary = selected.next_if(|entry| std::ptr::eq(*entry, action)).is_some();
            if disabled && super::lines::suppressed_self_command(action) {
                continue;
            }
            let named_command = options.compact && toolbar_invoke(projection, source, action);
            let item_invoke = options.compact && item_invoke(projection, source, action);
            let separate = action.text("kind") == Some("invoke") && distinguish_invoke.contains(&owner);
            if !named_command && !item_invoke && !separate && !secondary {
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
            let conflict = commands.conflicting_descriptions(action);
            let key = keys.get(name).map(String::as_str).unwrap_or(name);
            let label = if key != name {
                crate::action_keys::explanation(action, key).unwrap_or(key)
            } else if !conflict && (named_command || options.compact && super::lines::sort_command(source, action)) {
                name
            } else {
                action.text("description").filter(|label| !label.is_empty()).unwrap_or(name)
            };
            let ambiguous = conflict && label != key || commands.ambiguous(name, label);
            result.push(Action {
                source: owner,
                reference: source.reference.clone(),
                name: key.to_owned(),
                label: label.to_owned(),
                ambiguous,
                toolbar_invoke: named_command,
                item_invoke,
                description_alias: false,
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
    subject: &demand::Subject,
    options: &AtomOptions<'_>,
    folded: &[NodeId],
    demand: &crate::content::DisplayDemand,
    choices: &[demand::Choice],
) -> Result<Atom> {
    use super::lines::{has_selection, text_selection_descendants};
    use DispositionKind::Inline;

    let usage = projection.work.atom(demand.audit, projection.root, node.id);
    let mut builder = AtomBuilder {
        projection,
        node,
        options,
        demand,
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
    let show_value = subject.show_value;
    let toggle = super::lines::binary_value(node);
    let selected_descendants = focused
        && !has_selection(node)
        && !matches!(raw_role, "application" | "window")
        && !text_selection_descendants(projection, node)?.is_empty();
    let mut states = state_labels(
        node,
        options.compact,
        focused,
        selected_descendants,
        toggle.is_some(),
        show_value,
    )?;
    let popup = node.flag("hasPopup") && choices.iter().any(|choice| {
        matches!(choice, demand::Choice::Show(demand::Field { payload: demand::Payload::Popup(_), .. }))
    });
    if popup {
        states.retain(|state| !matches!(state.as_str(), "expanded" | "collapsed"));
    }
    let mut enablement = super::lines::enablement(node);
    if options.compact && options.captured_details && enablement == super::lines::Enablement::Implicit
        && demand.contrast_enabled.contains(&node.id)
    {
        states.push("enabled".to_owned());
        enablement = super::lines::Enablement::Explicit;
    }
    for label in &states {
        let attributes = state_attributes(node, label);
        let facts: Vec<_> = attributes.iter().flat_map(|key| source_facts(node, key)).collect();
        builder.mark(facts, &format!("state:{label}"), node.id, Inline);
        for attribute in attributes {
            builder.claim(node, attribute, node.id, ClaimKind::Display);
        }
    }
    if let Some(position) = demand.zones.get(&node.id) { states.push((*position).to_owned()); }
    if matches!(demand.part_content.get(&node.id), Some(crate::content::MemberMode::Decoration)) {
        states.push("icon".to_owned());
    }
    if options.compact && show_value && toggle.is_some() {
        builder.equivalent("toggleState", "value", None);
    }
    if node.field("expanded").is_some()
        && node.field("expanded") == node.field("disclosing")
        && (popup || states.iter().any(|label| matches!(label.as_str(), "expanded" | "collapsed")))
    {
        builder.equivalent("disclosing", if popup { "hasPopup" } else { "state:disclosure" }, None);
    }

    for &choice in choices {
        builder.materialize(choice, folded)?;
    }
    let declarations = declarations(projection, &mut builder)?;
    let mut actions = actions(projection, node, options, folded, &demand.distinguish_invoke)?;
    if options.compact && options.captured_details && demand.described_commands.contains(&node.id) {
        for action in &mut actions {
            action.description_alias = action.source == node.id && !action.ambiguous
                && action.record.text("kind") == Some("custom") && action.record.seq("target").is_empty()
                && !action.record.false_flag("available") && action.record.text("description") == Some(&action.label)
                && crate::facts::empty_action_envelope(&action.name, &action.label);
        }
    }
    Ok(Atom {
        usage,
        id: node.id,
        reference: node.reference.clone(),
        parent: subject.parent,
        role: role_label,
        source_description,
        states,
        slots: builder.slots,
        actions,
        actions_unavailable: node.flag("actionsUnavailable"),
        catalogue_notice: super::lines::catalogue_notice(node),
        enablement,
        coverage: coverage(node)?,
        declarations,
        dispositions: builder.dispositions,
        claims: builder.claims,
    })
}

#[cfg(test)]
pub(crate) fn plan_atoms(projection: &Projection, options: &AtomOptions<'_>) -> Result<AtomPlan> {
    let mut budget = Default::default();
    let selected = demand::select(projection, options, Default::default(), &Default::default(), &mut budget)?;
    selected_atoms(projection, options, selected, &mut budget)
}

pub(crate) fn selected_atoms(
    projection: &Projection, options: &AtomOptions<'_>, selected: demand::Selection,
    budget: &mut crate::delivery_budget::DeliveryBudget<'_>,
) -> Result<AtomPlan> {
    let demand::Selection { subjects, choices, demand, urls } = selected;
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
        demand,
        atoms: HashMap::with_capacity(subjects.len()),
        order: Vec::with_capacity(subjects.len()),
        captured_details: options.captured_details,
        roots: projection.roots.clone(),
        focused: options.focused,
        source_references,
        deferred_native_urls: urls.destinations,
        deferred_native_url_peers: urls.peer_groups,
        ..AtomPlan::default()
    };
    let mut toolbar_examples = HashSet::new();
    for subject in subjects {
        budget.step()?;
        let id = subject.id;
        let node = projection.node(id).ok_or(TextError::Invalid("atom target"))?;
        let mut atom = plan_atom(
            projection, node, &subject, options, folded.get(&id).map_or(&[], Vec::as_slice),
            &atoms.demand, &choices[subject.choices.clone()],
        )?;
        if atoms.demand.passive_frames.contains(&id) {
            if options.captured_details && atom.role == "container" && !atom.source_description
                && atom.slots.is_empty() && atom.states.is_empty() && atom.declarations.is_empty()
                && atom.actions.is_empty() && !atom.actions_unavailable && !atom.coverage.partial()
                && !atom.coverage.unexpanded_menu && !atom.coverage.observation_only
                && atom.claims.iter().all(|c| c.fact.source == id && c.fact.attribute == "role")
                && atom.dispositions.iter().all(|d| d.kind == DispositionKind::Details
                    || d.fact.key.source == id && d.fact.key.attribute == "role")
            {
                for row in &mut atom.dispositions { row.kind = DispositionKind::Details; }
                atom.claims.clear();
            } else {
                atoms.demand.passive_frames.remove(&id);
            }
        }
        // Show the call syntax once per toolbar or aligned strip of single
        // controls. Each owner retains its command in the body and delta.
        if options.captured_details && atom.actions.iter().any(|a| {
            a.toolbar_invoke && a.source == id && !a.ambiguous && !atom.actions_unavailable
        }) && atoms.demand.toolbar_strips.get(&id).copied().or(node.parent)
            .is_some_and(|owner| !toolbar_examples.insert(owner)) {
            atoms.repeated_toolbar_press.insert(id);
        }
        if node.flag("selected") {
            atoms.selected.push(id);
        }
        atoms.order.push(id);
        atoms.atoms.insert(id, atom);
    }
    Ok(atoms)
}

/// Only structural descriptions may be read from a shared prefix. A target's
/// selection, actions, current values and restrictions remain locally visible.
pub(crate) fn shared_state(label: &str) -> bool {
    label == "reports focus" || label.starts_with("heading level ") || label.ends_with(" landmark")
}

impl Atom {
    pub(super) fn contribute_prefix(&self, keys: &[String]) {
        self.usage.contribute_prefix();
        for slot in self.slots.iter().filter(|slot| keys.contains(&slot.key)) {
            slot.usage.contribute_prefix();
        }
    }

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
    if let Some(reference) = slot.key.strip_prefix("field-display:") {
        let value = slot.value.as_str().ok_or(TextError::Invalid("display caption"))?;
        // Keep the address of a distinct inscription on its control.
        // This is a source reference, never a number parsed from the text.
        return Ok(format!("[text {reference}: {}]", quoted(value)));
    }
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
    pub(crate) toggle: Option<crate::content::readable::Toggle>,
    pub(crate) outside_window: bool,
    pub(crate) shared_index_basis: bool,
    pub(crate) slots: Option<&'a [Slot]>,
    pub(crate) omit_slots: &'a [String],
    pub(crate) omit_actions: &'a [usize],
    pub(crate) action_display: ActionDisplay,
    pub(crate) shared_actions_unavailable: bool,
    pub(crate) shared_missing_enablement: bool,
    pub(crate) shared_selection_evidence: bool,
    pub(crate) shared_replacement: bool,
    pub(crate) shared_marker_input: bool,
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

pub(crate) fn direct_action_label<'a>(captured: bool, actions: impl IntoIterator<Item = &'a Action>) -> &'static str {
    if captured && actions.into_iter().any(standard_ax_command) { "Actions" } else { "Secondary Actions" }
}

/// A complete local spelling, without paths, ambiguity or per-item qualifiers.
/// It remains a different command on every numbered receiver.
pub(crate) fn plain_menu(action: &Action) -> bool {
    action.record.text("kind") == Some("show_menu")
        && !action.ambiguous && !action.item_invoke && !action.toolbar_invoke
        && (standard_ax_command(action) || action.name == action.label)
        && action.record.get("available").and_then(Value::as_bool) != Some(false)
        && action.record.get("target").is_none_or(|v| *v == Value::Null || v.as_seq().is_some_and(|s| s.is_empty()))
}

fn action_spelling(action: &Action, compact: bool, shared_description: bool) -> String {
    let key_only = shared_description || compact && standard_ax_command(action) && !action.ambiguous;
    let mut text = field(if key_only { &action.name } else { &action.label });
    if !key_only && !(compact && action.description_alias) && (action.ambiguous || action.label != action.name) {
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
    } else if group.len() <= 2 {
        2
    } else {
        // The two ordinary entries keep their places. A description earlier
        // in name order must not hide a later, directly usable native key.
        // This is also true for keys already seen on a partial page. Its
        // incomplete notice remains independent of the known commands.
        // Keep both the displayed and omitted lists in stable order.
        // Calling out the difference between an invoke and a menu must not
        // displace an already visible third operation such as window zoom.
        let competing = group[..2].iter().any(|a| a.record.text("kind") == Some("invoke"))
            && group.iter().any(|a| a.record.text("kind") == Some("show_menu"));
        let base = 2 + usize::from(competing);
        let tail = &mut group[base..];
        tail.sort_by_key(|action| !direct_native_key(action));
        base + tail.partition_point(|action| direct_native_key(action))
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
        if complete && rest.iter().map(|action| {
            if action.description_alias { action.label.len() } else { action.name.len() }
        }).sum::<usize>() < tail.len() {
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

fn atom_value(slot: &Slot, style: &AtomStyle<'_>) -> Result<String> {
    if let Some(value) = style.value_overrides.and_then(|values| values.get(&slot.key)) {
        return Ok(value.clone());
    }
    slot_value(slot)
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
        slot.usage.consume();
        let label = slot.label.map_or_else(|| capitalize_key(&slot.key), str::to_owned);
        fields.push(format!("{label}: {}", atom_value(slot, style)?));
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

pub(super) fn atom_prefix(atom: &Atom, style: &AtomStyle<'_>) -> String {
    use crate::content::readable::Toggle;
    let mut prefix = if style.role_first && style.toggle.is_none() {
        format!("{} [element {}]", atom.rendered_role(), atom.reference)
    } else {
        let mut lead = atom.reference.clone();
        if let Some(Toggle::Glyph(glyph)) = style.toggle { lead.push_str(&format!(" {glyph}")); }
        if !style.short && !style.prefix_member {
            lead.push(' ');
            lead.push_str(&atom.rendered_role());
        }
        lead
    };
    if style.column_header_group { prefix.push_str(" (column headers)"); }
    // A verbal toggle represents the original value. It belongs with the
    // states visually but remains part of a state-free comparison caption.
    let value = match style.toggle { Some(Toggle::State(s)) => Some(s), _ => None };
    if !style.omit_states || value.is_some() {
        let states: Vec<_> = value.into_iter().chain(atom
            .states
            .iter()
            .enumerate()
            .filter(|(index, label)| !style.omit_states && !style.states_to_remove.contains(index)
                && !(style.shared_replacement && label.as_str() == super::lines::TEXT_REPLACEMENT)
                && !(style.shared_marker_input && matches!(label.as_str(), "clickable" | "focusable"))
                && (!style.short || !shared_state(label)))
            .map(|(_, label)| {
                if style.shared_selection_evidence && label.starts_with("selection unknown [") {
                    "selection unknown"
                } else {
                    label.as_str()
                }
            }))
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
    atom: &Atom, style: &AtomStyle<'_>, atoms: &AtomPlan, omitted: Option<&mut super::OmittedActionKeys>,
) -> Result<Vec<String>> {
    compose_lines(atom, style, atoms, omitted, None)
}

fn compose_lines(
    atom: &Atom, style: &AtomStyle<'_>, atoms: &AtomPlan, mut omitted: Option<&mut super::OmittedActionKeys>,
    content: Option<&mut String>,
) -> Result<Vec<String>> {
    atom.usage.consume();
    let mut prefix = atom_prefix(atom, style);
    let header = prefix.len();
    let mut captions = Vec::new();
    let mut inline = Vec::new();
    let mut blocks = Vec::new();
    if let Some(&crate::content::Fitted::CompoundTitle(control)) = atoms.demand.fitted.get(&atom.id) {
        // A preview or a protected title can veto the proposed sharing.
        // Only refer to the button after the actual field transfer.
        if atom.dispositions.iter().any(|field| field.kind == DispositionKind::Equivalent
            && field.target == control && field.slot == "name")
        {
            if let Some(reference) = atoms.source_references.get(&control) {
                captions.push(format!("(same title as button {reference})"));
            }
        }
    }
    for slot in style.slots.unwrap_or(&atom.slots) {
        if style.note_slots.contains(&slot.key) || style.omit_slots.contains(&slot.key) {
            continue;
        }
        slot.usage.consume();
        if style.toggle_slot == Some(&slot.key) { continue; }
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
        if slot.placement == Placement::Block && slot.preview.is_none()
            && style.value_overrides.is_none_or(|values| !values.contains_key(&slot.key))
        {
            if let Some(original) = slot.value.as_str() {
                blocks.push(format!("{}:", label.as_deref().unwrap_or("Value")));
                let indent = if owned_block { "\t" } else { "" };
                // Keep blank and final paragraphs and normalize CRLF once.
                let normalized;
                let body = if original.contains('\r') {
                    normalized = original.replace("\r\n", "\n").replace('\r', "\n");
                    normalized.as_str()
                } else { original };
                blocks.extend(body.split('\n').map(|paragraph| format!("{indent}| {}", field(paragraph))));
                continue;
            }
        }
        let value = atom_value(slot, style)?;
        let text = match label { Some(label) => format!("{label}: {value}"), None => value };
        match slot.placement {
            Placement::Caption if !block => captions.push(text),
            Placement::Inline if !block => inline.push(text),
            _ => blocks.push(text),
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
        let label = if owner == atom.reference {
            if atom.coverage.observation_only {
                "Reported actions".to_owned()
            } else {
                direct_action_label(atoms.captured_details, actions.iter().copied()).to_owned()
            }
        } else {
            format!("Secondary Actions [element {owner}]")
        };
        let partial = atoms.atoms.get(&actions[0].source).is_none_or(|source| source.actions_unavailable);
        let direct = omitted.as_deref_mut().filter(|_| owner == atom.reference);
        let summary = action_summary(actions, partial, atoms.captured_details, style.action_display, direct);
        inline.push(format!("{label}: {summary}"));
    }
    if atom.catalogue_notice && !style.shared_actions_unavailable {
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
    // An independent update retains the first line without state labels.
    // Notes are separate blocks. The entire body after the header is shared.
    if let Some(content) = content {
        if style.omit_states || atom.states.is_empty() {
            content.push_str(&prefix);
        } else {
            content.push_str(&atom_prefix(atom, &AtomStyle { omit_states: true, ..*style }));
            content.push_str(&prefix[header..]);
        }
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
    format!("Inspect subtree: {}", subtree_call(reference))
}

pub(super) fn subtree_call(reference: &str) -> String {
    format!("app.element({reference}).read()")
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
        if coverage.observation_only && (coverage.next.is_some() || coverage.end != Some(total)) {
            count.push_str("; partial");
        } else if coverage.next.is_some() {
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
        if coverage.next.is_some() && !coverage.observation_only {
            count.push_str("; cursor below");
        }
        lines.push(format!("Children: {count}"));
        if coverage.next.is_none() && !coverage.enumeration_unsupported && !coverage.observation_only {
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
    let mut content = indent.clone();
    let own = compose_lines(atom, style, atoms, local_summary.then_some(&mut omitted_action_keys), Some(&mut content))?;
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
        content,
        hints,
        related,
        partial: atom.coverage.partial() && !atom.coverage.unexpanded_menu,
        layout: context.to_vec(),
        omitted_action_keys,
        enablement: atom.enablement,
        // A shared declaration counts as explicit too. Its occurrence
        // remains in the atom even when the per-row style suppresses it.
        implicit_invocation: !atom.actions.iter().any(|action| {
            action.source == atom.id && action.record.text("kind") == Some("invoke")
        }),
    })
}
