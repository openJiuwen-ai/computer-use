// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use super::{slices::TextSliceMode, *};
use crate::{
    facts::FactSnapshot, geometric::GeometricContext, projection::ProjectionOptions,
    render::atoms::{plan_atoms, AtomOptions}, wire::decode_json,
};

fn value(source: &str) -> Value { Value::text(source.to_owned()) }
fn json(source: &str) -> Value { decode_json(source.as_bytes()).unwrap() }
fn map<const N: usize>(fields: [(&str, Value); N]) -> Value {
    Value::Map(fields.into_iter().map(|(key, value)| (key.to_owned(), value)).collect())
}

fn projection(root: Value, references: &[&str]) -> Projection {
    let ids = references.iter().enumerate().map(|(index, reference)| ((*reference).to_owned(), NodeId(index))).collect();
    Projection::prepare(root, &ids, ProjectionOptions { native_facts: false, ..ProjectionOptions::default() }).unwrap()
}

#[test]
fn only_equal_complete_occurrences_under_one_owner_are_shared() {
    let help = "Explain the full context for this selected operation and retain the exact native object identity";
    let action = "AXDetailedSourceSpecificOperation";
    let actions = |key, extra| {
        let mut actions = vec![map([(key, value(action)), ("kind", value("custom"))])];
        if extra {
            actions.insert(0, map([(key, value("AXOtherMenu")), ("kind", value("custom"))]));
        }
        Value::Seq(actions)
    };
    let button = |reference: &str, name: &str| map([
        ("ref", value(reference)), ("role", value("button")), ("name", value(name)),
        ("help", value(help)), ("children", Value::Seq(Vec::new())),
        ("actions", actions("name", reference == "3")),
    ]);
    let projection = projection(map([
        ("ref", value("1")), ("role", value("window")),
        ("children", Value::Seq(vec![button("2", "One"), button("3", "Two")])),
    ]), &["1", "2", "3"]);
    let native_button = |extra| map([
        ("help", value(help)),
        ("actions", actions("key", extra)),
    ]);
    let fact = |token: &str| map([
        ("node", value(token)), ("actions", map([("state", value("complete"))])),
        ("values", map([("help", value(help))])),
        ("fieldPaths", map([("help", Value::Seq(vec![value("help")]))])),
    ]);
    let mut snapshot = FactSnapshot {
        observation: map([
            ("session", value("session")), ("id", value("capture")),
            ("nodes", map([("root", map([])), ("one", native_button(false)), ("two", native_button(true))])),
            ("issues", Value::Seq(Vec::new())),
        ]),
        facts: map([("nodes", Value::Seq(vec![fact("one"), fact("two")]))]),
        metadata: Value::Null, query: Value::Null,
    };
    let atoms = plan_atoms(&projection, &AtomOptions { compact: true, ..AtomOptions::default() }).unwrap();
    let geometry = HashMap::new();
    let interface = GeometricPlan::build(&GeometricContext {
        projection: &projection, geometry: &geometry, facts: None, shapes: None,
    }, false).unwrap();
    let excluded = HashSet::new();
    let plan = |snapshot: &FactSnapshot| {
        let evidence = capture_sharing_evidence(&projection, &atoms, snapshot, None, None).unwrap();
        plan_sharing(SharingRequest {
            projection: &projection, interface: &interface, atoms: &atoms, evidence: &evidence,
            compression: None, disclosure: None, excluded_sources: &excluded,
        }).unwrap()
    };
    let result = plan(&snapshot);
    let declaration = &result.by_block[&interface.roots[0]];
    assert_eq!(declaration.fields.len(), 1);
    assert_eq!(declaration.fields[0].refs, [NodeId(1), NodeId(2)]);
    assert_eq!(declaration.fields[0].source_slots[1].1.facts[0].key.source, NodeId(2));
    assert!(declaration.actions.is_empty());
    assert!(result.omitted_actions.is_empty());
    assert_eq!(atoms.atoms[&NodeId(1)].actions[0].name, action);
    assert_eq!(atoms.atoms[&NodeId(2)].actions[0].name, "AXOtherMenu");

    *snapshot.observation.get_mut("issues").unwrap() = json(r#"[
        {"path":["nodes","one","actions",0,"description"],"state":"unsupported","detail":"one-sided evidence"}
    ]"#);
    let with_issue = plan(&snapshot);
    assert!(with_issue.omitted_actions.is_empty());
    assert_eq!(with_issue.omitted_slots, result.omitted_slots);
}

