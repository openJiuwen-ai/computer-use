// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use std::collections::HashSet;

use super::super::compact::ViewportNote;
use super::super::diff::{Change, DeltaPlan, Mode, Reason, TreeDelta, ViewportChange};
use super::super::geometry::ViewportKind;
use super::super::value::Value;
use super::details::{detail_slice, element_details, DetailSource};
use super::text::{float, json, JsonFormat};
use super::*;

#[test]
fn formats_compact_fields_and_python_lines() {
    assert_eq!(indent("a\r\nb\u{85}\u{2028}z\u{1d}", 2), "\t\ta\n\t\tb\n\t\t\n\t\tz");
    assert_eq!(indent("\n\n", 1), "\t\n\t");
    assert_eq!(field("价格😀"), "价格😀");
    assert_eq!(field("x (partial:y"), "\"x (partial:y\"");
    assert_eq!(field("a\u{85}b"), "\"a\\u0085b\"");
    assert_eq!(field("\u{feff}x"), "\"\u{feff}x\"");
    assert_eq!(detail_slice("中😀a\r\n", 1, 2), Some(("😀a", 3, 5)));
}

#[test]
fn incremental_viewport_notes_follow_their_rendered_root_and_keep_other_suffixes() {
    let original = |reference: &str, outside: &str| ViewportNote {
        owner: reference.to_owned(), kind: ViewportKind::ScrollArea, outside: outside.to_owned(),
        intersecting_edge: String::new(), unknown: String::new(), page_text: String::new(),
    };
    let note = original("1", "2");
    let other = original("4", "5");
    let mut delta = TreeDelta::default();
    delta.viewport_notes.insert("1".to_owned(), vec![ViewportChange::Updated(note.clone())]);
    delta.viewport_notes.insert("4".to_owned(), vec![ViewportChange::Updated(other.clone())]);
    let plan = DeltaPlan {
        mode: Mode::Diff,
        trees: vec![Some(delta)],
        not_observed: HashSet::new(),
        retained: HashSet::new(),
        reason: Reason::ComparedNativeScopes,
    };

    let mut snapshot = RenderedSnapshot::default();
    let context = Value::Seq(vec![Value::Seq(vec![Value::text("0".to_owned()), Value::text("related".to_owned())])]);
    fallback::append_scoped(&mut snapshot.parts, RenderedSection {
        text: format!("1 scroll area\n{}", note.text()),
        viewport_root: Some(("1".to_owned(), 0)),
        ..Default::default()
    }, Some(&context), None).unwrap();
    fallback::append_scoped(&mut snapshot.parts, RenderedSection {
        text: "4 native element\nFallback coverage".to_owned(),
        suffix: "Fallback coverage".to_owned(),
        refresh: true,
        ..Default::default()
    }, None, Some(&context)).unwrap();

    let (result, refreshed) = tree_part(&snapshot, 1, false, Some(&plan), 0);
    assert!(refreshed);
    assert_eq!(result.lines().find(|line| line.ends_with(&note.text())), Some(format!("\t\t{}", note.text()).as_str()), "{result:?}");
    assert!(!result.contains(&other.text()));
    assert!(result.contains("\n\tFallback coverage"));
}

#[test]
fn preserves_full_and_incremental_rendering_boundaries() {
    let snapshot = RenderedSnapshot {
        parts: vec![
            RenderedPart::Section(RenderedSection {
                text: "Window\n0 pane\n1 first\n2 second\n3 third".to_owned(),
                prefix: "Window".to_owned(),
                nodes: vec![
                    RenderedNode {
                        reference: "0".to_owned(),
                        text: "0 pane\noptional annotation".to_owned(),
                        hints: vec!["\tOmitted: 9 chars".to_owned()],
                        ..RenderedNode::default()
                    },
                    RenderedNode {
                        reference: "1".to_owned(),
                        text: "1 first".to_owned(),
                        layout: vec![("key".to_owned(), "Group".to_owned())],
                        ..RenderedNode::default()
                    },
                    RenderedNode {
                        reference: "2".to_owned(),
                        text: "2 second".to_owned(),
                        layout: vec![("key".to_owned(), "Group".to_owned())],
                        ..RenderedNode::default()
                    },
                ],
                ..RenderedSection::default()
            }),
            RenderedPart::Text("\n\n".to_owned()),
            RenderedPart::Text("Observation note".to_owned()),
        ],
        model_notes: Default::default(),
        details: "entire detail".to_owned(),
        detail_supplement: Some("detail supplement".to_owned()),
        content_directory: Some(("Directory".to_owned(), "Payload".to_owned())),
    };
    assert_eq!(
        tree_part(&snapshot, 0, false, None, 0).0,
        "Window\n0 pane\n1 first\n2 second\n3 third\n\nObservation note"
    );
    assert_eq!(tree_part(&snapshot, 1, true, None, 1).0, "\tdetail supplement");

    let delta = TreeDelta::new(
        vec![("1".to_owned(), Change::Modified), ("2".to_owned(), Change::Added)],
        vec!["7".to_owned(), "8".to_owned(), "9".to_owned()],
        HashSet::from(["0".to_owned()]),
        HashSet::new(),
    );
    let plan = DeltaPlan {
        mode: Mode::Diff,
        trees: vec![Some(delta), None],
        not_observed: HashSet::from(["8".to_owned()]),
        retained: HashSet::from(["9".to_owned()]),
        reason: Reason::ComparedNativeScopes,
    };
    assert_eq!(
        tree_part(&snapshot, 0, false, Some(&plan), 0).0,
        concat!(
            "Window\nNo longer individually displayed: 9\nRemoved element IDs: 7\nNot observed in this read: 8\n",
            " 0 pane\nElement 0: Omitted: 9 chars\nGroup\n~1 first\n+2 second\n\nObservation note",
        )
    );
    assert_eq!(tree_part(&snapshot, 1, true, Some(&plan), 1).0, "Full tree for this scope:\n\tdetail supplement");
}

