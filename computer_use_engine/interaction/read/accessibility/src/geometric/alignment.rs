// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use std::cmp::Ordering;
use std::collections::{BTreeMap, HashMap, HashSet};

use super::{union, BlockId, Box};

#[derive(Clone, Debug, PartialEq)]
pub(crate) struct LayoutItem {
    pub(crate) key: BlockId,
    pub(crate) bounds: Box,
}

#[derive(Clone, Debug)]
pub(crate) struct RowBand {
    pub(crate) members: Vec<BlockId>,
    pub(crate) bounds: Box,
}

#[derive(Clone, Debug)]
pub(crate) struct Anchor {
    pub(crate) kind: &'static str,
    pub(crate) position: f64,
    pub(crate) members: Vec<BlockId>,
    pub(crate) rows: Vec<usize>,
}

#[derive(Clone, Debug, Default)]
pub(crate) struct Alignment {
    pub(crate) rows: Vec<RowBand>,
    pub(crate) anchors: Vec<Anchor>,
    pub(crate) scale: f64,
    pub(crate) items: Vec<LayoutItem>,
}

pub(super) fn cmp(a: f64, b: f64) -> Ordering {
    a.partial_cmp(&b).expect("layout boxes are finite")
}

pub(crate) fn median(values: impl IntoIterator<Item = f64>) -> f64 {
    let mut values: Vec<_> = values.into_iter().collect();
    values.sort_by(|&a, &b| cmp(a, b));
    let middle = values.len() / 2;
    if values.len() % 2 == 1 {
        values[middle]
    } else {
        (values[middle - 1] + values[middle]) / 2.0
    }
}

fn horizontal<'a>(items: &[&'a LayoutItem]) -> Vec<&'a LayoutItem> {
    let mut ordered = items.to_vec();
    ordered.sort_by(|a, b| {
        cmp(a.bounds.x, b.bounds.x)
            .then_with(|| cmp(a.bounds.center().0, b.bounds.center().0))
            .then_with(|| a.key.cmp(&b.key))
    });
    ordered
}

#[derive(Clone, Copy)]
pub(super) struct RowExtent {
    smallest: f64,
    largest: f64,
    top: f64,
    pub(super) bottom: f64,
    low: f64,
    high: f64,
}

impl RowExtent {
    pub(super) fn new(bounds: &Box) -> Self {
        let mid = bounds.center().1;
        Self { smallest: bounds.height, largest: bounds.height, top: bounds.y, bottom: bounds.bottom(), low: mid, high: mid }
    }

    pub(super) fn including(self, bounds: &Box) -> Self {
        let mid = bounds.center().1;
        Self {
            smallest: self.smallest.min(bounds.height), largest: self.largest.max(bounds.height),
            top: self.top.max(bounds.y), bottom: self.bottom.min(bounds.bottom()),
            low: self.low.min(mid), high: self.high.max(mid),
        }
    }

    pub(super) fn fits(self) -> bool {
        self.largest <= 3.0 * self.smallest
            && self.bottom - self.top >= 0.6 * self.smallest
            && self.high - self.low <= 0.5 * self.smallest
    }
}

fn row_compatible(items: &[&LayoutItem]) -> bool {
    let band = items[1..].iter().fold(RowExtent::new(&items[0].bounds), |extent, item| extent.including(&item.bounds));
    if !band.fits() {
        return false;
    }
    horizontal(items).windows(2).all(|pair| horizontal_pair(&pair[0].bounds, &pair[1].bounds))
}

pub(super) fn horizontal_pair(first: &Box, second: &Box) -> bool {
    let width = first.width.min(second.width);
    second.x > first.x
        && second.center().0 > first.center().0
        && !first.contains(second)
        && !second.contains(first)
        && first.right() - second.x <= 0.35 * width
        && second.center().0 - first.center().0 >= 0.5 * width
}

