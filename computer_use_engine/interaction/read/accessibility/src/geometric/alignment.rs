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
    pub(crate) row_visits: usize,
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
pub(super) fn x_key(x: f64) -> u64 {
    let bits = if x == 0.0 { 0 } else { x.to_bits() };
    if x < 0.0 {
        !bits
    } else {
        bits ^ (1 << 63)
    }
}

/// In a previously certified x-order, inserting one member changes only
/// its two incident pairs. An equal x fails the same test as a full sort.
pub(super) fn fits_gap<T>(
    occupied: &BTreeMap<u64, T>, bounds: &Box, rect: impl Fn(&T) -> &Box,
) -> bool {
    let key = x_key(bounds.x);
    occupied.range(..key).next_back().is_none_or(|(_, left)| horizontal_pair(rect(left), bounds))
        && occupied.range(key..).next().is_none_or(|(_, right)| horizontal_pair(bounds, rect(right)))
}

struct OpenRow<'a> {
    // Coincident singletons have identical distances to any next item. They
    // can veto a unique assignment, but none can win against its twin.
    tied: bool,
    extent: RowExtent,
    horizontal: BTreeMap<u64, &'a LayoutItem>,
    centers: Vec<f64>,
}

impl<'a> OpenRow<'a> {
    fn new(item: &'a LayoutItem) -> Self {
        Self { tied: false, extent: RowExtent::new(&item.bounds),
            horizontal: BTreeMap::from([(x_key(item.bounds.x), item)]), centers: vec![item.bounds.center().1] }
    }