include!(concat!(env!("CARGO_MANIFEST_DIR"), "/../../../../tests/native/accessibility/render.rs"));

fn v(value: &str) -> Value {
    Value::text(value.to_owned())
}

fn map(items: &[(&str, Value)]) -> Value {
    Value::Map(
        items
            .iter()
            .map(|(key, value)| ((*key).to_owned(), value.clone()))
            .collect(),
    )
}

#[test]
fn captured_element_retains_uncollected_targets_and_issue_ordinals() {
    let facts = map(&[
        ("observed", map(&[])),
        (
            "nodes",
            Value::Seq(vec![map(&[
                ("node", v("original")),
                ("values", map(&[("name", v("名称")), ("role", v("button"))])),
                ("fieldStatus", map(&[("name", v("retained"))])),
                ("fieldPaths", map(&[
                    ("name", Value::Seq(vec![v("name")])), ("role", Value::Seq(vec![v("role")])),
                ])),
                ("actions", Value::Seq(Vec::new())),
                ("observed", Value::Bool(false)),
            ])]),
        ),
        (
            "relations",
            Value::Seq(vec![map(&[
                ("source", v("original")),
                ("property", v("AXChildren")),
                ("recordKey", v("edge")),
                ("targets", Value::Seq(vec![v("uncollected"), v("original")])),
                ("kind", v("children")),
            ])]),
        ),
    ]);
    let issues = [
        map(&[
            ("path", Value::Seq(vec![v("nodes"), v("elsewhere")])),
            ("state", v("partial")),
        ]),
        map(&[
            ("path", Value::Seq(vec![v("nodes"), v("original")])),
            ("state", v("partial")),
        ]),
        map(&[
            ("path", Value::Seq(vec![v("roots")])),
            ("state", v("unavailable")),
            ("detail", v("old\u{85}new")),
        ]),
    ];
    let source = DetailSource::new("test", "s", "i", &[], &facts, &issues, [("5", "original")]).unwrap();
    assert_eq!(
        element_details("5", &[source]).unwrap(),
        concat!(
            "Captured element 5:\n\n",
            "Source: {\"backend\":\"test\",\"session\":\"s\",\"observation\":\"i\",\"node\":\"original\",\"scope\":[],\"observed\":{}}\n",
            "Collection: referenced element was not expanded; retained boundary facts follow.\n",
            "5 native element\n\t\"role\": \"button\"\n\t\"name\": \"名称\"\n\t\"name\" status: \"retained\"\n",
            "\tNative actions: []\n\tRelation \"AXChildren\": {\"recordKey\":\"edge\",\"kind\":\"children\",\"targets\":[{\"native\":\"uncollected\",\"ref\":null},\"5\"]}\n",
            "Native read issues {\"session\":\"s\",\"observation\":\"i\"}:\n",
            "\t{\"index\":1,\"ref\":\"5\",\"issue\":{\"path\":[\"nodes\",\"original\"],\"state\":\"partial\",\"detail\":null,\"continuation\":null,\"alternatives\":[]}}\n",
            "\t{\"index\":2,\"ref\":null,\"issue\":{\"path\":[\"roots\"],\"state\":\"unavailable\",\"detail\":\"old\\u0085new\",\"continuation\":null,\"alternatives\":[]}}",
        )
    );
}

#[test]
fn diagnostic_and_literal_values_keep_their_distinct_number_and_key_rules() {
    let value = map(&[
        ("10", Value::Float(-0.0)),
        ("a", v("\u{7f}")),
        ("2", Value::Float(1e-5)),
    ]);
    assert_eq!(
        json(&value, JsonFormat::Literal).unwrap(),
        r#"{"10":-0.0,"a":"\u007f","2":1e-05}"#
    );
    assert_eq!(
        json(&value, JsonFormat::Diagnostic).unwrap(),
        "{\"2\":0.00001,\"10\":0,\"a\":\"\u{7f}\"}"
    );
    assert_eq!(float(1e16, JsonFormat::Literal), "1e+16");
    assert_eq!(float(1e16, JsonFormat::Diagnostic), "10000000000000000");
    assert_eq!(float(1e-4, JsonFormat::Literal), "0.0001");
    assert_eq!(float(5e-324, JsonFormat::Literal), "5e-324");
}

