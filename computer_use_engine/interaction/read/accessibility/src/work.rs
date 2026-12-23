// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Capture-local measurements for an explicitly traced replay. No values, timing,
//! application handles or process-global counters. Reading a report never runs
//! another stage, even when the last request failed or was cancelled.

use std::{
    collections::{BTreeMap, HashSet},
    sync::{atomic::{AtomicU8, Ordering}, Arc, Mutex},
};

use crate::{numbering::NodeId, value::Value};

type Counts = BTreeMap<&'static str, usize>;

#[derive(Debug, Default)]
struct Measurements {
    capture: Counts,
    roots: BTreeMap<NodeId, Counts>,
    next_plan: usize,
    demands: Vec<Need>,
    instances: Vec<Arc<Instance>>,
}

#[derive(Clone, Debug, Default)]
pub(crate) struct Work(Option<Arc<Mutex<Measurements>>>);

/// A display field can be moved to an owner or cloned into a recovery
/// record. Count its first real consumer once per physical construction.
/// This is deliberately not triggered by validation or trace export.
#[derive(Clone, Debug)]
pub(crate) struct Usage(Option<Arc<Instance>>);

/// A fresh output request can have other bindings or recovery rules. Only
/// rebuilding the same source and destination in the same plan is a repeat.
#[derive(Clone, Copy, Debug, Eq, Hash, PartialEq)]
struct Need {
    plan: usize,
    root: NodeId,
    owner: NodeId,
    source: NodeId,
    slot: Option<&'static str>,
}

impl Need {
    fn row(self) -> Vec<(String, Value)> {
        vec![
            ("plan".into(), Value::Int(self.plan as i64)),
            ("root".into(), Value::Int(self.root.0 as i64)),
            ("owner".into(), Value::Int(self.owner.0 as i64)),
            ("source".into(), Value::Int(self.source.0 as i64)),
            ("slot".into(), self.slot.map_or(Value::Null, |key| Value::text(key.to_owned()))),
        ]
    }
}

#[derive(Debug)]
struct Instance {
    item: Need,
    used: AtomicU8,
}

impl Usage {
    #[inline]
    pub(crate) fn consume(&self) {
        if let Some(record) = &self.0 {
            record.used.fetch_or(1, Ordering::Relaxed);
        }
    }

    pub(crate) fn contribute_prefix(&self) {
        if let Some(record) = &self.0 {
            record.used.fetch_or(2, Ordering::Relaxed);
        }
    }
}

