// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use super::*;
use crate::{
    geometric::Relation,
    geometry::{Box, Geometry},
    projection::{Projection, ProjectionOptions},
    wire::decode_json,
};

fn projection(source: &str, count: usize) -> Projection {
    let aliases = (0..count).map(|id| (id.to_string(), NodeId(id))).collect();
    Projection::prepare(decode_json(source.as_bytes()).unwrap(), &aliases, ProjectionOptions::default()).unwrap()
}

#[test]
fn logical_table_selects_ordered_source_cells_and_leaves_unrelated_children() {
    let projection = projection(r#"{"ref":"0","role":"table","children":[
        {"ref":"1","role":"row","children":[
          {"ref":"2","role":"cell","rowRange":{"location":0,"length":1},"columnRange":{"location":0,"length":1},"children":[]},
          {"ref":"3","role":"cell","rowRange":{"location":0,"length":1},"columnRange":{"location":2,"length":1},"children":[]}]},
        {"ref":"4","role":"row","children":[
          {"ref":"5","role":"cell","rowRange":{"location":1,"length":1},"columnRange":{"location":0,"length":1},"children":[]},
          {"ref":"6","role":"cell","rowRange":{"location":1,"length":1},"columnRange":{"location":2,"length":1},"children":[]}]},
        {"ref":"7","role":"button","children":[]}] }"#, 8);
    let geometry = Geometry::new();
    let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
    let mut plan = GeometricPlan::seed(&context, true).unwrap();
    let owner = plan.roots[0];
    let original = plan.block(owner).unwrap().children.clone();
    apply_patterns(&mut plan, &context).unwrap();
    assert!(pattern_issues(&plan, &context).is_empty());
    assert_eq!(plan.block(owner).unwrap().children, original);
    let selected = &plan.geometric_patterns[0];
    assert_eq!(selected.kind, "table");
    assert_eq!(selected.column_count, 3);
    assert_eq!(selected.rows.iter().map(|row| row.reference).collect::<Vec<_>>(), [Some(NodeId(1)), Some(NodeId(4))]);
    assert_eq!(selected.rows[0].slots, [Some(0), Some(2)]);
    assert_eq!(selected.remaining_keys, [*original.last().unwrap()]);
    let value = selected.to_value(&plan, &context).unwrap();
    assert_eq!(value.get("owner_key").and_then(Value::as_str), Some("element:0"));
}

#[test]
fn measured_grid_keeps_positions_with_a_conflicting_reading_order() {
    let projection = projection(r#"{"ref":"0","role":"list","children":[
        {"ref":"1","role":"button","children":[]},{"ref":"2","role":"button","children":[]},
        {"ref":"3","role":"button","children":[]},{"ref":"4","role":"button","children":[]},
        {"ref":"5","role":"staticText","children":[]}] }"#, 6);
    let geometry = Geometry::from_iter([
        (NodeId(1), Box { space: "window".to_owned(), x: 0.0, y: 0.0, width: 10.0, height: 10.0 }),
        (NodeId(2), Box { space: "window".to_owned(), x: 40.0, y: 0.0, width: 10.0, height: 10.0 }),
        (NodeId(3), Box { space: "window".to_owned(), x: 0.0, y: 30.0, width: 10.0, height: 10.0 }),
        (NodeId(4), Box { space: "window".to_owned(), x: 40.0, y: 30.0, width: 10.0, height: 10.0 }),
    ]);
    let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
    let mut plan = GeometricPlan::seed(&context, true).unwrap();
    let original = plan.block(plan.roots[0]).unwrap().children.clone();
    apply_patterns(&mut plan, &context).unwrap();
    assert!(pattern_issues(&plan, &context).is_empty());
    assert_eq!(plan.geometric_patterns[0].kind, "grid");
    assert_eq!(plan.geometric_patterns[0].rows[0].members, original[..2]);
    assert_eq!(plan.geometric_patterns[0].remaining_keys, original[4..]);
    let mut conflicting = GeometricPlan::seed(&context, true).unwrap();
    conflicting.set_relations(vec![Relation {
        source: NodeId(1), property: "native".to_owned(), kind: "flows_from".to_owned(),
        targets: vec![NodeId(2)], complete: true, confirmed: true,
    }]);
    apply_patterns(&mut conflicting, &context).unwrap();
    assert_eq!(conflicting.geometric_patterns[0].rows[0].members, plan.geometric_patterns[0].rows[0].members);
    assert_eq!(conflicting.block(conflicting.roots[0]).unwrap().children, plan.block(plan.roots[0]).unwrap().children);
}

