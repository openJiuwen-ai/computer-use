// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Infer ordered column bands from independent in-bounds data rows.
use super::{Box, NodeId};
use std::collections::HashSet;

pub(crate) type Heading<'a> = (NodeId, &'a Box);
pub(crate) struct MeasuredRow<'a> {
    pub bounds: &'a Box,
    pub cells: Vec<Option<&'a Box>>,
}

pub(crate) fn same_band(a: &Box, b: &Box) -> bool {
    a.comparable(b)
        && a.vertical_overlap(b) >= 0.5
        && (a.center().1 - b.center().1).abs() <= 0.25 * a.height.min(b.height)
}

fn coverage(cell: &Box, header: &Box) -> f64 {
    if !cell.comparable(header) {
        return 0.0;
    }
    (cell.right().min(header.right()) - cell.x.max(header.x)).max(0.0) / cell.width
}

fn best_column(cell: &Box, strip: &[Heading<'_>]) -> (Option<usize>, f64) {
    let (mut winner, mut best, mut second) = (0, 0.0_f64, 0.0_f64);
    for (i, (_, header)) in strip.iter().enumerate() {
        let overlap = coverage(cell, header);
        if overlap > best {
            second = best;
            best = overlap;
            winner = i;
        } else {
            second = second.max(overlap);
        }
    }
    ((best >= 0.7 && best - second >= 0.2).then_some(winner), best)
}

pub(crate) fn correspondence(row: &MeasuredRow<'_>, strip: &[Option<Heading<'_>>]) -> bool {
    row.cells.len() == strip.len()
        && row.cells.iter().zip(strip).enumerate().all(|(i, (cell, heading))| {
            let Some(cell) = cell else {
                return true;
            };
            if !row.bounds.contains(cell) {
                return false;
            }
            let rival = strip
                .iter()
                .enumerate()
                .filter(|(j, _)| *j != i)
                .filter_map(|(_, h)| h.map(|(_, b)| coverage(cell, b)))
                .fold(0.0, f64::max);
            heading.map_or(rival < 0.7, |(_, b)| {
                let matched = coverage(cell, b);
                matched >= 0.7 && matched - rival >= 0.2
            })
        })
}

pub(crate) fn discover<'a>(
    candidates: &[Heading<'a>],
    data: &[MeasuredRow<'_>],
    first_row_bottom: f64,
) -> Option<Vec<Option<Heading<'a>>>> {
    use crate::geometric::alignment::median;
    use crate::geometric::decision::{frontier, residual, Evidence};
    use std::collections::BTreeMap;
    let mut candidates: Vec<_> = candidates
        .iter()
        .copied()
        .filter(|(_, b)| b.y < first_row_bottom)
        .collect();
    candidates.sort_by(|a, b| a.1.x.total_cmp(&b.1.x));
    let mut hypotheses = BTreeMap::<Vec<Option<NodeId>>, (Vec<Option<Heading>>, Evidence)>::new();
    let mut seen_bands = HashSet::new();
    for &(_, anchor) in &candidates {
        let band: Vec<_> = candidates
            .iter()
            .copied()
            .filter(|(_, b)| same_band(anchor, b))
            .collect();
        if band.len() < 2 || !seen_bands.insert(band.iter().map(|h| h.0).collect::<Vec<_>>()) {
            continue;
        }
        let mut supports = BTreeMap::<Vec<Option<usize>>, Vec<f64>>::new();
        for row in data {
            let Some(cells) = row.cells.iter().copied().collect::<Option<Vec<_>>>() else {
                continue;
            };
            if !cells.iter().all(|c| row.bounds.contains(c)) {
                continue;
            }
            let matches: Vec<_> = cells.iter().map(|cell| best_column(cell, &band)).collect();
            let indices: Vec<_> = matches.iter().map(|p| p.0).collect();
            let headers: Vec<_> = indices.iter().flatten().map(|&i| band[i].1).collect();
            if headers.len() < 2
                || headers.iter().any(|h| h.bottom() > row.bounds.y)
                || headers.windows(2).any(|w| w[0].right() > w[1].x)
                || !headers.iter().all(|a| headers.iter().all(|b| same_band(a, b)))
            {
                continue;
            }
            let error = median(
                matches
                    .iter()
                    .filter(|(i, _)| i.is_some())
                    .map(|(_, overlap)| 1.0 - overlap),
            );
            supports.entry(indices).or_default().push(error);
        }
        for (indices, errors) in supports.into_iter().filter(|(_, e)| e.len() >= 2) {
            let strip: Vec<_> = indices.iter().map(|i| i.map(|i| band[i])).collect();
            let quality = Evidence {
                support: errors.len(),
                broken: 0,
                missing: indices.iter().filter(|i| i.is_none()).count(),
                residual: residual(median(errors)),
            };
            let key = strip.iter().map(|h| h.map(|h| h.0)).collect();
            hypotheses
                .entry(key)
                .and_modify(|(_, old)| {
                    if quality.dominates(*old) {
                        *old = quality;
                    }
                })
                .or_insert((strip, quality));
        }
    }
    let (strips, evidence): (Vec<_>, Vec<_>) = hypotheses.into_values().unzip();
    let indices: Vec<_> = (0..strips.len()).collect();
    let mut winners = frontier(&indices, &evidence);
    let mut agreed = strips[winners.next()?].clone();
    for other in winners {
        if agreed.len() != strips[other].len() {
            return None;
        }
        for (slot, alternative) in agreed.iter_mut().zip(&strips[other]) {
            if slot.map(|h| h.0) != alternative.map(|h| h.0) {
                *slot = None;
            }
        }
    }
    agreed.iter().any(Option::is_some).then_some(agreed)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn duplicated_heading_only_removes_its_column_claim() {
        let rect = |x, y, width| Box {
            space: "doc".into(),
            x,
            y,
            width,
            height: 10.,
        };
        let bounds = [
            rect(0., 0., 30.),
            rect(30., 0., 30.),
            rect(60., 0., 30.),
            rect(30., 0., 30.),
            rect(0., 15., 90.),
        ];
        let mut headers: Vec<_> = bounds.iter().enumerate().map(|(i, b)| (NodeId(12 - i), b)).collect();
        let cells = [
            [rect(0., 22., 30.), rect(30., 22., 30.), rect(60., 22., 30.)],
            [rect(0., 42., 30.), rect(30., 42., 30.), rect(60., 42., 30.)],
        ];
        let rows = [rect(0., 22., 90.), rect(0., 42., 90.)];
        let data: Vec<_> = rows
            .iter()
            .zip(&cells)
            .map(|(bounds, cells)| MeasuredRow {
                bounds,
                cells: cells.iter().map(Some).collect(),
            })
            .collect();
        for _ in 0..2 {
            let chosen = discover(&headers, &data, 32.).unwrap();
            assert_eq!(
                chosen.iter().map(|h| h.map(|h| h.0)).collect::<Vec<_>>(),
                [Some(NodeId(12)), None, Some(NodeId(10))]
            );
            assert!(data.iter().all(|r| correspondence(r, &chosen)));
            headers.reverse();
        }
    }
}
