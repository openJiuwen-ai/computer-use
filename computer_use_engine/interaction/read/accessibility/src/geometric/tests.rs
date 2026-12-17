// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use super::*;
use crate::{projection::ProjectionOptions, wire::decode_json};

fn projection(source: &str, count: usize) -> Projection {
    let aliases = (0..count).map(|id| (id.to_string(), NodeId(id))).collect();
    Projection::prepare(
        decode_json(source.as_bytes()).unwrap(),
        &aliases,
        ProjectionOptions::default(),
    )
    .unwrap()
}

fn geometry(boxes: &[(usize, f64, f64, f64, f64)]) -> Geometry {
    boxes
        .iter()
        .map(|&(id, x, y, width, height)| {
            (
                NodeId(id),
                Box {
                    space: "window".into(),
                    x,
                    y,
                    width,
                    height,
                },
            )
        })
        .collect()
}

include!(concat!(env!("CARGO_MANIFEST_DIR"), "/../../../../tests/native/accessibility/geometric.rs"));

#[test]
fn shallow_source_keeps_deep_heading_sections_on_an_sdk_worker_stack() {
    const HEADINGS: usize = 1_200;
    let mut children = (1..=HEADINGS).map(|level| format!(
        r#"{{"ref":"{level}","role":"heading","headingLevel":{level},"children":[]}}"#,
    )).collect::<Vec<_>>();
    children.push(format!(r#"{{"ref":"{}","role":"staticText","children":[]}}"#, HEADINGS + 1));
    let source = format!(r#"{{"ref":"0","role":"window","children":[{}]}}"#, children.join(","));
    let projection = projection(&source, HEADINGS + 2);
    let geometry = Geometry::default();
    let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, atoms: None };
    std::thread::scope(|scope| {
        std::thread::Builder::new().stack_size(512 * 1024).spawn_scoped(scope, || {
            let mut plan = GeometricPlan::seed(&context, true).unwrap();
            composition::group_heading_sections(&mut plan, &context, &HashMap::new()).unwrap();
            let mut current = plan.block(plan.roots[0]).unwrap().children[0];
            for level in 1..=HEADINGS {
                let section = plan.block(current).unwrap();
                assert_eq!(section.label_ref, Some(NodeId(level)));
                assert_eq!(section.children.len(), 2);
                current = section.children[1];
            }
            assert_eq!(plan.block(current).unwrap().primary_ref, Some(NodeId(HEADINGS + 1)));
            assert_eq!(plan.block_sources(plan.roots[0]), (0..HEADINGS + 2).map(NodeId).collect::<Vec<_>>());
        }).unwrap().join().unwrap();
    });
}

#[test]
fn adjacent_full_height_native_groups_are_named_as_panes() {
    let source = projection(
        r#"{"ref":"0","role":"window","children":[
          {"ref":"1","role":"group","children":[{"ref":"2","role":"button","name":"One","children":[]}]},
          {"ref":"3","role":"group","children":[{"ref":"4","role":"button","name":"Two","children":[]}]},
          {"ref":"5","role":"button","name":"Close","children":[]}
        ]}"#,
        6,
    );
    let mut frames = geometry(&[
        (0, 0.0, 0.0, 600.0, 500.0),
        (1, 0.0, 40.0, 200.0, 455.0),
        (2, 20.0, 100.0, 60.0, 25.0),
        (3, 210.0, 40.0, 390.0, 455.0),
        (4, 250.0, 100.0, 60.0, 25.0),
        (5, 20.0, 5.0, 25.0, 25.0),
    ]);
    let panes = |frames: &Geometry| {
        let context = GeometricContext { projection: &source, geometry: frames, facts: None, atoms: None };
        let plan = GeometricPlan::build(&context, true).unwrap();
        let native = |id| {
            let block = plan.block(plan.ref_locations[&NodeId(id)]).unwrap();
            (block.kind, block.position.clone())
        };
        assert_eq!(plan.target_refs, (0..6).map(NodeId).collect::<Vec<_>>());
        (native(1), native(3), native(5))
    };
    assert_eq!(
        panes(&frames),
        (("region", Some("left".to_owned())), ("region", Some("right".to_owned())), ("control", None))
    );
    // Overlapping groups do not establish disjoint panes.
    frames.get_mut(&NodeId(3)).unwrap().x = 180.0;
    assert_ne!(panes(&frames).0.0, "region");
    assert_ne!(panes(&frames).1.0, "region");
}