pub(crate) fn same_row(items: &[LayoutItem], require_order: bool) -> bool {
    if items.is_empty()
        || items.iter().map(|item| item.key).collect::<HashSet<_>>().len() != items.len()
        || items.iter().any(|item| item.bounds.space != items[0].bounds.space)
    {
        return false;
    }
    let members: Vec<_> = items.iter().collect();
    row_compatible(&members)
        && (!require_order || {
            horizontal(&members)
                .iter()
                .map(|item| item.key)
                .eq(items.iter().map(|item| item.key))
        })
}

// Finite floating coordinates ordered numerically, including negative screens.
fn x_key(x: f64) -> u64 {
    let bits = if x == 0.0 { 0 } else { x.to_bits() };
    if x < 0.0 {
        !bits
    } else {
        bits ^ (1 << 63)
    }
}

struct OpenRow<'a> {
    extent: RowExtent,
    horizontal: BTreeMap<u64, &'a LayoutItem>,
    centers: Vec<f64>,
}

impl<'a> OpenRow<'a> {
    fn new(item: &'a LayoutItem) -> Self {
        Self { extent: RowExtent::new(&item.bounds),
            horizontal: BTreeMap::from([(x_key(item.bounds.x), item)]), centers: vec![item.bounds.center().1] }
    }

    fn distance(&self, item: &LayoutItem) -> Option<usize> {
        if !self.extent.including(&item.bounds).fits() { return None; }
        let key = x_key(item.bounds.x);
        let before = self.horizontal.range(..key).next_back();
        let after = self.horizontal.range(key..).next();
        if before.is_some_and(|(_, left)| !horizontal_pair(&left.bounds, &item.bounds))
            || after.is_some_and(|(_, right)| !horizontal_pair(&item.bounds,&right.bounds)) { return None; }
        let mid = self.centers.len()/2;
        let center = (self.centers[mid] + self.centers[(self.centers.len()-1)/2]) / 2.0;
        Some(super::decision::residual((item.bounds.center().1 - center).abs() / item.bounds.height))
    }

    fn insert(&mut self, item: &'a LayoutItem) {
        self.horizontal.insert(x_key(item.bounds.x), item);
        self.centers.push(item.bounds.center().1);
        self.extent = self.extent.including(&item.bounds);
    }
}

fn rows(items: &[LayoutItem]) -> Vec<RowBand> {
    let mut ordered: Vec<_> = items.iter().collect();
    ordered.sort_by(|a, b| {
        cmp(a.bounds.center().1, b.bounds.center().1)
            .then_with(|| cmp(a.bounds.y, b.bounds.y))
            .then_with(|| cmp(a.bounds.x, b.bounds.x))
            .then_with(|| a.key.cmp(&b.key))
    });
    let mut future_top = f64::INFINITY;
    let mut suffix_top: Vec<_> = ordered
        .iter()
        .rev()
        .map(|item| {
            future_top = future_top.min(item.bounds.y);
            future_top
        })
        .collect();
    suffix_top.reverse();

    let mut groups = Vec::<OpenRow<'_>>::new();
    let mut active = Vec::<(usize, f64)>::new();
    for (item, min_top) in ordered.into_iter().zip(suffix_top) {
        // Compatibility requires a common vertical intersection. Retire
        // a band only if none of the remaining rectangles can meet it.
        active.retain(|&(_, bottom)| bottom > min_top);
        let mut selected = None;
        for (index, &(group_id, _)) in active.iter().enumerate() {
            let Some(bucket) = groups[group_id].distance(item) else {
                continue;
            };
            match selected {
                None => selected = Some((bucket, Some(index))),
                Some((best, _)) if bucket < best => selected = Some((bucket, Some(index))),
                Some((best, _)) if bucket == best => selected = Some((best, None)),
                _ => {}
            }
        }
        if let Some((_, Some(index))) = selected {
            let (group_id, bottom) = &mut active[index];
            groups[*group_id].insert(item);
            *bottom = bottom.min(item.bounds.bottom());
        } else {
            active.push((groups.len(), item.bounds.bottom()));
            groups.push(OpenRow::new(item));
        }
    }
    let mut result: Vec<_> = groups
        .into_iter()
        .map(|group| RowBand {
            members: group.horizontal.values().map(|item| item.key).collect(),
            bounds: union(group.horizontal.values().map(|item| Some(item.bounds.clone()))).unwrap(),
        })
        .collect();
    result.sort_by(|a, b| {
        cmp(a.bounds.center().1, b.bounds.center().1)
            .then_with(|| cmp(a.bounds.y, b.bounds.y))
            .then_with(|| cmp(a.bounds.x, b.bounds.x))
            .then_with(|| a.members.cmp(&b.members))
    });
    result
}

