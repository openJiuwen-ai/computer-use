// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Prepare a public compact root and retain its exact presentation plans.

use std::{collections::HashSet, sync::Arc};

use super::{
    accounting::{self, deferred_actions, selection_summary_refs, AccountingPart, AccountingRequest},
    capture::{FailedPreparation, PreparedCapture},
    collections::{self, CollectionDocument, CollectionError},
    content::{self, readable::ReadablePlan, ContentError, FieldContentPlan},
    delivery_budget::{DeliveryBudget, DeliveryInterrupted},
    diff::{self, CurrentTree, DisplayOptions, InvalidPreparedComparison, Scope},
    disclosure::{
        self, coverage::{self, CoverageBlock, CoverageError, CoveragePlan},
        groups::{self, GroupDisclosurePlan, GroupError, GroupPolicy, GroupRequest, WindowContext},
        DisclosureError, DisclosurePlan, DisclosurePolicy,
    },
    geometric::{BlockId, GeometricContext, GeometricPlan, GeometryError},
    geometry::{outside_window_fields, viewport_ranges, ViewportKind, ViewportRange},
    numbering::NodeId,
    projection::{Projection, ProjectionError},
    render::{
        atoms::{finalize_atoms, plan_atoms, policy, AtomFinalizeOptions, AtomOptions, AtomPlan, DispositionKind},
        details::DetailSource,
        fallback::{self, append_scoped, FailureStage, PresentationFailure},
        geometric::{groups as group_text, render_geometric, GeometricRendered, WriterOptions},
        lines::reference_set,
        RenderedPart, RenderedSection, RenderedSnapshot, TextError,
    },
    value::Value,
    sharing::{
        capture_sharing_evidence, plan_sharing, plan_text_slices, SharingError, SharingPlan, SharingRequest,
        TextSliceDocument, TextSliceRequest,
    },
};

#[derive(Debug)]
pub(crate) enum CompactError {
    MissingRoot,
    Source(ProjectionError),
    Geometry(GeometryError),
    Disclosure(DisclosureError),
    Content(ContentError),
    Collection(CollectionError),
    Group(GroupError),
    Sharing(SharingError),
    Coverage(CoverageError),
    Render(TextError),
}

impl From<DeliveryInterrupted> for CompactError {
    fn from(interrupted: DeliveryInterrupted) -> Self {
        Self::Render(interrupted.into())
    }
}

pub(crate) struct CompactRoot {
    pub(crate) projection: Arc<Projection>,
    pub(crate) interface: GeometricPlan,
    flow_render: std::sync::OnceLock<GeometricRendered>,
    pub(crate) atoms: AtomPlan,
    pub(crate) disclosure: DisclosurePlan,
    pub(crate) collections: CollectionDocument,
    pub(crate) fields: FieldContentPlan,
    pub(crate) groups: GroupDisclosurePlan,
    pub(crate) sharing: SharingPlan,
    pub(crate) coverage: CoveragePlan<BlockId>,
    folded_outline_members: HashSet<NodeId>,
    pub(crate) viewport_notes: Vec<ViewportNote>,
    outside_viewport: HashSet<NodeId>,
    intersects_viewport: HashSet<NodeId>,
    pub(crate) slices: TextSliceDocument,
    pub(crate) readable: ReadablePlan,
    pub(crate) outside_window_fields: HashSet<NodeId>,
    pub(crate) deferred_native_fields: Vec<Value>,
}

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) struct ViewportNote {
    pub(crate) owner: String,
    pub(crate) kind: ViewportKind,
    pub(crate) outside: String,
    pub(crate) intersecting_edge: String,
    pub(crate) unknown: String,
    pub(crate) page_text: String,
}

impl ViewportNote {
    fn heading(&self) -> String {
        let scope = match self.kind {
            ViewportKind::Window => "Window bounds",
            ViewportKind::ScrollArea => "Viewport bounds",
        };
        format!("{scope} of element {} (reported geometry)", self.owner)
    }

