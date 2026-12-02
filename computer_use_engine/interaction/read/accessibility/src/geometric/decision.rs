// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Compare proposals only within the same local assignment or partition.
#[derive(Clone, Copy, Eq, PartialEq)]
pub(crate) struct Evidence {
    pub support: usize,
    pub broken: usize,
    pub missing: usize,
    pub residual: usize,
}

impl Evidence {
    pub fn dominates(self, other: Self) -> bool {
        self.support >= other.support
            && self.broken <= other.broken
            && self.missing <= other.missing
            && self.residual <= other.residual
            && self != other
    }
}

/// Dimensionless buckets keep sub-pixel noise from breaking an evidential tie.
pub(crate) fn residual(normalized: f64) -> usize {
    (normalized / 0.05).round() as usize
}

pub(crate) fn frontier<'a>(choices: &'a [usize], evidence: &'a [Evidence]) -> impl Iterator<Item = usize> + 'a {
    choices
        .iter()
        .copied()
        .filter(|&i| !choices.iter().any(|&j| evidence[j].dominates(evidence[i])))
}
