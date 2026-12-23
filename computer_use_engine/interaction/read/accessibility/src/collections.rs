// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

//! Logical table and outline plans backed by the original captured membership.

use std::collections::{BTreeSet, HashMap, HashSet};

use super::{
    facts::FactSnapshot,
    geometric::{role, GeometricPlan},
    geometry::Geometry,
    line_layout::{
        capture_row_collections, capture_table_grids, NativeTableGrid, SourceIssues, TableRowCollection,
    },
    numbering::NodeId,
    projection::{Projection, ProjectionNode},
    render::atoms::{Atom, AtomFact, AtomPlan, DispositionKind, Format, Slot},
    value::Value,
};

mod bands;
mod presentation;
mod representation;
pub(crate) use representation::prioritize_visible_records;
mod viewport;

#[derive(Debug, Eq, PartialEq)]
pub(crate) struct CollectionError(pub(crate) &'static str);

type Result<T> = std::result::Result<T, CollectionError>;
type Selection<T> = std::result::Result<T, &'static str>;

#[derive(Debug)]
pub(crate) struct TableCellPlan {
    pub(crate) reference: NodeId,
    pub(crate) row: usize,
    pub(crate) column: usize,
    pub(crate) row_span: usize,
    pub(crate) column_span: usize,
    pub(crate) children: Vec<NodeId>,
    pub(crate) descendant_refs: Vec<NodeId>,
    pub(crate) action_refs: Vec<NodeId>,
    pub(crate) partial: bool,
    pub(crate) inline_chain: Vec<NodeId>,
}

#[derive(Debug)]
pub(crate) struct TableRowPlan {
    pub(crate) reference: NodeId,
    pub(crate) index: Option<usize>,
    pub(crate) outline_level: Option<usize>,
    pub(crate) cells: Vec<TableCellPlan>,
    // Other direct children and their descendants retain their depth below the
    // original row, without acquiring a column or becoming part of a cell.
    pub(crate) extra_members: Vec<(NodeId, usize)>,
    pub(crate) action_refs: Vec<NodeId>,
    pub(crate) partial: bool,
    pub(crate) viewport_group: Option<representation::RecordVisibility>,
    pub(crate) record_caption: Option<(NodeId, Slot)>,
    pub(crate) represented_cell: Option<OutlineCellPresentation>,
}

impl TableRowPlan {
    /// A record can repeat a coordinate reported by all its cells even when
    /// its container does not publish an independent native row index.
    pub(crate) fn displayed_index(&self) -> Option<usize> {
        self.index.or_else(|| {
            let first = self.cells.first()?;
            (self.cells.len() >= 2 && self.cells.iter().all(|cell| {
                cell.row == first.row && cell.row_span == 1
            })).then_some(first.row)
        })
    }

    fn column(&self, index: usize) -> Option<&TableCellPlan> {
        let position = self.cells.binary_search_by_key(&index, |cell| cell.column).ok()?;
        self.cells.get(position)
    }

    fn members(&self) -> impl Iterator<Item = NodeId> + '_ {
        std::iter::once(self.reference)
            .chain(self.cells.iter().flat_map(|cell| {
                std::iter::once(cell.reference).chain(cell.descendant_refs.iter().copied())
            }))
            .chain(self.extra_members.iter().map(|&(id, _)| id))
    }
}

#[derive(Debug)]
pub(crate) struct OutlineCellPresentation {
    pub(crate) reference: NodeId,
    pub(crate) folded_wrappers: Vec<NodeId>,
    pub(crate) fields: Vec<Slot>,
    pub(crate) label_value: Option<NodeId>,
}

#[derive(Debug)]
pub(crate) struct TableColumnPlan {
    pub(crate) reference: NodeId,
    pub(crate) index: usize,
    pub(crate) cell_refs: Vec<NodeId>,
    pub(crate) action_refs: Vec<NodeId>,
}

#[derive(Debug)]
pub(crate) struct CollectionMemberPrefix {
    pub(crate) reference: NodeId,
    pub(crate) state_indices: Vec<usize>,
    pub(crate) slot_keys: Vec<String>,
}

#[derive(Debug)]
pub(crate) struct CollectionPrefixPlan {
    pub(crate) member_refs: Vec<NodeId>,
    pub(crate) role: String,
    pub(crate) role_facts: Vec<AtomFact>,
    pub(crate) source_description: bool,
    pub(crate) states: Vec<String>,
    pub(crate) state_facts: Vec<Vec<AtomFact>>,
    pub(crate) slots: Vec<Slot>,
    pub(crate) members: Vec<CollectionMemberPrefix>,
}

#[derive(Debug)]
pub(crate) struct CollectionDetailField {
    pub(crate) reference: NodeId,
    pub(crate) key: &'static str,
}

#[derive(Debug)]
pub(crate) struct OutlineLevelRun {
    pub(crate) rows: std::ops::Range<usize>,
    pub(crate) level: usize,
}

#[derive(Debug)]
pub(crate) struct TableHeading {
    pub(crate) reference: NodeId,
    pub(crate) label_source: NodeId,
    pub(crate) label: String,
}

impl TableHeading {
    pub(crate) fn caption(&self, projection: &Projection) -> Option<String> {
        let reference = &projection.node(self.reference)?.reference;
        let label_source = &projection.node(self.label_source)?.reference;
        if self.label.is_empty() { return Some(format!("[element {reference}]")); }
        let label = crate::render::atoms::caption_field(&self.label);
        Some(if reference == label_source {
            format!("{label} [element {reference}]")
        } else {
            format!("{label} [element {reference}, label {label_source}]")
        })
    }
}

#[derive(Debug)]
pub(crate) struct ReportedMembers {
    pub(crate) kind: &'static str,
    pub(crate) members: Vec<NodeId>,
    pub(crate) partial: bool,
}

#[derive(Debug)]
pub(crate) struct TablePlan {
    pub(crate) reference: NodeId,
    pub(crate) kind: &'static str,
    pub(crate) scope: [String; 3],
    pub(crate) rows: Vec<TableRowPlan>,
    pub(crate) columns: Vec<TableColumnPlan>,
    // Raw spanning rows before an independently aligned outline run.
    pub(crate) leading_refs: Vec<NodeId>,
    pub(crate) remaining_refs: Vec<NodeId>,
    pub(crate) unread_row_indices: HashMap<NodeId, (u64, u64, &'static str)>,
    pub(crate) consumed_refs: Vec<NodeId>,
    pub(crate) action_refs: Vec<NodeId>,
    pub(crate) row_count: Option<usize>,
    pub(crate) column_count: Option<usize>,
    pub(crate) partial: bool,
    pub(crate) layout: &'static str,
    pub(crate) column_indices: Vec<usize>,
    pub(crate) column_labels: Vec<Option<String>>,
    pub(crate) headings: Vec<Option<TableHeading>>,
    pub(crate) visible: Vec<ReportedMembers>,
    pub(crate) row_prefix: Option<CollectionPrefixPlan>,
    pub(crate) column_prefixes: Vec<Option<CollectionPrefixPlan>>,
    pub(crate) detail_fields: Vec<CollectionDetailField>,
    pub(crate) outline_level_runs: Vec<OutlineLevelRun>,
}

impl TablePlan {
    // In the expanded layout each original cell is rendered with its own
    // explicit, verified extent. A complete rectangle with no native titles
    // needs no second, generated list of the same column numbers. Keep the
    // guide for positional records, gaps, spans and independent headers.
    pub(crate) fn columns_described_locally(&self) -> bool {
        self.layout == "rows"
            && !self.partial && self.columns.is_empty()
            && self.headings.iter().all(Option::is_none)
            && self.column_labels.iter().all(Option::is_none)
            && self.column_count == Some(self.column_indices.len())
            && !self.column_indices.is_empty()
            && self.rows.iter().all(|row| {
                row.cells.len() == self.column_indices.len() && row.cells.iter().enumerate().all(|(index, cell)| {
                    cell.column == index && cell.column_span == 1 && cell.row_span == 1 && !cell.partial
                })
            })
    }

