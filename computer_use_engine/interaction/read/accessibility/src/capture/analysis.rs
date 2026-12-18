// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! One compatible source analysis per capture. The cache owns no capture,
//! callbacks, formatted output or delivery history. A preview lists IDs from
//! this plan. A formal view supplies its own bindings and disclosure inputs.

use super::*;

#[derive(Default)]
pub(super) struct Analysis {
    // The public whole-view projection is also used for numbering. Local
    // element reads may have different sharing / disclosure requirements.
    whole: Mutex<Option<Completed>>,
    order: OnceLock<Vec<NodeId>>,
}

struct Completed {
    options: ProjectionOptions,
    aliases: PartAliases,
    branches: Vec<PreparedBranch>,
}

struct Built {
    branches: Vec<PreparedBranch>,
    evidence: Option<Arc<CompressionEvidence>>,
    order: Vec<NodeId>,
}

impl Built {
    fn complete(&self) -> bool {
        self.evidence.is_some() && self.branches.iter().all(|branch| branch.projection.is_ok())
    }
}

impl ReadCapture {
    fn whole_options(&self) -> ProjectionOptions {
        ProjectionOptions {
            compact: true, public_api: true, defer_visual_composition: true,
            trace: self.work.enabled(), ..ProjectionOptions::default()
        }
    }

    fn publish_analysis(&self, aliases: &PartAliases, options: &ProjectionOptions, built: &Built) {
        if !built.complete() || !options.compact || !options.defer_visual_composition || !options.public_api
            || !options.share_descriptions || options.subtree.is_some()
        { return; }
        let mut slot = self.analysis.whole.lock().unwrap_or_else(|error| error.into_inner());
        *slot = Some(Completed {
            options: options.clone(), aliases: aliases.clone(), branches: built.branches.clone(),
        });
    }

    // Keep the last completed structure published even if the caller cancels
    // during its next checkpoint. No callback or rendering runs under this
    // lock. Most previews relinquish the only other handle before rebinding.
    fn compatible(
        &self, options: &ProjectionOptions, aliases: Option<&PartAliases>,
    ) -> Result<Option<Vec<PreparedBranch>>, CaptureError> {
        let mut slot = self.analysis.whole.lock().unwrap_or_else(|error| error.into_inner());
        let Some(ready) = slot.as_mut().filter(|entry| entry.options == *options) else { return Ok(None) };
        if let Some(aliases) = aliases.filter(|current| **current != ready.aliases) {
            let recipe = self.recipe.get().ok_or(CaptureError::Invalid("missing semantic inputs"))?;
            let mapper = semantic::bindings::Rebind::new(&ready.aliases, aliases, recipe);
            for branch in &mut ready.branches {
                let Ok(tree) = branch.projection.as_mut() else { unreachable!("completed branch") };
                if let Err(error) = Arc::make_mut(tree).bind(&mapper) {
                    *slot = None;
                    return Err(error.into());
                }
            }
            ready.aliases.clone_from(aliases);
        }
        Ok(Some(ready.branches.clone()))
    }

    fn build_checked<E: From<CaptureError>>(
        &self, aliases: &PartAliases, semantic: &Value, options: &ProjectionOptions,
        preview: bool, mut trace: Option<&mut Vec<ProjectionEvent>>, checkpoint: &mut impl FnMut() -> Result<(), E>,
    ) -> Result<Built, E> {
        let ids = self.display_index(aliases);
        let roots = semantic.get("roots").and_then(Value::as_seq)
            .ok_or(CaptureError::Invalid("missing semantic roots"))?;
        let evidence = self.evidence(semantic, &ids);
        if !preview {
            if let Err(error) = &evidence { return Err(CaptureError::from(error.clone()).into()); }
        }
        let mut order = Vec::new();
        let mut branches = Vec::with_capacity(roots.len());
        for root in roots {
            let members = match branch_members(root, &ids, &mut *checkpoint) {
                Ok(members) => members,
                Err(BranchError::Source(error)) => return Err(CaptureError::from(error).into()),
                Err(BranchError::Budget(error)) => return Err(error),
            };
            let projected = evidence.as_ref().map_err(Clone::clone).and_then(|evidence| {
                self.project_root(root, &ids, options.clone(), evidence, trace.as_deref_mut())
            });
            let projection = match projected {
                Ok(projection) => Ok(Arc::new(projection)),
                Err(error) => {
                    let failure = projection_failure(error).map_err(CaptureError::from)?;
                    let references = members.iter().map(|id| aliases.alias(*id).map(|number| number.to_string())
                        .ok_or(CaptureError::Invalid("prepared branch source alias")))
                        .collect::<Result<Vec<_>, _>>()?;
                    Err(FailedPreparation { references, failure })
                }
            };
            if preview {
                let visible = match &projection {
                    Ok(tree) => {
                        self.work.count(tree.root, "previews", 1);
                        tree.numbering_order(self.geometry()).unwrap_or_else(|_| members.clone())
                    }
                    Err(_) => members.clone(),
                };
                for batch in visible.chunks(128) {
                    checkpoint()?;
                    order.extend_from_slice(batch);
                }
            }
            branches.push(PreparedBranch { members: members.into(), projection, layout: Default::default() });
        }
        Ok(Built { branches, evidence: evidence.ok(), order })
    }

