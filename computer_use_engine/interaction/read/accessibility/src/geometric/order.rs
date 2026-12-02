// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Condense contradictory native flow locally, keeping precedence at its endpoints.
use std::cmp::Reverse;
use std::collections::{BinaryHeap, HashMap, HashSet};
use std::hash::Hash;

pub(crate) fn stable_order<K: Copy + Eq + Hash>(keys: &[K], edges: &[(K, K)]) -> Option<Vec<K>> {
    if edges.is_empty() {
        return Some(keys.to_vec());
    }
    let positions: HashMap<_, _> = keys.iter().enumerate().map(|(i, key)| (*key, i)).collect();
    let mut incoming = vec![0; keys.len()];
    let mut outgoing = vec![Vec::new(); keys.len()];
    for &(before, after) in edges {
        let (Some(&before), Some(&after)) = (positions.get(&before), positions.get(&after)) else {
            continue;
        };
        // Repeated edges increment and decrement together. Searching for
        // duplicates in a densely ordered scope costs more than doing both.
        if before != after {
            outgoing[before].push(after);
            incoming[after] += 1;
        }
    }
    let mut ready: BinaryHeap<_> = incoming
        .iter()
        .enumerate()
        .filter_map(|(index, &count)| (count == 0).then_some(Reverse(index)))
        .collect();
    let mut result = Vec::with_capacity(keys.len());
    while let Some(Reverse(index)) = ready.pop() {
        result.push(keys[index]);
        for &after in &outgoing[index] {
            incoming[after] -= 1;
            if incoming[after] == 0 {
                ready.push(Reverse(after));
            }
        }
    }
    (result.len() == keys.len()).then_some(result)
}

pub(crate) fn components<K: Copy + Eq + Hash>(keys: &[K], edges: &[(K, K)]) -> (HashMap<K, usize>, Vec<Vec<usize>>) {
    let index: HashMap<_, _> = keys.iter().enumerate().map(|(i, &k)| (k, i)).collect();
    let mut forward = vec![Vec::new(); keys.len()];
    let mut backward = forward.clone();
    for &(a, b) in edges {
        let (a, b) = (index[&a], index[&b]);
        forward[a].push(b);
        backward[b].push(a);
    }
    // Iterative postorder also handles deeply nested document flows.
    let mut seen = vec![false; keys.len()];
    let mut postorder = Vec::new();
    for start in 0..keys.len() {
        if seen[start] {
            continue;
        }
        seen[start] = true;
        let mut stack = vec![(start, 0)];
        while let Some((node, next)) = stack.last_mut() {
            if let Some(&child) = forward[*node].get(*next) {
                *next += 1;
                if !seen[child] {
                    seen[child] = true;
                    stack.push((child, 0));
                }
            } else {
                postorder.push(*node);
                stack.pop();
            }
        }
    }
    let mut component = vec![usize::MAX; keys.len()];
    let mut members = Vec::new();
    for start in postorder.into_iter().rev() {
        if component[start] != usize::MAX {
            continue;
        }
        let id = members.len();
        component[start] = id;
        let mut local = Vec::new();
        let mut stack = vec![start];
        while let Some(node) = stack.pop() {
            local.push(node);
            for &parent in &backward[node] {
                if component[parent] == usize::MAX {
                    component[parent] = id;
                    stack.push(parent);
                }
            }
        }
        local.sort_unstable();
        members.push(local);
    }
    let component_of = keys.iter().copied().zip(component).collect();
    (component_of, members)
}

pub(crate) fn resolve_cycles<K: Copy + Eq + Hash>(keys: &[K], edges: &[(K, K)]) -> Vec<(K, K)> {
    if edges.is_empty() || stable_order(keys, edges).is_some() {
        return edges.to_vec();
    }
    let (component, members) = components(keys, edges);
    let mut ordered: Vec<_> = members
        .iter()
        .flat_map(|m| m.windows(2).map(|w| (keys[w[0]], keys[w[1]])))
        .collect();
    let mut added = HashSet::new();
    for &(from, to) in edges {
        let (a, b) = (component[&from], component[&to]);
        if a != b && added.insert((a, b)) {
            ordered.push((keys[*members[a].last().unwrap()], keys[members[b][0]]));
        }
    }
    ordered
}