    // When the provider did not finish the table, only use the implicit row
    // coordinates of a complete, contiguous prefix of single-cell records.
    fn has_complete_outline_records(&self) -> bool {
        !self.partial || self.rows.iter().any(|row| row.cells.iter().any(|cell| !cell.children.is_empty()))
            && self.rows.iter().enumerate().all(|(i, row)| !row.partial && row.index == Some(i)
                && matches!(row.cells.as_slice(), [cell] if cell.row == i && cell.column == 0
                    && cell.row_span == 1 && cell.column_span == 1))
    }
}

#[derive(Debug, Eq, PartialEq)]
pub(crate) struct CollectionRejection {
    pub(crate) reference: NodeId,
    pub(crate) reason: &'static str,
}

/// Flat collections provide cell identities but no row controls. Keep their
/// logical-records pattern in charge of extent conflicts and sparse placement.
#[derive(Debug)]
pub(crate) struct FlatRecords {
    pub(crate) owner: NodeId,
    pub(crate) headings: Vec<Option<TableHeading>>,
    pub(crate) visible: Vec<ReportedMembers>,
    pub(crate) row_count: Option<usize>,
}

#[derive(Debug, PartialEq, Eq)]
pub(crate) enum HeaderCoverage {
    Columns,
    ColumnsAndCells,
}

#[derive(Debug, Default)]
pub(crate) struct CollectionDocument {
    pub(crate) flat: HashMap<String, FlatRecords>,
    pub(crate) column_header_groups: HashMap<NodeId, HeaderCoverage>,
    pub(crate) tables: HashMap<NodeId, TablePlan>,
    pub(crate) order: Vec<NodeId>,
    pub(crate) rejected: Vec<CollectionRejection>,
}

impl CollectionDocument {
    pub(crate) fn outline_representatives(&self) -> impl Iterator<Item = (NodeId, NodeId)> + '_ {
        self.tables.values().flat_map(|table| &table.rows).flat_map(|row| {
            row.represented_cell.iter().flat_map(move |cell| {
                std::iter::once(cell.reference).chain(cell.folded_wrappers.iter().copied())
                    .map(move |member| (member, row.reference))
            })
        })
    }

    pub(crate) fn folded_outline_members(&self) -> impl Iterator<Item = NodeId> + '_ {
        self.outline_representatives().map(|(member, _)| member)
    }

    pub(crate) fn retain_unclaimed_representatives(&mut self, claimed: impl Fn(NodeId) -> bool) {
        for table in self.tables.values_mut() {
            let table_claimed = claimed(table.reference);
            for row in &mut table.rows {
                if row.represented_cell.as_ref().is_some_and(|cell| {
                    table_claimed || claimed(row.reference) || claimed(cell.reference)
                        || cell.folded_wrappers.iter().copied().any(&claimed)
                }) {
                    row.represented_cell = None;
                }
            }
        }
    }
}

fn items(value: Option<&Value>) -> &[Value] {
    value.and_then(Value::as_seq).unwrap_or_default()
}

fn text<'a>(value: &'a Value, name: &str) -> Option<&'a str> {
    value.get(name).and_then(Value::as_str)
}

fn nonnegative(value: Option<&Value>) -> Option<usize> {
    match value? {
        Value::Int(value) => usize::try_from(*value).ok(),
        Value::BigInt(value) => value.parse().ok(),
        _ => None,
    }
}

fn number_equal(value: Option<&Value>, expected: usize) -> bool {
    match value {
        Some(Value::Bool(value)) => usize::from(*value) == expected,
        Some(Value::Float(value)) => *value == expected as f64,
        _ => nonnegative(value) == Some(expected),
    }
}

fn path_equal(left: &[Value], right: &[&str]) -> bool {
    left.len() == right.len() && path_prefix(left, right)
}

fn path_prefix(left: &[Value], right: &[&str]) -> bool {
    left.iter()
        .zip(right)
        .all(|(item, name)| item.as_str() == Some(name))
}

struct Source<'a> {
    interface: &'a GeometricPlan,
    projection: &'a Projection,
    inline: HashSet<NodeId>,
    native: &'a Value,
    nodes: &'a [(String, Value)],
    aliases: HashMap<&'a str, NodeId>,
    original_tokens: HashMap<NodeId, &'a str>,
    issues: SourceIssues<'a>,
    facts: &'a [Value],
    unread_parents: std::cell::OnceCell<HashSet<NodeId>>,
}

impl<'a> Source<'a> {
    fn new(
        interface: &'a GeometricPlan,
        projection: &'a Projection,
        demand: &crate::content::DisplayDemand,
        native: &'a FactSnapshot,
    ) -> Self {
        let facts = items(native.facts.get("nodes"));
        let native = &native.observation;
        let nodes = native
            .get("nodes")
            .and_then(Value::as_map)
            .unwrap_or_default();
        let mut aliases = HashMap::new();
        let mut original_tokens = HashMap::new();
        for &id in &projection.source_order {
            if let Some((token, _)) = nodes.get(id.0) {
                aliases.insert(token.as_str(), id);
                original_tokens.insert(id, token.as_str());
            }
        }
        Self {
            interface,
            projection,
            inline: demand.inline.keys().copied().filter(|&id| !demand.full(id)).collect(),
            native,
            nodes,
            aliases,
            original_tokens,
            issues: SourceIssues::new(native),
            facts,
            unread_parents: std::cell::OnceCell::new(),
        }
    }