#[test]
fn projected_lines_preserve_value_paragraphs_focus_and_action_uncertainty() {
    use std::collections::HashMap;

    use super::super::numbering::NodeId;
    use super::super::projection::{Projection, ProjectionOptions};
    use super::lines::{render_projection, LineOptions};

    let tree = map(&[
        ("ref", v("0")),
        ("role", v("window")),
        ("name", v("Demo")),
        (
            "children",
            Value::Seq(vec![
                map(&[
                    ("ref", v("1")),
                    ("role", v("textField")),
                    ("name", v("名称")),
                    ("value", v("a\r\nb")),
                    ("focused", Value::Bool(false)),
                    (
                        "selectionRange",
                        map(&[("location", Value::Int(0)), ("length", Value::Int(1))]),
                    ),
                    (
                        "capabilities",
                        map(&[
                            ("click", v("available")),
                            ("focus", v("available")),
                            ("typeText", v("available")),
                            ("replaceText", v("available")),
                        ]),
                    ),
                    ("children", Value::Seq(vec![])),
                ]),
                map(&[
                    ("ref", v("2")),
                    ("role", v("button")),
                    ("name", v("OK")),
                    ("enabled", Value::Bool(false)),
                    (
                        "capabilities",
                        map(&[
                            ("click", v("unknown")),
                            ("focus", v("unknown")),
                            ("typeText", v("unavailable")),
                            ("replaceText", v("unavailable")),
                        ]),
                    ),
                    ("children", Value::Seq(vec![])),
                ]),
            ]),
        ),
    ]);
    let ids = HashMap::from([
        ("0".to_owned(), NodeId(0)),
        ("1".to_owned(), NodeId(1)),
        ("2".to_owned(), NodeId(2)),
    ]);
    let projection = Projection::prepare(tree, &ids, ProjectionOptions::default()).unwrap();
    let options = LineOptions {
        app: Some("Test"),
        focused: Some("1"),
        compact: true,
        ..LineOptions::default()
    };
    let render = render_projection(&projection, &options, &mut Default::default()).unwrap();
    assert_eq!(
        render.section.text,
        concat!(
            "Window: \"Demo\", App: Test.\n",
            "Tree: full (current UI only)\n",
            "0 window Demo\n",
            "\t1 text field (text-input, focused) 名称, Focus flag: false, Selection: 0:1, Enabled: ?\n",
            "\t\tValue:\n",
            "\t\t| a\n",
            "\t\t| b\n",
            "\t2 button (reported disabled) OK, Click: deferred\n",
            "\nReported focus: 1 text field 名称; text selection: 1 UTF-16 units at offset 0",
        )
    );
    assert_eq!(
        render.section.nodes[1].content,
        "\t1 text field 名称, Focus flag: false, Selection: 0:1, Enabled: ?"
    );
}

#[test]
fn geometric_row_preserves_independent_target_and_region_context() {
    use std::collections::HashMap;

    use super::super::geometric::{Block, GeometricContext, GeometricPlan};
    use super::super::numbering::NodeId;
    use super::super::projection::{Projection, ProjectionOptions};
    use super::atoms::{plan_atoms, AtomOptions};
    use super::geometric::{render_geometric, WriterOptions};

    let leaf = |reference, name| {
        map(&[
            ("ref", v(reference)),
            ("role", v("button")),
            ("name", v(name)),
            ("children", Value::Seq(vec![])),
        ])
    };
    let tree = map(&[
        ("ref", v("0")),
        ("role", v("window")),
        ("name", v("Demo")),
        (
            "children",
            Value::Seq(vec![map(&[
                ("ref", v("1")),
                ("role", v("toolbar")),
                ("name", v("Tools")),
                ("children", Value::Seq(vec![leaf("2", "Open"), leaf("3", "保存")])),
            ])]),
        ),
    ]);
    let ids = HashMap::from([
        ("0".to_owned(), NodeId(0)),
        ("1".to_owned(), NodeId(1)),
        ("2".to_owned(), NodeId(2)),
        ("3".to_owned(), NodeId(3)),
    ]);
    let projection = Projection::prepare(tree, &ids, ProjectionOptions::default()).unwrap();
    let atoms = plan_atoms(
        &projection,
        &AtomOptions {
            compact: true,
            ..AtomOptions::default()
        },
    )
    .unwrap();
    let geometry = HashMap::new();
    let evidence = crate::geometric::layout_inputs(&projection);
    let context = GeometricContext {
        projection: &projection,
        geometry: &geometry,
        facts: None,
        shapes: Some(&evidence),
    };
    let mut plan = GeometricPlan::seed(&context, true).unwrap();
    let toolbar = plan.source_block(NodeId(1)).unwrap();
    let children = plan.block(toolbar).unwrap().children.clone();
    let mut row = Block::new("row:fixture".to_owned(), "row", None, children);
    row.layout = "visual-row";
    row.origin = "visual";
    let row = plan.insert(row);
    plan.block_mut(toolbar).unwrap().children = vec![row];
    let plan = plan.freeze().unwrap();
    let options = WriterOptions::from_plans(&plan, &atoms, None, None, None, None).unwrap();
    let rendered = render_geometric(&plan, &projection, &atoms, &options, &mut Default::default()).unwrap().section;
    assert_eq!(
        rendered.text,
        "0 window Demo\n\tToolbar: 1 toolbar Tools\n\t\t2 button Open, Enabled: ? | 3 button 保存, Enabled: ?"
    );
    assert_eq!(rendered.nodes[3].text, "\t\t3 button 保存, Enabled: ?");
    assert_eq!(rendered.nodes[3].parent.as_deref(), Some("1"));
    assert_eq!(
        rendered.nodes[3].layout,
        vec![("element:1".to_owned(), "\tToolbar: 1 toolbar Tools".to_owned())]
    );
}