impl Work {
    /// Register the immutable selection in one batch, before creating the
    /// first object. On an ordinary read the iterator is never advanced.
    pub(crate) fn selection(
        &self, root: NodeId, entries: impl Iterator<Item = (NodeId, NodeId, Option<&'static str>)>,
    ) -> usize {
        let Some(data) = &self.0 else { return 0 };
        let mut data = data.lock().unwrap_or_else(|err| err.into_inner());
        data.next_plan += 1;
        let plan = data.next_plan;
        let (mut atoms, mut slots) = (0, 0);
        for (owner, source, slot) in entries {
            if slot.is_some() { slots += 1; } else { atoms += 1; }
            data.demands.push(Need { plan, root, owner, source, slot });
        }
        let row = data.roots.entry(root).or_default();
        *row.entry("display_plans").or_default() += 1;
        *row.entry("selected_atoms").or_default() += atoms;
        *row.entry("selected_slots").or_default() += slots;
        plan
    }

    fn instance(&self, item: Need) -> Usage {
        let Some(data) = &self.0 else { return Usage(None) };
        let mut data = data.lock().unwrap_or_else(|err| err.into_inner());
        let built = if item.slot.is_some() { "slot_builds" } else { "atom_builds" };
        *data.roots.entry(item.root).or_default().entry(built).or_default() += 1;
        let instance = Arc::new(Instance { item, used: AtomicU8::new(0) });
        data.instances.push(Arc::clone(&instance));
        Usage(Some(instance))
    }

    pub(crate) fn atom(&self, plan: usize, root: NodeId, owner: NodeId) -> Usage {
        self.instance(Need { plan, root, owner, source: owner, slot: None })
    }

    pub(crate) fn slot(&self, plan: usize, root: NodeId, owner: NodeId, source: NodeId, key: &'static str) -> Usage {
        self.instance(Need { plan, root, owner, source, slot: Some(key) })
    }

    pub(crate) fn enabled(&self) -> bool { self.0.is_some() }

    pub(crate) fn traced(observed: usize) -> Self {
        let mut data = Measurements::default();
        data.capture.insert("observed_nodes", observed);
        data.capture.insert("semantic_builds", 0);
        Self(Some(Arc::new(Mutex::new(data))))
    }

    pub(crate) fn capture(&self, key: &'static str) {
        if let Some(data) = &self.0 {
            let mut data = data.lock().unwrap_or_else(|err| err.into_inner());
            *data.capture.entry(key).or_default() += 1;
        }
    }

    #[inline]
    pub(crate) fn count(&self, root: NodeId, key: &'static str, amount: usize) {
        if let Some(data) = &self.0 {
            let mut data = data.lock().unwrap_or_else(|err| err.into_inner());
            *data.roots.entry(root).or_default().entry(key).or_default() += amount;
        }
    }

    pub(crate) fn maximum(&self, root: NodeId, key: &'static str, amount: usize) {
        if let Some(data) = &self.0 {
            let mut data = data.lock().unwrap_or_else(|err| err.into_inner());
            let peak = data.roots.entry(root).or_default().entry(key).or_default();
            *peak = (*peak).max(amount);
        }
    }

    pub(crate) fn layout_started(&self, root: NodeId, inputs: usize) {
        if let Some(data) = &self.0 {
            let mut data = data.lock().unwrap_or_else(|err| err.into_inner());
            let counts = data.roots.entry(root).or_default();
            let built = counts.get("atom_builds").copied().unwrap_or_default();
            counts.entry("atoms_before_layout").or_insert(built);
            *counts.entry("layout_inputs").or_default() += inputs;
        }
    }

    pub(crate) fn report(&self, tokens: &[String], details: bool) -> Value {
        let Some(data) = &self.0 else { return Value::Null };
        let data = data.lock().unwrap_or_else(|err| err.into_inner());
        let counts = |rows: &Counts| -> Vec<_> {
            rows.iter().map(|(key, count)| ((*key).to_owned(), Value::Int(*count as i64))).collect()
        };
        let mut output = counts(&data.capture);
        let mut rows = data.roots.clone();
        let mut instances = Vec::new();
        let selected: HashSet<_> = data.demands.iter().copied().collect();
        let mut built = HashSet::with_capacity(data.instances.len());
        for instance in &data.instances {
            let item = instance.item;
            let row = rows.entry(item.root).or_default();
            if !selected.contains(&item) {
                let key = if item.slot.is_some() { "unplanned_slots" } else { "unplanned_atoms" };
                *row.entry(key).or_default() += 1;
            }
            if !built.insert(item) {
                let key = if item.slot.is_some() { "slot_rebuilds" } else { "atom_rebuilds" };
                *row.entry(key).or_default() += 1;
            }
            let usage = instance.used.load(Ordering::Relaxed);
            let consumed = usage != 0;
            if usage == 2 {
                let key = if item.slot.is_some() { "prefix_only_slots" } else { "prefix_only_atoms" };
                *row.entry(key).or_default() += 1;
            }
            let quantity = match (item.slot.is_some(), consumed) {
                (true, true) => "consumed_slots",
                (true, false) => "unused_slots",
                (false, true) => "consumed_atoms",
                (false, false) => "unused_atoms",
            };
            *row.entry(quantity).or_default() += 1;
            if details {
                let mut attrs = item.row();
                attrs.push(("consumed".into(), Value::Bool(consumed)));
                attrs.push(("prefix".into(), Value::Bool(usage & 2 != 0)));
                instances.push(Value::Map(attrs));
            }
        }
        if details {
            let demands = data.demands.iter().map(|item| Value::Map(item.row())).collect();
            output.push(("demands".into(), Value::Seq(demands)));
            output.push(("instances".into(), Value::Seq(instances)));
        }
        let roots = rows.iter_mut().map(|(root, row)| {
            for key in ["consumed_atoms", "unused_atoms", "consumed_slots", "unused_slots",
                        "unplanned_atoms", "unplanned_slots", "atom_rebuilds", "slot_rebuilds"] {
                row.entry(key).or_default();
            }
            let report = counts(row);
            (tokens[root.0].clone(), Value::Map(report))
        });
        output.push(("roots".to_owned(), Value::Map(roots.collect())));
        Value::Map(output)
    }
}