    fn node(&self, reference: NodeId) -> Option<&'a ProjectionNode> {
        self.projection.node(reference)
    }

    fn projected(&self, id: NodeId) -> Option<&'a ProjectionNode> {
        if self.inline.contains(&id) || self.interface.source_block(id).is_none() { return None; }
        self.node(id)
    }

    fn native_node(&self, reference: NodeId) -> Option<&'a Value> {
        let (token, node) = self.nodes.get(reference.0)?;
        (self.aliases.get(token.as_str()) == Some(&reference)).then_some(node)
    }

    fn original_node(&self, token: &str) -> Option<&'a Value> {
        if let Some(&id) = self.aliases.get(token) { return self.native_node(id); }
        self.native.get("nodes")?.get(token)
    }

    fn scope(&self, reference: NodeId) -> Option<NodeId> {
        self.interface
            .evidence
            .get(&reference)
            .map(|item| item.scope)
    }

    fn overlapping(&self, reference: NodeId, field: &[&str], allow_prefix: bool) -> bool {
        let Some(&token) = self.original_tokens.get(&reference) else {
            return true;
        };
        self.overlapping_token(token, field, allow_prefix)
    }

    fn overlapping_token(&self, token: &str, field: &[&str], allow_prefix: bool) -> bool {
        if self.issues.global.is_empty() && !self.issues.by_node.contains_key(token) { return false; }
        let mut path = vec!["nodes", token];
        path.extend_from_slice(field);
        self.issues.candidates(token, true)
            .any(|issue| {
                let issue_path = items(issue.get("path"));
                let partial = text(issue, "state") == Some("partial");
                path_prefix(issue_path, &path)
                    && !(partial
                        && (path_equal(issue_path, &["nodes"])
                            || allow_prefix && path_equal(issue_path, &path)))
            })
    }

    fn clean(&self, reference: NodeId, field: &[&str]) -> bool {
        !self.overlapping(reference, field, false)
    }

    // A provider can have separate table and cell header queries normalized
    // to the same kind. An unsupported query is not a second declaration.
    fn unavailable_header_query(&self, reference: NodeId, key: &str, edge: &Value) -> bool {
        if text(edge, "evidence") != Some("candidate") || !items(edge.get("targets")).is_empty() {
            return false;
        }
        let Some(token) = self.original_tokens.get(&reference) else { return false };
        let mut unknown = false;
        for issue in self.issues.by_node.get(token).into_iter().flatten() {
            if path_equal(items(issue.get("path")), &["nodes", token, "relations", key]) {
                if !matches!(text(issue, "state"), Some("unsupported" | "absent")) {
                    return false;
                }
                unknown = true;
            }
        }
        unknown
    }

    fn relation_targets(&self, reference: NodeId, kind: &str, allow_prefix: bool) -> Option<&'a [Value]> {
        let native = self.native_node(reference)?;
        let mut matches = native
            .get("relations")?
            .as_map()?
            .iter()
            .filter(|(key, edge)| text(edge, "kind") == Some(kind)
                && !(kind == "column_headers" && self.unavailable_header_query(reference, key, edge)));
        let (key, edge) = matches.next()?;
        let targets = edge.get("targets")?.as_seq()?;
        let total = nonnegative(edge.get("total"))?;
        // A dense, complete enumeration has implicit zero-based positions.
        // Explicit or paged positions must still prove the original order.
        let ordered = match edge.get("positions") {
            Some(list) => list.as_seq().is_some_and(|positions| positions.len() == targets.len()
                && positions.iter().enumerate().all(|(index, item)| number_equal(Some(item), index))),
            None => total == targets.len()
                && matches!(text(edge, "evidence"), Some("reported" | "verified"))
                && text(edge, "enumeration") == Some("enumerated")
                && !self.overlapping(reference, &["relations", key], false),
        };
        if matches.next().is_some()
            || self.overlapping(reference, &["relations", key], allow_prefix)
            || !matches!(
                text(edge, "evidence").unwrap_or("reported"),
                "reported" | "verified"
            )
            || text(edge, "enumeration").unwrap_or("enumerated") != "enumerated"
            || edge
                .get("offset")
                .is_some_and(|offset| *offset != Value::Null && !number_equal(Some(offset), 0))
            || if allow_prefix {
                total < targets.len()
            } else {
                total != targets.len()
            }
            || !ordered
            || !items(edge.get("unavailable_positions")).is_empty()
            || edge.get("inspected_count").is_some_and(|v| !number_equal(Some(v), targets.len()))
        {
            return None;
        }
        Some(targets)
    }

    fn relation(&self, reference: NodeId, kind: &str, allow_prefix: bool) -> Option<Vec<NodeId>> {
        let targets = self.relation_targets(reference, kind, allow_prefix)?;
        let mut unique = HashSet::new();
        targets
            .iter()
            .map(|target| {
                let id = *self.aliases.get(target.as_str()?)?;
                unique.insert(id).then_some(id)
            })
            .collect()
    }

    fn children_match(&self, reference: NodeId, allow_prefix: bool) -> bool {
        self.node(reference).is_some_and(|node| {
            self.relation(reference, "children", allow_prefix)
                .as_deref()
                == Some(&node.children)
        })
    }

    fn corroborated_outline_rows(&self, table: NodeId, rows: &[NodeId]) -> bool {
        let Some(native) = self.native_node(table) else { return false };
        let Some(relations) = native.get("relations").and_then(Value::as_map) else { return false };
        let mut candidates = relations.iter().map(|(_, edge)| edge).filter(|edge| text(edge, "kind") == Some("rows"));
        let Some(edge) = candidates.next() else { return false };
        // An inconclusive rows query cannot establish membership on its own. Use the
        // complete ordered children and reported row count as independent evidence.
        candidates.next().is_none()
            && text(edge, "evidence") == Some("candidate")
            && edge.get("total").is_none_or(|value| *value == Value::Null || number_equal(Some(value), rows.len()))
            && self.children_match(table, false)
            && self.clean(table, &["structure", "row_count"])
            && number_equal(native.get("structure").and_then(|s| s.get("row_count")), rows.len())
            && edge.get("targets").and_then(Value::as_seq).is_some_and(|targets| {
                targets.iter().map(|t| t.as_str().and_then(|s| self.aliases.get(s))).eq(rows.iter().map(Some))
            })
    }

    // A confirmed child edge can supply grouping when a reverse query
    // returned an unread object. Never alias it to the displayed parent or
    // absorb a conflict with another observed owner.
    fn with_unread_reverse_link(&self) -> HashSet<NodeId> {
        let mut forward = HashSet::new();
        let mut unread = HashSet::new();
        let mut other = HashSet::new();
        for edge in self.interface.native.relations.iter().filter(|edge| edge.confirmed) {
            match edge.kind.as_str() {
                "children" => {
                    for &id in &edge.targets {
                        if self.interface.projected_parents.get(&id) == Some(&edge.source) {
                            forward.insert(id);
                        } else {
                            other.insert(id);
                        }
                    }
                }
                "parent" => match edge.targets.as_slice() {
                    [parent] if self.interface.projected_parents.get(&edge.source) == Some(parent) => {}
                    [parent] if self.facts.get(parent.0).is_some_and(|fact| {
                        text(fact, "node") == self.nodes.get(parent.0).map(|(token, _)| token.as_str())
                            && fact.get("observed") == Some(&Value::Bool(false))
                    }) => { unread.insert(edge.source); }
                    _ => { other.insert(edge.source); }
                },
                _ => {}
            }
        }
        unread.retain(|id| forward.contains(id) && !other.contains(id));
        unread
    }

    fn member(&self, child: NodeId, parent: NodeId) -> bool {
        use crate::geometric::ParentReport;
        if self.scope(child) != self.scope(parent)
            || self.projected(child).is_none_or(|node| node.parent != Some(parent))
        {
            return false;
        }
        match self.interface.native.parent_reports.get(&child) {
            Some(ParentReport::Confirmed(id) | ParentReport::Semantic(Some(id))) => *id == parent,
            Some(ParentReport::Root | ParentReport::Semantic(None)) => false,
            Some(ParentReport::Conflict) => self.unread_parents
                .get_or_init(|| self.with_unread_reverse_link()).contains(&child),
            _ => true,
        }
    }

    fn table_owner(&self, id: NodeId, table: NodeId) -> Option<bool> {
        let targets = self.relation_targets(id, "table", false)?;
        let token = *self.original_tokens.get(&table)?;
        Some(matches!(targets, [target] if target.as_str() == Some(token)))
    }

    fn count(&self, id: NodeId, field: &str) -> Option<usize> {
        if !self.clean(id, &["structure", field]) { return None; }
        nonnegative(self.native_node(id)?.get("structure")?.get(field))
    }

    fn actions(&self, references: impl IntoIterator<Item = NodeId>) -> Vec<NodeId> {
        let mut seen = HashSet::new();
        references
            .into_iter()
            .filter(|&id| self.projected(id).is_some_and(|node| {
                items(node.field("actions")).iter().any(|action| {
                    action.get("available") != Some(&Value::Bool(false))
                        && text(action, "kind") != Some("scroll_into_view")
                })
            }))
            .filter(|reference| seen.insert(*reference))
            .collect()
    }

    fn descendants(&self, reference: NodeId, mut visit: impl FnMut(NodeId, usize)) -> Option<()> {
        let children = &self.node(reference)?.children;
        if children.is_empty() { return Some(()); }
        let mut seen = HashSet::from([reference]);
        let mut pending: Vec<_> = children.iter()
            .rev()
            .map(|&child| (child, reference, 1))
            .collect();
        while let Some((child, parent, depth)) = pending.pop() {
            if !seen.insert(child)
                || self.projected(child)?.parent != Some(parent)
                || self.scope(child) != self.scope(reference)
                || self.interface.projected_parents.get(&child) != Some(&parent)
            {
                return None;
            }
            visit(child, depth);
            pending.extend(
                self.node(child)?
                    .children
                    .iter()
                    .rev()
                    .map(|&member| (member, child, depth + 1)),
            );
        }
        Some(())
    }

    fn unread_index(&self, id: NodeId) -> Option<(u64, u64, &'static str)> {
        let node = self.projected(id)?;
        if role(node) != "row" || !node.children.is_empty() || node.partial_children() {
            return None;
        }
        let token = self.original_tokens.get(&id)?;
        let mut failures = self.issues.by_node.get(token)?.iter().filter(|issue| {
            path_equal(items(issue.get("path")), &["nodes", token, "relations", "children"])
        });
        let reason = match text(failures.next()?, "state")? {
            "timeout" => "timeout",
            "not_read" => "not read",
            _ => return None,
        };
        if failures.next().is_some() { return None; }
        Some((node.reference.parse().ok()?, u64::try_from(node.field("index")?.as_i128()?).ok()?, reason))
    }

    fn unread_structure(&self, reference: NodeId) -> bool {
        let mut pending = vec![reference];
        let mut seen = HashSet::new();
        while let Some(current) = pending.pop() {
            if !seen.insert(current) || self.projected(current).is_none() {
                continue;
            }
            if let Some(node) = self.node(current) {
                pending.extend(&node.children);
            }
            let Some(token) = self.original_tokens.get(&current) else {
                continue;
            };
            if self.issues.by_node.get(token).is_some_and(|issues| {
                issues.iter().any(|issue| {
                    matches!(text(issue, "state"), Some("timeout" | "not_read"))
                        && match items(issue.get("path")) {
                            [_, _] => true,
                            [_, _, field, ..] => {
                                matches!(field.as_str(), Some("role" | "structure" | "relations"))
                            }
                            _ => false,
                        }
                })
            }) {
                return true;
            }
        }
        false
    }
}

