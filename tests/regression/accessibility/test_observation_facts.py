# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Offline observation evidence must not infer display ownership from a text match."""

import json
from copy import deepcopy

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails
from computer_use.interaction.read.presentation.rendering.document import render_document
from manual import observation_facts as audit
from manual.observation_facts import observation_facts

from regression.accessibility.test_compound_caption_delivery import record
from regression.test_migrated_read_projection import macos_node, number_capture
from regression.test_migrated_read_provider_facts import PROVIDERS, observation, property_row, provider_value, value


def prepare(engine, raw):
    snapshot = number_capture(engine, raw)
    prepared = prepare_snapshot(snapshot, public_api=True)
    return snapshot, prepared, DisplayDocument.tree(prepared).scoped(("window",))


@pytest.mark.parametrize("platform", PROVIDERS)
def test_native_order_status_details_and_unread_objects_survive_the_join(native_read, platform):
    raw = observation(platform)
    source, kind, _, _, name = PROVIDERS[platform]
    raw["nodes"][0]["properties"].extend(
        [
            property_row(source, name, value("second title")),
            property_row(source, "Empty", value("")),
            property_row(source, "Null", value(None)),
            property_row(source, 32001, None, state="error", read={"issues": [{"reason": "failure"}]}),
            property_row(source, "Partial", value("part"), read={"complete": False}),
        ]
    )
    raw["nodes"].append(
        {
            "id": "outside",
            "kind": "element",
            "source": source,
            "nativeType": kind,
            "properties": None,
            "read": {"issues": [{"reason": "outside_window_scope"}]},
        }
    )
    original = deepcopy(raw)
    snapshot, prepared, document = prepare(native_read, raw)
    baseline = ComparisonDocument.capture(document).to_data()
    facts = observation_facts(raw, snapshot, prepared, document=document)
    assert json.loads(json.dumps(facts, allow_nan=False)) == facts
    assert facts["platform"] == platform and facts["scope"] == ["window"]
    root, outside = facts["nodes"]
    assert (root["id"], root["ref"], root["details_element"]) == ("root", "0", 0)
    assert root["prepared_target"] and root["body_record"]
    assert root["observed"] and root["role"] == "window"
    props = root["properties"]
    assert [row["index"] for row in props] == list(range(7))
    assert props[1]["key"] == props[2]["key"] == [source, name]
    assert props[3]["value_kind"] == "empty_string" and props[4]["value_kind"] == "null"
    assert props[5]["key"] == [source, 32001] and props[5]["state"] == "error"
    assert props[6]["complete"] is False and props[6]["disposition"] == "unknown"
    assert outside["properties"] is None and not outside["prepared_target"] and not outside["body_record"]
    assert (outside["ref"], outside["details_element"]) == ("1", 1)
    assert "not_read" in CapturedElementDetails.from_document(document)(1).text
    assert not outside["observed"] and outside["issues"] == ["outside_window_scope"]
    assert raw == original and ComparisonDocument.capture(document).to_data() == baseline


def test_pooled_windows_keys_and_incomplete_reads_point_back_to_the_same_original(native_read):
    raw = observation("windows")
    raw["readMetadata"] = [{"complete": False}]
    raw["propertyPool"] = [property_row("windows.uia", "ItemStatus", value(""), read={"metadataRead": 0})]
    raw["nodes"][0]["properties"].append({"property": 0})
    snapshot, prepared, _ = prepare(native_read, raw)
    item = observation_facts(raw, snapshot, prepared)["nodes"][0]["properties"][2]
    assert item["key"] == ["windows.uia", "ItemStatus"] and item["pool"] == 0
    assert item["index"] == 2 and item["value_kind"] == "empty_string" and item["complete"] is False
    assert item["disposition"] == "unknown" and raw["nodes"][0]["properties"][2] == {"property": 0}


