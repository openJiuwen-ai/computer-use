// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! A projection owns a subset of capture identities, in its own traversal
//! order. Index a common contiguous interval directly, without assuming its
//! order or allocating to the largest native ID in a sparse subtree.

use super::{HashMap, NodeId};

const VACANT: usize = usize::MAX;

#[derive(Clone, Debug)]
pub(super) struct SourceIndex {
    start: usize,
    positions: Vec<usize>,
    outside: HashMap<NodeId, usize>,
}

impl SourceIndex {
    pub(super) fn new(root: NodeId, size: usize) -> Self {
        Self {
            start: root.0,
            positions: vec![VACANT; size],
            outside: HashMap::new(),
        }
    }

    /// Every ID has exactly one location. Even if the interval starts near
    /// usize::MAX, a smaller ID must never wrap back into the same slots.
    #[inline]
    fn offset(&self, id: NodeId) -> Option<usize> {
        id.0.checked_sub(self.start).filter(|&i| i < self.positions.len())
    }

    pub(super) fn insert(&mut self, id: NodeId, position: usize) -> bool {
        if let Some(i) = self.offset(id) {
            if self.positions[i] != VACANT {
                return false;
            }
            self.positions[i] = position;
        } else if let std::collections::hash_map::Entry::Vacant(item) = self.outside.entry(id) {
            item.insert(position);
        } else {
            return false;
        }
        true
    }

    #[inline]
    pub(super) fn get(&self, id: &NodeId) -> Option<&usize> {
        match self.offset(*id) {
            Some(i) => (self.positions[i] != VACANT).then_some(&self.positions[i]),
            None => self.outside.get(id),
        }
    }

    pub(super) fn spilled(&self) -> usize {
        self.outside.len()
    }
}

impl std::ops::Index<&NodeId> for SourceIndex {
    type Output = usize;

    #[inline]
    fn index(&self, id: &NodeId) -> &usize {
        self.get(id).expect("known projection source")
    }
}