const EXTENTS: [&str; 4] = ["row_index", "column_index", "row_span", "column_span"];

fn has_extent(node: &Value) -> bool {
    node.get("structure").is_some_and(|structure| EXTENTS.iter().any(|field| structure.get(field).is_some()))
}

struct CellExtent {
    row: usize,
    column: usize,
    row_span: usize,
    column_span: usize,
}

fn cell_extent(source: &Source<'_>, reference: NodeId, table: NodeId) -> Option<CellExtent> {
    let native = source.native_node(reference)?;
    // For custom controls the provider's GridItem ownership and both exact
    // ranges establish cell membership independently of the role label.
    let native_cell = matches!(text(native, "role"), Some("cell" | "column_header"))
        && source.clean(reference, &["role"]);
    if !source.table_owner(reference, table).unwrap_or(native_cell) { return None; }
    let structure = native.get("structure")?;
    if EXTENTS
        .into_iter()
        .any(|field| !source.clean(reference, &["structure", field]))
    {
        return None;
    }
    let row = nonnegative(structure.get("row_index"))?;
    let column = nonnegative(structure.get("column_index"))?;
    let row_span = nonnegative(structure.get("row_span")).filter(|&span| span > 0)?;
    let column_span = nonnegative(structure.get("column_span")).filter(|&span| span > 0)?;
    let node = source.node(reference)?;
    for (key, position, span) in [
        ("rowRange", row, row_span),
        ("columnRange", column, column_span),
    ] {
        let value = node.field(key)?;
        if !number_equal(value.get("location"), position)
            || !number_equal(value.get("length"), span)
        {
            return None;
        }
    }
    Some(CellExtent { row, column, row_span, column_span })
}

fn cell(
    source: &Source<'_>, reference: NodeId, row_ref: NodeId,
    CellExtent { row, column, row_span, column_span }: CellExtent,
) -> Option<TableCellPlan> {
    if source.projected(reference)?.parent != Some(row_ref) || source.scope(reference) != source.scope(row_ref) {
        return None;
    }
    let node = source.node(reference)?;
    let mut descendants = Vec::new();
    source.descendants(reference, |id, _| descendants.push(id))?;
    let members = std::iter::once(reference).chain(descendants.iter().copied());
    let action_refs = source.actions(members.clone());
    let partial = members
        .filter_map(|id| source.projected(id))
        .any(ProjectionNode::partial_children);
    let inline_chain = presentation::passive_cell_chain(source, reference, &descendants);
    Some(TableCellPlan {
        reference,
        row,
        column,
        row_span,
        column_span,
        children: node.children.clone(),
        descendant_refs: descendants,
        action_refs,
        partial,
        inline_chain,
    })
}