#[test]
fn native_panes_keep_independent_sources_across_recursive_region_layout() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
      {"ref":"1","role":"scrollArea","children":[]},
      {"ref":"2","role":"scrollArea","children":[]}
    ]}"#,
        3,
    );
    let geometry = geometry(&[
        (0, 0.0, 0.0, 350.0, 200.0),
        (1, 210.0, 5.0, 120.0, 160.0),
        (2, 10.0, 5.0, 120.0, 160.0),
    ]);
    let context = GeometricContext {
        projection: &projection,
        geometry: &geometry,
        facts: None,
        atoms: None,
    };
    let plan = GeometricPlan::build(&context, true).unwrap();
    let root = plan.block(plan.roots[0]).unwrap();
    let children = root
        .children
        .iter()
        .map(|&id| plan.block(id).unwrap())
        .collect::<Vec<_>>();
    assert_eq!(
        children
            .iter()
            .map(|child| child.position.as_deref())
            .collect::<Vec<_>>(),
        [Some("left"), Some("right")]
    );
    assert_eq!(plan.block_sources(root.children[0]), [NodeId(2)]);
    assert_eq!(plan.block_sources(root.children[1]), [NodeId(1)]);
    assert_eq!(plan.target_refs, [NodeId(0), NodeId(1), NodeId(2)]);
    assert_eq!(
        children.iter().map(|child| child.key.as_str()).collect::<Vec<_>>(),
        [
            "geometric-region:99dd21d723ec1ed876ff6686",
            "geometric-region:221f3c9e8048e6712f16cbd5",
        ]
    );
    assert_eq!(
        plan.decisions,
        ["geometric-source-order:element:0", "geometric-regions:element:0"]
    );
    let value = plan.to_value(&context).unwrap();
    assert_eq!(value.get("format_version").and_then(Value::as_str), Some("geometric-2"));
}

#[test]
fn unmeasured_unit_is_a_local_barrier() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
      {"ref":"1","role":"button","name":"Right","children":[]},
      {"ref":"2","role":"button","name":"Unknown","children":[]},
      {"ref":"3","role":"button","name":"Left","children":[]}
    ]}"#,
        4,
    );
    let geometry = geometry(&[(1, 95.0, 0.0, 20.0, 20.0), (3, 0.0, 0.0, 20.0, 20.0)]);
    let context = GeometricContext {
        projection: &projection,
        geometry: &geometry,
        facts: None,
        atoms: None,
    };
    let plan = GeometricPlan::build(&context, true).unwrap();
    let root = plan.block(plan.roots[0]).unwrap();
    let children = root
        .children
        .iter()
        .map(|&id| plan.block(id).unwrap().primary_ref.unwrap())
        .collect::<Vec<_>>();
    assert_eq!(children, [NodeId(1), NodeId(2), NodeId(3)]);
    assert!(!plan.same_region(&[NodeId(1), NodeId(3)]));
    assert!(plan.decisions.is_empty());
}

#[test]
fn coincident_control_keeps_independent_native_action_owners() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
      {"ref":"1","role":"group","actions":[{"name":"AXPress","kind":"invoke"}],"children":[
        {"ref":"2","role":"button","name":"Edit","actions":[{"name":"AXPress","kind":"invoke"}],"children":[]}
      ]}
    ]}"#,
        3,
    );
    let geometry = geometry(&[(1, 10.0, 15.0, 90.0, 28.0), (2, 10.0, 15.0, 90.0, 28.0)]);
    let context = GeometricContext {
        projection: &projection,
        geometry: &geometry,
        facts: None,
        atoms: None,
    };
    let plan = GeometricPlan::build(&context, true).unwrap();
    let window = plan.block(plan.roots[0]).unwrap();
    let compound = plan.block(window.children[0]).unwrap();
    assert_eq!(compound.layout, "compound-control");
    assert_eq!(compound.field_target_ref, Some(NodeId(2)));
    assert_eq!(compound.member_roles, [(NodeId(1), "content"), (NodeId(2), "control")]);
    assert_eq!(plan.block_sources(window.children[0]), [NodeId(2), NodeId(1)]);
    assert_ne!(plan.ref_locations[&NodeId(1)], plan.ref_locations[&NodeId(2)]);
}