pub(super) fn coordinate(bounds: &Box, kind: &str) -> f64 {
    match kind {
        "left" => bounds.x,
        "right" => bounds.right(),
        _ => bounds.center().0,
    }
}

fn anchor_groups<'a>(
    items: &'a [LayoutItem],
    kind: &str,
    scale: f64,
) -> Vec<Vec<&'a LayoutItem>> {
    let mut ordered: Vec<_> = items.iter().collect();
    ordered.sort_by(|a, b| {
        cmp(coordinate(&a.bounds, kind), coordinate(&b.bounds, kind))
            .then_with(|| cmp(a.bounds.y, b.bounds.y))
            .then_with(|| a.key.cmp(&b.key))
    });
    let mut groups = Vec::<Vec<&LayoutItem>>::new();
    let mut min_height = scale;
    for item in ordered {
        if let Some(group) = groups.last_mut() {
            let tolerance = 0.25 * min_height.min(item.bounds.height);
            if coordinate(&item.bounds, kind) - coordinate(&group[0].bounds, kind) <= tolerance {
                min_height = min_height.min(item.bounds.height);
                group.push(item);
                continue;
            }
        }
        min_height = scale.min(item.bounds.height);
        groups.push(vec![item]);
    }
    groups
}

fn unambiguous_members<'a>(
    group: &[&'a LayoutItem],
    row_of: &HashMap<BlockId, usize>,
) -> Vec<&'a LayoutItem> {
    let mut counts = HashMap::<usize, usize>::new();
    for item in group {
        *counts.entry(row_of[&item.key]).or_default() += 1;
    }
    let mut candidates: Vec<_> = group
        .iter()
        .copied()
        .filter(|item| counts[&row_of[&item.key]] == 1)
        .collect();
    candidates
        .sort_by(|a, b| cmp(a.bounds.y, b.bounds.y).then_with(|| a.key.cmp(&b.key)));
    let mut active = Vec::<&LayoutItem>::new();
    let mut conflicting = HashSet::new();
    for item in &candidates {
        active.retain(|previous| previous.bounds.bottom() > item.bounds.y);
        for previous in &active {
            let overlap = previous.bounds.bottom().min(item.bounds.bottom()) - item.bounds.y;
            if overlap > 0.25 * previous.bounds.height.min(item.bounds.height) {
                conflicting.extend([previous.key, item.key]);
            }
        }
        active.push(item);
    }
    candidates.retain(|item| !conflicting.contains(&item.key));
    candidates.sort_by(|a, b| {
        row_of[&a.key]
            .cmp(&row_of[&b.key])
            .then_with(|| cmp(a.bounds.y, b.bounds.y))
            .then_with(|| a.key.cmp(&b.key))
    });
    candidates
}

