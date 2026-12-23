// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Join caption and control positions within a single local scope. Equal
//! rectangles of the same geometric eligibility count as ties. No source,
//! command or label is collapsed in the projection by this index.

use super::*;
use crate::geometry::neighbors::{Neighbors, Rect};

#[cfg(test)]
mod tests;

#[derive(Clone, Copy, PartialEq, Eq, Hash)]
enum Mode { Caption, Inside, Side, Trailing }

impl Mode {
    fn target(node: &ProjectionNode) -> Self {
        if matches!(role(&node.fields), "checkBox" | "radioButton" | "switch") { Self::Trailing }
        else if !caption_target(node) || form_control(node) { Self::Side }
        else { Self::Inside }
    }
}

struct Bucket<'a> {
    source: NodeId,
    ordinal: usize,
    bounds: &'a Box,
    mode: Mode,
    count: usize,
}

#[derive(Default)]
struct Band<'a> {
    labels: Vec<Bucket<'a>>,
    targets: Vec<Bucket<'a>>,
    exact: HashMap<(Mode, [u64; 4]), usize>,
}

#[derive(Default)]
struct Work {
    index_visits: usize,
    checks: usize,
    candidates: usize,
    max_bucket: usize,
    deferred: usize,
}

impl Work {
    fn record(&self, p: &Projection) {
        p.work.count(p.root, "label_index_visits", self.index_visits);
        p.work.count(p.root, "label_pair_checks", self.checks);
        p.work.count(p.root, "label_candidates", self.candidates);
        p.work.maximum(p.root, "label_max_bucket", self.max_bucket);
        p.work.count(p.root, "label_deferred", self.deferred);
    }
}

impl<'a> Band<'a> {
    fn add(&mut self, source: NodeId, ordinal: usize, bounds: &'a Box, mode: Mode, work: &mut Work) {
        let key = [bounds.x, bounds.y, bounds.width, bounds.height]
            .map(|v| if v == 0.0 { 0 } else { v.to_bits() });
        let buckets = if mode == Mode::Caption { &mut self.labels } else { &mut self.targets };
        let i = *self.exact.entry((mode, key)).or_insert(buckets.len());
        if i == buckets.len() {
            buckets.push(Bucket { source, ordinal, bounds, mode, count: 0 });
        }
        buckets[i].count += 1;
        work.max_bucket = work.max_bucket.max(buckets[i].count);
    }

    fn resolve(&self, out: &mut Vec<(usize, LabelMatch)>, work: &mut Work) {
        if self.labels.is_empty() || self.targets.is_empty() { return; }
        let index = Neighbors::new(self.targets.iter().map(|t| Rect::from(t.bounds)));
        let mut nearest = vec![f64::INFINITY; self.targets.len()];
        let mut pending = Vec::new();
        let mut deferred = Vec::new();
        let mut hits = Vec::new();
        for label in &self.labels {
            let area = search_area(label.bounds);
            if !index.query(area, &mut hits, &mut work.index_visits) {
                deferred.push(area);
                work.deferred += label.count;
                continue;
            }
            let start = pending.len();
            for &i in &hits {
                work.checks += 1;
                let Some(pair) = classify(label, &self.targets[i]) else { continue };
                work.candidates += 1;
                pending.push((i, pair, label));
            }
            // An inside candidate has zero gap and excludes touching
            // neighbors. A cohort is ambiguous even if it cannot be assigned.
            let possible = &pending[start..];
            let inside = possible.iter().any(|(_, c, _)| c.relation == "inside");
            let Some(best) = possible.iter().map(|(_, c, _)| c.distance).reduce(f64::min) else { continue };
            let mut end = start;
            for j in start..pending.len() {
                let (i, pair, _) = pending[j];
                if inside && pair.relation != "inside" || pair.distance > best + 0.25 { continue; }
                nearest[i] = nearest[i].min(pair.distance);
                pending[end] = pending[j];
                end += 1;
            }
            pending.truncate(end);
        }

        let mut contenders = vec![0usize; self.targets.len()];
        let mut choices = HashMap::<NodeId, usize>::new();
        for &(i, pair, label) in &pending {
            *choices.entry(label.source).or_default() += self.targets[i].count;
            if pair.distance <= nearest[i] + 0.25 { contenders[i] += label.count; }
        }
        let unresolved = (!deferred.is_empty()).then(|| Neighbors::new(deferred.into_iter()));
        for (i, pair, label) in pending {
            if !pair.assignable || choices[&label.source] != 1 || contenders[i] != 1
                || pair.distance > nearest[i] + 0.25
            {
                continue;
            }
            // A deferred label may still compete for this target. No other
            // branch, target outside its envelope, or native action is lost.
            if unresolved.as_ref().is_some_and(|unknown| {
                !unknown.query(Rect::from(self.targets[i].bounds), &mut hits, &mut work.index_visits)
                    || !hits.is_empty()
            }) {
                continue;
            }
            out.push((label.ordinal, pair));
        }
    }
}

fn search_area(label: &Box) -> Rect {
    // Side gap <= 2h. Above gap <= .75h. Include floating-point cancellation
    // at inclusive edges, without changing the exact acceptance thresholds.
    let pad = (label.x.abs() + label.y.abs() + label.width + label.height) * (4. * f64::EPSILON);
    Rect {
        left: label.x - 2. * label.height - pad, top: label.y - pad,
        right: label.right() + 2. * label.height + pad, bottom: label.bottom() + 0.75 * label.height + pad,
    }
}

fn classify(label: &Bucket<'_>, target: &Bucket<'_>) -> Option<LabelMatch> {
    let (a, b) = (label.bounds, target.bounds);
    let relation = relation(a, b, target.mode != Mode::Inside)?;
    let gap = match relation {
        "left" => b.x - a.right(),
        "right" => a.x - b.right(),
        "above" => b.y - a.bottom(),
        _ => 0.,
    };
    Some(LabelMatch {
        label: label.source, target: target.source, relation, distance: gap / a.height,
        assignable: relation != "right" || target.mode == Mode::Trailing,
    })
}

pub(super) fn unique_matches(
    projection: &Projection, labels: &[NodeId], targets: &[NodeId], geometry: &Geometry,
) -> Result<Vec<LabelMatch>> {
    if labels.is_empty() || targets.is_empty() { return Ok(Vec::new()); }
    let mut groups = HashMap::new();
    let mut work = Work::default();
    for (ids, is_label) in [(labels, true), (targets, false)] {
        for (ordinal, &id) in ids.iter().enumerate() {
            let Some(bounds) = geometry.get(&id) else { continue };
            let node = projection.display_node(id)?;
            let mode = if is_label { Mode::Caption } else { Mode::target(node) };
            let key = (node.scope, bounds.space.as_str(), blocking(node)?);
            let region = groups.entry(key).or_insert_with(Band::default);
            region.add(id, ordinal, bounds, mode, &mut work);
        }
    }
    let mut out = Vec::new();
    for band in groups.into_values() { band.resolve(&mut out, &mut work); }
    work.record(projection);
    out.sort_unstable_by_key(|item| item.0);
    Ok(out.into_iter().map(|(_, pair)| pair).collect())
}