#[test]
fn geometric_writer_compacts_offscreen_indexed_leaves_with_no_other_payload() {
    use super::super::{geometric::{GeometricContext, GeometricPlan}, numbering::NodeId, projection::Projection};
    use super::atoms::{plan_atoms, AtomOptions};
    use super::geometric::{render_geometric, WriterOptions};

    let children = (2..=11).map(|id| {
        let mut node = vec![
            ("ref".to_owned(), v(&id.to_string())),
            ("role".to_owned(), v(if id <= 5 { "group" } else { "list" })),
            ("enabled".to_owned(), Value::Bool(false)),
            ("index".to_owned(), Value::Int(id + 2)),
            ("children".to_owned(), Value::Seq(vec![])),
        ];
        if id <= 5 {
            node.push(("actionsUnavailable".to_owned(), Value::Bool(true)));
        } else {
            node.push(("actions".to_owned(), Value::Seq(vec![map(&[
                ("name", v("Scroll to visible")), ("kind", v("scroll_into_view")),
            ])])));
        }
        if id == 5 {
            node.push(("name".to_owned(), v("Loaded card")));
        }
        Value::Map(node)
    }).collect();
    let root = map(&[("ref", v("0")), ("role", v("window")), ("children", Value::Seq(vec![map(&[
        ("ref", v("1")), ("role", v("list")), ("children", Value::Seq(children)),
    ])]))]);
    let ids = (0..=11).map(|id| (id.to_string(), NodeId(id))).collect();
    let projection = Projection::prepare(root, &ids, Default::default()).unwrap();
    let atoms = plan_atoms(&projection, &AtomOptions { compact: true, captured_details: true, ..Default::default() }).unwrap();
    let geometry = Default::default();
    let plan = GeometricPlan::seed(&GeometricContext { projection: &projection, geometry: &geometry, facts: None, shapes: None }, true).unwrap().freeze().unwrap();
    let outside = (2..=10).map(NodeId).collect();
    let mut options = WriterOptions::from_plans(&plan, &atoms, None, None, None, None).unwrap();
    options.outside_viewport = Some(&outside);
    let rendered = render_geometric(&plan, &projection, &atoms, &options, &mut Default::default()).unwrap().section;
    let text = &rendered.text;
    assert!(text.lines().any(|line| line.contains("2–4; Indices (0-based) 4–6") && line.contains("Action list: incomplete")), "{text}");
    assert!(text.lines().any(|line| line.contains("6–10; Indices (0-based) 8–12") && line.ends_with("Scroll into view reported")), "{text}");
    assert!(text.lines().any(|line| line.trim_start().starts_with("5 ") && line.contains("Loaded card")), "{text}");
    assert!(text.lines().any(|line| line.trim_start().starts_with("11 ") && line.contains("Index (0-based): 13")), "{text}");
    assert_eq!(rendered.nodes.len(), 12);
    assert!(rendered.nodes.iter().find(|node| node.reference == "3").unwrap().text.contains("Index (0-based): 5"));
}

#[test]
fn geometric_writer_shares_unavailable_actions_without_changing_individual_facts() {
    use super::super::{
        geometric::{GeometricContext, GeometricPlan},
        numbering::NodeId,
        projection::Projection,
    };
    use super::atoms::{plan_atoms, AtomOptions};
    use super::geometric::{render_geometric, WriterOptions};

    let child = |reference: &str, unavailable: bool| {
        map(&[
            ("ref", v(reference)), ("role", v("group")), ("index", Value::Int(reference.parse().unwrap())),
            ("actionsUnavailable", Value::Bool(unavailable)), ("children", Value::Seq(vec![])),
        ])
    };
    let root = map(&[("ref", v("0")), ("role", v("window")), ("children", Value::Seq(vec![
        child("1", true), child("2", true), child("3", true), child("4", false), child("5", true),
    ]))]);
    let ids = (0..=5).map(|id| (id.to_string(), NodeId(id))).collect();
    let projection = Projection::prepare(root, &ids, Default::default()).unwrap();
    let atoms = plan_atoms(&projection, &AtomOptions { compact: true, ..Default::default() }).unwrap();
    let geometry = Default::default();
    let plan = GeometricPlan::seed(&GeometricContext {
        projection: &projection, geometry: &geometry, facts: None, shapes: None,
    }, true).unwrap().freeze().unwrap();
    let options = WriterOptions::from_plans(&plan, &atoms, None, None, None, None).unwrap();
    let section = render_geometric(&plan, &projection, &atoms, &options, &mut Default::default()).unwrap().section;

    assert!(section.text.contains("Action list [elements 1–3, 5]: incomplete"), "{}", section.text);
    assert!(!section.text.contains("Action list: incomplete"));
    assert_eq!(section.nodes.len(), 6);
    for node in section.nodes.iter().filter(|node| node.reference != "0") {
        assert_eq!(node.content.contains("Action list: incomplete"), node.reference != "4");
    }
}

