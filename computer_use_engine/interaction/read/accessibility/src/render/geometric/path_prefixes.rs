// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Repeated literal prefixes on adjacent measured rows. The strings
//! are never resolved against a filesystem or used to construct a target.

use super::{width, Declaration, DeliveryBudget, NodeId, Result, Writer};
use crate::diff::visible::key;
use crate::render::{
    atoms::{caption_field, Placement},
    quoted,
};

pub(super) struct RecordPath {
    row: NodeId,
    source: NodeId,
    prefix: String,
    original: String,
    suffix: String,
}

fn directory<'a>(path: &'a str, title: &str) -> Option<&'a str> {
    if path.len() > 512
        || path.chars().any(char::is_control)
        || title.contains(['/', '\\'])
        || title.trim() != title
        || matches!(title, "" | "." | "..")
    {
        return None;
    }
    let prefix = path.strip_suffix(title)?;
    // Require a complete separator at the join. Retain even very
    // similar URLs, relative explanations and partial paths literally.
    let (rest, separator) = if let Some(rest) = prefix.strip_prefix('/').or_else(|| prefix.strip_prefix("~/")) {
        if rest.contains('\\') {
            return None;
        }
        (rest, '/')
    } else if matches!(prefix.as_bytes(), [drive, b':', b'\\', ..] if drive.is_ascii_alphabetic()) {
        if prefix.contains('/') {
            return None;
        }
        (&prefix[3..], '\\')
    } else {
        return None;
    };
    let components = rest.strip_suffix(separator)?;
    if prefix.len() < 48 || components.split(separator).any(|s| matches!(s, "" | "." | "..")) {
        return None;
    }
    Some(prefix)
}

impl Writer<'_> {
    // Layer selection has proved the owner, source boundaries and action
    // membership. Only accept the literal slot as it was actually written.
    pub(super) fn capture_path(&mut self, start: usize, row: NodeId, source: NodeId) {
        if self.plan.footprints.previous_rows.is_empty()
            || self.projection.options.subtree.is_some()
            || self.reading_endpoints.contains(&row)
            || self.reading_endpoints.contains(&source)
        {
            return;
        }
        let [heading, line, _] = &self.lines[start..] else {
            return;
        };
        let owner = &self.atoms.atoms[&row];
        let holder = &self.atoms.atoms[&source];
        let Some(title) = owner
            .slots
            .iter()
            .find(|slot| {
                matches!(slot.key.as_str(), "name" | "description")
                    && slot.placement == Placement::Caption
                    && self.full_item_text(row, slot)
            })
            .and_then(|slot| slot.value.as_str())
        else {
            return;
        };
        let [slot] = holder.slots.as_slice() else {
            return;
        };
        if slot.placement != Placement::Caption || !self.full_item_text(source, slot) {
            return;
        }
        let Some(path) = slot.value.as_str() else {
            return;
        };
        let Some(prefix) = directory(path, title) else {
            return;
        };
        let lead = format!("{} {}", holder.reference, holder.rendered_role());
        let indent = &line[..line.len() - line.trim_start_matches('\t').len()];
        if *line != format!("{indent}{lead} {}", caption_field(path)) {
            return;
        }
        let suffix = format!("{indent}{lead} Path suffix: {}", quoted(title));
        self.paths.insert(
            heading.clone(),
            RecordPath {
                row,
                source,
                prefix: prefix.to_owned(),
                original: line.clone(),
                suffix,
            },
        );
    }

    // A row declaration is inserted after the heading during traversal.
    // Wait for final reading order and check both recorded lines. A row
    // with additional notes or a moved child breaks the run locally.
    pub(super) fn share_path_prefixes(&mut self, budget: &mut DeliveryBudget<'_>) -> Result<()> {
        if self.paths.len() < 3 {
            return Ok(());
        }
        const ROW_LINES: usize = 4;
        const PATH: usize = 2;
        let paths = std::mem::take(&mut self.paths);
        let mut declarations = Vec::new();
        let mut start = 0;
        while start < self.lines.len() {
            budget.step()?;
            let Some(first) = paths.get(&self.lines[start]) else {
                start += 1;
                continue;
            };
            let mut members = Vec::new();
            let mut pos = start;
            let mut saved = 0;
            let mut previous = None;
            while let Some(path) = self.lines.get(pos).and_then(|line| paths.get(line)) {
                if members.len() == 12
                    || path.prefix != first.prefix
                    || self.lines.get(pos + PATH) != Some(&path.original)
                    || previous.is_some_and(|id| self.plan.footprints.previous_rows.get(&path.row) != Some(&id))
                {
                    break;
                }
                previous = Some(path.row);
                saved += path.original.len().saturating_sub(path.suffix.len());
                members.push(path.source);
                pos += ROW_LINES;
            }
            if members.len() >= 3 {
                let header = Declaration::field(self.atoms, &members, "Path prefix", &quoted(&first.prefix))?;
                if header.text.len() < saved && width::width(&header.text) <= 2 * width::RECORD_COLUMNS {
                    let heading = &self.lines[start];
                    let indent = &heading[..heading.len() - heading.trim_start_matches('\t').len()];
                    declarations.push((start, format!("{indent}{}", header.text)));
                    self.local_declarations.push(header);
                    for i in (start..pos).step_by(ROW_LINES) {
                        let path = &paths[&self.lines[i]];
                        // An unchanged basename in another directory is
                        // still a different value for this receiver.
                        self.comparison_keys
                            .insert(key(&path.suffix), key(&format!("{}\n{}", path.prefix, path.suffix)));
                        self.lines[i + PATH].clone_from(&path.suffix);
                    }
                }
            }
            start = pos.max(start + 1);
        }
        if !declarations.is_empty() {
            let mut lines = Vec::with_capacity(self.lines.len() + declarations.len());
            let mut headers = declarations.into_iter().peekable();
            for (i, line) in self.lines.drain(..).enumerate() {
                budget.step()?;
                if let Some((_, heading)) = headers.next_if(|(at, _)| *at == i) {
                    lines.push(heading);
                }
                lines.push(line);
            }
            self.lines = lines;
        }
        Ok(())
    }
}
