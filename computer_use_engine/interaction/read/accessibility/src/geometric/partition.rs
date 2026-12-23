// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use std::collections::{HashMap, HashSet};

use super::{
    alignment::{analyze, cmp, median, Alignment, LayoutItem},
    decision::{residual, Evidence},
    scopes::stable_order,
    BlockId, GeometryError, Result,
};

#[derive(Clone, Copy, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub(super) enum Axis {
    Horizontal,
    Vertical,
}

#[derive(Clone, Debug)]
pub(super) struct Region {
    pub(super) keys: Vec<BlockId>,
    pub(super) axis: Option<Axis>,
    pub(super) children: Vec<Region>,
}

impl Region {
    pub(super) fn leaf(keys: Vec<BlockId>) -> Self {
        Self {
            keys,
            axis: None,
            children: Vec::new(),
        }
    }
}

#[derive(Clone, Copy)]
struct Gap {
    axis: Axis,
    start: f64,
    stop: f64,
}

impl Gap {
    fn width(self) -> f64 {
        self.stop - self.start
    }
}

struct Cut {
    gap: Gap,
    first: Vec<BlockId>,
    second: Vec<BlockId>,
    evidence: Evidence,
}

fn gaps(items: &[&LayoutItem], axis: Axis) -> Vec<Gap> {
    let mut intervals: Vec<_> = items
        .iter()
        .map(|item| match axis {
            Axis::Vertical => (item.bounds.x, item.bounds.right()),
            Axis::Horizontal => (item.bounds.y, item.bounds.bottom()),
        })
        .collect();
    intervals.sort_by(|a, b| cmp(a.0, b.0).then_with(|| cmp(a.1, b.1)));
    let Some(first) = intervals.first() else {
        return Vec::new();
    };
    let mut end = first.1;
    let mut result = Vec::new();
    for &(start, stop) in &intervals[1..] {
        if start > end {
            result.push(Gap {
                axis,
                start: end,
                stop: start,
            });
        }
        end = end.max(stop);
    }
    result
}

fn row_sets(keys: &HashSet<BlockId>, alignment: &Alignment) -> Vec<HashSet<BlockId>> {
    alignment
        .rows
        .iter()
        .filter_map(|row| {
            let members: HashSet<_> = row.members.iter().filter(|key| keys.contains(key)).copied().collect();
            (!members.is_empty()).then_some(members)
        })
        .collect()
}

fn independent_groups(
    first: &HashSet<BlockId>,
    second: &HashSet<BlockId>,
    groups: &[HashSet<BlockId>],
    alignment: &Alignment,
) -> bool {
    [first, second].into_iter().all(|side| {
        let rows = row_sets(side, alignment);
        groups.iter().any(|group| {
            group.len() >= 2
                && group.is_subset(side)
                && rows.iter().filter(|row| !group.is_disjoint(row)).count() as f64
                    >= 2.0_f64.max(0.6 * rows.len() as f64)
        })
    })
}

type Items<'a> = HashMap<BlockId, &'a LayoutItem>;
type Edge = (BlockId, BlockId);

fn pane(keys: &[BlockId], independent: &HashSet<BlockId>) -> bool {
    keys.len() == 1 && independent.contains(&keys[0])
}

fn columns_supported(
    first: &[BlockId],
    second: &[BlockId],
    items: &Items<'_>,
    groups: &[HashSet<BlockId>],
    alignment: &Alignment,
    independent: &HashSet<BlockId>,
) -> bool {
    let left: HashSet<_> = first.iter().copied().collect();
    let right: HashSet<_> = second.iter().copied().collect();
    let rows_left = row_sets(&left, alignment);
    let rows_right = row_sets(&right, alignment);
    if rows_left.len() < 2 && !pane(first, independent) || rows_right.len() < 2 && !pane(second, independent) {
        return false;
    }
    let band = |keys: &[BlockId]| {
        let top = keys.iter().map(|key| items[key].bounds.y).reduce(f64::min).unwrap();
        let bottom = keys
            .iter()
            .map(|key| items[key].bounds.bottom())
            .reduce(f64::max)
            .unwrap();
        (top, bottom)
    };
    let ((a, b), (c, d)) = (band(first), band(second));
    if b.min(d) - a.max(c) < 0.6 * (b - a).min(d - c) {
        return false;
    }
    let paired = alignment
        .rows
        .iter()
        .filter(|row| {
            row.members.iter().any(|key| left.contains(key)) && row.members.iter().any(|key| right.contains(key))
        })
        .count();
    if paired >= 2 && paired as f64 >= 0.6 * rows_left.len().min(rows_right.len()) as f64 {
        return independent_groups(&left, &right, groups, alignment);
    }
    true
}