#[test]
fn atom_finalization_uses_complete_captions_for_same_url_peers() {
    use std::collections::{HashMap, HashSet};

    use super::super::facts::FactSnapshot;
    use super::super::numbering::NodeId;
    use super::super::projection::{CompressionEvidence, FactKey, Projection, ProjectionOptions};
    use super::atoms::{finalize_atoms, AtomFinalizeOptions, AtomOptions};

    let url = "https://example.test/destination";
    let link = |reference| {
        map(&[
            ("ref", v(reference)),
            ("role", v("link")),
            ("name", v("Caption")),
            ("url", v(url)),
            ("children", Value::Seq(vec![])),
        ])
    };
    let tree = map(&[
        ("ref", v("0")),
        ("role", v("window")),
        ("children", Value::Seq(vec![link("1"), link("2")])),
    ]);
    let aliases = HashMap::from([
        ("0".to_owned(), NodeId(0)),
        ("1".to_owned(), NodeId(1)),
        ("2".to_owned(), NodeId(2)),
    ]);
    let projection = Projection::prepare(tree, &aliases, ProjectionOptions::default()).unwrap();
    let evidence = CompressionEvidence {
        complete_text: HashSet::from([
            FactKey {
                source: NodeId(1),
                attribute: "name".to_owned(),
            },
            FactKey {
                source: NodeId(2),
                attribute: "name".to_owned(),
            },
        ]),
        ..CompressionEvidence::default()
    };
    let tokens = ["window".to_owned(), "first".to_owned(), "second".to_owned()];
    let original = map(&[
        ("session", v("session")),
        ("id", v("observation")),
        (
            "nodes",
            map(&[
                ("window", map(&[])),
                ("first", map(&[("url", v(url))])),
                ("second", map(&[("url", v(url))])),
            ]),
        ),
    ]);
    let row = |reference, token| {
        map(&[
            ("ref", v(reference)),
            ("key", v("url")),
            (
                "value",
                map(&[
                    ("field", v("url")),
                    ("node", v(token)),
                    ("path", Value::Seq(vec![v("url")])),
                    ("normalized", v(url)),
                ]),
            ),
        ])
    };
    let semantic = map(&[
        (
            "refs",
            map(&[("0", v("window")), ("1", v("first")), ("2", v("second"))]),
        ),
        ("fields", Value::Seq(vec![row("1", "first"), row("2", "second")])),
    ]);
    let mut snapshot = FactSnapshot {
        observation: original,
        facts: map(&[("nodes", Value::Seq(vec![]))]),
        metadata: Value::Null,
        query: Value::Null,
    };

    for conflicting in [false, true] {
        if conflicting {
            let Value::Map(fields) = &mut snapshot.observation else {
                unreachable!()
            };
            fields.push((
                "issues".to_owned(),
                Value::Seq(vec![map(&[
                    ("state", v("unavailable")),
                    ("path", Value::Seq(vec![v("nodes"), v("second"), v("url")])),
                ])]),
            ));
        }
        let options = AtomFinalizeOptions {
            compact: true,
            snapshot: Some(&snapshot),
            semantic: Some(&semantic),
            evidence: Some(&evidence),
            tokens: &tokens,
            ..AtomFinalizeOptions::default()
        };
        let config = AtomOptions { compact: true, ..Default::default() };
        let mut budget = Default::default();
        let fields = super::atoms::select_fields(&projection, &config, Default::default(), &options, &mut budget).unwrap();
        let mut atoms = super::atoms::selected_atoms(&projection, &config, fields, &mut budget).unwrap();
        finalize_atoms(&mut atoms, &projection, &options).unwrap();
        for id in [NodeId(1), NodeId(2)] {
            assert_eq!(atoms.atoms[&id].slots.iter().any(|slot| slot.key == "url"), conflicting);
        }
        if conflicting {
            assert!(atoms.deferred_native_urls.is_empty());
        } else {
            assert_eq!(atoms.deferred_native_urls.len(), 2);
            // URL, path and scope remain accountable. Peer evidence belongs
            // only to an explicitly traced view and must not repeat the text.
            assert!(atoms.deferred_native_url_peers.is_empty());
            assert!(atoms.deferred_native_urls.iter().all(|item| item.get("caption").is_none()));
        }
    }
}

#[test]
fn multiline_finalization_requires_complete_original_provenance() {
    use std::collections::{HashMap, HashSet};

    use super::super::numbering::NodeId;
    use super::super::projection::{CompressionEvidence, FactKey, Projection, ProjectionOptions};
    use super::atoms::{finalize_atoms, plan_atoms, AtomFinalizeOptions, AtomOptions, Placement};

    let tree = map(&[
        ("ref", v("0")),
        ("role", v("window")),
        (
            "children",
            Value::Seq(vec![map(&[
                ("ref", v("1")),
                ("role", v("textField")),
                ("value", v("甲\n乙\r\n丙\n丁")),
                ("children", Value::Seq(vec![])),
            ])]),
        ),
    ]);
    let ids = HashMap::from([("0".to_owned(), NodeId(0)), ("1".to_owned(), NodeId(1))]);
    let projection = Projection::prepare(tree, &ids, ProjectionOptions::default()).unwrap();
    let evidence = CompressionEvidence {
        complete_text: HashSet::from([FactKey {
            source: NodeId(1),
            attribute: "value".to_owned(),
        }]),
        ..CompressionEvidence::default()
    };
    let mut atoms = plan_atoms(
        &projection,
        &AtomOptions {
            compact: true,
            ..AtomOptions::default()
        },
    )
    .unwrap();
    assert_eq!(atoms.atoms[&NodeId(1)].slots[0].placement, Placement::Block);
    finalize_atoms(
        &mut atoms,
        &projection,
        &AtomFinalizeOptions {
            evidence: Some(&evidence),
            ..AtomFinalizeOptions::default()
        },
    )
    .unwrap();
    assert_eq!(atoms.atoms[&NodeId(1)].slots[0].placement, Placement::Inline);
}