#[test]
fn flat_logical_cells_keep_sparse_rows_and_leave_conflicting_extents_local() {
    let projection = projection(r#"{"ref":"0","role":"table","children":[
        {"ref":"9","role":"cell","rowRange":{"location":6,"length":1},"columnRange":{"location":2,"length":1},"children":[]},
        {"ref":"2","role":"cell","rowRange":{"location":0,"length":1},"columnRange":{"location":0,"length":1},"children":[]},
        {"ref":"3","role":"cell","rowRange":{"location":0,"length":1},"columnRange":{"location":2,"length":1},"children":[]},
        {"ref":"4","role":"cell","rowRange":{"location":1,"length":1},"columnRange":{"location":1,"length":1},"children":[]},
        {"ref":"5","role":"cell","rowRange":{"location":1,"length":1},"columnRange":{"location":1,"length":1},"children":[]},
        {"ref":"6","role":"cell","rowRange":{"location":2,"length":2},"columnRange":{"location":0,"length":1},"children":[]},
        {"ref":"7","role":"cell","rowRange":{"location":3,"length":1},"columnRange":{"location":0,"length":1},"children":[]},
        {"ref":"8","role":"cell","rowRange":{"location":6,"length":1},"columnRange":{"location":1,"length":1},"children":[]},
        {"ref":"1","role":"columnHeader","name":"Column header","children":[]},
        {"ref":"10","role":"cell","children":[]}]}"#, 11);
    let geometry = Geometry::new();
    let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
    let plan = GeometricPlan::build(&context, true).unwrap();
    assert!(pattern_issues(&plan, &context).is_empty());
    let pattern = plan.geometric_patterns.first().expect("table cell coordinates define records without geometry");
    assert_eq!(pattern.kind, "logical-cells");
    let ids = |keys: &[BlockId]| keys.iter().flat_map(|key| plan.block_sources(*key)).collect::<Vec<_>>();
    assert_eq!(ids(&pattern.rows[0].members), [NodeId(2), NodeId(3)]);
    assert_eq!(pattern.rows[0].slots, [Some(0), Some(2)]);
    assert_eq!(ids(&pattern.rows[1].members), [NodeId(8), NodeId(9)]);
    assert_eq!(pattern.rows[1].slots, [Some(1), Some(2)]);
    assert_eq!(ids(&pattern.remaining_keys), [NodeId(4), NodeId(5), NodeId(6), NodeId(7), NodeId(1), NodeId(10)]);
    let owner = plan.block(pattern.owner).unwrap();
    assert_eq!(plan.block(owner.children[0]).unwrap().primary_ref, Some(NodeId(1)));
    let records = plan.block(owner.children[1]).unwrap();
    assert_eq!(records.layout, "logical-records");
    assert!(records.primary_ref.is_none());
    assert_eq!(records.columns, ["Column 1", "Column 2", "Column 3"]);

    use crate::render::{atoms::{plan_atoms, AtomOptions}, geometric::{render_geometric, WriterOptions}};
    let atoms = plan_atoms(&projection, &AtomOptions::default()).unwrap();
    let rendered = render_geometric(&plan, &projection, &atoms, &WriterOptions::default(), &mut Default::default()).unwrap().section;
    assert_eq!(rendered.nodes.len(), 11);
    let content = rendered.text;
    assert!(content.find("Column header").unwrap() < content.find("Records:").unwrap(), "{content}");
    assert!(content.contains("Row 1: Column 1 = 2 cell") && content.contains("Column 3 = 3 cell"), "{content}");
    assert!(content.contains("Row 7: Column 2 = 8 cell") && content.contains("Column 3 = 9 cell"), "{content}");

    let mut conflicting = GeometricPlan::seed(&context, true).unwrap();
    let flows = |from, to| Relation {
        source: NodeId(from), property: "native".to_owned(), kind: "flows_to".to_owned(),
        targets: vec![NodeId(to)], complete: false, confirmed: true,
    };
    conflicting.set_relations(vec![flows(2, 8), flows(8, 3)]);
    apply_patterns(&mut conflicting, &context).unwrap();
    assert_eq!(conflicting.geometric_patterns[0].rows[0].members, pattern.rows[0].members);
    let delivered = render_geometric(&conflicting, &projection, &atoms, &WriterOptions::default(), &mut Default::default()).unwrap().section;
    assert_eq!(delivered.nodes.len(), 11);
    assert!(delivered.text.contains("Row 1, Column 1 = 2 cell") && delivered.text.contains("Row 1, Column 3 = 3 cell"), "{}", delivered.text);
    let unaffected = content.lines().find(|line| line.contains("Row 7:")).unwrap();
    let second_row = delivered.text.find(unaffected).unwrap();
    assert!(delivered.text.find("Row 1, Column 1").unwrap() < second_row);
    assert!(second_row < delivered.text.find("Row 1, Column 3").unwrap());
}