/// Two successive bands can establish a gutter for just part of a
/// scope. A full-width heading and footer may both cross its x position.
fn gutter_boundaries(alignment: &Alignment, items: &Items<'_>, scale: f64) -> Vec<f64> {
    let rows = &alignment.rows;
    let corridors: Vec<Vec<_>> = rows
        .iter()
        .map(|row| {
            row.members
                .windows(2)
                .filter_map(|pair| {
                    let (a, b) = (&items[&pair[0]].bounds, &items[&pair[1]].bounds);
                    (b.x - a.right() >= 0.75 * scale).then_some((a.right(), b.x))
                })
                .collect()
        })
        .collect();
    let mut boundaries = Vec::new();
    for i in 1..rows.len() {
        let (left, right) = (&corridors[i - 1], &corridors[i]);
        let (mut a, mut b) = (0, 0);
        while a < left.len() && b < right.len() {
            let (lo, hi) = (left[a].0.max(right[b].0), left[a].1.min(right[b].1));
            if hi - lo >= 0.75 * scale {
                let crosses = |index: usize| {
                    rows[index].members.iter().any(|k| {
                        let rect = &items[k].bounds;
                        rect.x < lo && rect.right() > hi
                    })
                };
                if i >= 2 && crosses(i - 2) && rows[i - 2].bounds.bottom() < rows[i - 1].bounds.y {
                    boundaries.push((rows[i - 2].bounds.bottom() + rows[i - 1].bounds.y) * 0.5);
                }
                if i + 1 < rows.len() && crosses(i + 1) && rows[i].bounds.bottom() < rows[i + 1].bounds.y {
                    boundaries.push((rows[i].bounds.bottom() + rows[i + 1].bounds.y) * 0.5);
                }
            }
            match cmp(left[a].1, right[b].1) {
                std::cmp::Ordering::Less => a += 1,
                std::cmp::Ordering::Greater => b += 1,
                std::cmp::Ordering::Equal => {
                    a += 1;
                    b += 1;
                }
            }
        }
    }
    boundaries.sort_by(|a, b| cmp(*a, *b));
    boundaries.dedup();
    boundaries
}

/// A horizontal cut can reveal a gutter only if another item straddles
/// both inner edges of that gutter. Reject the whole family of small cuts
/// when this necessary condition fails, e.g. a long uniformly aligned list.
fn can_span_gutter(items: &[&LayoutItem], scale: f64) -> bool {
    let mut starts = items.iter().map(|i| i.bounds.x).collect::<Vec<_>>();
    let mut ends = items.iter().map(|i| i.bounds.right()).collect::<Vec<_>>();
    starts.sort_unstable_by(|&a, &b| cmp(a, b));
    ends.sort_unstable_by(|&a, &b| cmp(a, b));
    items.iter().any(|item| {
        let Some(&left) = ends.get(ends.partition_point(|&end| end <= item.bounds.x)) else { return false; };
        let right = starts.partition_point(|&start| start < item.bounds.right());
        right > 0 && starts[right - 1] - left >= 0.25 * scale
    })
}

#[test]
fn only_a_crossing_item_can_support_a_spanning_gutter() {
    let item = |i, x, width| LayoutItem {
        key: BlockId(i),
        bounds: super::Box { space: "test".into(), x, y: 0., width, height: 20. },
    };
    let columns = [item(0, -40., 26.), item(1, -9., 13.), item(2, 20., 50.)];
    let mut items: Vec<_> = columns.iter().collect();
    assert!(!can_span_gutter(&items, 20.));
    let heading = item(3, -21., 18.);
    items.push(&heading);
    assert!(can_span_gutter(&items, 20.));
    assert!(!can_span_gutter(&items, 21.));
}

