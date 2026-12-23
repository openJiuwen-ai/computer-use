// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Two short numeric declarations can cost more to enumerate than to
//! repeat. When the recipients coincide, enumerate them once instead.

use super::{
    canonical, field_saving, grouped, member_scope, short_field_profitable, Atom, Canonical, HashMap, MemberScope,
    NodeId, Planner, Result, SharingError, SharingPlan, Slot, Value,
};

pub(crate) struct Limits {
    pub refs: Vec<NodeId>,
    pub minimum: Slot,
    pub maximum: Slot,
}

#[derive(Default)]
pub(super) struct Candidates<'a> {
    indexes: HashMap<(MemberScope, Canonical, Canonical), usize>,
    groups: Vec<Vec<(NodeId, &'a Slot, &'a Slot)>>,
}

fn number(value: &Value) -> Option<Canonical> {
    match value {
        Value::Float(n) if n.is_finite() => Some(Canonical::Float(n.to_bits())),
        Value::Int(_) | Value::BigInt(_) => canonical(value),
        _ => None,
    }
}

impl<'a> Candidates<'a> {
    pub(super) fn add(
        &mut self,
        planner: &Planner<'_>,
        atom: &Atom,
        first: NodeId,
        low: &'a Slot,
        high: &'a Slot,
    ) -> Result<()> {
        let (Some(min), Some(max)) = (number(&low.value), number(&high.value)) else {
            return Ok(());
        };
        let Some(mut scope) = member_scope(&planner.request, atom, Some("rangeMinimum"))? else {
            return Ok(());
        };
        // The fitted strip is the local context for this exact pair only.
        // Retain the native scope, blocking and capability evidence.
        scope.boundary = first;
        grouped(
            &mut self.indexes,
            &mut self.groups,
            (scope, min, max),
            (atom.id, low, high),
        );
        Ok(())
    }

    pub(super) fn declare(self, planner: &Planner<'_>, plan: &mut SharingPlan) -> Result<()> {
        for rows in self.groups.into_iter().filter(|rows| rows.len() >= 4) {
            let (_, low, high) = rows[0];
            let refs: Vec<_> = rows.iter().map(|r| r.0).collect();
            let ids = planner.rendered_refs(&refs)?;
            if !short_field_profitable(2 * refs.len(), &ids, low)
                || field_saving(refs.len(), &ids, low) + field_saving(refs.len(), &ids, high) == 0
            {
                continue;
            }
            let Some(block) = planner.enumerated_declaration_parent(&refs)? else {
                continue;
            };
            for (id, minimum, maximum) in rows {
                let omitted = plan.omitted_slots.entry(id).or_default();
                if !omitted.insert(minimum.key.clone()) || !omitted.insert(maximum.key.clone()) {
                    return Err(SharingError("numeric range shared twice"));
                }
            }
            plan.by_block.entry(block).or_default().ranges.push(Limits {
                refs,
                minimum: low.clone(),
                maximum: high.clone(),
            });
        }
        Ok(())
    }
}