#[test]
fn merged_native_cell_keeps_one_primary_position_and_reported_extents() {
    let projection = projection(
        r#"{"ref":"0","role":"table","children":[
        {"ref":"1","role":"cell","rowRange":{"location":0,"length":2},"columnRange":{"location":0,"length":2},"children":[]},
        {"ref":"2","role":"cell","rowRange":{"location":0,"length":1},"columnRange":{"location":2,"length":1},"children":[]},
        {"ref":"3","role":"cell","rowRange":{"location":1,"length":1},"columnRange":{"location":2,"length":1},"children":[]}
    ]}"#,
        4,
    );
    let geometry = Geometry::new();
    let context = GeometricContext {
        projection: &projection,
        geometry: &geometry,
        facts: None,
        shapes: None,
    };
    let plan = GeometricPlan::build(&context, true).unwrap();
    let pattern = &plan.geometric_patterns[0];
    assert_eq!(pattern.rows.len(), 2);
    assert_eq!(pattern.rows.iter().flat_map(|r| &r.members).count(), 3);
    use crate::render::{
        atoms::{plan_atoms, AtomOptions},
        geometric::{render_geometric, WriterOptions},
    };
    let atoms = plan_atoms(&projection, &AtomOptions::default()).unwrap();
    let section = render_geometric(&plan, &projection, &atoms, &WriterOptions::default(), &mut Default::default())
        .unwrap()
        .section;
    assert!(section.text.contains("[rows 1–2] [columns 1–2]"), "{}", section.text);
    assert_eq!(section.nodes.len(), 4);
}

#[test]
fn two_measured_grids_preserve_the_unmeasured_sibling_between_them() {
    let children = (1..10)
        .map(|i| format!(r#"{{"ref":"{i}","role":"button","children":[]}}"#))
        .collect::<Vec<_>>()
        .join(",");
    let p = projection(&format!(r#"{{"ref":"0","role":"list","children":[{children}]}}"#), 10);
    let mut g = Geometry::new();
    for (base, top) in [(1, 0.), (6, 180.)] {
        for i in 0..4 {
            g.insert(
                NodeId(base + i),
                Box {
                    space: "w".into(),
                    x: 40. * (i % 2) as f64,
                    y: top + 30. * (i / 2) as f64,
                    width: 10.,
                    height: 10.,
                },
            );
        }
    }
    let cx = GeometricContext {
        projection: &p,
        geometry: &g,
        facts: None,
        shapes: None,
    };
    let plan = GeometricPlan::build(&cx, true).unwrap();
    let owner = plan.block(plan.roots[0]).unwrap();
    assert_eq!(owner.children.len(), 3);
    assert_eq!(plan.block(owner.children[1]).unwrap().primary_ref, Some(NodeId(5)));
    assert!(pattern_issues(&plan, &cx).is_empty());
    assert_eq!(plan.geometric_patterns[0].grid_segments.len(), 2);
}
