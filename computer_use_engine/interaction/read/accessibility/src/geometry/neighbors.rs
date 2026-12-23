// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Candidate generation within one space and scope. Intersection includes
//! touching edges. A broad-phase hit must still pass the original relation.

use super::Box;

#[derive(Clone, Copy, Debug)]
pub(crate) struct Rect {
    pub(crate) left: f64,
    pub(crate) top: f64,
    pub(crate) right: f64,
    pub(crate) bottom: f64,
}

impl From<&Box> for Rect {
    fn from(b: &Box) -> Self {
        Self { left: b.x, top: b.y, right: b.right(), bottom: b.bottom() }
    }
}

impl Rect {
    fn union(self, b: Self) -> Self {
        Self {
            left: self.left.min(b.left), top: self.top.min(b.top),
            right: self.right.max(b.right), bottom: self.bottom.max(b.bottom),
        }
    }

    fn intersects(self, b: Self) -> bool {
        self.left <= b.right && b.left <= self.right && self.top <= b.bottom && b.top <= self.bottom
    }
}

#[derive(Clone, Copy)]
struct Branch {
    extent: Rect,
    start: usize,
    end: usize,
    after: usize,
}

/// Median split on the longer axis. Descendants occupy consecutive slots so
/// a miss skips the whole branch, with no recursion or allocation per query.
pub(crate) struct Neighbors {
    items: Vec<(Rect, usize)>,
    branches: Vec<Branch>,
}

impl Neighbors {
    pub(crate) fn new(items: impl Iterator<Item = Rect>) -> Self {
        let mut index = Self {
            items: items.enumerate().map(|(i, rect)| (rect, i)).collect(),
            branches: Vec::new(),
        };
        if !index.items.is_empty() {
            index.build(0, index.items.len());
        }
        index
    }

    fn build(&mut self, start: usize, end: usize) {
        const LEAF: usize = 8;
        let items = &mut self.items[start..end];
        let extent = items.iter().map(|p| p.0).reduce(Rect::union).expect("nonempty subrange");
        let current = self.branches.len();
        self.branches.push(Branch { extent, start, end, after: current + 1 });
        if items.len() <= LEAF { return; }
        let horizontal = extent.right - extent.left >= extent.bottom - extent.top;
        let center = |r: Rect| if horizontal { r.left * 0.5 + r.right * 0.5 } else { r.top * 0.5 + r.bottom * 0.5 };
        let mid = items.len() / 2;
        items.select_nth_unstable_by(mid, |a, b| center(a.0).total_cmp(&center(b.0)).then(a.1.cmp(&b.1)));
        self.build(start, start + mid);
        self.build(start + mid, end);
        self.branches[current].after = self.branches.len();
    }

    /// False means the neighborhood is unresolved. Callers must not accept
    /// a winner based on a prefix, including the reverse assignment.
    pub(crate) fn query(&self, area: Rect, out: &mut Vec<usize>, visits: &mut usize) -> bool {
        const MAX_HITS: usize = 128;
        out.clear();
        self.any(area, visits, |index| {
            if out.len() == MAX_HITS { return true; }
            out.push(index);
            false
        }) == Some(false)
    }

    /// Return as soon as there is a witness. Absence requires a complete
    /// traversal. None leaves only this particular query unresolved.
    pub(crate) fn any(
        &self, area: Rect, visits: &mut usize, mut matches: impl FnMut(usize) -> bool,
    ) -> Option<bool> {
        const MAX_VISITS: usize = 1024;
        let mut cursor = 0;
        let before = *visits;
        while let Some(branch) = self.branches.get(cursor) {
            if *visits - before >= MAX_VISITS { return None; }
            *visits += 1;
            if !area.intersects(branch.extent) {
                cursor = branch.after;
                continue;
            }
            cursor += 1;
            if cursor != branch.after { continue; }
            for &(bounds, index) in &self.items[branch.start..branch.end] {
                if *visits - before >= MAX_VISITS { return None; }
                *visits += 1;
                if area.intersects(bounds) && matches(index) { return Some(true); }
            }
        }
        Some(false)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rect(x: f64, y: f64, width: f64, height: f64) -> Rect {
        Rect { left: x, top: y, right: x + width, bottom: y + height }
    }

    #[test]
    fn matches_full_overlap_scan_for_negative_fractional_and_spanning_boxes() {
        let mut items = vec![rect(-123.75, -0.25, 8000.0, 0.5)];
        for i in 0..1024 {
            items.push(rect((i % 16) as f64 * 7.5 - 45., (i / 16) as f64 * 2.1 - 33., 3.75, 1.0));
        }
        let index = Neighbors::new(items.iter().copied());
        let mut visits = 0;
        let mut out = Vec::new();
        for &bbox in &items[1..] {
            let query = rect(bbox.right, bbox.top, 6.0, 4.0);
            let expected = items.iter().enumerate()
                .filter_map(|(i, r)| query.intersects(*r).then_some(i)).collect::<Vec<_>>();
            assert!(index.query(query, &mut out, &mut visits));
            out.sort_unstable();
            assert_eq!(out, expected);
        }
        assert!(visits < 1024 * 128);
    }
}