    pub(crate) fn preview_checked<E: From<CaptureError>>(
        &self, aliases: &PartAliases, trace: Option<&mut Vec<ProjectionEvent>>,
        mut checkpoint: impl FnMut() -> Result<(), E>,
    ) -> Result<Vec<NodeId>, E> {
        checkpoint()?;
        if let Some(order) = self.analysis.order.get() {
            let mut out = Vec::with_capacity(order.len());
            for batch in order.chunks(128) {
                checkpoint()?;
                out.extend_from_slice(batch);
            }
            checkpoint()?;
            self.work.capture("preview_hits");
            return Ok(out);
        }
        let options = self.whole_options();
        if let Some(branches) = self.compatible(&options, None)? {
            let mut order = Vec::new();
            for branch in &branches {
                let Ok(tree) = &branch.projection else { unreachable!("completed branch") };
                self.work.count(tree.root, "previews", 1);
                let visible = tree.numbering_order(self.geometry()).unwrap_or_else(|_| branch.members.to_vec());
                for batch in visible.chunks(128) {
                    checkpoint()?;
                    order.extend_from_slice(batch);
                }
            }
            checkpoint()?;
            self.work.capture("preview_analysis_hits");
            let _ = self.analysis.order.set(order.clone());
            return Ok(order);
        }
        let semantic = self.bound(aliases).map_err(E::from)?;
        let built = self.build_checked(aliases, &semantic, &options, true, trace, &mut checkpoint)?;
        checkpoint()?;
        if built.complete() {
            self.publish_analysis(aliases, &options, &built);
            let _ = self.analysis.order.set(built.order.clone());
        }
        Ok(built.order)
    }

    pub(crate) fn prepare_bound_checked<E: From<CaptureError>>(
        self: &Arc<Self>, aliases: &PartAliases, semantic: Arc<SemanticTree>, options: ProjectionOptions,
        mut checkpoint: impl FnMut() -> Result<(), E>,
    ) -> Result<PreparedCapture, E> {
        checkpoint()?;
        let mut analysis = options.clone();
        analysis.trace |= self.work.enabled();
        if let Some(branches) = self.compatible(&analysis, Some(aliases))? {
            for branch in &branches {
                for _ in branch.members.chunks(128) { checkpoint()?; }
                let Ok(tree) = &branch.projection else { unreachable!("completed branch") };
                self.work.count(tree.root, "analysis_hits", 1);
            }
            checkpoint()?;
            let built = Built { branches, evidence: self.compression_evidence.get().cloned(), order: Vec::new() };
            return self.prepared(semantic, options, built).map_err(E::from);
        }
        self.work.capture("analysis_misses");
        let built = self.build_checked(aliases, &semantic, &analysis, false, None, &mut checkpoint)?;
        checkpoint()?;
        self.publish_analysis(aliases, &analysis, &built);
        self.prepared(semantic, options, built).map_err(E::from)
    }

    fn prepared(
        self: &Arc<Self>, semantic: Arc<SemanticTree>, options: ProjectionOptions, built: Built,
    ) -> Result<PreparedCapture, CaptureError> {
        Ok(PreparedCapture {
            capture: Arc::clone(self), options, semantic, branches: built.branches, geometry: Arc::clone(self.geometry()),
            evidence: built.evidence.ok_or(CaptureError::Invalid("missing source evidence"))?,
        })
    }

    // Fault injection tests supply intentionally inconsistent trees. They
    // must never consume or publish a plan of the admitted capture.
    #[cfg(test)]
    pub(crate) fn prepare_projected_checked<E: From<CaptureError>>(
        self: &Arc<Self>, aliases: &PartAliases, semantic: Arc<SemanticTree>, options: ProjectionOptions,
        mut checkpoint: impl FnMut() -> Result<(), E>,
    ) -> Result<PreparedCapture, E> {
        checkpoint()?;
        let built = self.build_checked(aliases, &semantic, &options, false, None, &mut checkpoint)?;
        checkpoint()?;
        self.prepared(semantic, options, built).map_err(E::from)
    }

    #[cfg(test)]
    pub(crate) fn preview_projected_checked<E: From<CaptureError>>(
        &self, aliases: &PartAliases, semantic: &Value, mut checkpoint: impl FnMut() -> Result<(), E>,
    ) -> Result<Vec<NodeId>, E> {
        checkpoint()?;
        let built = self.build_checked(aliases, semantic, &self.whole_options(), true, None, &mut checkpoint)?;
        checkpoint()?;
        Ok(built.order)
    }
}