#[test]
fn invalid_optional_layout_recovers_only_the_closed_original_subtree() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
      {"ref":"1","role":"group","children":[{"ref":"2","role":"staticText","children":[]}]},
      {"ref":"3","role":"button","children":[]}
    ]}"#,
        4,
    );
    let geometry = Geometry::new();
    let context = GeometricContext {
        projection: &projection,
        geometry: &geometry,
        facts: None,
        atoms: None,
    };
    let mut plan = GeometricPlan::seed(&context, true).unwrap();
    let owner = plan.source_block(NodeId(1)).unwrap();
    let stable_sibling = plan.source_block(NodeId(3)).unwrap();
    plan.block_mut(owner).unwrap().layout = "visual-row";
    let plan = validation::finish(plan, &context).unwrap();
    assert_eq!(plan.source_block(NodeId(3)), Some(stable_sibling));
    let recovered = plan.source_block(NodeId(1)).unwrap();
    assert_eq!(plan.block(recovered).unwrap().layout, "tree");
    assert_eq!(plan.block_sources(recovered), [NodeId(1), NodeId(2)]);
    assert_eq!(
        plan.decisions,
        ["local-layout-fallback:1: visual row lacks a common geometric band"]
    );
}

#[test]
fn alignment_and_column_refinement_keep_sparse_rows_and_original_members() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
      {"ref":"1","role":"button","children":[]},{"ref":"2","role":"button","children":[]},
      {"ref":"3","role":"button","children":[]},{"ref":"4","role":"button","children":[]},
      {"ref":"5","role":"button","children":[]}
    ]}"#,
        6,
    );
    let geometry = geometry(&[
        (1, 0.0, 0.0, 20.0, 20.0),
        (2, 80.0, 0.0, 20.0, 20.0),
        (3, 0.0, 40.0, 20.0, 20.0),
        (4, 80.0, 40.0, 20.0, 20.0),
        (5, 80.0, 80.0, 20.0, 20.0),
    ]);
    let context = GeometricContext {
        projection: &projection,
        geometry: &geometry,
        facts: None,
        atoms: None,
    };
    let plan = GeometricPlan::seed(&context, true).unwrap();
    let items = [5, 3, 4, 2, 1].map(|id| alignment::LayoutItem {
        key: plan.source_block(NodeId(id)).unwrap(),
        bounds: geometry[&NodeId(id)].clone(),
    });
    let alignment = alignment::analyze(&items).unwrap();
    let columns = columns::project_columns(&alignment).unwrap();
    assert_eq!(columns.alignments, ["left", "left"]);
    assert_eq!(
        columns.rows.iter().map(|row| row.slots.as_slice()).collect::<Vec<_>>(),
        [&[Some(0), Some(1)][..], &[Some(0), Some(1)][..], &[Some(1)][..]]
    );
    assert_eq!(
        synthetic_key("visual-row", "element:0", &["element:2", "element:5"]),
        "visual-row:091b7f1b7d6e01fa9d53c1c0"
    );
}

fn atom(role: &str, caption: Option<&str>) -> AtomLayoutEvidence {
    AtomLayoutEvidence {
        role_label: role.to_owned(),
        source_description: None,
        state_labels: Vec::new(),
        has_actions: false,
        actions_unavailable: false,
        declarations: false,
        partial: false,
        focused: false,
        slots: caption
            .map(|caption| AtomSlot {
                key: "name".into(),
                format: "text".into(),
                value: Value::Text(caption.into()),
                block: false,
                caption: true,
                protected: false,
                preview: false,
                label: None,
            })
            .into_iter()
            .collect(),
    }
}

#[test]
fn coincident_objects_keep_all_sources_without_inventing_columns() {
    let rect = Box {
        space: "s".into(),
        x: -32.,
        y: 5.,
        width: 20.,
        height: 20.,
    };
    let items: Vec<_> = (0..2048)
        .rev()
        .map(|i| alignment::LayoutItem {
            key: BlockId(i),
            bounds: rect.clone(),
        })
        .collect();
    let layout = alignment::analyze(&items).unwrap();
    assert!(layout.anchors.is_empty());
    assert!(layout
        .rows
        .iter()
        .enumerate()
        .all(|(i, row)| row.members == [BlockId(i)]));
    assert!(columns::project_columns(&layout).is_none());
}

#[test]
fn a_local_gutter_between_full_width_heading_and_footer_keeps_both_panels() {
    use alignment::LayoutItem;
    let items: Vec<_> = [
        (0., 0., 200.),
        (0., 13., 40.),
        (150., 13., 40.),
        (0., 26., 40.),
        (150., 26., 40.),
        (0., 39., 200.),
    ]
    .into_iter()
    .enumerate()
    .map(|(i, (x, y, width))| LayoutItem {
        key: BlockId(i),
        bounds: Box {
            space: "s".into(),
            x,
            y,
            width,
            height: 10.,
        },
    })
    .collect();
    let groups = [vec![BlockId(1), BlockId(3)], vec![BlockId(2), BlockId(4)]];
    let tree = partition::partition(&items, &groups, &[], None, &[]).unwrap();
    assert_eq!(tree.keys, [0, 1, 3, 2, 4, 5].map(BlockId));
    assert_eq!(tree.axis, Some(partition::Axis::Horizontal));
    assert_eq!(partition::leaf_memberships(&[tree]).unwrap().len(), 6);
}