fn corridor(
    items: &[LayoutItem],
    position: f64,
    supported: &HashSet<usize>,
    row_of: &HashMap<BlockId, usize>,
) -> Vec<(f64, f64)> {
    let mut intervals: Vec<_> = items
        .iter()
        .filter(|item| {
            !supported.contains(&row_of[&item.key]) && item.bounds.x < position && position < item.bounds.right()
        })
        .map(|item| (item.bounds.y, item.bounds.bottom()))
        .collect();
    intervals.sort_by(|a, b| cmp(a.0, b.0).then_with(|| cmp(a.1, b.1)));
    let mut highest = f64::NEG_INFINITY;
    for (_, bottom) in &mut intervals {
        highest = highest.max(*bottom);
        *bottom = highest;
    }
    intervals
}

fn blocked(before: &LayoutItem, after: &LayoutItem, intervals: &[(f64, f64)]) -> bool {
    let top = before.bounds.bottom();
    let bottom = after.bounds.y;
    bottom > top
        && intervals
            .partition_point(|&(start, _)| start < bottom)
            .checked_sub(1)
            .is_some_and(|index| intervals[index].1 > top)
}

fn anchors(items: &[LayoutItem], rows: &[RowBand], scale: f64) -> Vec<Anchor> {
    let row_of: HashMap<_, _> = rows
        .iter()
        .enumerate()
        .flat_map(|(index, row)| row.members.iter().map(move |&member| (member, index)))
        .collect();
    let mut output = Vec::new();
    for kind in ["left", "right", "center"] {
        let mut emit = |members: &[&LayoutItem]| {
            if members.len() >= 2 {
                output.push(Anchor {
                    kind,
                    position: median(members.iter().map(|item| coordinate(&item.bounds, kind))),
                    members: members.iter().map(|item| item.key).collect(),
                    rows: members.iter().map(|item| row_of[&item.key]).collect(),
                });
            }
        };
        for group in anchor_groups(items, kind, scale) {
            let members = unambiguous_members(&group, &row_of);
            if members.len() < 2 {
                continue;
            }
            let position = median(members.iter().map(|item| coordinate(&item.bounds, kind)));
            let supported: HashSet<_> = members.iter().map(|item| row_of[&item.key]).collect();
            let intervals = corridor(items, position, &supported, &row_of);
            let mut start = 0;
            for index in 1..members.len() {
                let (before, after) = (members[index - 1], members[index]);
                let overlap = before.bounds.bottom().min(after.bounds.bottom()) - before.bounds.y.max(after.bounds.y);
                if overlap > 0.25 * before.bounds.height.min(after.bounds.height) || blocked(before, after, &intervals)
                {
                    emit(&members[start..index]);
                    start = index;
                }
            }
            emit(&members[start..]);
        }
    }
    output
}

pub(crate) fn analyze(items: &[LayoutItem]) -> Option<Alignment> {
    if items.is_empty() {
        return Some(Alignment::default());
    }
    if items.iter().map(|item| item.key).collect::<HashSet<_>>().len() != items.len()
        || items.iter().any(|item| item.bounds.space != items[0].bounds.space)
    {
        return None;
    }
    if items.len() > 1 && items.iter().skip(1).all(|i| i.bounds == items[0].bounds) {
        // Coincident members provide neither an axis nor a precedence edge.
        // Keep every source once, without building a quadratic overlap graph.
        let mut ordered = items.to_vec();
        ordered.sort_unstable_by_key(|i| i.key);
        let rows = ordered
            .iter()
            .map(|i| RowBand {
                members: vec![i.key],
                bounds: i.bounds.clone(),
            })
            .collect();
        return Some(Alignment {
            rows,
            anchors: Vec::new(),
            scale: items[0].bounds.height,
            items: ordered,
        });
    }
    let scale = median(items.iter().map(|item| item.bounds.height));
    let rows = rows(items);
    let by_key: HashMap<_, _> = items.iter().map(|item| (item.key, item)).collect();
    let ordered = rows
        .iter()
        .flat_map(|row| row.members.iter().map(|id| by_key[id].clone()))
        .collect();
    Some(Alignment {
        anchors: anchors(items, &rows, scale),
        scale,
        rows,
        items: ordered,
    })
}