fn spanning_boundary(
    first: &[BlockId],
    second: &[BlockId],
    items: &Items<'_>,
    scale: f64,
    independent: &HashSet<BlockId>,
) -> bool {
    [(first, second), (second, first)].into_iter().any(|(spanning, body)| {
        if body.len() < 4 && !(body.len() >= 3 && body.iter().any(|key| independent.contains(key))) {
            return false;
        }
        let local: Vec<_> = body.iter().map(|key| items[key]).collect();
        gaps(&local, Axis::Vertical).into_iter().any(|gutter| {
            let left: Vec<_> = body
                .iter()
                .filter(|key| items[key].bounds.right() <= gutter.start)
                .copied()
                .collect();
            let right: Vec<_> = body
                .iter()
                .filter(|key| items[key].bounds.x >= gutter.stop)
                .copied()
                .collect();
            let pane_left = pane(&left, independent);
            let pane_right = pane(&right, independent);
            gutter.width()
                >= if pane_left || pane_right {
                    0.25 * scale
                } else {
                    0.75 * scale
                }
                && (left.len() >= 2 || pane_left)
                && (right.len() >= 2 || pane_right)
                && spanning
                    .iter()
                    .any(|key| items[key].bounds.x < gutter.start && items[key].bounds.right() > gutter.stop)
        })
    })
}

fn repeated_pair(first: &[BlockId], second: &[BlockId], alignment: &Alignment) -> bool {
    let upper: HashSet<_> = first.iter().copied().collect();
    let lower: HashSet<_> = second.iter().copied().collect();
    if row_sets(&upper, alignment).len() != 1 || row_sets(&lower, alignment).len() != 1 {
        return false;
    }
    let pairs: Vec<_> = alignment
        .anchors
        .iter()
        .filter_map(|anchor| {
            let upper: Vec<_> = anchor
                .members
                .iter()
                .filter(|key| upper.contains(key))
                .copied()
                .collect();
            let lower: Vec<_> = anchor
                .members
                .iter()
                .filter(|key| lower.contains(key))
                .copied()
                .collect();
            match (upper.as_slice(), lower.as_slice()) {
                ([a], [b]) => Some((*a, *b)),
                _ => None,
            }
        })
        .collect();
    pairs.iter().any(|&(a, b)| pairs.iter().any(|&(c, d)| a != c && b != d))
}

fn cut_order(first: &[BlockId], second: &[BlockId], edges: &[Edge]) -> Option<bool> {
    let forward = edges.iter().any(|(a, b)| first.contains(a) && second.contains(b));
    let backward = edges.iter().any(|(a, b)| second.contains(a) && first.contains(b));
    (!(forward && backward)).then_some(backward)
}

struct Partition<'a> {
    items: Items<'a>,
    groups: Vec<HashSet<BlockId>>,
    before: &'a [Edge],
    independent: HashSet<BlockId>,
}