    pub(crate) fn text(&self) -> String {
        let bounds = [("outside", &self.outside), ("intersect edge", &self.intersecting_edge), ("unknown", &self.unknown)]
            .into_iter().filter(|(_, refs)| !refs.is_empty()).map(|(label, refs)| format!("{label}: {refs}"))
            .collect::<Vec<_>>();
        let mut text = self.heading();
        if !self.page_text.is_empty() {
            text.push_str(&format!(". Page text in viewport: {}", self.page_text));
        }
        if !bounds.is_empty() {
            text.push_str(if self.page_text.is_empty() { ": " } else { ". " });
            text.push_str(&bounds.join("; "));
        }
        text.push('.');
        text
    }

    pub(crate) fn removed_text(&self) -> String {
        let record = if self.outside.is_empty() && self.intersecting_edge.is_empty() && self.unknown.is_empty() {
            "previous page text no longer confirmed"
        } else {
            "previous clipping report no longer shown"
        };
        format!("{}: {record}.", self.heading())
    }
}

fn viewport_note(
    projection: &Projection, atoms: &AtomPlan, owner: NodeId, range: ViewportRange, is_displayed: impl Fn(NodeId) -> bool,
) -> Result<Option<ViewportNote>, TextError> {
    if range.page_text.is_empty() && range.outside.is_empty() && range.intersects_edge.is_empty() { return Ok(None); }
    let display_ref = |id| {
        is_displayed(id).then(|| projection.node(id)).flatten().map(|node| node.reference.as_str())
    };
    let Some(owner) = display_ref(owner) else { return Ok(None); };
    let references = |members: &[NodeId]| reference_set(members.iter().copied().filter_map(display_ref));
    let outside = references(&range.outside)?;
    let intersecting_edge = references(&range.intersects_edge)?;
    let mut unknown = references(&range.unknown)?;
    // Keep the scope's unresolved geometry without naming unlisted sources.
    if range.unknown.iter().any(|&id| !is_displayed(id)) {
        if !unknown.is_empty() { unknown.push_str(", plus "); }
        unknown.push_str("unlisted captured content");
    }
    // Cite one short displayed text per page. Page ownership follows confirmed
    // source edges, including passive wrappers, independently of their layout.
    let mut reported_page = None;
    let page_text = range.page_text.iter().filter_map(|&(page, child)| {
        if Some(page) == reported_page || !is_displayed(page) || !is_displayed(child) { return None; }
        let atom = atoms.atoms.get(&child)?;
        let text = atom.slots.iter().filter(|slot| matches!(slot.key.as_str(), "name" | "value")
            && slot.protection.is_none() && !slot.has_preview()).find_map(|slot| slot.value.as_str()
            .filter(|text| !text.trim().is_empty() && text.chars().take(121).count() <= 120
                && !text.chars().any(char::is_control)))?;
        let reference = display_ref(page)?;
        reported_page = Some(page);
        Some(format!("page element {reference}, text {} {text:?}", atom.reference))
    }).collect::<Vec<_>>().join("; ");
    let has_clipping = !range.outside.is_empty() || !range.intersects_edge.is_empty();
    Ok((!page_text.is_empty() || has_clipping && (!outside.is_empty() || !intersecting_edge.is_empty() || !unknown.is_empty())).then(|| ViewportNote {
        owner: owner.to_owned(), kind: range.kind, outside, intersecting_edge, unknown, page_text,
    }))
}