#[test]
fn renamed_public_references_and_atom_text_keep_the_same_grid() {
    let mut views = Vec::new();
    for refs in [["root", "1", "2", "3", "4"], ["scope", "900", "foo", "08", "zero"]] {
        let names: Vec<_> = refs
            .iter()
            .enumerate()
            .map(|(i, &s)| (s.to_owned(), NodeId(i)))
            .collect();
        let nodes: Vec<_> = refs[1..]
            .iter()
            .map(|r| format!(r#"{{"ref":"{r}","role":"button","name":"{r}","children":[]}}"#))
            .collect();
        let input = format!(
            r#"{{"ref":"{}","role":"list","children":[{}]}}"#,
            refs[0],
            nodes.join(",")
        );
        let p = Projection::prepare(
            decode_json(input.as_bytes()).unwrap(),
            &names.into_iter().collect(),
            ProjectionOptions::default(),
        )
        .unwrap();
        let g = geometry(&[
            (1, 0., 0., 10., 10.),
            (2, 40., 0., 10., 10.),
            (3, 0., 30., 10., 10.),
            (4, 40., 30., 10., 10.),
        ]);
        let cx = GeometricContext {
            projection: &p,
            geometry: &g,
            facts: None,
            atoms: None,
        };
        let plan = GeometricPlan::build(&cx, true).unwrap();
        let grid = plan.geometric_patterns.iter().find(|p| p.kind == "grid").unwrap();
        views.push(
            grid.rows
                .iter()
                .map(|r| {
                    (
                        r.members
                            .iter()
                            .map(|k| plan.block(*k).unwrap().primary_ref.unwrap())
                            .collect::<Vec<_>>(),
                        r.slots.clone(),
                    )
                })
                .collect::<Vec<_>>(),
        );
    }
    assert_eq!(views[0], views[1]);
}

#[test]
fn declared_reading_direction_applies_to_numeric_controls() {
    let p = projection(
        r#"{"ref":"0","role":"window","writingDirection":"rtl","children":[
        {"ref":"1","role":"button","name":"1","children":[]},{"ref":"2","role":"button","name":"2","children":[]}]}"#,
        3,
    );
    let g = geometry(&[
        (0, 0., 0., 320., 140.),
        (1, 10., 10., 50., 20.),
        (2, 100., 10., 50., 20.),
    ]);
    let cx = GeometricContext {
        projection: &p,
        geometry: &g,
        atoms: None,
        facts: None,
    };
    let plan = GeometricPlan::build(&cx, true).unwrap();
    let root = plan.block(plan.roots[0]).unwrap();
    assert_eq!(plan.block_sources(root.children[0]), [NodeId(2), NodeId(1)]);
}

#[test]
fn similar_controls_only_share_a_line_with_spatial_evidence() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
          {"ref":"1","role":"button","name":"First","children":[]},
          {"ref":"2","role":"button","name":"Second","children":[]},
          {"ref":"3","role":"button","name":"Third","children":[]}
        ]}"#,
        4,
    );
    for (boxes, expected) in [
        (geometry(&[(1, 10.0, 10.0, 80.0, 20.0), (2, 10.0, 40.0, 80.0, 20.0), (3, 10.0, 70.0, 80.0, 20.0)]), "sequence"),
        (geometry(&[(1, 10.0, 10.0, 80.0, 20.0), (2, 110.0, 10.0, 80.0, 20.0), (3, 210.0, 10.0, 80.0, 20.0)]), "visual-row"),
        (Geometry::new(), "sequence"),
    ] {
        let context = GeometricContext { projection: &projection, geometry: &boxes, facts: None, atoms: None };
        let plan = GeometricPlan::build(&context, true).unwrap();
        let root = plan.block(plan.roots[0]).unwrap();
        if expected == "visual-row" {
            let [row] = root.children.as_slice() else { panic!("one horizontal row") };
            assert_eq!(plan.block(*row).unwrap().layout, expected);
            assert_eq!(plan.block_sources(*row), [NodeId(1), NodeId(2), NodeId(3)]);
        } else {
            assert_eq!(root.children.len(), 3);
            assert!(root.children.iter().all(|&id| plan.block(id).unwrap().layout == "tree"));
        }
    }
}