impl Partition<'_> {
    fn choose(&self, keys: &[BlockId], alignment: &Alignment) -> Result<Region> {
        let geometric: Vec<_> = alignment
            .rows
            .iter()
            .flat_map(|row| row.members.iter().copied())
            .collect();
        if geometric.len() != keys.len()
            || geometric.iter().copied().collect::<HashSet<_>>() != keys.iter().copied().collect()
        {
            return Err(GeometryError::Invalid(
                "geometric partition alignment differs from its input",
            ));
        }
        let keys = stable_order(&geometric, self.before).ok_or(GeometryError::Invalid("cyclic partition precedence"))?;
        if keys.len() < 2 {
            return Ok(Region::leaf(keys));
        }
        let local: Vec<_> = keys.iter().map(|key| self.items[key]).collect();
        let scale = median(local.iter().map(|item| item.bounds.height));
        let vertical = gaps(&local, Axis::Vertical);
        let horizontal = gaps(&local, Axis::Horizontal);
        let ordinary_gap = if horizontal.is_empty() {
            0.0
        } else {
            median(horizontal.iter().map(|gap| gap.width()))
        };
        let horizontal_threshold = if horizontal.len() > 1 {
            (1.5 * scale).max(1.65 * ordinary_gap)
        } else {
            1.5 * scale
        };
        let can_span = !horizontal.is_empty() && can_span_gutter(&local, scale);
        let width = local.iter().map(|item| item.bounds.right()).reduce(f64::max).unwrap()
            - local.iter().map(|item| item.bounds.x).reduce(f64::min).unwrap();
        let local_boundaries = if can_span { gutter_boundaries(alignment, &self.items, scale) } else { Vec::new() };
        let key_set: HashSet<_> = keys.iter().copied().collect();
        let cuts = vertical
            .iter()
            .chain(&horizontal)
            .filter_map(|&gap| {
                if gap.axis == Axis::Horizontal && !can_span && gap.width() < horizontal_threshold {
                    return None;
                }
                let (first, second): (Vec<_>, Vec<_>) = keys.iter().copied().partition(|key| {
                    let bounds = &self.items[key].bounds;
                    (match gap.axis {
                        Axis::Vertical => bounds.right(),
                        Axis::Horizontal => bounds.bottom(),
                    }) <= gap.start
                });
                if first.is_empty() || second.is_empty() {
                    return None;
                }
                if self.groups.iter().any(|group| {
                    group.is_subset(&key_set)
                        && group.iter().any(|key| first.contains(key))
                        && group.iter().any(|key| second.contains(key))
                }) {
                    return None;
                }
                if gap.axis == Axis::Vertical {
                    let minimum = if pane(&first, &self.independent) || pane(&second, &self.independent) {
                        0.25 * scale
                    } else {
                        (1.25 * scale).min(0.06 * width)
                    };
                    if gap.width() < minimum {
                        return None;
                    }
                }
                let reverse = cut_order(&first, &second, self.before)?;
                let spanning = if gap.axis == Axis::Vertical {
                    if !columns_supported(&first, &second, &self.items, &self.groups, alignment, &self.independent) {
                        return None;
                    }
                    false
                } else {
                    let begins_or_ends_gutter = local_boundaries.get(local_boundaries.partition_point(|&y| y < gap.start))
                        .is_some_and(|&y| y<=gap.stop);
                    let spanning = begins_or_ends_gutter || (can_span && spanning_boundary(&first, &second, &self.items, scale, &self.independent));
                    if horizontal.len() == 1 && !spanning && repeated_pair(&first, &second, alignment) {
                        return None;
                    }
                    if gap.width() < horizontal_threshold && !spanning {
                        return None;
                    }
                    spanning
                };
                let crossing_rows = if gap.axis == Axis::Vertical {
                    let left: HashSet<_> = first.iter().copied().collect();
                    alignment
                        .rows
                        .iter()
                        .filter(|row| {
                            row.members.iter().any(|k| left.contains(k)) && row.members.iter().any(|k| !left.contains(k))
                        })
                        .count()
                } else {
                    0
                };
                let support = 1
                    + usize::from(spanning)
                    + usize::from(pane(&first, &self.independent))
                    + usize::from(pane(&second, &self.independent))
                    + usize::from(
                        self.groups
                            .iter()
                            .any(|group| group.len() >= 2 && group.iter().all(|k| first.contains(k))),
                    )
                    + usize::from(
                        self.groups
                            .iter()
                            .any(|group| group.len() >= 2 && group.iter().all(|k| second.contains(k))),
                    );
                let evidence = Evidence {
                    support,
                    broken: crossing_rows,
                    missing: 0,
                    residual: residual(scale / gap.width()),
                };
                let (first, second) = if reverse { (second, first) } else { (first, second) };
                Some(Cut {
                    gap,
                    first,
                    second,
                    evidence,
                })
            })
            .collect::<Vec<_>>();
        // Parallel gutters are compatible recursive cuts. A perpendicular
        // explanation must lose on evidence before imposing cross-pane order.
        let axes = [Axis::Horizontal, Axis::Vertical]
            .map(|axis| cuts.iter().filter(|cut| cut.gap.axis == axis).collect::<Vec<_>>());
        let survivors: Vec<_> = cuts
            .iter()
            .filter(|cut| {
                let competing = &axes[usize::from(cut.gap.axis == Axis::Horizontal)];
                !competing.iter().any(|other| other.evidence.dominates(cut.evidence))
            })
            .collect();
        let axis = survivors.first().map(|c| c.gap.axis);
        if survivors.iter().any(|c| Some(c.gap.axis) != axis) {
            return Ok(Region::leaf(keys));
        }
        let best = survivors.into_iter().min_by(|a, b| {
            b.first
                .len()
                .min(b.second.len())
                .cmp(&a.first.len().min(a.second.len()))
                .then_with(|| a.evidence.residual.cmp(&b.evidence.residual))
                .then_with(|| cmp(a.gap.start, b.gap.start))
        });
        let Some(cut) = best else {
            return Ok(Region::leaf(keys));
        };
        let keys = cut.first.iter().chain(&cut.second).copied().collect();
        Ok(Region {
            keys,
            axis: Some(cut.gap.axis),
            children: vec![Region::leaf(cut.first.clone()), Region::leaf(cut.second.clone())],
        })
    }

    fn select(&self, keys: Vec<BlockId>, alignment: Option<&Alignment>) -> Result<Region> {
        enum Work<'a> {
            Visit(Vec<BlockId>, Option<&'a Alignment>),
            Join(Axis),
        }
        let mut pending = vec![Work::Visit(keys, alignment)];
        let mut done = Vec::<Region>::new();
        while let Some(work) = pending.pop() {
            match work {
                Work::Visit(keys, cached) => {
                    let owned;
                    let analysis = if let Some(analysis) = cached {
                        analysis
                    } else {
                        let local: Vec<_> = keys.iter().map(|k| self.items[k].clone()).collect();
                        owned = analyze(&local).ok_or(GeometryError::Invalid("incomparable partition members"))?;
                        &owned
                    };
                    let choice = self.choose(&keys, analysis)?;
                    if let Some(axis) = choice.axis {
                        pending.push(Work::Join(axis));
                        pending.extend(
                            choice
                                .children
                                .into_iter()
                                .rev()
                                .map(|child| Work::Visit(child.keys, None)),
                        );
                    } else {
                        done.push(choice);
                    }
                }
                Work::Join(axis) => {
                    let right = done.pop().expect("completed second partition");
                    let left = done.pop().expect("completed first partition");
                    let keys = left.keys.iter().chain(&right.keys).copied().collect();
                    done.push(Region {
                        keys,
                        axis: Some(axis),
                        children: vec![left, right],
                    });
                }
            }
        }
        done.pop().ok_or(GeometryError::Invalid("empty partition traversal"))
    }
}