impl CompactRoot {
    pub(crate) fn prepare(
        capture: &PreparedCapture, root: usize, window: Option<&WindowContext>, recovery_prefix: usize,
    ) -> Result<Self, CompactError> {
        let branch = capture.branches.get(root).ok_or(CompactError::MissingRoot)?;
        let projection = branch.projection.as_ref().map_err(|_| CompactError::MissingRoot)?;
        let snapshot = &capture.capture.snapshot;
        let summarized = selection_summary_refs(snapshot, &capture.semantic, projection, capture.capture.tokens())
            .map_err(CompactError::Render)?;
        let actions = deferred_actions(snapshot, &capture.semantic, projection, capture.capture.tokens())
            .map_err(CompactError::Render)?;
        let detail_policy = policy::plan(snapshot, &capture.semantic, projection, &capture.evidence, &summarized)
            .map_err(CompactError::Render)?;
        let options = AtomOptions {
            compact: true, captured_details: true, focused: projection.options.focused,
            windows_compact: snapshot.observation.get("backend").and_then(Value::as_str) == Some("windows"),
            summarized_selection: Some(&summarized), deferred: Some(&detail_policy.deferred),
            role_aliases: Some(&detail_policy.role_aliases), suppressed_actions: Some(&actions.projected),
            ..AtomOptions::default()
        };
        let mut atoms = plan_atoms(projection, &options).map_err(CompactError::Render)?;
        let actual: HashSet<_> = atoms.atoms.values().flat_map(|atom| &atom.dispositions)
            .filter(|item| item.kind == DispositionKind::Details).map(|item| &item.fact.key).collect();
        let deferred_native_fields = detail_policy.destinations.into_iter()
            .filter_map(|(fact, destination)| actual.contains(&fact).then_some(destination)).collect();
        let atom_evidence = atoms.layout_evidence();
        let context = GeometricContext {
            projection, geometry: &capture.geometry, facts: Some(snapshot), atoms: Some(&atom_evidence),
        };
        let mut interface = GeometricPlan::build(&context, true).map_err(CompactError::Geometry)?;
        content::record::bind_entries(&mut interface, &context);
        let disclosure = disclosure::plan(
            snapshot, projection, &capture.semantic, capture.capture.tokens(), true, DisclosurePolicy::default(),
        ).map_err(CompactError::Disclosure)?;
        finalize_atoms(&mut atoms, projection, &AtomFinalizeOptions {
            compact: projection.options.compact, public_api: projection.options.public_api,
            share_descriptions: projection.options.share_descriptions, subtree: projection.options.subtree.is_some(),
            interface: Some(&interface), disclosure: Some(&disclosure), evidence: Some(&capture.evidence),
            snapshot: Some(snapshot), semantic: Some(&capture.semantic), tokens: capture.capture.tokens(),
        }).map_err(CompactError::Render)?;
        let fields = content::plan_fields(projection, &interface, &atoms, Some(&capture.evidence), true)
            .map_err(CompactError::Content)?;
        let groups = groups::plan(&GroupRequest {
            interface: &interface, projection, atoms: &atoms, snapshot, semantic: &capture.semantic,
            tokens: capture.capture.tokens(), enabled: true, policy: GroupPolicy::default(), window,
            field_disclosure: Some(&disclosure), deferred_actions: Some(&actions.native),
            recovery_prefix_units: recovery_prefix,
        }).map_err(CompactError::Group)?;
        let mut excluded_sources = fields.excluded_sources();
        excluded_sources.extend(groups.groups.iter().flat_map(|group| group.recovery_refs.iter().copied()));
        let mut collections = collections::prepare(&interface, projection, &atoms, snapshot, &capture.geometry)
            .map_err(CompactError::Collection)?;
        // Group/field formatting owns its members and takes precedence over the table writer.
        let claimed_blocks: HashSet<_> = fields.fields.iter().map(|field| field.block)
            .chain(groups.groups.iter().map(|group| group.parent)).collect();
        collections.retain_unclaimed_representatives(|id| {
            excluded_sources.contains(&id)
                || interface.ref_locations.get(&id).is_some_and(|block| claimed_blocks.contains(block))
        });
        let folded_outline_members: HashSet<_> = collections.folded_outline_members().collect();
        let mut outside_viewport = HashSet::new();
        let mut intersects_viewport = HashSet::new();
        let viewport_notes = viewport_ranges(&snapshot.observation, &capture.geometry, capture.capture.other_bounds(), &branch.members)
            .into_iter().filter_map(|(owner, range)| {
                collections::prioritize_visible_records(&mut collections, &range, &interface, &atoms);
                outside_viewport.extend(range.outside.iter().copied());
                intersects_viewport.extend(range.intersects_edge.iter().copied());
                viewport_note(projection, &atoms, owner, range, |id| {
                    interface.ref_locations.contains_key(&id) && !folded_outline_members.contains(&id)
                }).transpose()
            })
            .collect::<Result<_, _>>().map_err(CompactError::Render)?;
        let sharing_evidence = capture_sharing_evidence(
            projection, &atoms, snapshot, Some(&capture.evidence), Some(&actions.projected),
        ).map_err(CompactError::Sharing)?;
        let sharing = plan_sharing(SharingRequest {
            projection, interface: &interface, atoms: &atoms, evidence: &sharing_evidence,
            compression: Some(&capture.evidence), disclosure: Some(&disclosure), excluded_sources: &excluded_sources,
        }).map_err(CompactError::Sharing)?;
        let coverage = coverage::plan(projection, &atoms, &interface.roots, &interface.target_refs, |id| {
            interface.block(id).map(|block| CoverageBlock {
                primary: block.primary_ref, source_refs: &block.source_refs, children: &block.children,
            })
        }).map_err(CompactError::Coverage)?;
        let excluded_slots = sharing.omitted_slots.iter().flat_map(|(source, slots)| {
            slots.iter().map(move |slot| (*source, slot.clone()))
        }).collect();
        let slices = plan_text_slices(TextSliceRequest {
            projection, atoms: &atoms, snapshot, value_fields: capture.semantic.get("value_fields"),
            disclosure: Some(&disclosure), excluded_sources: &excluded_sources, excluded_slots: &excluded_slots,
        }).map_err(CompactError::Sharing)?;
        let mut readable = content::readable::plan(projection, &interface, &atoms, &sharing).map_err(CompactError::Content)?;
        readable.application_menu_bar = capture.capture.part().scope_kind == Some("applicationMenu")
            && snapshot.observation.get("backend").and_then(Value::as_str) == Some("macos")
            && matches!(projection.roots.as_slice(), [root] if projection.node(*root)
                .is_some_and(|node| node.field("role").and_then(Value::as_str) == Some("menuBar")));
        let options = &projection.options;
        let mut outside_window_fields = if options.compact && options.public_api && options.share_descriptions
            && capture.semantic.get("scope_kind").and_then(Value::as_str) == Some("window")
        {
            outside_window_fields(&snapshot.observation, &capture.geometry, projection.root)
        } else {
            HashSet::new()
        };
        outside_window_fields.retain(|id| projection.node(*id).is_some());
        Ok(Self { projection: Arc::clone(projection), interface, flow_render: Default::default(), atoms, disclosure, collections, fields, groups, sharing, coverage, folded_outline_members, outside_window_fields, viewport_notes, outside_viewport, intersects_viewport, slices, readable, deferred_native_fields })
    }