#[test]
fn common_role_alias_requires_exact_same_capture_evidence() {
    use std::collections::{HashMap, HashSet};

    use super::super::facts::FactSnapshot;
    use super::super::numbering::NodeId;
    use super::super::projection::{CompressionEvidence, Projection, ProjectionOptions};
    use super::atoms::{plan_atoms, policy, AtomOptions};

    let tree = map(&[
        ("ref", v("0")),
        ("role", v("window")),
        ("roleDescription", v("标准窗口")),
        ("subrole", v("standard")),
        ("children", Value::Seq(vec![])),
    ]);
    let aliases = HashMap::from([("0".to_owned(), NodeId(0))]);
    let options = ProjectionOptions {
        compact: true,
        public_api: true,
        share_descriptions: true,
        ..ProjectionOptions::default()
    };
    let projection = Projection::prepare(tree, &aliases, options).unwrap();
    let native = map(&[
        ("role", v("window")),
        ("role_description", v("标准窗口")),
        ("role_detail", v("standard")),
    ]);
    let mut snapshot = FactSnapshot {
        observation: map(&[
            ("backend", v("macos")),
            ("session", v("s")),
            ("id", v("obs")),
            ("nodes", map(&[("token", native.clone())])),
        ]),
        facts: map(&[(
            "nodes",
            Value::Seq(vec![map(&[("node", v("token")), ("values", native)])]),
        )]),
        metadata: Value::Null,
        query: Value::Null,
    };
    let evidence = |property, attribute, value| {
        map(&[
            ("ref", v("0")),
            ("key", v(property)),
            (
                "value",
                map(&[
                    ("node", v("token")),
                    ("representation", v("field")),
                    ("path", Value::Seq(vec![v(property)])),
                    ("field", v(attribute)),
                    ("normalized", v(value)),
                ]),
            ),
        ])
    };
    let semantic = map(&[
        ("refs", map(&[("0", v("token"))])),
        (
            "fields",
            Value::Seq(vec![
                evidence("role", "role", "window"),
                evidence("role_description", "roleDescription", "标准窗口"),
                evidence("role_detail", "subrole", "standard"),
            ]),
        ),
    ]);
    for restricted in [false, true] {
        if restricted {
            let Value::Map(fields) = &mut snapshot.observation else {
                unreachable!()
            };
            fields.push((
                "issues".to_owned(),
                Value::Seq(vec![map(&[
                    ("state", v("unavailable")),
                    ("path", Value::Seq(vec![v("nodes"), v("token"), v("role_description")])),
                ])]),
            ));
        }
        let tokens = ["token".to_owned()];
        let model = crate::accounting::ModelSources::new(&snapshot, &semantic, &tokens).unwrap();
        let detail = policy::plan(
            &model.atom_sources(),
            &projection,
            &CompressionEvidence::default(),
            &HashSet::new(),
            &HashSet::new(),
        )
        .unwrap();
        let options = AtomOptions {
            compact: true,
            captured_details: true,
            deferred: Some(&detail.deferred),
            role_aliases: Some(&detail.role_aliases),
            ..AtomOptions::default()
        };
        let atoms = plan_atoms(&projection, &options).unwrap();
        assert_eq!(
            atoms.atoms[&NodeId(0)].role,
            if restricted { "标准窗口" } else { "standard window" }
        );
        assert_eq!(detail.destinations.len(), usize::from(!restricted));
    }
}

#[test]
fn a_pressable_control_keeps_its_only_named_menu_command() {
    use crate::{numbering::NodeId, projection::Projection, wire::decode_json};
    use super::atoms::{plan_atoms, AtomOptions};
    let root = decode_json(br#"{"ref":"0","role":"window","children":[
        {"ref":"1","role":"popUpButton","pressable":true,"actions":[{"name":"AXShowMenu","kind":"show_menu"}],"children":[]},
        {"ref":"2","role":"menuButton","pressable":true,"capabilities":{"click":"available"},
            "actions":[{"name":"show-menu","kind":"show_menu"}],"children":[]}
    ]}"#).unwrap();
    let ids = (0..=2).map(|id| (id.to_string(), NodeId(id))).collect();
    let p = Projection::prepare(root, &ids, Default::default()).unwrap();
    let a = plan_atoms(&p, &AtomOptions { compact: true, ..Default::default() }).unwrap();
    for (id, name) in [(1, "AXShowMenu"), (2, "show-menu")] {
        let commands = &a.atoms[&NodeId(id)].actions;
        assert_eq!(commands.len(), 1);
        assert_eq!((&commands[0].name[..], commands[0].source), (name, NodeId(id)));
    }
}

#[test]
fn named_toolbar_activation_stays_on_its_available_native_source() {
    use crate::{numbering::NodeId, projection::Projection, wire::decode_json};
    use super::atoms::{plan_atoms, AtomOptions};
    let root = decode_json(br#"{"ref":"0","role":"window","children":[
        {"ref":"1","role":"toolbar","children":[
            {"ref":"2","role":"checkBox","actions":[{"name":"AXPress","kind":"invoke","description":"press"}],"children":[]},
            {"ref":"3","role":"checkBox","enabled":false,"actions":[{"name":"AXPress","kind":"invoke"}],"children":[]}]},
        {"ref":"4","role":"checkBox","actions":[{"name":"AXPress","kind":"invoke"}],"children":[]}]}"#).unwrap();
    let ids = (0..=4).map(|id| (id.to_string(), NodeId(id))).collect();
    let p = Projection::prepare(root, &ids, Default::default()).unwrap();
    let a = plan_atoms(&p, &AtomOptions { compact: true, ..Default::default() }).unwrap();
    let commands = &a.atoms[&NodeId(2)].actions;
    assert_eq!(commands.len(), 1);
    assert_eq!((&commands[0].label[..], commands[0].source, commands[0].catalogue_index), ("AXPress", NodeId(2), 0));
    for id in [3,4] { assert!(a.atoms[&NodeId(id)].actions.is_empty()); }
}