    fn distance(&self, item: &LayoutItem) -> Option<usize> {
        if !self.extent.including(&item.bounds).fits() { return None; }
        if !fits_gap(&self.horizontal, &item.bounds, |item| &item.bounds) { return None; }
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

fn rows(items: &[LayoutItem], visits: &mut usize) -> Vec<RowBand> {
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
    let mut singletons = HashMap::<[u64; 4], usize>::new();
    let mut separate = Vec::new();
    for (item, min_top) in ordered.into_iter().zip(suffix_top) {
        // Compatibility requires a common vertical intersection. Retire
        // a band only if none of the remaining rectangles can meet it.
        active.retain(|&(_, bottom)| bottom > min_top);
        let mut selected = None;
        for (index, &(group_id, _)) in active.iter().enumerate() {
            *visits += 1;
            let Some(bucket) = groups[group_id].distance(item) else {
                continue;
            };
            let winner = (!groups[group_id].tied).then_some(index);
            match selected {
                None => selected = Some((bucket, winner)),
                Some((best, _)) if bucket < best => selected = Some((bucket, winner)),
                Some((best, _)) if bucket == best => selected = Some((best, None)),
                _ => {}
            }
        }
        if let Some((_, Some(index))) = selected {
            let (group_id, bottom) = &mut active[index];
            groups[*group_id].insert(item);
            *bottom = bottom.min(item.bounds.bottom());
        } else {
            let bounds = &item.bounds;
            let key = [bounds.x, bounds.y, bounds.width, bounds.height].map(x_key);
            if let Some(group) = singletons.get(&key).map(|&i| &mut groups[i]) {
                if group.horizontal.len() == 1 {
                    group.tied = true;
                    separate.push(RowBand { members: vec![item.key], bounds: bounds.clone() });
                    continue;
                }
            }
            singletons.insert(key, groups.len());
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
    result.extend(separate);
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
    let conflicting = vertical_conflicts(&candidates);
    candidates.retain(|item| !conflicting.contains(&item.key));
    candidates.sort_by(|a, b| {
        row_of[&a.key]
            .cmp(&row_of[&b.key])
            .then_with(|| cmp(a.bounds.y, b.bounds.y))
            .then_with(|| a.key.cmp(&b.key))
    });
    candidates
}

/// For a pair ordered by top, overlap must exceed either quarter height.
/// Preserve the original subtraction order even at fractional thresholds:
/// bottom - top > q and bottom > top + q can differ after rounding.
fn vertical_conflicts(items: &[&LayoutItem]) -> HashSet<BlockId> {
    let mut conflicts = HashSet::new();
    if items.len() < 2 { return conflicts; }
    // A positive declared height can still round to zero in this coordinate
    // space. Such a box has zero measured overlap with every other box.
    let measurable = |item: &&LayoutItem| item.bounds.bottom() > item.bounds.y;
    let mut later = items.iter().copied().enumerate().filter(|(_, item)| measurable(item)).peekable();
    let mut pending = Vec::<&LayoutItem>::new();
    let mut bottom = f64::NEG_INFINITY;
    for (i, item) in items.iter().copied().enumerate().filter(|(_, item)| measurable(item)) {
        let b = &item.bounds;
        let quarter = b.height * 0.25;
        // An earlier item's own threshold covers a consecutive range of
        // later tops. Each covered item is consumed once across all ranges.
        if later.peek().is_some_and(|(j, _)| *j == i) { later.next(); }
        while let Some(&(_, other)) = later.peek() {
            if b.bottom() - other.bounds.y <= quarter { break; }
            conflicts.extend([item.key, other.key]);
            later.next();
        }
        // Test the current threshold against all earlier bottoms. Unmarked
        // earlier items have increasing bottoms: a containing item would
        // already have marked this one. Each pending item is popped once.
        if bottom - b.y > quarter {
            conflicts.insert(item.key);
            while pending.last().is_some_and(|prev| prev.bounds.bottom() - b.y > quarter) {
                conflicts.insert(pending.pop().expect("pending item").key);
            }
        }
        if !conflicts.contains(&item.key) { pending.push(item); }
        bottom = bottom.max(b.bottom());
    }
    conflicts
}

#[test]
fn overlap_threshold_keeps_both_endpoints_at_fractional_boundaries() {
    fn check(pairs: &[(f64, f64)]) {
        let mut items: Vec<_> = pairs.iter().enumerate().map(|(i, &(y, height))| LayoutItem {
            key: BlockId(i), bounds: Box { space: "s".into(), x: 0., y, width: 1., height },
        }).collect();
        items.sort_by(|a, b| cmp(a.bounds.y, b.bounds.y));
        let actual = vertical_conflicts(&items.iter().collect::<Vec<_>>());
        let mut expected = HashSet::new();
        for (i, a) in items.iter().enumerate() {
            for b in &items[i + 1..] {
                if a.bounds.bottom().min(b.bounds.bottom()) - b.bounds.y > 0.25 * a.bounds.height.min(b.bounds.height) {
                    expected.extend([a.key, b.key]);
                }
            }
        }
        assert_eq!(actual, expected, "{pairs:?}");
    }
    check(&[(0.1, 0.2), (0.2775, 0.09)]);
    for y in [-1e15, -17.3, -0.1, 0., 0.1, 15.4, 1e15] {
        for h in [0.01_f64, 0.2, 0.69, 3.33, 15., 1e6] {
            for k in [0.09, 0.2, 1.1, 3.33, 5., 1e5] {
                let end = y + h;
                let next = end - h.min(k) * 0.25;
                check(&[(y, h), (next, k)]);
                check(&[(y, h), (y - h, h), (next, k), (end, k), (next - k, k), (end + k, h)]);
            }
        }
    }
}

#[test]
fn overlap_extrema_agree_with_all_pairs_including_containment_and_equal_edges() {
    for start in [-256., 0., 1.25, 1024.] {
        for n in 1..=32 {
            let items: Vec<_> = (0..64).map(|i| LayoutItem {
                key: BlockId(i),
                bounds: Box {
                    space: "s".into(), x: 0., y: start + i as f64 * 3., width: 10.,
                    height: ((i * 13 + n) % n + 1) as f64,
                },
            }).collect();
            let actual = vertical_conflicts(&items.iter().collect::<Vec<_>>());
            let mut expected = HashSet::new();
            for (i, first) in items.iter().enumerate() {
                for second in &items[i + 1..] {
                    let (a, b) = (&first.bounds, &second.bounds);
                    if a.bottom().min(b.bottom()) - b.y > 0.25 * a.height.min(b.height) {
                        expected.extend([first.key, second.key]);
                    }
                }
            }
            assert_eq!(actual, expected);
        }
    }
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
            row_visits: 0,
            rows,
            anchors: Vec::new(),
            scale: items[0].bounds.height,
            items: ordered,
        });
    }
    let scale = median(items.iter().map(|item| item.bounds.height));
    let mut row_visits = 0;
    let rows = rows(items, &mut row_visits);
    let by_key: HashMap<_, _> = items.iter().map(|item| (item.key, item)).collect();
    let ordered = rows
        .iter()
        .flat_map(|row| row.members.iter().map(|id| by_key[id].clone()))
        .collect();
    Some(Alignment {
        row_visits,
        anchors: anchors(items, &rows, scale),
        scale,
        rows,
        items: ordered,
    })
}

#[test]
fn coincident_rows_next_to_an_independent_band_do_not_form_all_pairs() {
    let mut items: Vec<_> = (0..1024).map(|i| LayoutItem {
        key: BlockId(i),
        bounds: Box { space: "s".into(), x: 0., y: 0., width: 20., height: 20. },
    }).collect();
    let mut side = items[0].clone();
    side.key = BlockId(1024);
    side.bounds.x = 60.;
    items.push(side);
    let alignment = analyze(&items).unwrap();
    assert_eq!(alignment.rows.len(), items.len());
    assert!(alignment.rows.iter().all(|r| r.members.len() == 1));
    assert!(alignment.row_visits <= items.len() * 2, "visits {}", alignment.row_visits);
}