    pub(crate) fn represented_by_outline_row(&self, id: NodeId) -> bool {
        self.folded_outline_members.contains(&id)
    }

    fn reading_presentation(&self, backend: &str, budget: &mut DeliveryBudget<'_>) -> Result<&GeometricRendered, CompactError> {
        if self.flow_render.get().is_none() {
            let rendered = self.render(backend, budget)?;
            let _ = self.flow_render.set(rendered);
        }
        Ok(self.flow_render.get().expect("completed reading presentation"))
    }

    pub(crate) fn render(&self, backend: &str, budget: &mut DeliveryBudget<'_>) -> Result<GeometricRendered, CompactError> {
        let mut options = WriterOptions::from_plans(
            &self.interface, &self.atoms, Some(&self.disclosure), Some(&self.fields), Some(&self.readable), Some(&self.coverage),
        ).map_err(CompactError::Render)?.with_sharing(&self.atoms, Some(&self.sharing), Some(&self.slices))
            .map_err(CompactError::Render)?;
        // The geometry is also part of comparison evidence on other platforms.
        if backend == "macos" {
            options = options.with_outside_window(&self.outside_window_fields);
        }
        options.groups = Some(&self.groups);
        options.collections = Some(&self.collections);
        options.outside_viewport = Some(&self.outside_viewport);
        options.intersects_viewport = Some(&self.intersects_viewport);
        let mut rendered = render_geometric(&self.interface, &self.projection, &self.atoms, &options, budget)
            .map_err(CompactError::Render)?;
        rendered.section.viewport_notes = self.viewport_notes.iter().map(ViewportNote::text).collect();
        Ok(rendered)
    }
}

