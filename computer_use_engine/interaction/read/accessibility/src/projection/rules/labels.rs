// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use super::{put, role, short_value, text_sources, truth, HashMap, HashSet, NodeId, Projection, ProjectionError, Result, Value};

impl Projection {
    /// Resolve display ownership only after every original anchor and directed
    /// native label edge has participated in the source layout.
    pub(crate) fn associate_labels(&mut self) -> Result<()> {
        for (label, owner) in self.sources.labels.groups.clone() {
            let target = Value::text(self.display_node(owner)?.reference.clone());
            let fields = &mut self.node_mut(label)?.fields;
            if let Some((_, Value::Seq(items))) = fields.iter_mut().find(|(key, _)| key == "labelTargets") {
                if !items.contains(&target) { items.push(target); }
            } else {
                put(fields, "labelTargets", Value::Seq(vec![target]));
            }
        }
        for source in self.sources.labels.order.clone() {
            let mut refs = self.display_node(source)?.field("labelTargets").and_then(Value::as_seq)
                .unwrap_or_default().to_vec();
            let mut existing: HashSet<_> = refs.iter().filter_map(Value::as_str).map(str::to_owned).collect();
            for &id in &self.sources.labels.by_label[&source] {
                let reference = &self.display_node(id)?.reference;
                if existing.insert(reference.clone()) { refs.push(Value::text(reference.clone())); }
            }
            put(&mut self.node_mut(source)?.fields, "labelTargets", Value::Seq(refs));
        }
        let mut consumed = HashSet::new();
        let mut additions: HashMap<NodeId, Vec<NodeId>> = HashMap::new();
        for id in self.display_order.clone() {
            let Some(linked) = self.sources.labels.by_target.get(&id).cloned() else { continue };
            let target = self.display_node(id)?;
            let primary = target.field("titleRef").and_then(Value::as_str)
                .and_then(|title| self.by_reference(title)).map(|title| title.id)
                .filter(|title| linked.contains(title)).unwrap_or(linked[0]);
            let primary = self.display_node(primary)?;
            if !truth(target, "name") && short_value(primary)? {
                self.adopt(id, &text_sources(primary), "name", " ", false)?;
            }
            for &label in &linked {
                let node = self.display_node(label)?;
                if short_value(node)? {
                    let target = self.display_node(id)?;
                    let parts: Vec<_> = text_sources(node).into_iter().filter(|part| {
                        !target.text_sources.iter().any(|known| known.text == part.text)
                    }).collect();
                    if !parts.is_empty() {
                        self.adopt(id, &parts, "description", " ", false)?;
                    }
                }
            }
            put(&mut self.node_mut(id)?.fields, "linkedLabel", Value::Bool(true));
            for &label in &linked {
                let source = self.display_node(label)?;
                let target = self.display_node(id)?;
                let exclusive = self.sources.labels.exclusive(label, id);
                let parts = text_sources(source);
                if exclusive && !self.ancestor_of(label, id) && self.passive_caption(source, target, &parts)?
                    && parts.iter().all(|part| target.text_sources.iter().any(|known| known.text == part.text))
                    && source.children.iter().all(|&child| {
                        child != id && self.node(child).is_some_and(|node| role(node) == "link")
                    })
                {
                    consumed.insert(label);
                    additions.entry(id).or_default().extend_from_slice(&source.children);
                    self.fold(label, id, "associate_labels", "label")?;
                }
            }
        }
        let mut pending = vec![self.root];
        let mut seen = HashSet::new();
        while let Some(id) = pending.pop() {
            if !seen.insert(id) {
                return Err(ProjectionError::Invalid("label arrangement produced repeated containment"));
            }
            let mut children: Vec<_> = self.display_node(id)?.children.iter().copied()
                .filter(|child| !consumed.contains(child)).collect();
            children.extend(additions.remove(&id).unwrap_or_default());
            pending.extend(children.iter().rev().copied());
            self.node_mut(id)?.children = children;
        }
        Ok(())
    }
}