#[test]
fn ordered_ancestor_and_multiline_payload_do_not_block_local_rows() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
          {"ref":"1","role":"list","children":[
            {"ref":"2","role":"group","children":[
              {"ref":"3","role":"button","name":"First","children":[]},
              {"ref":"4","role":"button","name":"Second\nline","children":[]}
            ]}
          ]}
        ]}"#,
        5,
    );
    let boxes = geometry(&[
        (0, 0.0, 0.0, 350.0, 200.0), (1, 0.0, 0.0, 350.0, 200.0),
        (2, 10.0, 10.0, 210.0, 30.0),
        (3, 10.0, 10.0, 80.0, 30.0), (4, 110.0, 10.0, 80.0, 30.0),
    ]);
    let context = GeometricContext { projection: &projection, geometry: &boxes, facts: None, atoms: None };
    let mut plan = GeometricPlan::seed(&context, true).unwrap();
    rows::group_rows(&mut plan, &context).unwrap();
    let owner = plan.block(plan.source_block(NodeId(2)).unwrap()).unwrap();
    let row = plan.block(owner.children[0]).unwrap();
    assert_eq!(row.layout, "visual-row");
    assert_eq!(plan.block_sources(owner.children[0]), [NodeId(3), NodeId(4)]);
}

#[test]
fn mixed_direction_row_keeps_capture_order_without_losing_layout() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
          {"ref":"1","role":"button","name":"التالي","children":[]},
          {"ref":"2","role":"button","name":"Cancel","children":[]}
        ]}"#,
        3,
    );
    let boxes = geometry(&[
        (0, 0.0, 0.0, 350.0, 200.0),
        (1, 110.0, 10.0, 80.0, 30.0), (2, 10.0, 10.0, 80.0, 30.0),
    ]);
    let context = GeometricContext { projection: &projection, geometry: &boxes, facts: None, atoms: None };
    let plan = GeometricPlan::build(&context, true).unwrap();
    let root = plan.block(plan.roots[0]).unwrap();
    let [row] = root.children.as_slice() else { panic!("one visual row") };
    assert_eq!(plan.block(*row).unwrap().layout, "visual-row");
    assert_eq!(plan.block_sources(*row), [NodeId(1), NodeId(2)]);
}

#[test]
fn menu_owns_its_child_order_even_when_rectangles_suggest_reordering() {
    let projection = projection(
        r#"{"ref":"0","role":"menu","children":[
          {"ref":"1","role":"menuItem","name":"First","children":[]},
          {"ref":"2","role":"menuItem","name":"Second","children":[]}
        ]}"#,
        3,
    );
    let boxes = geometry(&[
        (0, 0.0, 0.0, 120.0, 120.0),
        (1, 10.0, 60.0, 100.0, 20.0), (2, 10.0, 10.0, 100.0, 20.0),
    ]);
    let context = GeometricContext { projection: &projection, geometry: &boxes, facts: None, atoms: None };
    let mut plan = GeometricPlan::seed(&context, true).unwrap();
    rows::order_regions(&mut plan, &context);
    assert_eq!(plan.block_sources(plan.roots[0]), [NodeId(0), NodeId(1), NodeId(2)]);
}

#[test]
fn overlapping_units_do_not_block_unrelated_spatial_segments() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
          {"ref":"1","role":"button","name":"First","children":[]},
          {"ref":"2","role":"button","name":"Second","children":[]},
          {"ref":"3","role":"button","name":"Third","children":[]},
          {"ref":"4","role":"button","name":"Fourth","children":[]}
        ]}"#,
        5,
    );
    let boxes = geometry(&[
        (0, 0.0, 0.0, 350.0, 300.0),
        (1, 10.0, 10.0, 80.0, 40.0), (2, 20.0, 30.0, 80.0, 40.0),
        (3, 10.0, 120.0, 80.0, 30.0), (4, 110.0, 120.0, 80.0, 30.0),
    ]);
    let context = GeometricContext { projection: &projection, geometry: &boxes, facts: None, atoms: None };
    let plan = GeometricPlan::seed(&context, true).unwrap();
    let scope = scopes::scope_plan(&plan, &context, plan.roots[0], None).unwrap();
    assert_eq!(scope.unplaced, [plan.source_block(NodeId(1)).unwrap(), plan.source_block(NodeId(2)).unwrap()]);
    assert_eq!(scope.segments, [vec![plan.source_block(NodeId(3)).unwrap(), plan.source_block(NodeId(4)).unwrap()]]);
}