pub(crate) struct CompactSnapshot {
    capture: PreparedCapture,
    pub(crate) roots: Vec<CompactBranch>,
    model_notes: Arc<Vec<(String, String)>>,
}

pub(crate) enum CompactBranch {
    Projected(Box<CompactRoot>),
    Uncompressed(FailedPreparation),
}

impl CompactBranch {
    pub(crate) fn projected(&self) -> Option<&CompactRoot> {
        match self {
            Self::Projected(root) => Some(root),
            Self::Uncompressed(_) => None,
        }
    }
}

pub(crate) struct CompactPresentation {
    pub(crate) body: RenderedSnapshot,
    uncompressed: Vec<bool>,
}

impl CompactSnapshot {
    pub(crate) fn prepared_capture(&self) -> &PreparedCapture { &self.capture }

    pub(crate) fn projected_roots(&self) -> impl Iterator<Item = &CompactRoot> {
        self.roots.iter().filter_map(CompactBranch::projected)
    }

    pub(crate) fn visible_refs(&self) -> Result<Vec<&str>, CompactError> {
        let mut refs = Vec::new();
        for branch in &self.roots {
            match branch {
                CompactBranch::Projected(root) => {
                    for &id in &root.interface.target_refs {
                        if root.represented_by_outline_row(id) {
                            continue;
                        }
                        let node = root.projection.node(id).ok_or(CompactError::MissingRoot)?;
                        refs.push(node.reference.as_str());
                    }
                }
                CompactBranch::Uncompressed(failure) => refs.extend(failure.references.iter().map(String::as_str)),
            }
        }
        Ok(refs)
    }

    pub(crate) fn prepare(
        capture: PreparedCapture, window: Option<&WindowContext>, mut recovery_prefix: usize,
    ) -> Result<Self, CompactError> {
        let mut roots = Vec::with_capacity(capture.branches.len());
        for (index, branch) in capture.branches.iter().enumerate() {
            if let Err(failure) = &branch.projection {
                roots.push(CompactBranch::Uncompressed(failure.clone()));
                continue;
            }
            match CompactRoot::prepare(&capture, index, window, recovery_prefix) {
                Ok(root) => {
                    recovery_prefix = root.groups.groups.iter().map(|group| group.recovery_units)
                        .max().unwrap_or(recovery_prefix);
                    roots.push(CompactBranch::Projected(Box::new(root)));
                }
                Err(error) => {
                    let failure = presentation_failure(error, FailureStage::Preparation)?;
                    let references = branch.member_refs().map_err(CompactError::Source)?;
                    roots.push(CompactBranch::Uncompressed(FailedPreparation { references, failure }));
                }
            }
        }
        let model_notes = accounting::model_notes(&capture.capture.snapshot, &capture.semantic, capture.capture.tokens())
            .map_err(CompactError::Render)?;
        Ok(Self { capture, roots, model_notes: Arc::new(model_notes) })
    }

