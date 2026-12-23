// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

use super::*;
use crate::{
    geometric::GeometricContext,
    geometry::Geometry,
    projection::ProjectionOptions,
    render::{
        atoms::{plan_atoms, AtomOptions},
        geometric::{render_geometric, WriterOptions},
    },
    wire::decode_json,
};

fn decode(value: &str) -> Value {
    decode_json(value.as_bytes()).unwrap()
}

fn fixture(
    outline: bool,
    count: usize,
    overlap: bool,
    missing_last: bool,
    unread_issue: bool,
) -> (Projection, FactSnapshot) {
    fixture_with_levels(outline, &vec![Some(1); count], overlap, missing_last, unread_issue)
}

fn fixture_with_levels(
    outline: bool,
    levels: &[Option<usize>],
    overlap: bool,
    missing_last: bool,
    unread_issue: bool,
) -> (Projection, FactSnapshot) {
    let count = levels.len();
    let display_role = if outline { "outline" } else { "table" };
    let native_role = if outline { "tree" } else { "table" };
    let mut rows = Vec::new();
    let mut native = Vec::new();
    let mut native_rows = Vec::new();
    let mut positions = Vec::new();
    for (index, level) in levels.iter().enumerate() {
        let row = 1 + index * 2;
        let cell = row + 1;
        let span = if index == 0 && overlap { 2 } else { 1 };
        let selected = index == 1;
        let display_level = level.map_or_else(String::new, |level| format!(r#", "disclosureLevel":{level}"#));
        let native_level = level.map_or_else(String::new, |level| format!(r#", "level":{level}"#));
        rows.push(format!(r#"{{"ref":"{row}","role":"row","index":{index}{display_level},
            "selected":{selected},"children":[
            {{"ref":"{cell}","role":"cell","rowRange":{{"location":{index},"length":{span}}},
             "columnRange":{{"location":0,"length":1}},"name":"Cell {cell}","children":[]}}
        ]}}"#));
        native_rows.push(format!(r#""row{row}""#));
        positions.push(index.to_string());
        native.push(format!(r#""row{row}":{{"role":"row","structure":{{"index":{index}{native_level}}},"relations":{{
            "children":{{"kind":"children","targets":["cell{cell}"],"positions":[0],"total":1,"evidence":"reported","enumeration":"enumerated"}}
        }}}}"#));
        let structure = if missing_last && index + 1 == count {
            String::new()
        } else {
            format!(
                r#", "structure":{{"row_index":{index},"column_index":0,"row_span":{span},"column_span":1}}"#
            )
        };
        native.push(format!(
            r#""cell{cell}":{{"role":"cell","name":"Cell {cell}"{structure}}}"#
        ));
    }
    let row_names = native_rows.join(",");
    let row_positions = positions.join(",");
    let row_edges = |kind| {
        format!(
            r#""{kind}":{{"kind":"{kind}","targets":[{row_names}],"positions":[{row_positions}],"total":{count},"enumeration":"enumerated","evidence":"reported"}}"#
        )
    };
    let relations = if outline {
        [row_edges("children"), row_edges("rows")].join(",")
    } else {
        row_edges("children")
    };
    native.insert(0, format!(r#""table":{{"role":"{native_role}","structure":{{"row_count":{count},"column_count":1}},"relations":{{{relations}}}}}"#));
    let root = format!(
        r#"{{"ref":"0","role":"{display_role}","children":[{}]}}"#,
        rows.join(",")
    );
    let aliases = (0..=count * 2)
        .map(|id| (id.to_string(), NodeId(id)))
        .collect();
    let projection =
        Projection::prepare(decode(&root), &aliases, ProjectionOptions::default()).unwrap();
    let issues = if unread_issue {
        format!(
            r#"{{"state":"timeout","path":["nodes","cell{}","structure"]}}"#,
            count * 2
        )
    } else {
        String::new()
    };
    let observation = decode(&format!(
        r#"{{"session":"read-session","id":"read-id","nodes":{{{}}},"issues":[{issues}]}}"#,
        native.join(",")
    ));
    let facts = FactSnapshot {
        observation,
        facts: Value::Null,
        metadata: Value::Null,
        query: Value::Null,
    };
    (projection, facts)
}

fn run(projection: &Projection, facts: &FactSnapshot) -> CollectionDocument {
    let geometry = Geometry::new();
    run_with_geometry(projection, facts, &geometry)
}

pub(crate) fn run_with_geometry(projection: &Projection, facts: &FactSnapshot, geometry: &Geometry) -> CollectionDocument {
    let context = GeometricContext {
        projection,
        geometry,
        facts: Some(facts),
        shapes: None,
    };
    let interface = GeometricPlan::seed(&context, true).unwrap();
    let atoms = plan_atoms(
        projection,
        &AtomOptions {
            compact: true,
            captured_details: true,
            ..AtomOptions::default()
        },
    )
    .unwrap();
    select(&interface, projection, &mut Default::default(), facts, geometry).finish(&atoms, geometry).unwrap()
}

pub(crate) fn viewport_fixture(repeated_selection: bool) -> (Projection, FactSnapshot, Geometry) {
    const TITLES: [&str; 2] = ["Name", "Size"];
    let edge = |kind: &str, targets: &[usize]| {
        let refs: Vec<_> = targets.iter().map(|id| format!(r#""node{id}""#)).collect();
        let positions: Vec<_> = (0..targets.len()).map(|position| position.to_string()).collect();
        format!(
            r#""{kind}":{{"kind":"{kind}","targets":[{}],"positions":[{}],"total":{},"evidence":"reported","enumeration":"enumerated"}}"#,
            refs.join(","), positions.join(","), targets.len()
        )
    };
    let children = |targets: &[usize]| edge("children", targets);
    let parent = |id| edge("parent", &[id]);
    let mut native = vec![format!(r#""node0":{{"role":"scroll_area","relations":{{{}}}}}"#, children(&[1, 2, 4]))];
    let table_edges = [
        parent(0), children(&[6, 9, 12]), edge("rows", &[6, 9, 12]),
        edge("visible_rows", &[6, 9, 12]), edge("column_headers", &[2, 4]),
    ].join(",");
    native.push(format!(r#""node1":{{"role":"tree","relations":{{{table_edges}}}}}"#));
    let mut headers = Vec::new();
    let region = |x, y, width, height| crate::geometry::Box {
        space: "viewport".to_owned(), x, y, width, height,
    };
    let mut geometry = Geometry::from([(NodeId(0), region(0., 0., 200., 90.))]);
    for (column, title) in TITLES.into_iter().enumerate() {
        let id = 2 + column * 2;
        let label = id + 1;
        let relations = [parent(0), children(&[label])].join(",");
        native.push(format!(r#""node{id}":{{"role":"button","relations":{{{relations}}}}}"#));
        native.push(format!(
            r#""node{label}":{{"role":"static_text","control_value":{{"value":"{title}"}},"relations":{{{}}}}}"#,
            parent(id),
        ));
        headers.push(format!(
            r#"{{"ref":"{id}","role":"button","children":[{{"ref":"{label}","role":"text","value":"{title}","children":[]}}]}}"#
        ));
        geometry.insert(NodeId(id), region(100. * column as f64, 0., 100., 20.));
    }
    let mut rows = Vec::new();
    for (index, row, y) in [(0, 6, 20.), (1, 9, 50.), (2, 12, 80.)] {
        geometry.insert(NodeId(row), region(0., y, 200., 30.));
        native.push(format!(
            r#""node{row}":{{"role":"row","structure":{{"index":{index}}},"relations":{{{}}}}}"#,
            children(&[row + 1, row + 2]),
        ));
        let mut cells = Vec::new();
        for (column, cell) in [(0, row + 1), (1, row + 2)] {
            geometry.insert(NodeId(cell), region(100. * column as f64, y, 100., 30.));
            native.push(format!(
                r#""node{cell}":{{"role":"cell","structure":{{"row_index":{index},"row_span":1,
                    "column_index":{column},"column_span":1}}}}"#
            ));
            cells.push(format!(
                r#"{{"ref":"{cell}","role":"cell","name":"Value {cell}","rowRange":{{"location":{index},"length":1}},
                     "columnRange":{{"location":{column},"length":1}},"children":[]}}"#
            ));
        }
        rows.push(format!(
            r#"{{"ref":"{row}","role":"row","index":{index},"selected":{},"children":[{}]}}"#,
            repeated_selection || index == 1, cells.join(","),
        ));
    }
    let display = format!(
        r#"{{"ref":"0","role":"scrollArea","children":[{{"ref":"1","role":"outline","children":[{}]}},{}]}}"#,
        rows.join(","), headers.join(","),
    );
    let aliases = (0..15).map(|id| (id.to_string(), NodeId(id))).collect();
    let projection = Projection::prepare(decode(&display), &aliases, ProjectionOptions::default()).unwrap();
    let observation = decode(&format!(
        r#"{{"session":"read-session","id":"capture","nodes":{{{}}},"issues":[]}}"#, native.join(","),
    ));
    let types = FactSnapshot {
        observation,
        facts: Value::Null,
        metadata: Value::Null,
        query: Value::Null,
    };
    (projection, types, geometry)
}

#[test]
fn visible_rows_match_their_original_header_buttons_and_leave_clipped_rows_in_the_tree() {
    let (projection, facts, geometry) = viewport_fixture(false);
    let document = run_with_geometry(&projection, &facts, &geometry);
    let table = &document.tables[&NodeId(1)];
    assert_eq!(table.layout, "viewport-table");
    assert_eq!(
        table.headings.iter().flatten()
            .map(|heading| (heading.reference, heading.label_source, heading.label.as_str())).collect::<Vec<_>>(),
        [(NodeId(2), NodeId(3), "Name"), (NodeId(4), NodeId(5), "Size")],
    );
    assert_eq!(table.remaining_refs, [NodeId(12)]);
    assert_eq!(table.consumed_refs, [NodeId(6), NodeId(7), NodeId(8), NodeId(9), NodeId(10), NodeId(11)]);
    assert!(table.row_prefix.as_ref().unwrap().states.is_empty());
    assert_eq!(table.detail_fields.iter().map(|field| field.reference).collect::<Vec<_>>(),
        [NodeId(7), NodeId(8), NodeId(10), NodeId(11)]);
}

#[test]
fn conflicting_visual_positions_do_not_override_reported_column_indices() {
    let (projection, mut facts, geometry) = viewport_fixture(false);
    let nodes = facts.observation.get_mut("nodes").unwrap();
    for (token, index, label) in [("node2", 1, "Name"), ("node4", 0, "Size")] {
        let Value::Map(header) = nodes.get_mut(token).unwrap() else { panic!("expected a header") };
        header.push(("name".into(), Value::Text(label.into())));
        header.push(("structure".into(), Value::Map(vec![("column_index".into(), Value::Int(index))])));
    }
    let document = run_with_geometry(&projection, &facts, &geometry);
    let table = &document.tables[&NodeId(1)];
    assert_eq!(table.column_labels, [Some("Size".into()), Some("Name".into())]);
    assert!(table.headings.iter().all(Option::is_none));
}

#[test]
fn column_correspondence_survives_an_inset_header_while_a_floating_strip_is_not_a_header() {
    let (projection, facts, mut geometry) = viewport_fixture(false);
    for id in [NodeId(2), NodeId(4)] {
        let header = geometry.get_mut(&id).unwrap();
        header.y = 2.;
        header.height = 17.;
    }
    let document = run_with_geometry(&projection, &facts, &geometry);
    let table = &document.tables[&NodeId(1)];
    assert_eq!(table.layout, "viewport-table");
    assert_eq!(table.headings.iter().flatten().map(|h| h.reference).collect::<Vec<_>>(), [NodeId(2), NodeId(4)]);
    // A strip above later rows cannot claim columns across an earlier visible row.
    for id in [NodeId(2), NodeId(4)] {
        geometry.get_mut(&id).unwrap().y = 51.;
    }
    assert_eq!(run_with_geometry(&projection, &facts, &geometry).tables[&NodeId(1)].layout, "table");
}

#[test]
fn overlapping_header_frames_keep_the_original_table_route() {
    let (projection, facts, mut geometry) = viewport_fixture(false);
    geometry.get_mut(&NodeId(4)).unwrap().x = 25.;
    let document = run_with_geometry(&projection, &facts, &geometry);
    let table = &document.tables[&NodeId(1)];
    assert_eq!(table.layout, "table");
    assert!(table.headings.is_empty());
    assert_eq!(table.rows.len(), 3);
}

#[test]
fn narrow_viewport_keeps_clipped_column_in_the_original_table() {
    let (projection, facts, mut geometry) = viewport_fixture(false);
    geometry.get_mut(&NodeId(0)).unwrap().width = 150.;
    let document = run_with_geometry(&projection, &facts, &geometry);
    let table = &document.tables[&NodeId(1)];
    assert_eq!(table.layout, "table");
    assert_eq!(table.rows[0].cells.len(), 2);
}

#[test]
fn repeated_selection_stays_on_each_row_reference() {
    let (projection, facts, geometry) = viewport_fixture(true);
    let document = run_with_geometry(&projection, &facts, &geometry);
    let table = &document.tables[&NodeId(1)];
    assert_eq!(table.layout, "viewport-table");
    let shared = table.row_prefix.as_ref().unwrap();
    assert!(shared.states.is_empty());
    assert_eq!(shared.member_refs, [NodeId(6), NodeId(9)]);
    assert_eq!(table.remaining_refs, [NodeId(12)]);
}

#[test]
fn viewport_table_renders_source_references_and_values_in_their_bound_columns() {
    use crate::render::geometric::{render_geometric, WriterOptions};

    let (projection, facts, geometry) = viewport_fixture(true);
    let interface = GeometricPlan::build(&GeometricContext {
        projection: &projection,
        geometry: &geometry,
        facts: Some(&facts),
        shapes: None,
    }, true).unwrap();
    let atoms = plan_atoms(&projection, &AtomOptions::default()).unwrap();
    let collections = select(&interface, &projection, &mut Default::default(), &facts, &geometry).finish(&atoms, &geometry).unwrap();
    let mut options = WriterOptions::default();
    options.collections = Some(&collections);
    let rendered = render_geometric(&interface, &projection, &atoms, &options, &mut Default::default()).unwrap().section;
    assert_eq!(rendered.text.matches("Visible records:").count(), 1);
    assert!(rendered.text.contains("Name [element 2, label 3]"));
    assert!(rendered.text.contains("Size [element 4, label 5]"));
    let first = rendered.text.lines().find(|line| line.trim_start().starts_with("6 ")).unwrap();
    assert_eq!(first.matches("Row: 1").count(), 1);
    assert!(first.split('|').next().unwrap().contains("Row: 1"));
    assert!(first.contains("7 Value 7") && first.contains("8 Value 8"));
    let rest = rendered.text.split_once("Other captured members:").unwrap().1;
    assert!(rest.lines().any(|line| line.trim_start().starts_with("12 ")));
    assert_eq!(rendered.nodes.iter().map(|node| node.reference.as_str()).collect::<HashSet<_>>().len(), 15);
}

#[test]
fn complete_native_table_keeps_independent_rows_cells_and_exact_common_prefixes() {
    let (projection, facts) = fixture(false, 2, false, false, false);
    let document = run(&projection, &facts);
    assert_eq!(document.order, [NodeId(0)]);
    assert!(document.rejected.is_empty());
    let table = &document.tables[&NodeId(0)];
    assert_eq!(table.layout, "table");
    assert_eq!(table.scope, ["read-session", "read-id", "0"]);
    assert_eq!(
        table.consumed_refs,
        [NodeId(1), NodeId(2), NodeId(3), NodeId(4)]
    );
    assert!(table.remaining_refs.is_empty());
    assert!(!table.partial);
    let prefix = table.row_prefix.as_ref().unwrap();
    assert_eq!(prefix.member_refs, [NodeId(1), NodeId(3)]);
    assert!(!prefix.states.contains(&"selected".to_owned()));
    assert_eq!(prefix.members[0].slot_keys, ["disclosureLevel"]);
    let column = table.column_prefixes[0].as_ref().unwrap();
    assert_eq!(column.member_refs, [NodeId(2), NodeId(4)]);
    assert_eq!(column.slots[0].key, "columnRange");
    assert_eq!(
        column.slots[0]
            .facts
            .iter()
            .map(|fact| fact.key.source)
            .collect::<Vec<_>>(),
        [NodeId(2), NodeId(4)]
    );
}

#[test]
fn native_table_moves_matching_cell_rows_to_the_record_without_geometry() {
    let (projection, facts) = fixture(false, 3, false, false, false);
    let document = run(&projection, &facts);
    let table = &document.tables[&NodeId(0)];
    assert_eq!(table.layout, "table");
    assert_eq!(table.detail_fields.iter().filter(|field| field.key == "rowRange")
        .map(|field| field.reference).collect::<Vec<_>>(), [NodeId(2), NodeId(4), NodeId(6)]);
}

#[test]
fn simple_outline_defers_only_exact_original_fields_and_removes_shared_deferred_slots() {
    let (projection, facts) = fixture(true, 2, false, false, false);
    let document = run(&projection, &facts);
    let table = &document.tables[&NodeId(0)];
    assert_eq!(table.layout, "outline");
    assert_eq!(table.column_indices, [0]);
    assert_eq!(
        table
            .detail_fields
            .iter()
            .map(|item| (item.reference, item.key))
            .collect::<Vec<_>>(),
        [
            (NodeId(1), "index"),
            (NodeId(1), "disclosureLevel"),
            (NodeId(2), "rowRange"),
            (NodeId(2), "columnRange"),
            (NodeId(3), "index"),
            (NodeId(3), "disclosureLevel"),
            (NodeId(4), "rowRange"),
            (NodeId(4), "columnRange"),
        ]
    );
    assert!(table.row_prefix.as_ref().unwrap().slots.is_empty());
    assert!(table.column_prefixes[0].as_ref().unwrap().slots.is_empty());
}

#[test]
fn mixed_outline_reports_contiguous_levels_once_in_full_and_member_records() {
    let (projection, facts) = fixture_with_levels(
        true,
        &[Some(0), Some(1), Some(1), None, Some(1), Some(1), Some(2)],
        false,
        false,
        false,
    );
    let geometry = Geometry::new();
    let atoms = plan_atoms(
        &projection,
        &AtomOptions { compact: true, captured_details: true, ..AtomOptions::default() },
    ).unwrap();
    let atom_evidence = crate::geometric::layout_inputs(&projection);
    let context = GeometricContext {
        projection: &projection,
        geometry: &geometry,
        facts: Some(&facts),
        shapes: Some(&atom_evidence),
    };
    let interface = GeometricPlan::build(&context, true).unwrap();
    let document = select(&interface, &projection, &mut Default::default(), &facts, &geometry).finish(&atoms, &geometry).unwrap();
    let mut options = WriterOptions::from_plans(&interface, &atoms, None, None, None, None).unwrap();
    options.collections = Some(&document);
    let section = render_geometric(&interface, &projection, &atoms, &options, &mut Default::default()).unwrap().section;

    assert_eq!(section.text.matches("Outline level 1:").count(), 2, "{}", section.text);
    assert!(section.text.contains("Outline level: 0"));
    assert!(section.text.contains("Outline level: 2"));
    assert!(!section.text.contains("Outline level: 1"));
    for reference in ["3", "5", "9", "11"] {
        let row = section.nodes.iter().find(|node| node.reference == reference).unwrap();
        assert!(!row.text.contains("Outline level: 1"));
        assert!(row.layout.iter().any(|(_, caption)| caption.contains("Outline level 1:")));
    }
    let unknown = section.nodes.iter().find(|node| node.reference == "7").unwrap();
    assert!(!unknown.layout.iter().any(|(_, caption)| caption.contains("Outline level")));
}

#[test]
fn unavailable_suffix_can_keep_complete_prefix_but_unproved_or_overlapping_extents_cannot() {
    let (projection, facts) = fixture(true, 3, false, true, true);
    let document = run(&projection, &facts);
    let table = &document.tables[&NodeId(0)];
    assert!(table.partial);
    assert_eq!(table.layout, "table");
    assert_eq!(table.rows.len(), 2);
    assert_eq!(table.remaining_refs, [NodeId(5)]);
    assert_eq!(table.detail_fields.iter().map(|field| (field.reference, field.key))
        .collect::<Vec<_>>(), [(NodeId(2), "rowRange"), (NodeId(4), "rowRange")]);

    let (projection, facts) = fixture(true, 3, false, true, false);
    let document = run(&projection, &facts);
    assert!(document.tables.is_empty());
    assert_eq!(
        document.rejected[0].reason,
        "a captured row has conflicting or unavailable cell structure"
    );

    let (projection, facts) = fixture(false, 2, true, false, false);
    let document = run(&projection, &facts);
    assert!(document.tables.is_empty());
    assert_eq!(
        document.rejected[0].reason,
        "reported logical cell extents overlap"
    );
}

#[test]
fn compact_outline_delivers_the_row_and_retains_independent_cells() {
    let projected = decode(r#"{"ref":"0","role":"outline","children":[
        {"ref":"1","role":"row","name":"Wi-Fi","index":0,"selected":false,"children":[
            {"ref":"2","role":"cell","enabled":true,"focused":true,"selected":false,
             "rowRange":{"location":0,"length":1},"columnRange":{"location":0,"length":1},"children":[]}]},
        {"ref":"3","role":"row","index":1,"selected":true,"children":[
            {"ref":"4","role":"cell","enabled":true,"focused":true,"selected":true,"name":"Detail",
             "rowRange":{"location":1,"length":1},"columnRange":{"location":0,"length":1},"children":[]}]},
        {"ref":"5","role":"row","index":2,"selected":false,"children":[
            {"ref":"6","role":"cell","enabled":true,"focused":true,"selected":false,"name":"Edit",
             "capabilities":{"typeText":"available"},"rowRange":{"location":2,"length":1},
             "columnRange":{"location":0,"length":1},"children":[]}]}
    ]}"#);
    let observation = decode(r#"{"session":"driver","id":"capture","nodes":{
        "outline":{"role":"tree","structure":{"row_count":3,"column_count":1},"relations":{
            "children":{"kind":"children","targets":["row1","row3","row5"],"positions":[0,1,2],"total":3},
            "rows":{"kind":"rows","targets":["row1","row3","row5"],"positions":[0,1,2],"total":3}}},
        "row1":{"role":"row","states":{"selected":false},"structure":{"index":0},"relations":{
            "children":{"kind":"children","targets":["cell2"],"positions":[0],"total":1}}},
        "cell2":{"role":"cell","states":{"enabled":true,"selected":false},"actions":[],
            "structure":{"row_index":0,"column_index":0,"row_span":1,"column_span":1},"relations":{
            "children":{"kind":"children","targets":[],"positions":[],"total":0}}},
        "row3":{"role":"row","states":{"selected":true},"structure":{"index":1},"relations":{
            "children":{"kind":"children","targets":["cell4"],"positions":[0],"total":1}}},
        "cell4":{"role":"cell","states":{"enabled":true,"selected":true},"actions":[],
            "structure":{"row_index":1,"column_index":0,"row_span":1,"column_span":1},"relations":{
            "children":{"kind":"children","targets":[],"positions":[],"total":0}}},
        "row5":{"role":"row","states":{"selected":false},"structure":{"index":2},"relations":{
            "children":{"kind":"children","targets":["cell6"],"positions":[0],"total":1}}},
        "cell6":{"role":"cell","states":{"enabled":true,"selected":false},"actions":[{"kind":"set_value","available":true}],
            "structure":{"row_index":2,"column_index":0,"row_span":1,"column_span":1},"relations":{
            "children":{"kind":"children","targets":[],"positions":[],"total":0}}}
    },"issues":[]}"#);
    let aliases = (0..7).map(|id| (id.to_string(), NodeId(id))).collect();
    let mut projection = Projection::prepare(projected, &aliases, ProjectionOptions { compact: true, ..Default::default() }).unwrap();
    projection.work = crate::work::Work::traced(7);
    let facts = FactSnapshot { observation, facts: Value::Null, metadata: Value::Null, query: Value::Null };
    let geometry = (0..7).map(|id| (NodeId(id), crate::geometry::Box {
        space: "screen".to_owned(),
        x: 0.0,
        y: 0.0,
        width: 100.0,
        height: 20.0,
    })).collect();
    let atom_evidence = crate::geometric::layout_inputs(&projection);
    let interface = GeometricPlan::build(&GeometricContext {
        projection: &projection, geometry: &geometry, facts: Some(&facts), shapes: Some(&atom_evidence),
    }, true).unwrap();
    let mut demand = crate::content::DisplayDemand::select(&projection, &interface, &Default::default(), false).unwrap();
    let selected = select(&interface, &projection, &mut demand, &facts, &geometry);
    let options = AtomOptions { compact: true, ..AtomOptions::default() };
    let mut budget = Default::default();
    let selection = crate::render::atoms::select_fields(
        &projection, &options, demand, &Default::default(), &mut budget,
    ).unwrap();
    let atoms = crate::render::atoms::selected_atoms(&projection, &options, selection, &mut budget).unwrap();
    let mut collections = selected.finish(&atoms, &geometry).unwrap();
    let work = || {
        let result = projection.work.report(&["outline".to_owned()], false);
        result.get("roots").unwrap().get("outline").unwrap().clone()
    };
    assert_eq!(work().get("unused_atoms"), Some(&Value::Int(7)));
    let mut options = WriterOptions::default();
    options.collections = Some(&collections);
    let section = render_geometric(&interface, &projection, &atoms, &options, &mut Default::default()).unwrap().section;
    assert_eq!(collections.tables[&NodeId(0)].layout, "outline");
    assert!(section.text.lines().any(|line| line.trim_start().starts_with("1 Wi-Fi") && !line.contains(" > ")), "{}", section.text);
    assert!(section.text.lines().any(|line| line.trim_start().starts_with("3 ") && line.contains("Detail") && !line.contains(" > ")), "{}", section.text);
    assert!(!section.nodes.iter().any(|row| matches!(row.reference.as_str(), "2" | "4")));
    assert!(section.nodes.iter().any(|row| row.reference == "6"));
    assert!(section.text.lines().any(|line| line.trim_start().starts_with("6 ") && line.contains("Edit")), "{}", section.text);
    assert_eq!(collections.folded_outline_members().collect::<Vec<_>>(), [NodeId(2), NodeId(4)]);
    assert!(section.text.contains("Cells [cell (reports focus)]"));
    assert_eq!(work().get("unused_atoms"), Some(&Value::Int(0)));
    assert_eq!(work().get("prefix_only_atoms"), Some(&Value::Int(2)));
    assert_eq!(projection.by_reference("2").unwrap().reference, "2");
    assert_eq!(projection.by_reference("4").unwrap().reference, "4");
    collections.retain_unclaimed_representatives(|id| id == NodeId(3));
    assert_eq!(collections.folded_outline_members().collect::<Vec<_>>(), [NodeId(2)]);
}

#[test]
fn consecutive_unread_rows_publish_indices_and_stop_at_selection_or_a_different_read_status() {
    let mut members = vec![r#"{"ref":"1","role":"row","index":0,"children":[
        {"ref":"2","role":"cell","name":"Visible","rowRange":{"location":0,"length":1},
         "columnRange":{"location":0,"length":1},"children":[]}]}"#.to_owned()];
    let mut native = vec![r#""r1":{"role":"row","structure":{"index":0},"relations":{"children":{
        "kind":"children","targets":["cell"],"positions":[0],"total":1,"enumeration":"enumerated","evidence":"reported"}}}"#.to_owned(),
        r#""cell":{"role":"cell","name":"Visible","structure":{"row_index":0,"column_index":0,"row_span":1,"column_span":1}}"#.to_owned()];
    let mut issues = Vec::new();
    let mut names = vec![r#""r1""#.to_owned()];
    for id in 3..=10 {
        let index = id - 2;
        let selected = id == 6;
        let status = if id == 10 { "not_read" } else { "timeout" };
        names.push(format!(r#""r{id}""#));
        members.push(format!(r#"{{"ref":"{id}","role":"row","index":{index},"selected":{selected},"children":[]}}"#));
        native.push(format!(r#""r{id}":{{"role":"row","structure":{{"index":{index}}}}}"#));
        issues.push(format!(r#"{{"state":"{status}","path":["nodes","r{id}","relations","children"]}}"#));
    }
    let children = names.join(",");
    let positions = (0..names.len()).map(|i| i.to_string()).collect::<Vec<_>>().join(",");
    native.insert(0, format!(r#""table":{{"role":"table","relations":{{"children":{{"kind":"children",
        "targets":[{children}],"positions":[{positions}],"total":9,"enumeration":"enumerated","evidence":"reported"}}}}}}"#));
    let root = decode(&format!(r#"{{"ref":"0","role":"table","children":[{}]}}"#, members.join(",")));
    let aliases = (0..=10).map(|id| (id.to_string(), NodeId(id))).collect();
    let projection = Projection::prepare(root, &aliases, ProjectionOptions::default()).unwrap();
    let facts = FactSnapshot {
        observation: decode(&format!(r#"{{"session":"s","id":"c","nodes":{{{}}},"issues":[{}]}}"#, native.join(","),issues.join(","))),
        facts: Value::Null, metadata: Value::Null, query: Value::Null,
    };
    let geometry = Geometry::new();
    let atoms = plan_atoms(&projection, &AtomOptions { compact: true, ..Default::default() }).unwrap();
    let interface = GeometricPlan::build(&GeometricContext { projection: &projection, geometry: &geometry,
        facts: Some(&facts), shapes: None }, false).unwrap();
    let document = select(&interface, &projection, &mut Default::default(), &facts, &geometry).finish(&atoms, &geometry).unwrap();
    let mut options = WriterOptions::default();
    options.collections = Some(&document);
    let rendered = render_geometric(&interface, &projection, &atoms, &options, &mut Default::default()).unwrap().section;
    assert!(rendered.text.contains("Rows 3–5; Indices (0-based) 1–3 respectively; cells not read (timeout)"), "{}", rendered.text);
    assert!(rendered.text.contains("Rows 7–9; Indices (0-based) 5–7 respectively; cells not read (timeout)"));
    assert!(rendered.text.lines().any(|line| line.trim_start().starts_with("6 ") && line.contains("selected")));
    assert!(rendered.text.lines().any(|line| line.trim_start().starts_with("10 ")));
    assert_eq!(rendered.nodes.len(), 11);
}

#[test]
fn proven_header_survives_one_missing_cell_frame_but_not_a_contradiction() {
    let (projection, facts, mut geometry) = viewport_fixture(false);
    geometry.get_mut(&NodeId(0)).unwrap().height = 120.;
    let mut cell = geometry.remove(&NodeId(7)).unwrap();
    let document = run_with_geometry(&projection, &facts, &geometry);
    let table = &document.tables[&NodeId(1)];
    assert_eq!(table.layout, "viewport-table");
    assert_eq!(table.rows.iter().map(|r| r.reference).collect::<Vec<_>>(), [NodeId(6),NodeId(9),NodeId(12)]);
    cell.x = 100.;
    geometry.insert(NodeId(7), cell);
    let document = run_with_geometry(&projection, &facts, &geometry);
    assert!(document.tables[&NodeId(1)].remaining_refs.contains(&NodeId(6)));
}
include!(concat!(env!("CARGO_MANIFEST_DIR"), "/../../../../tests/native/accessibility/collections.rs"));