#[test]
fn scope_reuses_only_unchanged_measurements() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
          {"ref":"1","role":"button","name":"One","children":[]},
          {"ref":"2","role":"button","name":"Two","children":[]}
        ]}"#,
        3,
    );
    let horizontal = geometry(&[
        (0, 0.0, 0.0, 350.0, 300.0),
        (1, 10.0, 10.0, 80.0, 30.0), (2, 110.0, 10.0, 80.0, 30.0),
    ]);
    let mut context = GeometricContext { projection: &projection, geometry: &horizontal, facts: None, atoms: None };
    let plan = GeometricPlan::seed(&context, true).unwrap();
    let root = plan.roots[0];
    let original = scopes::scope_plan(&plan, &context, root, None).unwrap();
    let repeated = scopes::scope_plan(&plan, &context, root, Some(&original)).unwrap();
    assert!(original.same_geometry(&repeated));
    assert_eq!(repeated.alignment().rows.len(), 1);

    let mut stacked = horizontal.clone();
    let second = stacked.get_mut(&NodeId(2)).unwrap();
    second.x = 10.0;
    second.y = 80.0;
    context.geometry = &stacked;
    let modified = scopes::scope_plan(&plan, &context, root, Some(&original)).unwrap();
    assert_eq!(original.source_order, modified.source_order);
    assert!(!original.same_geometry(&modified));
    assert_eq!(modified.alignment().rows.len(), 2);
}

#[test]
fn region_runs_check_all_ancestors_and_ignore_unassigned_sources() {
    use regions::{RegionMembership, RegionRun};

    let [a, b, c, unknown] = [NodeId(1), NodeId(2), NodeId(3), NodeId(4)];
    let mut regions = RegionMembership::default();
    regions.record(BlockId(0), HashMap::from([(a, 0), (b, 0), (c, 1)]));
    regions.record(BlockId(1), HashMap::from([(a, 0), (b, 1)]));
    let mut run = RegionRun::default();
    assert!(run.extend(&regions, &[a, unknown]));
    assert!(!run.extend(&regions, &[b]));
    run.clear();
    assert!(run.extend(&regions, &[c, unknown]));
    assert!(!run.extend(&regions, &[a]));
}

#[test]
fn scope_caption_index_skips_empty_reports_but_keeps_one_way_links() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
            {"ref":"1","role":"staticText","value":"Caption","children":[]},
            {"ref":"2","role":"button","name":"Open","children":[]}
        ]}"#, 3,
    );
    let boxes = geometry(&[
        (0, 0.0, 0.0, 250.0, 100.0), (1, 10.0, 10.0, 80.0, 30.0), (2, 110.0, 10.0, 80.0, 30.0),
    ]);
    let context = GeometricContext { projection: &projection, geometry: &boxes, facts: None, atoms: None };
    let mut plan = GeometricPlan::seed(&context, true).unwrap();
    let root = plan.roots[0];
    let owners = scopes::owners(&plan, &plan.block(root).unwrap().children);
    let report = |targets, complete| Relation {
        source: NodeId(2), property: "labelled_by".into(), kind: "labelled_by".into(),
        targets, complete, confirmed: true,
    };
    for complete in [false, true] {
        plan.set_relations(vec![report(vec![], true), report(vec![], false), report(vec![NodeId(1)], complete)]);
        assert_eq!(plan.relations.len(), 3);
        assert!(scopes::linked_members(&owners, &plan, &context));
        let scope = scopes::scope_plan(&plan, &context, root, None).unwrap();
        assert_eq!(scope.keep_together.len(), usize::from(complete));
        assert_eq!(plan.caption_relations().count(), 1);
    }
}

#[test]
fn uncertain_order_relation_preserves_independent_layout_segments() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
          {"ref":"1","role":"staticText","value":"External flow","children":[]},
          {"ref":"2","role":"button","name":"One","children":[]},
          {"ref":"3","role":"button","name":"Two","children":[]}
        ]}"#,
        4,
    );
    let boxes = geometry(&[
        (0, 0.0, 0.0, 350.0, 300.0), (1, 10.0, 10.0, 80.0, 30.0),
        (2, 10.0, 120.0, 80.0, 30.0), (3, 110.0, 120.0, 80.0, 30.0),
    ]);
    let context = GeometricContext { projection: &projection, geometry: &boxes, facts: None, atoms: None };
    let mut plan = GeometricPlan::seed(&context, true).unwrap();
    let neutral = scopes::scope_plan(&plan, &context, plan.roots[0], None).unwrap();
    plan.set_relations(vec![Relation {
        source: NodeId(1), property: "flow".into(), kind: "flows_to".into(),
        targets: vec![NodeId(99)], complete: false, confirmed: true,
    }]);
    let scope = scopes::scope_plan(&plan, &context, plan.roots[0], None).unwrap();
    assert_eq!(scope.unplaced, neutral.unplaced);
    assert_eq!(scope.segments, neutral.segments);
}