#[test]
fn visual_grid_shares_prefix_and_unavailable_actions_but_keeps_individual_facts() {
    use crate::{
        geometric::{GeometricContext, GeometricPlan},
        geometry::Box,
        numbering::NodeId,
        projection::Projection,
        render::{
            atoms::{plan_atoms, AtomOptions},
            geometric::{render_geometric, WriterOptions},
        },
    };
    let items = (1..=6)
        .map(|i| {
            map(&[
                ("ref", v(&i.to_string())),
                ("role", v("button")),
                ("name", v(&format!("Item {i}"))),
                ("enabled", Value::Bool(false)),
                ("actionsUnavailable", Value::Bool(true)),
                ("children", Value::Seq(vec![])),
            ])
        })
        .collect();
    let root = map(&[
        ("ref", v("0")),
        ("role", v("list")),
        ("children", Value::Seq(items)),
    ]);
    let ids = (0..=6).map(|i| (i.to_string(), NodeId(i))).collect();
    let p = Projection::prepare(root, &ids, Default::default()).unwrap();
    let g = (0..6)
        .map(|i| {
            (
                NodeId(i + 1),
                Box {
                    space: "s".into(),
                    x: (i % 3) as f64 * 50.,
                    y: (i / 3) as f64 * 30.,
                    width: 20.,
                    height: 12.,
                },
            )
        })
        .collect();
    let atoms = plan_atoms(
        &p,
        &AtomOptions {
            compact: true,
            ..Default::default()
        },
    )
    .unwrap();
    let plan = GeometricPlan::build(
        &GeometricContext {
            projection: &p,
            geometry: &g,
            facts: None,
            shapes: None,
        },
        true,
    )
    .unwrap();
    let opts = WriterOptions::from_plans(&plan, &atoms, None, None, None, None).unwrap();
    let body = render_geometric(&plan, &p, &atoms, &opts, &mut Default::default()).unwrap().section;
    assert!(
        (1..=6).all(|i| body.text.contains(&format!("{i} button (disabled) Item {i}"))),
        "{}",
        body.text
    );
    assert_eq!(
        body.text.matches("]: incomplete").count(),
        1,
        "{}",
        body.text
    );
    assert!(body
        .nodes
        .iter()
        .filter(|n| n.reference != "0")
        .all(|n| n.content.contains("Action list: incomplete")));
}

#[test]
fn annotation_budget_bounds_each_physical_line_and_marks_overflow_once() {
    let mut budget = NoteBudget::default();
    let mut text = String::new();
    let multiline = format!("selection\r\n{}\u{2028}end", "界😀".repeat(200));
    for _ in 0..8 { budget.append(&mut text, &multiline, 5); }
    let lines: Vec<_> = text.lines().collect();
    assert_eq!(lines.len(), 4);
    assert!(lines[..3].iter().all(|line| line.chars().count() == 160 && line.ends_with('…')));
    assert!(!text.contains(['\r', '\u{2028}']));
    assert_eq!(lines[3], "More in captured details.");
}

#[test]
fn comparison_uses_the_printed_note_excerpt_and_remaining_document_slots() {
    let frame = |tail: &str| RenderedSnapshot {
        model_notes: std::sync::Arc::new(vec![
            ("selection".to_owned(), format!("{}{tail}", "x".repeat(190))),
            ("another".to_owned(), tail.to_owned()),
        ]),
        ..Default::default()
    };
    let before = frame("old");
    let after = frame("new");
    assert_ne!(before.comparison_notes(1, 0), after.comparison_notes(1, 0));
    let (visible, hidden) = after.comparison_notes(1, 2);
    assert!(hidden.contains("another"));
    assert_eq!(before.comparison_notes(1, 2).0, visible);
    let full = after.compact_text(1, &mut NoteBudget(2));
    assert_eq!(visible.into_iter().map(|(_, s)| s).collect::<Vec<_>>(), full.lines().collect::<Vec<_>>());
    assert!(after.comparison_notes(1, 4).0.is_empty());
}

#[test]
fn missing_references_preserve_evidence_classes_and_original_order() {
    let missing = ["80", "10", "11", "12", "8", "9", "13", "14", "15", "17", "18", "19"];
    let delta = TreeDelta::new(
        Vec::new(), missing.map(str::to_owned).to_vec(), HashSet::new(), HashSet::new(),
    );
    let plan = DeltaPlan {
        mode: Mode::Diff, trees: vec![],
        not_observed: ["13", "14", "15"].map(str::to_owned).into_iter().collect(),
        retained: ["17", "18", "19"].map(str::to_owned).into_iter().collect(),
        reason: Reason::ComparedNativeScopes,
    };
    let expected = [
        "No longer individually displayed: 17–19",
        "Removed element IDs: 80, 10–12, 8, 9",
        "Not observed in this read: 13–15",
    ].join("\n");
    assert_eq!(
        visible_delta::render(&RenderedSnapshot::default(), &delta, &plan, 0, &mut NoteBudget(0)),
        expected,
    );
    assert_eq!(section_delta(&RenderedSection::default(), &delta, true, &plan, 0, &mut NoteBudget(0)), expected);
    assert!(section_delta(&RenderedSection::default(), &delta, false, &plan, 0, &mut NoteBudget(0)).is_empty());
    assert_eq!(delta.missing, missing);
}

fn visible_change(before: &str, section: RenderedSection) -> String {
    let old: Vec<_> = before.lines().map(str::to_owned).collect();
    let new: Vec<_> = section.text.lines().map(str::to_owned).collect();
    let mut delta = TreeDelta::default();
    delta.hunks = Some(crate::diff::visible::between(&old, &new));
    let plan = DeltaPlan {
        mode: Mode::Diff, trees: Vec::new(), not_observed: HashSet::new(),
        retained: HashSet::new(), reason: Reason::ComparedNativeScopes,
    };
    let snapshot = RenderedSnapshot { parts: vec![RenderedPart::Section(section)], ..Default::default() };
    visible_delta::render(&snapshot, &delta, &plan, 0, &mut NoteBudget(0))
}