#[test]
fn text_reuse_requires_original_ancestry_and_keeps_exact_unicode_ranges() {
    let child = "開場🧪".repeat(64) + "\" complete original ending";
    let anchor = format!("🪶 {child} — end");
    let projection = projection(map([
        ("ref", value("1")), ("role", value("window")), ("name", value(&anchor)),
        ("children", Value::Seq(vec![map([
            ("ref", value("2")), ("role", value("staticText")), ("value", value(&child)),
            ("children", Value::Seq(Vec::new())),
        ])])),
    ]), &["1", "2"]);
    let mut snapshot = FactSnapshot {
        observation: map([("session", value("session")), ("id", value("capture")), ("nodes", map([
            ("root", map([
                ("name", value(&anchor)),
                ("relations", json(r#"{"children":{"kind":"children","targets":["leaf"],"evidence":"reported","enumeration":"enumerated"}}"#)),
            ])),
            ("leaf", map([
                ("control_value", map([("value", value(&child))])),
                ("relations", map([])),
            ])),
        ]))]),
        facts: Value::Null, metadata: Value::Null, query: Value::Null,
    };
    let atoms = plan_atoms(&projection, &AtomOptions::default()).unwrap();
    let selectors = json(r#"{"2":"control_value.value"}"#);
    let sources = HashSet::new();
    let slots = HashSet::new();
    let plan = |snapshot: &FactSnapshot| {
        plan_text_slices(TextSliceRequest {
            projection: &projection, atoms: &atoms, snapshot, value_fields: Some(&selectors),
            disclosure: None, excluded_sources: &sources, excluded_slots: &slots,
        }).unwrap()
    };
    let selected = plan(&snapshot);
    let excerpt = selected.get(NodeId(1), "value").unwrap();
    assert_eq!(excerpt.mode, TextSliceMode::Excerpt);
    assert_eq!(excerpt.anchor.reference, "1");
    assert_eq!(excerpt.start_utf16, 3);
    assert_eq!(excerpt.end_utf16, 3 + child.encode_utf16().count());
    assert_eq!(excerpt.fragments.len(), 2);
    assert_eq!(excerpt.fragments[0].start, 0);
    assert_eq!(excerpt.fragments[1].end, child.chars().count());
    let destination = selected.destinations().next().unwrap();
    let original = snapshot.observation.get("nodes").unwrap();
    let body = original.get("leaf").unwrap().get("control_value").unwrap().get("value").unwrap().as_str().unwrap();
    let title = original.get("root").unwrap().get("name").unwrap().as_str().unwrap();
    assert_eq!(body.as_ptr(), excerpt.source.value.as_ptr());
    assert_eq!(title.as_ptr(), excerpt.anchor.value.as_ptr());
    assert_eq!(body.as_ptr(), destination.get("value").unwrap().as_str().unwrap().as_ptr());
    assert_eq!(destination.get("scope"), Some(&Value::Seq(vec![value("session"), value("capture"), value("1")])));
    assert!(destination.get("statement").and_then(Value::as_str).unwrap().ends_with("captured details: element 2]"));
    assert_eq!(atoms.atoms[&NodeId(1)].slots.iter().find(|slot| slot.key == "value").unwrap().value, value(&child));

    *snapshot.observation.get_mut("nodes").unwrap().get_mut("leaf").unwrap().get_mut("relations").unwrap()
        = json(r#"{"parent":{"kind":"parent","targets":["other"],"evidence":"reported"}}"#);
    assert!(plan(&snapshot).plans.is_empty());
}

#[test]
fn complete_mirror_preserves_original_range_and_never_crosses_field_declarations() {
    let body = "開場🧪\r\n".repeat(30);
    let projection = projection(map([
        ("ref", value("7")), ("role", value("textArea")), ("value", value(&body)),
        ("children", Value::Seq(vec![map([
            ("ref", value("32")), ("role", value("staticText")), ("value", value(&body)),
            ("children", Value::Seq(Vec::new())),
        ])])),
    ]), &["7", "32"]);
    let control = || map([("value", value(&body))]);
    let snapshot = FactSnapshot {
        observation: map([("session", value("session")), ("id", value("capture")), ("nodes", map([
            ("editor", map([
                ("control_value", control()),
                ("relations", json(r#"{"children":{"kind":"children","targets":["display"]}}"#)),
            ])),
            ("display", map([("control_value", control())])),
        ]))]),
        facts: Value::Null, metadata: Value::Null, query: Value::Null,
    };
    let atoms = plan_atoms(&projection, &AtomOptions::default()).unwrap();
    let sources = HashSet::new();
    let plan = |slots: &HashSet<_>| {
        plan_text_slices(TextSliceRequest {
            projection: &projection, atoms: &atoms, snapshot: &snapshot, value_fields: None,
            disclosure: None, excluded_sources: &sources, excluded_slots: slots,
        }).unwrap()
    };
    let selected = plan(&HashSet::new());
    let exact = selected.get(NodeId(1), "value").unwrap();
    assert_eq!(exact.mode, TextSliceMode::Same);
    assert_eq!((exact.start_utf16, exact.end_utf16), (0, body.encode_utf16().count()));
    assert_eq!(exact.statement(), "same text as element 7.Value");
    let destination = exact.destination();
    assert_eq!(destination.get("native"), Some(&value("display")));
    assert_eq!(destination.get("anchorNative"), Some(&value("editor")));
    assert_eq!(destination.get("value"), Some(&value(&body)));
    for id in [NodeId(0), NodeId(1)] {
        assert!(plan(&HashSet::from([(id, "value".to_owned())])).plans.is_empty());
    }
}

#[test]
fn unavailable_peer_command_keeps_its_qualification_on_the_control() {
    let members = ["1", "2", "3", "4", "5"];
    for available in [false, true] {
        let command = map([
            ("name", value("Invoke.Invoke")), ("kind", value("invoke")), ("available", Value::Bool(available))
        ]);
        let buttons = members.iter().map(|reference| map([
            ("ref", value(reference)), ("role", value("button")), ("name", value(reference)),
            ("capabilities", map([("click", value("unknown"))])),
            ("children", Value::Seq(Vec::new())), ("actions", Value::Seq(vec![command.clone()])),
        ])).collect();
        let projection = projection(map([
            ("ref", value("0")), ("role", value("window")), ("children", Value::Seq(buttons)),
        ]), &["0", "1", "2", "3", "4", "5"]);
        let atoms = plan_atoms(&projection, &AtomOptions {
            compact: true, captured_details: true, ..AtomOptions::default()
        }).unwrap();
        let interface = GeometricPlan::build(&GeometricContext {
            projection: &projection, geometry: &HashMap::new(), facts: None, shapes: None,
        }, false).unwrap();
        let mut evidence = SharingEvidence::default();
        for id in 1..=members.len() {
            evidence.actions.insert(NodeId(id), ActionCatalogue {
                names: vec!["Invoke.Invoke".into()], keys: vec![command.clone()],
            });
        }
        let plan = plan_sharing(SharingRequest {
            projection: &projection, interface: &interface, atoms: &atoms, evidence: &evidence,
            compression: None, disclosure: None, excluded_sources: &HashSet::new(),
        }).unwrap();
        assert_eq!(plan.omitted_actions.len(), if available { members.len() } else { 0 });
    }
}