#[test]
fn repeated_top_and_left_anchors_preserve_grid_despite_bad_heights() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
            {"ref":"1","role":"button","name":"One","children":[]},
            {"ref":"2","role":"button","name":"Two","children":[]},
            {"ref":"3","role":"button","name":"Three","children":[]},
            {"ref":"4","role":"button","name":"Four","children":[]},
            {"ref":"5","role":"button","name":"Five","children":[]},
            {"ref":"6","role":"button","name":"Six","children":[]}
        ]}"#,
        7,
    );
    let boxes = geometry(&[
        (0, 0.0, 0.0, 400.0, 800.0),
        (1, 10.0, 10.0, 150.0, 125.0), (2, 180.0, 10.0, 150.0, 125.0),
        (3, 10.0, 74.0, 150.0, 189.0), (4, 180.0, 74.0, 150.0, 189.0),
        (5, 10.0, 138.0, 150.0, 253.0), (6, 180.0, 138.0, 150.0, 253.0),
    ]);
    let context = GeometricContext { projection: &projection, geometry: &boxes, facts: None, atoms: None };
    let plan = GeometricPlan::build(&context, true).unwrap();
    let root = plan.block(plan.roots[0]).unwrap();
    let [grid] = root.children.as_slice() else { panic!("one grid, decisions: {:?}", plan.decisions) };
    assert_eq!(plan.block(*grid).unwrap().layout, "visual-grid");
    assert_eq!(plan.block_sources(*grid), (1..=6).map(NodeId).collect::<Vec<_>>());
    assert_eq!(boxes[&NodeId(5)].height, 253.0);
}

#[test]
fn final_member_plans_keep_all_empty_and_named_controls_addressable() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
      {"ref":"1","role":"button","children":[]},{"ref":"2","role":"button","children":[]},
      {"ref":"3","role":"button","children":[]},
      {"ref":"4","role":"button","name":"One","children":[]},{"ref":"5","role":"button","name":"Two","children":[]},
      {"ref":"6","role":"button","name":"Three","children":[]}
    ]}"#,
        7,
    );
    let geometry = Geometry::new();
    let atoms = HashMap::from([
        (NodeId(0), atom("window", None)),
        (NodeId(1), atom("button", None)),
        (NodeId(2), atom("button", None)),
        (NodeId(3), atom("button", None)),
        (NodeId(4), atom("button", Some("One"))),
        (NodeId(5), atom("button", Some("Two"))),
        (NodeId(6), atom("button", Some("Three"))),
    ]);
    let context = GeometricContext {
        projection: &projection,
        geometry: &geometry,
        facts: None,
        atoms: Some(&atoms),
    };
    let plan = GeometricPlan::build(&context, true).unwrap();
    let children = &plan.block(plan.roots[0]).unwrap().children;
    assert_eq!(children.len(), 6);
    assert!(children.iter().all(|&id| plan.block(id).unwrap().layout == "tree"));
    assert_eq!(children.iter().flat_map(|&id| plan.block_sources(id)).collect::<Vec<_>>(),
        (1..=6).map(NodeId).collect::<Vec<_>>());
}

#[test]
fn wrapper_layout_does_not_depend_on_action_disclosure() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
      {"ref":"1","role":"group","name":"Wrapper","visualChainChild":"2","children":[
        {"ref":"2","role":"button","name":"Target","children":[]}]}
    ]}"#,
        3,
    );
    let geometry = Geometry::new();
    let mut atoms = HashMap::from([
        (NodeId(0), atom("window", None)),
        (NodeId(1), atom("group", Some("Wrapper"))),
        (NodeId(2), atom("button", Some("Target"))),
    ]);
    let make_plan = |atoms: &HashMap<NodeId, AtomLayoutEvidence>| {
        GeometricPlan::build(
            &GeometricContext {
                projection: &projection,
                geometry: &geometry,
                facts: None,
                atoms: Some(atoms),
            },
            true,
        )
        .unwrap()
    };
    for available in [true, false] {
        atoms.get_mut(&NodeId(2)).unwrap().has_actions = available;
        let plan = make_plan(&atoms);
        let root = plan.block(plan.roots[0]).unwrap();
        let wrapper = plan.source_block(NodeId(1)).unwrap();
        let target = plan.source_block(NodeId(2)).unwrap();
        assert_eq!(root.children, [target, wrapper]);
        assert_eq!(plan.block(wrapper).unwrap().layout, "source-only");
        assert_eq!(plan.block_sources(wrapper), [NodeId(1)]);
        assert_eq!(plan.block_sources(target), [NodeId(2)]);
    }
}