#[test]
fn record_retries_do_not_replace_an_independent_recovery_hint() {
    let field = SharedField { label: "Children".into(), members: vec!["3".into(), "6".into()] };
    let line = format!("Children [elements 3, 6]: partial. Inspect subtrees: {}", field.subtree_calls());
    let mut delta = TreeDelta::default();
    delta.coverage_changed.insert("3".into());
    delta.hunks = Some(crate::diff::visible::between(&[], std::slice::from_ref(&line)));
    let plan = DeltaPlan {
        mode: Mode::Diff, trees: Vec::new(), not_observed: HashSet::new(),
        retained: HashSet::new(), reason: Reason::ComparedNativeScopes,
    };
    for extra in [None, Some("\tText: partial. Read more text."), Some("\tInspect sibling: app.element(4).read()")] {
        let mut hints = vec!["\tChildren: partial".to_owned(), format!("\t{}", atoms::inspect_subtree("3"))];
        hints.extend(extra.map(str::to_owned));
        let section = RenderedSection {
            text: line.clone(), shared: vec![(0, field.clone())],
            retry_details: [(0, "partial".to_owned())].into_iter().collect(),
            nodes: vec![RenderedNode {
                reference: "3".into(), partial: true, text: format!("3 cell\n{}", hints.join("\n")), hints,
                ..Default::default()
            }], ..Default::default()
        };
        let snapshot = RenderedSnapshot { parts: vec![RenderedPart::Section(section)], ..Default::default() };
        let actual = visible_delta::render(&snapshot, &delta, &plan, 0, &mut NoteBudget(0));
        assert!(actual.contains(&line), "{actual}");
        assert_eq!(actual.contains("3 cell"), extra.is_some(), "{actual}");
        if let Some(hint) = extra { assert!(actual.contains(hint), "{actual}"); }
    }
}

#[test]
fn repeated_table_headings_keep_their_own_container_and_cell_context() {
    let heading = "\tRecords: Name | Amount";
    let text = [
        "1 table Orders", heading, "\t\t2 Maple | 3 31",
        "4 table Returns", heading, "\t\t5 Cedar | 6 23", "\t\t\t6 (focused)",
    ].join("\n");
    let before = text.replace("(focused)", "(disabled)");
    let nodes = [("3", "1"), ("6", "4")].map(|(id, table)| RenderedNode {
        reference: id.to_owned(), layout: vec![(format!("table:{table}"), heading.to_owned())], ..Default::default()
    });
    let actual = visible_change(&before, RenderedSection { text, nodes: nodes.to_vec(), ..Default::default() });
    assert_eq!(actual.matches(heading).count(), 1, "{actual}");
    assert!(actual.contains("4 table Returns") && actual.contains("5 Cedar | 6 23"), "{actual}");
    assert!(actual.contains("~\t\t\t6 (focused)") && !actual.contains("Maple"), "{actual}");
}

#[test]
fn dense_changes_publish_exact_current_rows_and_previous_extent_only_when_smaller() {
    let rows = |label: &str, count: usize| (1..=count).map(|i| format!("{i} button {label} {i}"))
        .collect::<Vec<_>>().join("\n");
    let before = rows("Old", 80);
    let current = rows("New", 48);
    let section = || RenderedSection { text: current.clone(), ..Default::default() };
    let changed = visible_change(&before, section());
    assert_eq!(changed, format!("Current lines 1–48 replace 1–80:\n{current}"));
    assert!(changed.len() < current.len() + 48);
    let added = visible_change("", section());
    assert_eq!(added, format!("Added lines 1–48:\n{current}"));
    let same_size = visible_change(&rows("Old", 48), section());
    assert_eq!(same_size, format!("Changed lines 1–48:\n{current}"));
    let sparse = visible_change(&current.replace("button New 9", "button Old 9"), section());
    assert_eq!(sparse, "~9 button New 9");
    let mixed = visible_change(&rows("Old", 47), section());
    assert!(mixed.contains("~47 button New 47\n+48 button New 48"));
    let moved = visible_change(&format!("{before}\n{current}"), RenderedSection {
        text: format!("{current}\n{before}"), ..Default::default()
    });
    assert!(moved.contains("Reading order:") && moved.contains("~1 button New 1"), "{moved}");
}

#[test]
fn a_short_body_cannot_replace_capability_details_it_does_not_contain() {
    let action = "9 button Commands, Secondary Actions: RevealCommand, ShowMenu";
    let mut delta = TreeDelta::default();
    delta.action_catalogue_completed.insert("9".into());
    delta.hunks = Some(Vec::new());
    let plan = DeltaPlan {
        mode: Mode::Diff, trees: Vec::new(), not_observed: HashSet::new(),
        retained: HashSet::new(), reason: Reason::ComparedNativeScopes,
    };
    for (text, record) in [
        ("0 window Panel", action.to_owned()),
        (action, format!("{action}\n\tHelp: Press this button to display all commands in this group")),
    ] {
        let section = RenderedSection {
            text: text.to_owned(), nodes: vec![RenderedNode {
                reference: "9".into(), text: record.clone(), ..Default::default()
            }], ..Default::default()
        };
        let snapshot = RenderedSnapshot { parts: vec![RenderedPart::Section(section)], ..Default::default() };
        let actual = visible_delta::render(&snapshot, &delta, &plan, 0, &mut NoteBudget(0));
        assert!(actual.contains(&record), "{actual}");
    }
}