    pub(crate) fn delivered_comparison(
        &self, scope: Scope, indent: i64, rendered: &RenderedSnapshot, used_note_lines: usize, budget: &mut DeliveryBudget<'_>,
    ) -> Result<CurrentTree, InvalidPreparedComparison> {
        if self.roots.iter().any(|branch| branch.projected().is_none())
            || rendered.parts.iter().any(|part| matches!(part, RenderedPart::Section(s) if s.refresh))
        {
            let options = DisplayOptions { compact: true, public_api: true, details: false };
            return self.comparison(scope, options, indent, budget);
        }
        diff::visible::prepare(&self.capture, scope, indent, rendered, used_note_lines, budget)
    }

    pub(crate) fn comparison(
        &self, scope: Scope, options: DisplayOptions, indent: i64, budget: &mut DeliveryBudget<'_>,
    ) -> Result<CurrentTree, InvalidPreparedComparison> {
        let mut current = diff::prepare_compact_comparison(scope, options, indent, &self.capture, &self.roots, budget)?;
        let baseline = Arc::make_mut(&mut current.comparison);
        baseline.model_notes = Arc::clone(&self.model_notes);
        if !baseline.options.details {
            let backend = self.capture.capture.snapshot.observation.get("backend").and_then(Value::as_str).unwrap_or("");
            for root in self.roots.iter().filter_map(CompactBranch::projected).filter(|r| !r.interface.reading_edges.is_empty()) {
                match root.reading_presentation(backend, budget) {
                    Ok(rendered) => baseline.reading_predecessors.extend(rendered.reading_predecessors.clone()),
                    Err(CompactError::Render(TextError::Interrupted)) => return Err(InvalidPreparedComparison::Interrupted),
                    Err(_) => {} // The normal terminal fallback has no reordered compact text.
                }
            }
        }
        Ok(current)
    }

    pub(crate) fn render(&self, budget: &mut DeliveryBudget<'_>) -> Result<CompactPresentation, CompactError> {
        let capture = &self.capture.capture;
        let native = &capture.snapshot.observation;
        let identity = ["backend", "session", "id"].map(|key| native.get(key).and_then(Value::as_str));
        let [Some(backend), Some(session), Some(observation)] = identity else {
            return Err(CompactError::Render(TextError::Invalid("captured observation identity")));
        };
        let mut parts = Vec::new();
        let mut directories = Vec::new();
        let mut payloads = Vec::new();
        let mut uncompressed = Vec::with_capacity(self.roots.len());
        let contexts = self.capture.semantic.get("root_contexts");
        let mut previous = None;
        for (root, branch) in self.roots.iter().zip(&self.capture.branches) {
            budget.step()?;
            let reference = branch.reference().ok_or(CompactError::MissingRoot)?;
            let context = contexts.and_then(|contexts| contexts.get(reference));
            let (section, used_fallback) = match root {
                CompactBranch::Uncompressed(failure) => (
                    self.render_fallback([backend, session, observation], &failure.references, &failure.failure)?, true,
                ),
                CompactBranch::Projected(root) => match render_root(root, [backend, session, observation], capture.tokens(), budget) {
                    Ok((mut section, catalogue)) => {
                        section.viewport_root = Some((reference.to_owned(), 0));
                        if let Some((directory, payload)) = catalogue {
                            directories.push(directory);
                            payloads.push(payload);
                        }
                        (section, false)
                    }
                    Err(error) => {
                        let failure = presentation_failure(error, FailureStage::Terminal)?;
                        let members = branch.member_refs().map_err(CompactError::Source)?;
                        (self.render_fallback([backend, session, observation], &members, &failure)?, true)
                    }
                }
            };
            uncompressed.push(used_fallback);
            append_scoped(&mut parts, section, context, previous).map_err(CompactError::Render)?;
            previous = context;
        }
        let content_directory = (!directories.is_empty()).then(|| (directories.join("\n\n"), payloads.join("\n\n")));
        let body = RenderedSnapshot { parts, content_directory, model_notes: Arc::clone(&self.model_notes), ..Default::default() };
        Ok(CompactPresentation { body, uncompressed })
    }