fn row(source: &Source<'_>, reference: NodeId, table: NodeId, indexed: bool) -> Option<TableRowPlan> {
    let native = source.native_node(reference)?;
    let data_row = text(native, "role") == Some("row") && source.clean(reference, &["role"]);
    let indexed_item = indexed && text(native, "role") == Some("list_item") && source.clean(reference, &["role"]);
    if !data_row && !indexed_item && !(indexed && matches!(text(native, "role"), None | Some("unknown" | "group"))) {
        return None;
    }
    let member = source.projected(reference)?;
    if indexed && !source.member(reference, table)
        || member.parent != Some(table)
        || source.scope(reference) != source.scope(table)
        || !source.children_match(reference, false)
    {
        return None;
    }
    let allow_extra = indexed || text(source.native_node(table)?, "role") == Some("table");
    let mut cells = Vec::new();
    let mut extra_members = Vec::new();
    for &child in &source.node(reference)?.children {
        let item = source.native_node(child)?;
        if indexed && !source.member(child, reference) { return None; }
        if has_extent(item) || matches!(text(item, "role"), Some("cell" | "column_header"))
            || indexed && source.relation_targets(child, "table", false).is_some_and(|targets| !targets.is_empty())
        {
            cells.push(cell(source, child, reference, cell_extent(source, child, table)?)?);
        } else if allow_extra && source.member(child, reference) {
            extra_members.push((child, 1));
            source.descendants(child, |id, depth| extra_members.push((id, depth + 1)))?;
        } else {
            return None;
        }
    }
    if !data_row && (cells.len() < 2 || cells.iter().any(|cell| source.table_owner(cell.reference, table) != Some(true))) {
        return None;
    }
    record(source, reference, cells, extra_members)
}

fn record(
    source: &Source<'_>,
    reference: NodeId,
    cells: Vec<TableCellPlan>,
    extra_members: Vec<(NodeId, usize)>,
) -> Option<TableRowPlan> {
    let member = source.projected(reference)?;
    let first = cells.first()?;
    if cells.iter().any(|cell| cell.row != first.row)
        || cells.windows(2).any(|pair| pair[0].column > pair[1].column)
    {
        return None;
    }
    let position = |field| source.count(reference, field);
    let partial = member.partial_children() || cells.iter().any(|cell| cell.partial)
        || extra_members.iter().filter_map(|(id, _)| source.projected(*id)).any(ProjectionNode::partial_children);
    Some(TableRowPlan {
        reference,
        index: position("index"),
        outline_level: position("level"),
        cells,
        action_refs: source.actions(std::iter::once(reference).chain(extra_members.iter().map(|&(id, _)| id))),
        extra_members,
        partial,
        viewport_group: None,
        record_caption: None,
        represented_cell: None,
    })
}

fn aligned(rows: &[TableRowPlan]) -> bool {
    let columns = || rows[0].cells.iter().map(|cell| cell.column);
    rows.iter().all(|row| {
        row.cells.iter().map(|cell| cell.column).eq(columns())
            && row
                .cells
                .iter()
                .all(|cell| cell.row_span == 1 && cell.column_span == 1)
    })
}

fn compact_cells(source: &Source<'_>, rows: &[TableRowPlan]) -> bool {
    if !aligned(rows) {
        return false;
    }
    for row in rows {
        let mut total = 0usize;
        for cell in &row.cells {
            if cell.partial || cell.descendant_refs.len() > 6 {
                return false;
            }
            let mut size = 0usize;
            for reference in
                std::iter::once(cell.reference).chain(cell.descendant_refs.iter().copied())
            {
                let Some(node) = source.projected(reference) else { return false };
                // A bounded source estimate determines suitability for a
                // compact row. Verbosity, action aliases and later sharing
                // cannot turn the same native grid into a different layout.
                for key in ["name", "description", "value", "help", "placeholder", "controlValue",
                    "documentText", "selectedText", "url", "fullDescription", "valueDescription", "rangeDescription"]
                {
                    if let Some(value) = node.field(key).and_then(Value::as_str) {
                        if value.len() > 1280 || value.contains(['\r', '\n']) { return false; }
                        size += value.chars().take(321).count();
                    }
                }
                let states = ["selected", "focused", "editable", "busy", "invalid", "readOnly", "modal"]
                    .iter().filter(|key| node.field(key) == Some(&Value::Bool(true))).count();
                size += items(node.field("actions")).len().min(14) * 24 + states * 12 + 12;
            }
            if size > 320 {
                return false;
            }
            total += size;
        }
        if total > 640 {
            return false;
        }
    }
    true
}

fn matches_names(source: &Source<'_>, ids: &[NodeId], names: &[String]) -> bool {
    ids.iter()
        .map(|&id| source.node(id).map(|node| node.reference.as_str()))
        .eq(names.iter().map(|name| Some(name.as_str())))
}

fn extent(position: usize, length: usize) -> u128 {
    position as u128 + length as u128
}

fn overlaps(left: &TableCellPlan, right: &TableCellPlan) -> bool {
    (left.row as u128) < extent(right.row, right.row_span)
        && (right.row as u128) < extent(left.row, left.row_span)
        && (left.column as u128) < extent(right.column, right.column_span)
        && (right.column as u128) < extent(left.column, left.column_span)
}

fn columns(
    source: &Source<'_>,
    name: &str,
    rows: &[NodeId],
    grids: &[NativeTableGrid],
) -> Vec<TableColumnPlan> {
    let mut matching = grids.iter().filter(|grid| grid.reference == name);
    let Some(grid) = matching.next() else {
        return Vec::new();
    };
    if matching.next().is_some()
        || !rows
            .iter()
            .map(|&id| source.node(id).map(|node| node.reference.as_str()))
            .eq(grid.rows.iter().map(|row| Some(row.reference.as_str())))
    {
        return Vec::new();
    }
    grid.columns
        .iter()
        .filter_map(|column| {
            let reference = source.projection.by_reference(&column.reference)?.id;
            source.projected(reference)?;
            let index = usize::try_from(column.column.checked_sub(1)?).ok()?;
            let cell_refs = column
                .targets
                .iter()
                .map(|name| source.projection.by_reference(name).map(|node| node.id))
                .collect::<Option<_>>()?;
            Some(TableColumnPlan {
                reference,
                index,
                cell_refs,
                action_refs: source.actions([reference]),
            })
        })
        .collect()
}

// A merged outline heading can be repeated in each of its logical
// columns. Keep those targets verbatim, outside the record template. Only
// split along a native row boundary that no reported range crosses.
fn spanning_prefix(source: &Source<'_>, children: &[NodeId], rows: &[TableRowPlan]) -> usize {
    let n = rows.iter().take_while(|row| row.cells.iter().any(|cell| cell.column_span > 1)).count();
    let (leading, records) = rows.split_at(n);
    let [first, _, ..] = records else { return 0 };
    // A consistent but truncated suffix is not evidence for a narrower
    // outline. Every covered column must still have an individual cell.
    let width = first.cells.len();
    if n == 0 || rows.iter().any(|row| row.partial)
        || !children.iter().copied().take(rows.len()).eq(rows.iter().map(|row| row.reference))
        || !rows.windows(2).all(|pair| pair[0].cells[0].row < pair[1].cells[0].row)
        || !first.cells.iter().map(|cell| cell.column).eq(0..width)
        || leading.iter().flat_map(|row| &row.cells).any(|cell| {
            cell.row_span != 1 || extent(cell.column, cell.column_span) > width as u128
        })
        || !compact_cells(source, records)
    {
        return 0;
    }
    n
}