#[test]
fn local_row_path_keeps_cell_and_button_numbers_when_the_outer_table_is_unknown() {
    use crate::render::{atoms::{plan_atoms, AtomOptions}, geometric::{render_geometric, WriterOptions}};
    let p = projection(r#"{"ref":"0","role":"window","children":[
        {"ref":"1","role":"row","selected":true,"children":[
          {"ref":"2","role":"cell","name":"Discover","children":[
            {"ref":"3","role":"button","name":"Discover","children":[]}]}]}]}"#, 4);
    let geometry = Geometry::new();
    let atoms = plan_atoms(&p, &AtomOptions { compact: true, ..Default::default() }).unwrap();
    let evidence = atoms.layout_evidence();
    let context = GeometricContext { projection: &p, geometry: &geometry, facts: None, atoms: Some(&evidence) };
    for confirmed in [false, true] {
        let mut plan = GeometricPlan::seed(&context, true).unwrap();
        plan.relations = [1,2].into_iter().map(|id| Relation {
            source: NodeId(id), property: "children".into(), kind: "children".into(),
            targets: vec![NodeId(id+1)], complete: true, confirmed: id == 1 || confirmed,
        }).collect();
        terminal::plan_record_members(&mut plan, &context).unwrap();
        let rendered = render_geometric(&plan.freeze().unwrap(), &p, &atoms, &WriterOptions::default(), &mut Default::default()).unwrap().section;
        assert_eq!(rendered.nodes.len(), 4);
        let lines: Vec<_> = rendered.text.lines().collect();
        assert!(lines.iter().any(|line| line.starts_with("\t1 row")), "{}", rendered.text);
        assert!(lines.iter().any(|line| line.starts_with("\t\t2 cell Discover")));
        assert!(lines.iter().any(|line| line.starts_with("\t\t\t3 button")));
        assert!(!rendered.text.contains(" > "));
        assert!(rendered.nodes.iter().find(|n| n.reference == "3").unwrap().content.contains("Discover"));
    }
}

#[test]
fn lone_zero_width_text_keeps_its_reference_and_mixed_content_stays_literal() {
    use crate::{content::readable, sharing::SharingPlan, render::{
        atoms::{plan_atoms, AtomOptions}, geometric::{render_geometric, WriterOptions},
    }};
    let p = projection(r#"{"ref":"0","role":"window","children":[
       {"ref":"1","role":"group","name":"Folder","children":[
          {"ref":"2","role":"staticText","value":"\u200b","children":[]},
          {"ref":"3","role":"staticText","value":"a\u200bb","children":[]}]}]}"#, 4);
    let geometry = Geometry::new();
    let atoms = plan_atoms(&p, &AtomOptions { compact: true, ..Default::default() }).unwrap();
    let context = GeometricContext { projection: &p, geometry: &geometry, facts: None, atoms: None };
    let plan = GeometricPlan::seed(&context, true).unwrap().freeze().unwrap();
    let styles = readable::plan(&p, &plan, &atoms, &SharingPlan::default()).unwrap();
    let options = WriterOptions::from_plans(&plan, &atoms, None, None, Some(&styles), None).unwrap();
    let rendered = render_geometric(&plan, &p, &atoms, &options, &mut Default::default()).unwrap().section;
    assert!(rendered.text.lines().any(|l| l.contains("Folder") && l.contains("[2 static text Value: U+200B]")), "{}", rendered.text);
    assert!(rendered.text.contains("a\u{200b}b"));
    assert!(rendered.nodes.iter().find(|n| n.reference == "2").unwrap().content.contains('\u{200b}'));
}

#[test]
fn visual_span_survives_translation_and_scale_with_one_original_member() {
    let measured = [
        (0., 0., 28.),
        (48., 0., 28.),
        (0., 32., 28.),
        (48., 32., 28.),
        (0., 64., 76.),
    ];
    for (scale, dx, dy) in [(1., 0., 0.), (0.125, -1400., 33.), (8., 120., -520.)] {
        let mut items: Vec<_> = measured
            .iter()
            .enumerate()
            .map(|(i, &(x, y, w))| alignment::LayoutItem {
                key: BlockId(i),
                bounds: Box {
                    space: "s".into(),
                    x: dx + x * scale,
                    y: dy + y * scale,
                    width: w * scale,
                    height: 16. * scale,
                },
            })
            .collect();
        items.reverse();
        let aligned = alignment::analyze(&items).unwrap();
        let grid = columns::project_columns(&aligned).unwrap();
        assert_eq!(grid.rows[2].members, [BlockId(4)]);
        assert_eq!(
            grid.rows[2].spans,
            [columns::ColumnSpan {
                member: 0,
                first: 0,
                last: 1
            }]
        );
        assert_eq!(grid.rows.iter().flat_map(|r| &r.members).count(), 5);
    }
}