def identical_controls(engine):
    raw = observation("macos")
    keys = [f"key-{i}" for i in range(9)]
    message = "Insert the selected digit"
    raw["nodes"] = [macos_node("root", "AXWindow", message, children=keys)]
    for index, key in enumerate(keys):
        box = (94 * (index % 3), 55 * (index // 3), 91, 53)
        item = macos_node(key, "AXButton", "Same", box=box, children=[], action="AXPress")
        item["properties"].append(property_row("macos.ax", "AXHelp", value(message)))
        raw["nodes"].append(item)
    return raw, *prepare(engine, raw)


def test_shared_field_uses_numbered_members_and_verified_full_line_not_coinciding_text(native_read):
    raw, snapshot, prepared, document = identical_controls(native_read)
    facts = observation_facts(raw, snapshot, prepared, document=document)
    declaration = next(item for item in facts["shared"] if item["field"] == "Help")
    full = render_document(document, public_api=True)
    line = full.split("\n")[declaration["full_line"] - 1]
    assert "Elements 1–9 all have Help: Insert the selected digit" in line
    assert declaration["members"] == [str(i) for i in range(1, 10)]
    root, *buttons = facts["nodes"]
    assert root["properties"][1]["disposition"] == "unknown"
    for index, node in enumerate(buttons):
        assert (node["ref"], node["id"]) == (str(index + 1), f"key-{index}")
        assert node["bounds"]["x"] == 94 * (index % 3) and node["parent_ref"] == "0"
        prop = node["properties"][-1]
        assert prop["disposition"] == "shared" and prop["full_line"] == declaration["full_line"]
        assert node["properties"][1]["disposition"] == "unknown"


@pytest.mark.parametrize("missing", ["shared", "visible_lines"])
def test_unavailable_comparison_evidence_does_not_guess_from_visible_text(native_read, monkeypatch, missing):
    raw, snapshot, prepared, document = identical_controls(native_read)
    data = ComparisonDocument.capture(document).to_data()
    data["trees"][0].pop(missing)
    monkeypatch.setattr(ComparisonDocument, "to_data", lambda self: data)
    facts = observation_facts(raw, snapshot, prepared, document=document)
    assert missing in facts["unavailable"]
    assert not facts["shared"]
    assert all(node["properties"][-1]["disposition"] == "unknown" for node in facts["nodes"])


def test_document_prefix_shifts_lines_and_repeated_text_cannot_prove_a_position(native_read):
    raw, snapshot, prepared, document = identical_controls(native_read)
    original = observation_facts(raw, snapshot, prepared, document=document)["shared"][0]
    with_prefix = DisplayDocument.join(("Window title", document))
    shifted = observation_facts(raw, snapshot, prepared, document=with_prefix)
    assert shifted["shared"][0]["full_line"] == original["full_line"] + 1
    repeated = render_document(document, public_api=True).split("\n")[original["full_line"] - 1]
    ambiguous = observation_facts(raw, snapshot, prepared, document=DisplayDocument.join((repeated, document)))
    assert ambiguous["shared"][0]["full_line"] is None
    assert ambiguous["nodes"][1]["properties"][-1]["disposition"] == "unknown"


def test_same_number_in_another_capture_is_not_provenance(native_read):
    raw, snapshot, prepared, document = identical_controls(native_read)
    other = deepcopy(raw)
    other["read"]["details"][0][1] = value("other-capture")
    with pytest.raises(ValueError, match="Raw observation"):
        observation_facts(other, snapshot, prepared)
    with pytest.raises(ValueError, match="numbered snapshot"):
        observation_facts(raw, prepare(native_read, raw)[0], prepared, document=document)


def test_recorded_value_objects_keep_an_ordered_source_without_an_invented_binding(native_read):
    raw = observation("linux")
    raw["nodes"].append(
        {
            "id": "extra",
            "source": "linux.atspi",
            "kind": "native_value",
            "nativeType": "Record",
            "properties": [property_row("linux.atspi", "name", value("原窗口"))],
        }
    )
    snapshot, prepared, _ = prepare(native_read, raw)
    node = observation_facts(raw, snapshot, prepared)["nodes"][1]
    assert node["ref"] is node["details_element"] is None
    assert node["properties"][0]["disposition"] == "unknown"
    assert not node["prepared_target"] and not node["body_record"]


@pytest.mark.parametrize("complete", [True, False])
def test_shared_explanations_do_not_move_the_action_keys(native_read, monkeypatch, complete):
    raw = observation("linux")
    commands = [{"name": "activate", "description": "Use this cell"}]
    raw["nodes"][0]["properties"].append(
        property_row("toolkit", "actions", provider_value(commands), read={"complete": complete})
    )
    snapshot, prepared, document = prepare(native_read, raw)
    # The declaration identifies explanations only. A catalogue may include independent command keys.
    declaration = {"field": "Action descriptions", "members": ["0"], "full_line": 4}
    monkeypatch.setattr(audit, "_comparison", lambda *args: ({"0": {"parent": None}}, [declaration]))
    prop = observation_facts(raw, snapshot, prepared, document=document)["nodes"][0]["properties"][-1]
    assert prop["disposition"] == "unknown"
    assert prop.get("shared_descriptions_line") == (4 if complete else None)


def test_trace_identifies_the_owner_of_a_folded_caption_without_changing_its_reference(native_read):
    snapshot, original = record(native_read)
    traced = prepare_snapshot(snapshot, public_api=True, trace=True)
    assert DisplayDocument.tree(traced).text == original.text
    (root,) = traced.handle.presentation_evidence()
    assert any(stage["calls"] and stage["changes"] for stage in root["stages"])
    (caption,) = [item for item in root["elisions"] if item["source"] == "3"]
    assert caption["resolved"] == ["2"] and caption["rule"]
    assert snapshot.refs["3"] == "caption"
    assert any(row["source"] == "2" and row["target"] == "2" for row in root["fields"])
    assert any("2" in block["members"] for block in root["layout"])
    assert json.loads(json.dumps(root)) == root
    independent, _ = record(native_read, action="independent")
    (ordinary,) = prepare_snapshot(independent, public_api=True).handle.presentation_evidence()
    assert ordinary["stages"] is None
    assert all(item["source"] != "3" for item in ordinary["elisions"])


def test_observation_joins_the_prepared_trace_without_claiming_provider_provenance(native_read):
    raw = observation("macos")
    snapshot = number_capture(native_read, raw)
    plain = observation_facts(raw, snapshot, prepare_snapshot(snapshot, public_api=True))
    assert "stage_trace" in plain["unavailable"]
    traced = observation_facts(raw, snapshot, prepare_snapshot(snapshot, public_api=True, trace=True))
    assert "stage_trace" not in traced["unavailable"]
    assert "elisions" not in traced["unavailable"]
    assert traced["projection"][0]["stages"] and traced["projection"][0]["root"] == "0"
    assert traced["nodes"] == plain["nodes"]


@pytest.mark.parametrize("platform", PROVIDERS)
def test_provider_to_numbered_slot_uses_this_preparation_and_never_repeats_the_text(native_read, platform):
    raw = observation(platform)
    snapshot, prepared, document = prepare(native_read, raw)
    traced = observation_facts(raw, snapshot, prepared, document=document)
    (root,) = traced["nodes"]
    name = next(item for item in root["normalization"] if item["key"] == "name")
    assert name["path"] == ["name"] and name["representation"] == "field"
    assert name["property_index"] == 1 and name["attributes"] == ["name"]
    assert "原窗口" not in json.dumps(root["normalization"], ensure_ascii=False)
    slots = [traced["projection"][part]["fields"][index] for part, index in name["dispositions"]]
    assert any(row["attribute"] == "name" and row["source"] == root["ref"] for row in slots)
    # Finding a disposition is independent from actual publication in a diff.
    assert root["properties"][1]["disposition"] == "unknown"


def test_normalization_does_not_attach_a_single_origin_to_repeated_provider_fields(native_read):
    raw = observation("macos")
    row = raw["nodes"][0]
    row["properties"].extend([property_row("macos.ax", "AXTitle", value("原窗口")),
                              property_row("macos.ax", "AXHelp", value("原窗口"))])
    snapshot, prepared, _ = prepare(native_read, raw)
    (root,) = observation_facts(raw, snapshot, prepared)["nodes"]
    paths = {item["key"]: item for item in root["normalization"]}
    assert paths["name"]["property_index"] is None
    assert paths["help"]["property_index"] == 3
    assert paths["help"]["attributes"] == ["help"]
    assert paths["help"]["dispositions"] != paths["name"]["dispositions"]


def capture_facts(engine, raw, *, trace):
    body = json.dumps(raw).encode()
    frame = engine.open_read_frame("json", body, len(body), trace=trace)
    capture = frame.capture("window", [])
    snapshot = NativeSnapshot.number(capture, {token: str(i) for i, token in enumerate(capture.source_tokens)})
    prepared = prepare_snapshot(snapshot, public_api=True, trace=trace)
    return observation_facts(raw, snapshot, prepared), render_document(DisplayDocument.tree(prepared), public_api=True)


@pytest.mark.parametrize("platform", PROVIDERS)
def test_trace_records_actual_query_positions_including_generated_provider_keys(native_read, platform):
    source, _, _, _, name = PROVIDERS[platform]
    raw = observation(platform)
    duplicate = property_row(source, name, value("原窗口"))
    if platform == "windows":
        raw["propertyPool"] = [duplicate]
        duplicate = {"property": 0}
    raw["nodes"][0]["properties"].extend([
        property_row("toolkit", "actions", provider_value([{"name": "Toggle"}]), read={"complete": True}),
        duplicate,
        property_row(source, 32001, value("原窗口"), arguments=[value(1)]),
        property_row("toolkit", name, value("原窗口")),
    ])
    trace, rendered = capture_facts(native_read, raw, trace=True)
    plain, original = capture_facts(native_read, raw, trace=False)
    assert original == rendered
    (node,) = trace["nodes"]
    assert "provider_inputs" not in trace["unavailable"]
    assert "provider_inputs" in plain["unavailable"]
    assert all("provider" not in p for p in plain["nodes"][0]["properties"])
    props = node["properties"]
    assert props[1]["provider"] == name and props[1]["normalization_path"] == ["name"]
    assert "provider" not in props[2]
    assert props[3]["provider"] == f"{source}::{name}#3"
    assert props[4]["provider"] == f"{source}::32001#4"
    assert props[5]["provider"] == f"toolkit::{name}#5"
    paths = {item["key"]: item for item in node["normalization"]}
    assert paths["name"]["property_index"] == 1
    assert all(prop["disposition"] == "unknown" for prop in props)
    assert "原窗口" not in json.dumps(props, ensure_ascii=False)


def test_trace_preserves_native_positions_around_a_relation_and_distinct_node_ids(native_read):
    raw = observation("macos")
    raw["nodes"] = [
        macos_node("root", "AXWindow", "标题", children=["child"], box=(20, 20, 300, 200)),
        macos_node("child", "AXButton", "标题", children=[], action="AXPress"),
    ]
    raw["nodes"][1]["properties"].append(property_row("macos.ax", "AXHelp", value("标题")))
    trace, rendered = capture_facts(native_read, raw, trace=True)
    assert rendered == capture_facts(native_read, raw, trace=False)[1]
    root, child = trace["nodes"]
    assert all("provider" not in p for p in root["properties"] if p["key"][1] == "AXChildren")
    assert root["properties"][-1]["provider"] == "AXSize"
    assert child["properties"][-1]["normalization_path"] == ["help"]
    assert child["properties"][-1]["provider"] == "AXHelp"


@pytest.mark.parametrize("name", ["ItemType", "IsControlElement"])
@pytest.mark.parametrize("payload", [None, {"bytes": "QUJD"}])
def test_failed_supplement_cannot_invalidate_the_next_status(native_read, name, payload):
    raw = observation("windows")
    source = "windows.uia"
    props = raw["nodes"][0]["properties"]
    props.append(property_row(source, name, value(payload, "providerBlob")))
    props.append(property_row(source, "ItemStatus", value("Pending")))
    traced, text = capture_facts(native_read, raw, trace=True)
    assert "Item status: Pending" in text
    assert text == capture_facts(native_read, raw, trace=False)[1]
    (node,) = traced["nodes"]
    first, second = node["properties"][-2:]
    assert first["normalization_path"] == ["supplements", name]
    assert second["normalization_path"] == ["supplements", 0, "value"]
    snapshot, _, doc = prepare(native_read, raw)
    detail = CapturedElementDetails.from_document(doc)(int(snapshot.aliases["root"])).text
    assert '"item_status","value":"Pending"' in detail
    assert f'"path":["nodes","root","supplements","{name}"]' in detail
    assert '"supplements[0].value" status' not in detail
    if name == "IsControlElement":
        assert "Provider declaration is not a boolean." in detail
    if payload is not None:
        assert "Binary provider content" in detail


@pytest.mark.parametrize("complete", [False, True])
def test_traced_supplement_follows_its_exact_provider_slot_even_when_partial(native_read, complete):
    raw = observation("windows")
    source = "windows.uia"
    raw["propertyPool"] = [
        property_row(source, "ItemStatus", value("Pending"), read={"complete": complete}),
    ]
    raw["nodes"][0]["properties"].extend(
        [
            property_row(source, "ItemType", value("Pending")),
            {"property": 0},
            property_row(source, "ItemStatus", value("Pending"), arguments=[value(1)]),
        ]
    )
    traced, text = capture_facts(native_read, raw, trace=True)
    plain, original = capture_facts(native_read, raw, trace=False)
    assert text == original
    assert ("Item status: Pending" in text) is complete
    (node,) = traced["nodes"]
    paths = {item["key"]: item for item in node["normalization"]}
    assert paths["supplements[0]"]["property_index"] == 2
    assert paths["supplements[1]"]["property_index"] == 3
    assert paths["supplements[2]"]["property_index"] == 4
    assert paths["supplements[1]"]["attributes"] == (["itemStatus"] if complete else [])
    assert all(
        item["property_index"] is None
        for item in plain["nodes"][0]["normalization"]
        if item["key"].startswith("supplements[")
    )