fn overlapping_cells(rows: &[TableRowPlan], cells: &[&TableCellPlan]) -> bool {
    // Row ordinals are unique and columns are already in provider order.
    // Unit row spans need only adjacent comparisons, even for large grids.
    if cells.iter().all(|cell| cell.row_span == 1) {
        return rows.iter().any(|row| row.cells.windows(2).any(|pair| overlaps(&pair[0], &pair[1])));
    }
    cells.iter().enumerate().any(|(index, left)| {
        cells[index + 1..].iter().any(|right| overlaps(left, right))
    })
}

/// Keep independently confirmed grid rows even when one template is
/// incomplete. A merged cell still owns its full range if shown separately.
fn indexed_rows(
    source: &Source<'_>, table: NodeId, candidates: &[NodeId],
    row_count: Option<usize>, column_count: Option<usize>,
) -> Vec<TableRowPlan> {
    let mut rows: Vec<_> = candidates.iter().filter_map(|&id| row(source, id, table, true)).collect();
    let mut seen = HashSet::new();
    let mut conflicts = HashSet::new();
    for row in &rows {
        let index = row.cells[0].row;
        if !seen.insert(index) { conflicts.insert(index); }
        for span in row.cells.iter().filter(|cell| cell.row_span > 1) {
            for other in rows.iter().filter(|other| other.cells.iter().any(|cell| overlaps(cell, span))) {
                conflicts.insert(other.cells[0].row);
            }
        }
    }
    rows.retain(|row| {
        !row.partial && !conflicts.contains(&row.cells[0].row)
            && compact_cells(source, std::slice::from_ref(row))
            && row.cells.windows(2).all(|pair| pair[0].column != pair[1].column)
            && row.cells.iter().all(|cell| {
                row_count.is_none_or(|total| cell.row < total) && column_count.is_none_or(|total| cell.column < total)
            })
    });
    if let Some(count) = column_count {
        if rows.iter().filter(|row| row.cells.len() == count).take(2).count() == 2 {
            rows.retain(|row| row.cells.len() == count);
        }
    }
    rows
}

fn table(
    source: &Source<'_>,
    reference: NodeId,
    outlines: &HashMap<String, TableRowCollection>,
    grids: &[NativeTableGrid],
    geometry: &Geometry,
) -> Selection<TablePlan> {
    const IDENTITY: &str = "logical table identity or source scope is unavailable";
    let native = source.native_node(reference).ok_or(IDENTITY)?;
    let role_name = text(native, "role")
        .filter(|role| matches!(*role, "table" | "tree" | "grid" | "list"))
        .ok_or(IDENTITY)?;
    let scope = source
        .scope(reference)
        .and_then(|id| source.node(id))
        .ok_or(IDENTITY)?;
    let node = source.node(reference).ok_or(IDENTITY)?;
    if !source.clean(reference, &["role"]) {
        return Err(IDENTITY);
    }
    if !source.children_match(reference, true) {
        return Err("captured native children differ from the projected table");
    }
    let children = &node.children;
    let row_count = source.count(reference, "row_count");
    let column_count = source.count(reference, "column_count");
    let mut row_refs = Vec::new();
    let mut indexed = role_name == "grid";
    let mut positioned = false;
    for &child in children {
        let Some(node) = source.node(child) else { continue };
        let mut declared = false;
        if role_name != "tree" {
            for &item in &node.children {
                if source.native_node(item).is_some_and(has_extent) && !source.header(item) {
                    positioned = true;
                    declared |= source.table_owner(item, reference) == Some(true);
                }
            }
        }
        if role(node) == "row" || declared {
            row_refs.push(child);
            indexed |= declared;
        }
    }
    // Native ranges take precedence. Measured positions never fill holes
    // in a partially indexed table.
    // The list role says nothing about its columns. Only let a list
    // enter through the indexed route, with actual grid owners. A list
    // of visually aligned cards is not enough to infer a table.
    if role_name == "list" && (!indexed || !column_count.is_some_and(|count| count >= 2)) {
        return Err("a list has no confirmed indexed columns");
    }
    let measured = if role_name != "tree" && !positioned {
        bands::select(source, reference, geometry)
    } else {
        None
    };
    if row_refs.is_empty() && measured.is_none() {
        return Err("no captured native rows");
    }
    if role_name == "tree" {
        let valid = if let Some(proof) = outlines.get(&node.reference) {
            matches_names(source, &row_refs, &proof.rows)
                && matches_names(source, children, &proof.children)
        } else {
            (source.relation(reference, "rows", true).as_deref() == Some(row_refs.as_slice())
                || source.corroborated_outline_rows(reference, &row_refs))
                && children
                    .iter()
                    .copied()
                    .filter(|&child| {
                        source
                            .native_node(child)
                            .and_then(|node| text(node, "role"))
                            == Some("row")
                    })
                    .eq(row_refs.iter().copied())
        };
        if !valid {
            return Err("outline row membership is unconfirmed");
        }
    }
    let (mut rows, headings) = if let Some(measured) = measured {
        measured
    } else if indexed {
        (indexed_rows(source, reference, &row_refs, row_count, column_count), Vec::new())
    } else {
        let mut rows: Vec<TableRowPlan> = Vec::new();
        for &row_ref in &row_refs {
            let Some(row) = row(source, row_ref, reference, false) else {
                if !source.unread_structure(row_ref) {
                    return Err("a captured row has conflicting or unavailable cell structure");
                }
                break;
            };
            if row.partial && rows.first().is_some_and(|row| !row.partial) {
                break;
            }
            rows.push(row);
        }
        (rows, Vec::new())
    };
    let spatial = !headings.is_empty();
    if rows.is_empty() {
        return Err("no complete initial row has available cell structure");
    }
    let planned: Vec<_> = rows.iter().map(|row| row.reference).collect();
    if rows
        .iter()
        .map(|row| row.cells[0].row)
        .collect::<HashSet<_>>()
        .len()
        != rows.len()
    {
        return Err("multiple original rows claim the same logical row");
    }
    let mut consumed: Vec<_> = rows.iter().flat_map(TableRowPlan::members).collect();
    if consumed.iter().collect::<HashSet<_>>().len() != consumed.len() {
        return Err("row content has repeated projected identities");
    }
    let cells: Vec<_> = rows.iter().flat_map(|row| &row.cells).collect();
    let leading = if role_name == "tree" { spanning_prefix(source, children, &rows) } else { 0 };
    // The split already requires distinct single-column cells in every
    // record and unit row spans on both sides of the boundary.
    if leading == 0 && overlapping_cells(&rows, &cells) {
        return Err("reported logical cell extents overlap");
    }
    let columns = if spatial { Vec::new() } else { columns(source, &node.reference, &planned[leading..], grids) };
    if spatial && (row_count.is_some_and(|count| count < rows.len())
        || column_count.is_some_and(|count| count < headings.len())) {
        return Err("more aligned records than reported members");
    }
    if !spatial && cells.iter().any(|cell| {
        row_count.is_some_and(|count| extent(cell.row, cell.row_span) > count as u128)
            || column_count
                .is_some_and(|count| extent(cell.column, cell.column_span) > count as u128)
    }) {
        return Err("cell extents exceed the reported logical table size");
    }
    let selected: HashSet<_> = planned.iter().copied().collect();
    let partial = source.projected(reference).ok_or(IDENTITY)?.partial_children()
        || spatial && children.len() > selected.len() + 1
        || rows.len() < row_refs.len()
        || rows.iter().any(|row| row.partial)
        || row_count.is_some_and(|count| rows.len() < count);
    let leading_refs = planned[..leading].to_vec();
    if leading != 0 {
        consumed.drain(..rows[..leading].iter().flat_map(TableRowPlan::members).count());
        rows.drain(..leading);
    }
    let layout = if spatial {
        "aligned-table"
    } else if leading != 0 || !rows.iter().any(|row| row.partial) && compact_cells(source, &rows) {
        "table"
    } else {
        "rows"
    };
    let action_refs = source.actions(std::iter::once(reference).chain(consumed.iter().copied()));
    let mut plan = TablePlan {
        reference,
        kind: if role_name == "tree" {
            "outline"
        } else {
            "table"
        },
        scope: [
            text(source.native, "session").ok_or(IDENTITY)?.to_owned(),
            text(source.native, "id").ok_or(IDENTITY)?.to_owned(),
            scope.reference.clone(),
        ],
        rows,
        columns,
        unread_row_indices: row_refs.iter().filter(|id| !selected.contains(id)).filter_map(|&id| Some((id, source.unread_index(id)?))).collect(),
        leading_refs,
        remaining_refs: children
            .iter()
            .copied()
            .filter(|id| !selected.contains(id))
            .collect(),
        consumed_refs: consumed,
        action_refs,
        row_count,
        column_count,
        partial,
        layout,
        column_indices: Vec::new(),
        column_labels: Vec::new(),
        headings,
        visible: viewport::reported(source, reference),
        row_prefix: None,
        column_prefixes: Vec::new(),
        detail_fields: Vec::new(),
        outline_level_runs: Vec::new(),
    };
    presentation::columns(&mut plan, source);
    presentation::select_outline_layout(&mut plan, source);
    if plan.layout == "table" {
        presentation::defer_matching_row_extents(&mut plan, source);
    }
    Ok(plan)
}

