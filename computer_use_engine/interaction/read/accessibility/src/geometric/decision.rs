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

#[derive(Default)]
pub(super) struct ChoiceWork {
    candidates: usize,
    visits: usize,
    max_choices: usize,
}

impl ChoiceWork {
    /// In a finite partially ordered set a unique maximal element dominates
    /// every other element. It attains all four extrema at once. Two equal
    /// maxima, or maxima attained by different options, remain ambiguous.
    /// Use frontier() instead where agreement across winners is significant.
    pub(super) fn unique(&mut self, choices: &[usize], evidence: &[Evidence]) -> Option<usize> {
        let (&first, rest) = choices.split_first()?;
        self.max_choices = self.max_choices.max(choices.len());
        self.candidates += choices.len();
        self.visits += choices.len();
        if rest.is_empty() { return Some(first); }
        let mut ideal = evidence[first];
        for &i in rest {
            let e = evidence[i];
            ideal.support = ideal.support.max(e.support);
            ideal.broken = ideal.broken.min(e.broken);
            ideal.missing = ideal.missing.min(e.missing);
            ideal.residual = ideal.residual.min(e.residual);
        }
        let mut winner = None;
        for &i in choices {
            self.visits += 1;
            if evidence[i] == ideal && winner.replace(i).is_some() { return None; }
        }
        winner
    }

    pub(super) fn record(&self, projection: &crate::projection::Projection) {
        let root = projection.root;
        projection.work.count(root, "choice_candidates", self.candidates);
        projection.work.count(root, "choice_visits", self.visits);
        projection.work.maximum(root, "max_choices", self.max_choices);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn unique(choices: &[usize], evidence: &[Evidence]) -> (Option<usize>, usize) {
        let mut work = ChoiceWork::default();
        let winner = work.unique(choices, evidence);
        (winner, work.visits)
    }

    #[test]
    fn unique_choice_is_the_only_member_of_the_original_pareto_frontier() {
        let values: Vec<_> = (0..16).map(|bits| Evidence {
            support: bits & 1,
            broken: bits >> 1 & 1,
            missing: bits >> 2 & 1,
            residual: bits >> 3 & 1,
        }).collect();
        for len in 0..=4 {
            for bits in 0..(1 << (len * 4)) {
                let choices = (0..len).map(|i| (bits >> (4 * i)) & 15).collect::<Vec<_>>();
                let mut front = frontier(&choices, &values);
                let expected = front.next().filter(|_| front.next().is_none());
                let (winner, visits) = unique(&choices, &values);
                assert_eq!(winner, expected, "{choices:?}");
                assert!(visits <= choices.len() * 2);
            }
        }
    }

    #[test]
    fn dense_tie_and_last_winner_take_at_most_two_visits_per_candidate() {
        let choices = (0..1024).collect::<Vec<_>>();
        let mut scores = vec![Evidence { support: 1, missing: 0, broken: 0, residual: 0 }; choices.len()];
        let (winner, visits) = unique(&choices, &scores);
        assert_eq!(winner, None);
        assert!(visits <= choices.len() * 2);
        scores[1023].support = 2;
        assert_eq!(unique(&choices, &scores), (Some(1023), 2048));
        scores[1023].residual = 1;
        assert_eq!(unique(&choices, &scores).0, None);
    }
}
