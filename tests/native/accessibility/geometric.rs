// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

const PROSE_AND_NAVIGATION: &str = r#"{"ref":"0","role":"window","children":[
    {"ref":"1","role":"webArea","children":[
        {"ref":"2","role":"group","children":[
            {"ref":"3","role":"heading","children":[]},
            {"ref":"4","role":"staticText","children":[]},
            {"ref":"5","role":"heading","children":[]},
            {"ref":"6","role":"paragraph","children":[]}
        ]}
    ]},
    {"ref":"7","role":"group","children":[{"ref":"8","role":"button","children":[]}]},
    {"ref":"9","role":"group","children":[
        {"ref":"10","role":"group","children":[
            {"ref":"11","role":"heading","children":[]}, {"ref":"12","role":"staticText","children":[]}
        ]},
        {"ref":"13","role":"group","children":[
            {"ref":"14","role":"heading","children":[]}, {"ref":"15","role":"staticText","children":[]}
        ]}
    ]}
]}"#;

#[test]
fn prose_scope_uses_original_ancestors_without_promoting_neighboring_controls() {
    let projection = projection(PROSE_AND_NAVIGATION, 16);
    let geometry = Geometry::default();
    let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
    let plan = GeometricPlan::seed(&context, true).unwrap();

    for reference in [4, 7, 1, 10, 6, 9, 8, 0, 15, 2, 7, 4] {
        let block = plan.source_block(NodeId(reference)).unwrap();
        assert_eq!(scopes::document_flow_scope(&plan, &context, block), matches!(reference, 1 | 2 | 4 | 6));
    }
}

#[test]
fn prose_scope_uses_the_current_block_source_and_does_not_share_across_captures() {
    let original = projection(PROSE_AND_NAVIGATION, 16);
    let geometry = Geometry::default();
    let context = GeometricContext { projection: &original, geometry: &geometry, facts: None, shapes: None };
    let mut plan = GeometricPlan::seed(&context, true).unwrap();
    let key = plan.source_block(NodeId(4)).unwrap();
    assert!(scopes::document_flow_scope(&plan, &context, key));
    plan.block_mut(key).unwrap().primary_ref = Some(NodeId(7));
    assert!(!scopes::document_flow_scope(&plan, &context, key));

    let block = plan.block_mut(key).unwrap();
    block.primary_ref = None;
    block.label_ref = None;
    block.source_refs = vec![NodeId(6)];
    assert!(scopes::document_flow_scope(&plan, &context, key));

    let changed_source = PROSE_AND_NAVIGATION.replace(
        r#"{"ref":"4","role":"staticText","children":[]}"#,
        r#"{"ref":"4","role":"button","children":[]}"#,
    );
    let changed = projection(&changed_source, 16);
    let changed_context = GeometricContext { projection: &changed, ..context };
    let changed_plan = GeometricPlan::seed(&changed_context, true).unwrap();
    let changed_key = changed_plan.source_block(NodeId(2)).unwrap();
    assert!(!scopes::document_flow_scope(&changed_plan, &changed_context, changed_key));
    assert!(scopes::document_flow_scope(&plan, &context, key));
}

#[test]
fn invalid_grid_row_recovers_the_dependent_grid_but_keeps_its_peer() {
    let projection = projection(
        r#"{"ref":"0","role":"window","children":[
          {"ref":"1","role":"table","children":[
            {"ref":"2","role":"button","children":[]},{"ref":"3","role":"button","children":[]},
            {"ref":"4","role":"button","children":[]},{"ref":"5","role":"button","children":[]}
          ]},{"ref":"6","role":"button","children":[]}
        ]}"#, 7,
    );
    let geometry = geometry(&[
        (2, 0., 0., 10., 10.), (3, 40., 0., 10., 10.),
        (4, 0., 30., 10., 10.), (5, 40., 30., 10., 10.),
    ]);
    let context = GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None };
    let mut plan = GeometricPlan::seed(&context, true).unwrap();
    patterns::apply_patterns(&mut plan, &context).unwrap();
    let peer = plan.source_block(NodeId(6));
    assert_eq!(plan.geometric_patterns[0].kind, "grid");
    // At final validation the partition no longer supports one generated
    // row. A row alone is not a closed recovery unit of the typed grid.
    std::sync::Arc::make_mut(&mut plan.native).parent_reports.insert(NodeId(2), ParentReport::Conflict);
    let plan = validation::finish(plan, &context).unwrap();
    assert!(plan.geometric_patterns.is_empty());
    assert_eq!(plan.source_block(NodeId(6)), peer);
    let table = plan.source_block(NodeId(1)).unwrap();
    assert_eq!(plan.block_sources(table), [1, 2, 3, 4, 5].map(NodeId));
    assert!(plan.decisions.iter().any(|decision| decision.starts_with("local-layout-fallback:1:")));
}