/// Native membership and exact detail destinations are fixed before any
/// display record exists. Keep the source indices for prefix and exception
/// checks, then release them together.
pub(crate) struct CollectionSelection<'a> {
    document: CollectionDocument,
    source: Option<Source<'a>>,
}

impl CollectionSelection<'_> {
    pub(crate) fn finish(mut self, atoms: &AtomPlan, geometry: &Geometry) -> Result<CollectionDocument> {
        if let Some(source) = &self.source {
            for plan in self.document.tables.values_mut() {
                presentation::share_prefixes(plan, atoms);
                representation::select_row_representatives(plan, atoms, source, geometry);
            }
        }
        validate(&self.document)?;
        Ok(self.document)
    }
}

pub(crate) fn select<'a>(
    interface: &'a GeometricPlan, projection: &'a Projection, demand: &mut crate::content::DisplayDemand,
    native: &'a FactSnapshot, geometry: &Geometry,
) -> CollectionSelection<'a> {
    let mut document = CollectionDocument::default();
    let structured: HashSet<_> = interface.geometric_patterns.iter()
        .filter(|plan| matches!(plan.kind, "grid" | "cards" | "logical-cells"))
        .map(|plan| plan.owner_ref).collect();
    let targets: Vec<_> = interface.target_refs.iter().copied().filter(|id| {
        projection.node(*id).is_some_and(|node| matches!(role(node), "table" | "outline" | "grid")
            || role(node) == "list" && node.field("columnCount").and_then(Value::as_i64).is_some_and(|n| n > 1))
            && !structured.contains(id) && demand.full(*id)
    }).collect();
    if targets.is_empty() && !interface.geometric_patterns.iter().any(|p| p.kind == "logical-cells") {
        return CollectionSelection { document, source: None };
    }
    let source = Source::new(interface, projection, demand, native);
    for pattern in interface.geometric_patterns.iter().filter(|p| p.kind == "logical-cells") {
        if let Some(block) = interface.block(pattern.owner).into_iter()
            .flat_map(|block| &block.children).filter_map(|&id| interface.block(id))
            .find(|block| block.layout == "logical-records")
        {
            if let Some(flat) = presentation::flat_records(&source, pattern.owner_ref, block) {
                document.flat.insert(block.key.clone(), flat);
            }
        }
    }
    // The native outline and column projections need owned alias maps.
    // Neither is used by a flat table or by a grid with no column objects.
    let outlines_needed = targets.iter().any(|&id| {
        source.native_node(id).and_then(|node| text(node, "role")) == Some("tree")
    });
    let columns_needed = targets.iter().any(|&id| {
        source.node(id).is_some_and(|node| node.children.iter().any(|&child| {
            source.native_node(child).and_then(|node| text(node, "role")) == Some("column")
        }))
    });
    let (mut outlines, mut grids) = (HashMap::new(), Vec::new());
    if outlines_needed || columns_needed {
        let refs: HashMap<_, _> = source.original_tokens.iter().filter_map(|(&id, &token)| {
            Some((projection.node(id)?.reference.clone(), token.to_owned()))
        }).collect();
        if outlines_needed {
            outlines = capture_row_collections(&native.observation, &refs, &source.issues);
        }
        if columns_needed {
            let scopes: HashMap<_, _> = projection.source_order.iter().filter_map(|&id| {
                let node = projection.node(id)?;
                let scope = projection.node(node.scope)?;
                Some((node.reference.clone(), scope.reference.clone()))
            }).collect();
            grids = capture_table_grids(&native.observation, &refs, &scopes, &source.issues);
        }
    }
    for reference in targets {
        match viewport::prepare(&source, reference, geometry)
            .map_or_else(|| table(&source, reference, &outlines, &grids, geometry), Ok)
        {
            Ok(plan) => {
                demand.collection_details.extend(plan.detail_fields.iter().map(|field| (field.reference, field.key)));
                if let Some((group, coverage)) = bands::sort_headers(&source, &plan, geometry) {
                    document.column_header_groups.insert(group, coverage);
                }
                document.order.push(reference);
                document.tables.insert(reference, plan);
            }
            Err(reason) => document
                .rejected
                .push(CollectionRejection { reference, reason }),
        }
    }
    projection.work.count(projection.root, "collection_detail_fields", demand.collection_details.len());
    CollectionSelection { document, source: Some(source) }
}