pub(super) fn partition(
    items: &[LayoutItem],
    together: &[Vec<BlockId>],
    before: &[Edge],
    alignment: Option<&Alignment>,
    independent: &[BlockId],
) -> Result<Region> {
    let measured: Items<'_> = items.iter().map(|item| (item.key, item)).collect();
    if measured.len() != items.len() {
        return Err(GeometryError::Invalid(
            "geometric partition contains duplicate unit keys",
        ));
    }
    if items
        .first()
        .is_some_and(|first| items.iter().any(|item| item.bounds.space != first.bounds.space))
    {
        return Err(GeometryError::Invalid(
            "geometric partition requires comparable coordinate spaces",
        ));
    }
    let groups: Vec<_> = together
        .iter()
        .filter(|group| !group.is_empty())
        .map(|group| group.iter().copied().collect())
        .collect();
    if together.iter().flatten().any(|key| !measured.contains_key(key))
        || before
            .iter()
            .any(|(a, b)| !measured.contains_key(a) || !measured.contains_key(b))
    {
        return Err(GeometryError::Invalid(
            "geometric partition constraint is outside its input",
        ));
    }
    let partition = Partition {
        items: measured,
        groups,
        before,
        independent: independent.iter().copied().collect(),
    };
    let keys = items.iter().map(|item| item.key).collect();
    partition.select(keys, alignment)
}

pub(super) fn leaf_memberships(forest: &[Region]) -> Result<Vec<(BlockId, usize)>> {
    let mut pending: Vec<_> = forest.iter().rev().collect();
    let mut members = Vec::new();
    let mut seen = HashSet::new();
    let mut leaf = 0;
    while let Some(region) = pending.pop() {
        if region.children.is_empty() {
            for &key in &region.keys {
                if !seen.insert(key) {
                    return Err(GeometryError::Invalid(
                        "geometric region unit occurs in multiple leaves",
                    ));
                }
                members.push((key, leaf));
            }
            leaf += 1;
        } else {
            if !region
                .keys
                .iter()
                .eq(region.children.iter().flat_map(|child| &child.keys))
            {
                return Err(GeometryError::Invalid(
                    "geometric region children changed parent membership",
                ));
            }
            pending.extend(region.children.iter().rev());
        }
    }
    Ok(members)
}
