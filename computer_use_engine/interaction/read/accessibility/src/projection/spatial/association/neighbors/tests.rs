// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use super::*;

fn rect(x: f64, y: f64, width: f64, height: f64) -> Box {
    Box { space: "local".into(), x, y, width, height }
}

fn input(items: &[(Box, Mode)]) -> (Vec<(usize, LabelMatch)>, Work) {
    let mut band = Band::default();
    let mut work = Work::default();
    for (i, (b, mode)) in items.iter().enumerate() { band.add(NodeId(i), i, b, *mode, &mut work); }
    let mut result = Vec::new();
    band.resolve(&mut result, &mut work);
    (result, work)
}

#[test]
fn exact_ties_contribute_all_competitors_without_cross_expansion() {
    let mut items = Vec::new();
    for i in 0..1024 {
        let x = if i % 2 == 0 { 0.0 } else { -0.0 };
        items.push((rect(x, -5., 10., 5.), Mode::Caption));
        items.push((rect(x, -10., 20., 10.), Mode::Inside));
    }
    let (matches, work) = input(&items);
    assert!(matches.is_empty());
    assert_eq!((work.max_bucket, work.checks, work.deferred), (1024, 1, 0));
}

#[test]
fn unresolved_dense_label_blocks_reverse_competitor_but_not_another_row() {
    let mut items = vec![
        (rect(0., 0., 10., 100.), Mode::Caption),
        (rect(22., 2., 4., 5.), Mode::Caption),
        (rect(20., 0., 14., 100.), Mode::Side),
        (rect(4., -500., 10., 18.), Mode::Caption),
        (rect(0., -500., 20., 20.), Mode::Inside),
    ];
    items.extend((0..256).map(|i| (rect(120. + i as f64 / 10., 0., 12., 100.), Mode::Side)));
    let (matches, cost) = input(&items);
    assert_eq!(cost.deferred, 1);
    assert_eq!(matches.len(), 1);
    assert_eq!((matches[0].1.label, matches[0].1.target), (NodeId(3), NodeId(4)));
    items.remove(0);
    assert_eq!(input(&items).0.len(), 2);
}

#[test]
fn indexed_assignment_matches_exhaustive_geometry_including_mixed_ties() {
    let mut seed = 71u64;
    let mut draw = |max| {
        seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
        ((seed >> 32) % max) as usize
    };
    for _ in 0..128 {
        let mut items = Vec::new();
        for i in 0..72 {
            let mode = if i < 24 { Mode::Caption } else { [Mode::Inside, Mode::Side, Mode::Trailing][draw(3)] };
            let area = rect(draw(12) as f64 * 6. - 30., draw(9) as f64 * 5., draw(6) as f64 * 4. + 6., 10.);
            items.push((area, mode));
        }
        for id in [0, 6, 25, 28] { items.push(items[id].clone()); }
        let nodes: Vec<_> = items.iter().enumerate().map(|(i, (bounds, mode))| Bucket {
            source: NodeId(i), bounds, mode: *mode, ordinal: i, count: 1,
        }).collect();
        let mut candidates = Vec::new();
        for label in nodes.iter().filter(|n| n.mode == Mode::Caption) {
            let possible = nodes.iter().filter(|n| n.mode != Mode::Caption)
                .filter_map(|target| classify(label, target)).collect::<Vec<_>>();
            let inside = possible.iter().any(|c| c.relation == "inside");
            let min = possible.iter().map(|c| c.distance).fold(f64::INFINITY, f64::min);
            candidates.extend(possible.into_iter().filter(|c| {
                (!inside || c.relation == "inside") && c.distance <= min + 0.25
            }));
        }
        let mut expected = Vec::new();
        for c in &candidates {
            let min = candidates.iter().filter(|a| a.target == c.target).map(|a| a.distance).fold(f64::INFINITY, f64::min);
            if c.assignable && c.distance <= min + 0.25
                && candidates.iter().filter(|a| a.label == c.label).count() == 1
                && candidates.iter().filter(|a| a.target == c.target && a.distance <= min + 0.25).count() == 1
            {
                expected.push((c.label, c.target, c.relation));
            }
        }
        let (matched, work) = input(&items);
        assert_eq!(work.deferred, 0);
        assert_eq!(matched.iter().map(|(_, c)| (c.label, c.target, c.relation)).collect::<Vec<_>>(), expected);
    }
}
