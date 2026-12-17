// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

#[test]
fn overlapping_collection_issues_cannot_prove_exact_cell_placement() {
    let (projection, facts) = fixture(false, 1, false, false, false);
    let issues = [
        ("error", vec!["nodes"], "logical table identity or source scope is unavailable"),
        ("unavailable", vec!["nodes"], "logical table identity or source scope is unavailable"),
        ("conflict", vec!["nodes"], "logical table identity or source scope is unavailable"),
        ("not_read", vec!["nodes"], "logical table identity or source scope is unavailable"),
        (
            "unavailable",
            vec!["nodes", "cell2", "structure", "row_index"],
            "a captured row has conflicting or unavailable cell structure",
        ),
    ];
    for (state, path, reason) in issues {
        let mut fields = facts.observation.as_map().unwrap().to_vec();
        let (_, issuer) = fields.iter_mut().find(|(key, _)| key == "issues").unwrap();
        *issuer = Value::Seq(vec![Value::Map(vec![
            ("state".to_owned(), Value::Text(state.to_owned())),
            ("path".to_owned(), Value::Seq(path.into_iter().map(|field| Value::Text(field.to_owned())).collect())),
        ])]);
        let candidate = FactSnapshot {
            observation: Value::Map(fields),
            facts: Value::Null,
            metadata: Value::Null,
            query: Value::Null,
        };
        let document = run(&projection, &candidate);
        assert!(document.tables.is_empty(), "{state} should block exact cell placement");
        assert_eq!(document.rejected.len(), 1);
        assert_eq!(document.rejected[0].reason, reason);
    }
}

#[test]
fn viewport_header_inference_distinguishes_unknown_and_declared_membership() {
    for (edge, typed_header) in [
        (None, true),
        (Some(r#"{"kind":"column_headers","targets":[],"evidence":"candidate"}"#), true),
        (Some(r#"{"kind":"column_headers","targets":[],"positions":[],"total":0,"evidence":"reported"}"#), false),
        (Some(r#"{"kind":"column_headers","targets":["other"],"positions":[0],"total":1,"evidence":"reported"}"#), false),
    ] {
        let (projection, mut facts, geometry) = viewport_fixture(false);
        let relations = facts.observation.get_mut("nodes").unwrap().get_mut("node1").unwrap().get_mut("relations").unwrap();
        let Value::Map(entries) = relations else { panic!("expected table relations") };
        entries.retain(|(key, _)| key != "column_headers");
        if let Some(edge) = edge { entries.push(("column_headers".into(), decode(edge))); }
        let table = &run_with_geometry(&projection, &facts, &geometry).tables[&NodeId(1)];
        assert_eq!(table.layout, "table", "ordinary sibling buttons cannot claim columns");
        for id in ["node2", "node4"] {
            *facts.observation.get_mut("nodes").unwrap().get_mut(id).unwrap().get_mut("role").unwrap()
                = Value::Text("column_header".into());
        }
        let table = &run_with_geometry(&projection, &facts, &geometry).tables[&NodeId(1)];
        assert_eq!(table.layout == "viewport-table", typed_header);
        if typed_header {
            let headers: Vec<_> = table.headings.iter().flatten().map(|h| (h.reference, h.label.as_str())).collect();
            assert_eq!(headers, [(NodeId(2), "Name"), (NodeId(4), "Size")]);
            let mut floating = geometry.clone();
            for id in [NodeId(2), NodeId(4)] { floating.get_mut(&id).unwrap().y = 51.; }
            assert_eq!(run_with_geometry(&projection, &facts, &floating).tables[&NodeId(1)].layout, "table");
            for id in ["node2", "node4"] {
                *facts.observation.get_mut("nodes").unwrap().get_mut(id).unwrap().get_mut("role").unwrap()
                    = Value::Text("text_field".into());
            }
            assert_eq!(run_with_geometry(&projection, &facts, &geometry).tables[&NodeId(1)].layout, "table");
        }
    }
}

#[test]
fn dense_enumeration_does_not_require_a_redundant_position_vector() {
    for (extra, complete) in [
        ("", true),
        (r#","inspected_count":1"#, true),
        (r#","inspected_count":2"#, false),
        (r#","offset":1"#, false),
        (r#","positions":[1]"#, false),
        (r#","positions":[]"#, false),
        (r#","unavailable_positions":[0]"#, false),
    ] {
        let (projection, mut facts) = fixture(false, 1, false, false, false);
        let rows = facts.observation.get_mut("nodes").unwrap().get_mut("table").unwrap();
        let children = rows.get_mut("relations").unwrap().get_mut("children").unwrap();
        *children = decode(&format!(
            r#"{{"kind":"children","targets":["row1"],"total":1,"evidence":"reported","enumeration":"enumerated"{extra}}}"#
        ));
        assert_eq!(run(&projection, &facts).tables.contains_key(&NodeId(0)), complete, "{extra}");
    }
}