    fn render_fallback(
        &self, [backend, session, observation]: [&str; 3], members: &[String], failure: &PresentationFailure,
    ) -> Result<RenderedSection, CompactError> {
        let snapshot = &self.capture.capture.snapshot;
        let refs = self.capture.semantic.get("refs").and_then(Value::as_map).ok_or(CompactError::MissingRoot)?;
        let issues = snapshot.observation.get("issues").and_then(Value::as_seq).unwrap_or_default();
        let source = DetailSource::new(
            backend, session, observation, &[], &snapshot.facts, issues,
            refs.iter().filter_map(|(reference, token)| token.as_str().map(|token| (reference.as_str(), token))),
        ).map_err(CompactError::Render)?;
        fallback::render(&source, members, failure).map(|rendered| rendered.section).map_err(CompactError::Render)
    }

    fn accounting_parts(&self, uncompressed: &[bool]) -> Vec<AccountingPart<'_>> {
        self.roots.iter().zip(&self.capture.branches).zip(uncompressed).map(|((root, branch), fallback)| {
            match root.projected() {
                Some(root) if !fallback => AccountingPart::compact(root, &branch.members),
                _ => AccountingPart::uncompressed(&branch.members),
            }
        }).collect()
    }

    fn accounting_request<'s>(&'s self, parts: &'s [AccountingPart<'s>]) -> AccountingRequest<'s> {
        let capture = &self.capture.capture;
        AccountingRequest {
            snapshot: &capture.snapshot, semantic: &self.capture.semantic, tokens: capture.tokens(), parts,
            compact: true, public_api: true, share_descriptions: true,
        }
    }

    pub(crate) fn render_details(&self, rendered: &mut CompactPresentation) -> Result<(), CompactError> {
        let parts = self.accounting_parts(&rendered.uncompressed);
        let accounting = accounting::plan(&self.accounting_request(&parts)).map_err(CompactError::Render)?;
        let body = &mut rendered.body;
        let mut roots = String::new();
        for part in &body.parts {
            roots.push_str(part.text());
            if let RenderedPart::Section(section) = part {
                for note in &section.viewport_notes {
                    roots.push('\n');
                    roots.push_str(note);
                }
            }
        }
        let supplement = accounting.diagnostic_prefixes.into_iter().chain([roots])
            .chain(accounting.full_notes).filter(|part| !part.is_empty()).collect::<Vec<_>>().join("\n\n");
        if let Some((directory, payload)) = &body.content_directory {
            body.details = format!("{directory}\n\n{payload}\n\n{supplement}");
            body.detail_supplement = Some(supplement);
        } else {
            body.details = supplement;
        }
        Ok(())
    }
}

fn presentation_failure(error: CompactError, stage: FailureStage) -> Result<PresentationFailure, CompactError> {
    let detail = match error {
        CompactError::MissingRoot | CompactError::Source(_)
        | CompactError::Render(TextError::Unsupported(_) | TextError::Interrupted) => {
            return Err(error);
        }
        CompactError::Render(TextError::Invalid(detail)) => detail.to_owned(),
        error => format!("{error:?}"),
    };
    Ok(PresentationFailure { error: "ValueError", detail, stage })
}

fn render_root(
    root: &CompactRoot, capture: [&str; 3], tokens: &[String], budget: &mut DeliveryBudget<'_>,
) -> Result<(RenderedSection, Option<(String, String)>), CompactError> {
    let GeometricRendered { section, background, .. } = if root.interface.reading_edges.is_empty() {
        root.render(capture[0], budget)?
    } else { root.reading_presentation(capture[0], budget)?.clone() };
    let catalogue = if root.groups.groups.is_empty() {
        None
    } else {
        Some((
            group_text::directory(&root.groups, &root.atoms).map_err(CompactError::Render)?,
            group_text::payload(&root.groups, &root.atoms, capture, tokens, &background).map_err(CompactError::Render)?,
        ))
    };
    Ok((section, catalogue))
}