fn column_refs(plan: &TablePlan, index: usize, single_span: bool) -> Vec<NodeId> {
    plan.rows
        .iter()
        .filter_map(|row| row.column(index))
        .filter(|cell| !single_span || cell.column_span == 1)
        .map(|cell| cell.reference)
        .collect()
}

fn validate_prefix(prefix: &CollectionPrefixPlan, references: &[NodeId]) -> Result<()> {
    if prefix.member_refs != references
        || !prefix
            .members
            .iter()
            .map(|member| member.reference)
            .eq(references.iter().copied())
    {
        return Err(CollectionError(
            "A collection prefix changed its original member sequence",
        ));
    }
    let keys: Vec<_> = prefix.slots.iter().map(|slot| slot.key.as_str()).collect();
    if references.len() < 2
        || references.iter().collect::<HashSet<_>>().len() != references.len()
        || keys.iter().collect::<HashSet<_>>().len() != keys.len()
    {
        return Err(CollectionError(
            "A collection prefix lacks distinct members or fields",
        ));
    }
    for member in &prefix.members {
        if member.state_indices.len() != prefix.states.len()
            || member.state_indices.iter().collect::<HashSet<_>>().len()
                != member.state_indices.len()
            || !member
                .slot_keys
                .iter()
                .map(String::as_str)
                .eq(keys.iter().copied())
        {
            return Err(CollectionError(
                "A collection prefix has inconsistent member field destinations",
            ));
        }
    }
    Ok(())
}

fn validate(document: &CollectionDocument) -> Result<()> {
    const DETAIL: CollectionError =
        CollectionError("An outline detail field lacks its original structural source");
    for &reference in &document.order {
        let plan = document.tables.get(&reference).ok_or(CollectionError(
            "A table plan lacks its original identity or rows",
        ))?;
        if plan.reference != reference || plan.rows.is_empty() {
            return Err(CollectionError(
                "A table plan lacks its original identity or rows",
            ));
        }
        if matches!(plan.layout, "table" | "outline" | "viewport-table" | "aligned-table") && !aligned(&plan.rows) {
            return Err(CollectionError(
                "A compact collection requires aligned unmerged rows",
            ));
        }
        let mut members = Vec::new();
        for row in &plan.rows {
            if row.represented_cell.as_ref().is_some_and(|represented| {
                plan.layout != "outline" || !matches!(row.cells.as_slice(), [cell] if cell.reference == represented.reference)
            }) {
                return Err(CollectionError("A represented cell must be the only cell of its outline row"));
            }
            if row
                .cells
                .first()
                .is_none_or(|first| row.cells.iter().any(|cell| cell.row != first.row))
            {
                return Err(CollectionError(
                    "A logical row has inconsistent cell coordinates",
                ));
            }
            members.push(row.reference);
            for cell in &row.cells {
                if cell.row_span == 0 || cell.column_span == 0 {
                    return Err(CollectionError(
                        "A cell lacks a valid original logical extent",
                    ));
                }
                if cell
                    .children
                    .iter()
                    .any(|child| !cell.descendant_refs.contains(child))
                {
                    return Err(CollectionError(
                        "A cell lost one of its original content branches",
                    ));
                }
                let original =
                    std::iter::once(cell.reference).chain(cell.descendant_refs.iter().copied());
                if !cell.inline_chain.is_empty()
                    && !cell.inline_chain.iter().copied().eq(original.clone())
                {
                    return Err(CollectionError(
                        "An inline cell chain changed its original member sequence",
                    ));
                }
                members.extend(original);
            }
            members.extend(row.extra_members.iter().map(|&(id, _)| id));
        }
        let member_set: HashSet<_> = members.iter().copied().collect();
        if members != plan.consumed_refs || member_set.len() != members.len() {
            return Err(CollectionError(
                "A table layout lost or duplicated an original member",
            ));
        }
        if member_set.contains(&plan.reference)
            || plan
                .remaining_refs
                .iter()
                .chain(&plan.leading_refs)
                .any(|reference| member_set.contains(reference))
        {
            return Err(CollectionError(
                "A table layout consumed an unrelated or parent object",
            ));
        }
        let mut seen_details = HashSet::new();
        let record_extents = matches!(plan.layout, "viewport-table" | "table");
        if !plan.detail_fields.is_empty() && !record_extents
            && (plan.layout != "outline"
                || plan.kind != "outline"
                || plan.column_indices != [0]
                || !plan.has_complete_outline_records())
        {
            return Err(DETAIL);
        }
        for field in &plan.detail_fields {
            let key = field.key;
            if !seen_details.insert((field.reference, key))
                || !member_set.contains(&field.reference)
                || record_extents && key != "rowRange"
                || !matches!(
                    key,
                    "index" | "disclosureLevel" | "rowRange" | "columnRange"
                )
            {
                return Err(DETAIL);
            }
        }
        let mut previous_end = 0;
        for run in &plan.outline_level_runs {
            if plan.layout != "outline"
                || run.rows.start < previous_end
                || run.rows.len() < 2
                || !plan.rows.get(run.rows.clone()).is_some_and(|rows| {
                    rows.iter().all(|row| {
                        row.outline_level == Some(run.level)
                            && seen_details.contains(&(row.reference, "disclosureLevel"))
                    })
                })
            {
                return Err(DETAIL);
            }
            previous_end = run.rows.end;
        }
        let indices: BTreeSet<_> = plan
            .rows
            .iter()
            .flat_map(|row| row.cells.iter().map(|cell| cell.column))
            .collect();
        if plan.column_indices.len() != plan.column_labels.len()
            || plan.column_indices.len() != plan.column_prefixes.len()
            || !plan.column_indices.iter().copied().eq(indices)
        {
            return Err(CollectionError(
                "A table has inconsistent column prefix slots",
            ));
        }
        if (!plan.headings.is_empty() && plan.headings.len() != plan.column_indices.len())
            || plan.headings.iter().flatten().any(|heading| {
                (heading.label.is_empty() && heading.label_source != heading.reference)
                    || member_set.contains(&heading.reference)
                    || member_set.contains(&heading.label_source)
            })
        {
            return Err(CollectionError("A table lacks its captured heading sources"));
        }
        if let Some(prefix) = &plan.row_prefix {
            validate_prefix(prefix, &plan.rows.iter().map(|row| row.reference).collect::<Vec<_>>())?;
        }
        for (&index, prefix) in plan.column_indices.iter().zip(&plan.column_prefixes) {
            if let Some(prefix) = prefix {
                validate_prefix(prefix, &column_refs(plan, index, false))?;
            }
        }
        for column in &plan.columns {
            if column_refs(plan, column.index, true) != column.cell_refs
                || !plan.remaining_refs.contains(&column.reference)
            {
                return Err(CollectionError(
                    "A native column no longer matches its captured cell sequence",
                ));
            }
        }
    }
    Ok(())
}

#[cfg(test)]
pub(crate) mod tests;
