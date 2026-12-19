// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Prepare a public compact root and retain its exact presentation plans.

use std::{collections::HashSet, sync::Arc};

use super::{
    accounting::{self, AccountingPart, AccountingRequest, ModelSources},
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
        atoms::{finalize_atoms, policy, AtomFinalizeOptions, AtomOptions, AtomPlan, DispositionKind},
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
    pub(crate) interface: Arc<GeometricPlan>,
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

/// A structural match is only a proposal for sharing a prefix. A focused
/// member, role alias or state exception in the actual delivery revokes it.
fn confirm_prefixes(plan: &mut GeometricPlan, atoms: &AtomPlan) {
    let agrees = |source, prefix| {
        let (Some(a), Some(b)) = (atoms.atoms.get(&source), atoms.atoms.get(&prefix)) else { return false; };
        a.role == b.role && a.source_description == b.source_description && a.states == b.states
    };
    let proposals: Vec<_> = plan.active_ids().filter(|&id| {
        plan.block(id).is_some_and(|b| b.shared_prefix_ref.is_some() || b.column_prefix_refs.iter().any(Option::is_some))
    }).collect();
    for id in proposals {
        let block = plan.block(id).expect("active prefix proposal");
        let mut shared = block.shared_prefix_ref;
        let mut columns = block.column_prefix_refs.clone();
        for child in block.children.iter().filter_map(|&child| plan.block(child)) {
            shared = shared.filter(|&prefix| child.primary_ref.is_some_and(|source| agrees(source, prefix)));
            if columns.is_empty() { continue; }
            for (i, &member) in child.children.iter().enumerate() {
                let slot = child.column_slots.get(i).copied().unwrap_or(Some(i));
                if let Some(prefix) = slot.and_then(|column| columns.get_mut(column)) {
                    *prefix = prefix.filter(|&p| plan.block(member).and_then(|b| b.primary_ref).is_some_and(|s| agrees(s, p)));
                }
            }
        }
        let block = plan.block_mut(id).expect("active prefix proposal");
        block.shared_prefix_ref = shared;
        block.column_prefix_refs = columns;
    }
}

impl CompactRoot {
    pub(crate) fn prepare(
        capture: &PreparedCapture, model: &ModelSources<'_>, atom_sources: &policy::Captured<'_>, root: usize,
        window: Option<&WindowContext>, recovery_prefix: usize, until_text: Option<&str>,
        budget: &mut DeliveryBudget<'_>,
    ) -> Result<Self, CompactError> {
        let branch = capture.branches.get(root).ok_or(CompactError::MissingRoot)?;
        let projection = branch.projection.as_ref().map_err(|_| CompactError::MissingRoot)?;
        let snapshot = &capture.capture.snapshot;
        let mut interface = if let Some(plan) = branch.layout.get() {
            projection.work.count(projection.root, "layout_hits", 1);
            Arc::clone(plan)
        } else {
            let shapes = crate::geometric::layout_inputs(projection);
            let context = GeometricContext {
                projection, geometry: &capture.geometry, facts: Some(snapshot), shapes: Some(&shapes),
            };
            let mut plan = GeometricPlan::build_checked(&context, true, budget).map_err(CompactError::Geometry)?;
            content::record::bind_entries(&mut plan, &context);
            Arc::new(plan)
        };
        let recovery_records = groups::needs_background_records(&interface, window);
        let mut demand = content::DisplayDemand::select(projection, &interface, &capture.evidence, recovery_records)
            .map_err(CompactError::Content)?;
        let selected = collections::select(&interface, projection, &mut demand, snapshot, &capture.geometry);
        let summarized = model.selection_summary_refs(projection);
        let actions = model.deferred_actions(projection).map_err(CompactError::Render)?;
        let detail_policy = policy::plan(atom_sources, projection, &capture.evidence, &summarized, &demand.incidental_empty_values)
            .map_err(CompactError::Render)?;
        let options = AtomOptions {
            compact: true, captured_details: true, focused: projection.options.focused,
            windows_compact: snapshot.observation.get("backend").and_then(Value::as_str) == Some("windows"),
            summarized_selection: Some(&summarized), deferred: Some(&detail_policy.deferred),
            role_aliases: Some(&detail_policy.role_aliases), suppressed_actions: Some(&actions.projected),
            ..AtomOptions::default()
        };
        budget.batch(interface.target_refs.len())?;
        let disclosure = disclosure::plan(
            snapshot, projection, &capture.semantic, capture.capture.tokens(), until_text, DisclosurePolicy::default(),
        ).map_err(CompactError::Disclosure)?;
        let context = AtomFinalizeOptions {
            compact: projection.options.compact, public_api: projection.options.public_api,
            share_descriptions: projection.options.share_descriptions, subtree: projection.options.subtree.is_some(),
            interface: Some(&interface), disclosure: Some(&disclosure), evidence: Some(&capture.evidence),
            snapshot: Some(snapshot), semantic: Some(&capture.semantic), tokens: capture.capture.tokens(),
        };
        let fields = crate::render::atoms::select_fields(projection, &options, demand, &context, budget)
            .map_err(CompactError::Render)?;
        budget.batch(interface.target_refs.len())?;
        let mut atoms = crate::render::atoms::selected_atoms(projection, &options, fields, budget)
            .map_err(CompactError::Render)?;
        let actual: HashSet<_> = atoms.atoms.values().flat_map(|atom| &atom.dispositions)
            .filter(|item| item.kind == DispositionKind::Details).map(|item| &item.fact.key).collect();
        let deferred_native_fields = detail_policy.destinations.into_iter()
            .filter_map(|(fact, destination)| actual.contains(&fact).then_some(destination)).collect();
        finalize_atoms(&mut atoms, projection, &context).map_err(CompactError::Render)?;
        budget.batch(atoms.order.len())?;
        let mut collections = selected.finish(&atoms, &capture.geometry).map_err(CompactError::Collection)?;
        // Prefix eligibility uses roles and states for this semantic plan.
        // Alias width, disclosure and window recovery do not change either.
        if let Some(plan) = Arc::get_mut(&mut interface) { confirm_prefixes(plan, &atoms); }
        let fields = content::plan_fields(projection, &interface, &atoms, Some(&capture.evidence), true)
            .map_err(CompactError::Content)?;
        let groups = groups::plan(&GroupRequest {
            interface: &interface, projection, atoms: &atoms, snapshot, semantic: &capture.semantic,
            tokens: capture.capture.tokens(), enabled: true, policy: GroupPolicy::default(), window,
            field_disclosure: Some(&disclosure), deferred_actions: Some(&actions.native),
            recovery_prefix_units: recovery_prefix,
        }).map_err(CompactError::Group)?;
        budget.batch(interface.target_refs.len())?;
        let mut excluded_sources = fields.excluded_sources();
        excluded_sources.extend(groups.groups.iter().flat_map(|group| group.recovery_refs.iter().copied()));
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
        if projection.options.compact && projection.options.share_descriptions && projection.options.subtree.is_none() {
            collections.share_row_policies(&atoms, &sharing_evidence, &sharing);
        }
        let coverage = coverage::plan(projection, &atoms, &interface.roots, &atoms.order, |id| {
            interface.block(id).map(|block| CoverageBlock {
                primary: block.primary_ref, source_refs: &block.source_refs, children: &block.children,
                logical_records: block.layout == "logical-records",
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
        budget.batch(interface.target_refs.len())?;
        let _ = branch.layout.set(Arc::clone(&interface));
        Ok(Self { projection: Arc::clone(projection), interface, flow_render: Default::default(), atoms, disclosure, collections, fields, groups, sharing, coverage, folded_outline_members, outside_window_fields, viewport_notes, outside_viewport, intersects_viewport, slices, readable, deferred_native_fields })
    }

    pub(crate) fn outside_visible_bounds(&self, id: NodeId) -> bool {
        self.outside_window_fields.contains(&id) || self.outside_viewport.contains(&id)
    }

    /// A folded reference or a clipped row cannot explain visible OCR text.
    pub(crate) fn fully_visible_target(&self, id: NodeId) -> bool {
        self.interface.target_refs.contains(&id) && !self.represented_by_outline_row(id)
            && !self.outside_visible_bounds(id) && !self.intersects_viewport.contains(&id)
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
        ).map_err(CompactError::Render)?;
        options.collections = Some(&self.collections);
        options = options.with_sharing(&self.interface, &self.atoms, Some(&self.sharing), Some(&self.slices))
            .map_err(CompactError::Render)?;
        // The geometry is also part of comparison evidence on other platforms.
        if backend == "macos" {
            options = options.with_outside_window(&self.outside_window_fields);
        }
        options.groups = Some(&self.groups);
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

    #[cfg(test)]
    pub(crate) fn prepare(
        capture: PreparedCapture, window: Option<&WindowContext>, recovery_prefix: usize, until_text: Option<&str>,
    ) -> Result<Self, CompactError> {
        Self::prepare_checked(capture, window, recovery_prefix, until_text, &mut DeliveryBudget::default())
    }

    pub(crate) fn prepare_checked(
        capture: PreparedCapture, window: Option<&WindowContext>, mut recovery_prefix: usize, until_text: Option<&str>,
        budget: &mut DeliveryBudget<'_>,
    ) -> Result<Self, CompactError> {
        let model = ModelSources::new(&capture.capture.snapshot, &capture.semantic, capture.capture.tokens())
            .map_err(CompactError::Render)?;
        let atom_sources = model.atom_sources();
        let mut roots = Vec::with_capacity(capture.branches.len());
        for (index, branch) in capture.branches.iter().enumerate() {
            if let Err(failure) = &branch.projection {
                roots.push(CompactBranch::Uncompressed(failure.clone()));
                continue;
            }
            // An element read has one requested root. Other semantic roots
            // are references or unplaced captures outside its subtree.
            let literal = if index == 0 { until_text } else { None };
            match CompactRoot::prepare(&capture, &model, &atom_sources, index, window, recovery_prefix, literal, budget) {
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
        let model_notes = model.model_notes().map_err(CompactError::Render)?;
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
            for root in self.roots.iter().filter_map(CompactBranch::projected).filter(|r| !r.interface.native.reading_edges.is_empty()) {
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
        CompactError::MissingRoot | CompactError::Source(_) | CompactError::Geometry(GeometryError::Interrupted)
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
    let GeometricRendered { section, background, .. } = if root.interface.native.reading_edges.is_empty() {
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

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{capture::ReadCapture, numbering::SessionAliases, projection::ProjectionOptions, wire::decode_json};

    type TestNode<'a> = (usize, &'a str, &'a str, Option<[i32; 4]>, Vec<usize>);

    fn viewport_capture(items: impl IntoIterator<Item = TestNode<'static>>) -> String {
        let mut nodes = Vec::new();
        for (id, role, title, rect, children) in items {
            let mut properties = vec![
                format!(r#"{{"key":["macos.ax","AXRole"],"value":{{"nativeType":"CFString","data":"{role}"}}}}"#),
                format!(r#"{{"key":["macos.ax","AXTitle"],"value":{{"nativeType":"CFString","data":"{title}"}}}}"#),
                r#"{"key":["toolkit","actions"],"value":{"nativeType":"CFArray","data":{"items":[]}},"read":{"complete":true}}"#.to_owned(),
            ];
            if let Some([x, y, w, h]) = rect {
                properties.push(format!(concat!(
                    r#"{{"key":["macos.ax","AXPosition"],"value":{{"nativeType":"AXValue.CGPoint","data":{{"fields":["#,
                    r#"["x",{{"nativeType":"CFNumber","data":{x}}}],["y",{{"nativeType":"CFNumber","data":{y}}}]]}}}}}}"#,
                ), x = x, y = y));
                properties.push(format!(concat!(
                    r#"{{"key":["macos.ax","AXSize"],"value":{{"nativeType":"AXValue.CGSize","data":{{"fields":["#,
                    r#"["width",{{"nativeType":"CFNumber","data":{w}}}],["height",{{"nativeType":"CFNumber","data":{h}}}]]}}}}}}"#,
                ), w = w, h = h));
            }
            if !children.is_empty() {
                let items = children.iter().map(|child| {
                    format!(r#"{{"nativeType":"AXUIElement","data":{{"ref":"n{child}"}}}}"#)
                }).collect::<Vec<_>>().join(",");
                properties.push(format!(concat!(
                    r#"{{"key":["macos.ax","AXChildren"],"value":{{"nativeType":"CFArray","data":{{"items":[{items}]}}}},"#,
                    r#""read":{{"complete":true,"details":[["relation",{{"nativeType":"CFBoolean","data":true}}],"#,
                    r#"["certainty",{{"nativeType":"CFString","data":"confirmed"}}],"#,
                    r#"["state",{{"nativeType":"CFString","data":"complete"}}],"#,
                    r#"["total",{{"nativeType":"CFNumber","data":{total}}}]]}}}}"#,
                ), items = items, total = children.len()));
            }
            nodes.push(format!(concat!(
                r#"{{"id":"n{id}","source":"macos.ax","kind":"element","nativeType":"AXUIElement","properties":[{properties}]}}"#,
            ), id = id, properties = properties.join(",")));
        }
        format!(concat!(
            r#"{{"kind":"observation","session":"driver","platform":"macos","roots":["n0"],"nodes":[{nodes}],"#,
            r#""read":{{"intervalNs":[1,2],"details":[["surface",{{"nativeType":"CFString","data":"window-surface"}}],"#,
            r#"["observation_id",{{"nativeType":"CFString","data":"capture"}}]]}}}}"#,
        ), nodes = nodes.join(","))
    }

    #[test]
    fn selection_actions_and_notes_index_a_multi_root_capture_once() {
        let raw = viewport_capture([
            (0, "AXWindow", "Parcel", None, vec![1]),
            (1, "AXButton", "Confirm", None, vec![]),
            (2, "AXWindow", "Inspector", None, vec![3]),
            (3, "AXButton", "Close", None, vec![]),
        ]).replace(r#""roots":["n0"]"#, r#""roots":["n0","n2"]"#);
        let capture = ReadCapture::from_wire_value(&decode_json(raw.as_bytes()).unwrap(),
            Some("window".to_owned()), Vec::new()).unwrap();
        let aliases = capture.initial_aliases(&mut SessionAliases::new("driver".to_owned())).unwrap();
        for _ in 0..2 {
            let prepared = capture.prepare(&aliases, ProjectionOptions {
                compact: true, public_api: true, share_descriptions: true, ..Default::default()
            }).unwrap();
            let before = accounting::SOURCE_INDEX_BUILDS.get();
            let policy_before = policy::POLICY_INDEX_BUILDS.get();
            let snapshot = CompactSnapshot::prepare(prepared, None, 0, None).unwrap();
            assert_eq!(snapshot.projected_roots().count(), 2);
            let body = snapshot.render(&mut Default::default()).unwrap().body.text();
            assert!(body.contains("Confirm") && body.contains("Close"), "{body}");
            assert_eq!(accounting::SOURCE_INDEX_BUILDS.get() - before, 1);
            assert_eq!(policy::POLICY_INDEX_BUILDS.get() - policy_before, 1);
        }
    }

    #[test]
    fn page_viewport_identifies_only_fully_visible_source_text() {
        let capture_page = |y: i32, second: Option<[i32; 4]>, page_role| {
            let raw = viewport_capture([
                (0, "AXWindow", "Window", Some([0, 0, 400, 300]), vec![1]),
                (1, "AXScrollArea", "Reader", Some([10, 10, 300, 200]), vec![2, 4]),
                (2, "AXPage", "", Some([20, y, 250, 400]), vec![3]),
                (3, "AXStaticText", "Harbor", Some([30, y + 20, 100, 20]), vec![]),
                (4, page_role, "", Some([20, y + 400, 250, 400]), vec![6]),
                (5, "AXStaticText", "Bridge", second, vec![]),
                (6, "AXGroup", "", None, vec![5]),
            ]);
            let capture = ReadCapture::from_wire_value(&decode_json(raw.as_bytes()).unwrap(),
                Some("window".to_owned()), Vec::new()).unwrap();
            let aliases = capture.initial_aliases(&mut SessionAliases::new("driver".to_owned())).unwrap();
            let prepared = capture.prepare(&aliases, ProjectionOptions { compact: true, public_api: true,
                defer_visual_composition: true, ..Default::default() }).unwrap();
            CompactSnapshot::prepare(prepared, None, 0, None).unwrap()
        };
        let render = |y, second, role| capture_page(y, second, role).render(&mut Default::default()).unwrap().body.text();
        let first = render(10, Some([30, 430, 100, 20]), "AXPage");
        let next = render(-390, Some([30, 30, 100, 20]), "AXPage");
        let excerpt = |text: &str, name: &str| text.lines().any(|line| line.contains("Page text in viewport") && line.contains(name));
        assert!(excerpt(&first, "Harbor"), "{first}");
        assert!(!excerpt(&first, "Bridge"));
        assert!(excerpt(&next, "Bridge"), "{next}");
        assert!(!excerpt(&next, "Harbor"));
        assert!(!excerpt(&render(-390, None, "AXPage"), "Bridge"));
        assert!(!excerpt(&render(-390, Some([30, 205, 100, 20]), "AXPage"), "Bridge"));
        assert!(!excerpt(&render(-390, Some([30, 30, 100, 20]), "AXGroup"), "Bridge"));

        let original = capture_page(10, Some([30, 430, 100, 20]), "AXPage");
        let options = DisplayOptions { compact: true, public_api: true, details: false };
        let scope = vec![Some("window-surface".to_owned())];
        let baseline = diff::ComparisonDocument { trees: vec![original.comparison(scope.clone(), options, 0, &mut Default::default()).unwrap().comparison] };
        let refs = original.visible_refs().unwrap().into_iter().map(|id| (id.to_owned(), format!("native-{id}"))).collect();
        let compare = |page: &CompactSnapshot| {
            let current = page.comparison(scope.clone(), options, 0, &mut Default::default()).unwrap();
            let delta = diff::plan_document_diff(Some(&baseline), Some(&[current]), &refs, &refs, &HashSet::new()).unwrap();
            (delta.mode, crate::render::tree_part(&page.render(&mut Default::default()).unwrap().body, 0, false, Some(&delta), 0).0)
        };
        assert_eq!(compare(&original).0, diff::Mode::Unchanged);
        let (mode, delta) = compare(&capture_page(-390, Some([30, 30, 100, 20]), "AXPage"));
        assert_eq!(mode, diff::Mode::Diff);
        assert!(excerpt(&delta, "Bridge"), "{delta}");
        assert!(!excerpt(&delta, "Harbor"));
    }

    /// A nested scroll area extends beyond its parent. Menu geometry is independent of both clips.
    #[test]
    fn renders_effective_viewport_ranges_without_hiding_controls_or_clipping_menu_items() {
        let raw = viewport_capture([
            (0, "AXWindow", "Window", Some([0, 0, 500, 500]), vec![1]),
            (1, "AXScrollArea", "Outer", Some([30, 30, 200, 100]), vec![2]),
            (2, "AXScrollArea", "Inner", Some([50, 60, 100, 100]), vec![3, 4, 5, 6, 7]),
            (3, "AXButton", "Beyond outer clip", Some([60, 140, 20, 10]), vec![9]),
            (4, "AXButton", "Crosses clip edge", Some([60, 120, 20, 20]), vec![]),
            (5, "AXButton", "Inside clip", Some([60, 100, 20, 10]), vec![]),
            (6, "AXButton", "Missing bounds", None, vec![]),
            (7, "AXMenu", "Open menu", Some([500, 120, 100, 100]), vec![8]),
            (8, "AXMenuItem", "Outside the host", Some([510, 130, 20, 10]), vec![]),
            (9, "AXStaticText", "Beyond outer clip", None, vec![]),
        ]);
        let mut session = SessionAliases::new("driver".to_owned());
        let mut prepare = |raw: &str| {
            let capture = ReadCapture::from_wire_value(&decode_json(raw.as_bytes()).unwrap(), Some("window".to_owned()), Vec::new()).unwrap();
            let aliases = capture.initial_aliases(&mut session).unwrap();
            let prepared = capture.prepare(&aliases, ProjectionOptions {
                compact: true, public_api: true, defer_visual_composition: true, ..Default::default()
            }).unwrap();
            CompactSnapshot::prepare(prepared, None, 0, None).unwrap()
        };
        let snapshot = prepare(&raw);
        let text = snapshot.render(&mut Default::default()).unwrap().body.text();
        let note = text.lines().find(|line| line.contains("Viewport bounds of element 2")).unwrap_or_else(|| panic!("{text}"));
        assert!(note.contains("outside: 3"), "{note}");
        assert!(note.contains("intersect edge: 4"), "{note}");
        assert!(note.contains("unknown: 6, plus unlisted captured content"), "{note}");
        assert!(text.contains("8 menu item Outside the host"), "{text}");
        assert!(!text.contains("outside: 7") && !text.contains("outside: 8"), "{text}");
        assert_eq!(snapshot.visible_refs().unwrap().len(), 9);

        let reidentified = prepare(&raw.replace(r#""n9""#, r#""new-label""#));
        let reidentified_text = reidentified.render(&mut Default::default()).unwrap().body.text();
        let reidentified_note = reidentified_text.lines()
            .find(|line| line.contains("Viewport bounds of element 2")).unwrap();
        assert_eq!(note, reidentified_note);

        let moved = prepare(&raw.replace(r#"["y",{"nativeType":"CFNumber","data":140}]"#, r#"["y",{"nativeType":"CFNumber","data":125}]"#));
        let moved_body = moved.render(&mut Default::default()).unwrap().body;
        let moved_text = moved_body.text();
        let moved_note = moved_text.lines().find(|line| line.contains("Viewport bounds of element 2")).unwrap();
        assert!(moved_note.contains("intersect edge: 3, 4"), "{moved_note}");
        let options = DisplayOptions { compact: true, public_api: true, details: false };
        let scope = vec![Some("window-surface".to_owned())];
        let comparison = snapshot.comparison(scope.clone(), options, 0, &mut Default::default()).unwrap();
        let refs = snapshot.visible_refs().unwrap().into_iter().map(|id| (id.to_owned(), format!("native-{id}"))).collect();
        let baseline = diff::ComparisonDocument { trees: vec![comparison.comparison.clone()] };
        let incremental = |current: &CompactSnapshot, body: &RenderedSnapshot| {
            let current = current.comparison(scope.clone(), options, 0, &mut Default::default()).unwrap();
            let delta = diff::plan_document_diff(Some(&baseline), Some(&[current]), &refs, &refs, &HashSet::new()).unwrap();
            (delta.mode, crate::render::tree_part(body, 0, false, Some(&delta), 0).0)
        };
        let same = snapshot.render(&mut Default::default()).unwrap().body;
        let (mode, text) = incremental(&snapshot, &same);
        assert_eq!(mode, diff::Mode::Unchanged);
        assert!(!text.contains("Viewport bounds"), "{text}");
        assert!(!incremental(&reidentified, &reidentified.render(&mut Default::default()).unwrap().body).1.contains("Viewport bounds"));

        let (mode, text) = incremental(&moved, &moved_body);
        assert_eq!(mode, diff::Mode::Diff);
        assert!(text.contains(moved_note), "{text}");
        assert!(!text.contains("Viewport bounds of element 1") && !text.contains("~\t\t2"), "{text}");

        let cleared = prepare(&raw.replace(r#"["y",{"nativeType":"CFNumber","data":140}]"#, r#"["y",{"nativeType":"CFNumber","data":100}]"#)
            .replace(r#"["y",{"nativeType":"CFNumber","data":120}]"#, r#"["y",{"nativeType":"CFNumber","data":110}]"#));
        let cleared_body = cleared.render(&mut Default::default()).unwrap().body;
        assert!(cleared_body.text().contains("Viewport bounds of element 1"));
        assert!(!cleared_body.text().contains("Viewport bounds of element 2"));
        let (mode, text) = incremental(&cleared, &cleared_body);
        assert_eq!(mode, diff::Mode::Diff);
        assert!(text.contains("Viewport bounds of element 2 (reported geometry): previous clipping report no longer shown."), "{text}");
        assert!(!text.contains("Viewport bounds of element 1"), "{text}");
    }
}
