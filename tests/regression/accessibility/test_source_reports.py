# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The display policy can inspect confirmed facts without interpreting a formatted line."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_read_work import numbered, traced_capture
from regression.test_migrated_read_projection import macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def reports(engine, raw):
    capture = traced_capture(engine, raw)
    snapshot = numbered(capture)
    prepared = prepare_snapshot(snapshot, public_api=True, trace=True)
    text = DisplayDocument.tree(prepared).text
    work = capture.read_work()
    evidence = capture.read_evidence()
    assert capture.read_work() == work
    assert work["geometry_builds"] == 1
    return evidence, text


@pytest.mark.parametrize("role", ["Text", "Group"])
@pytest.mark.parametrize(
    ("control", "content", "extra", "expected"),
    [
        (True, True, None, "true"),
        (True, False, None, "true"),
        (False, True, None, "false"),
        (False, False, None, "false"),
        (None, True, None, "unknown"),
        (False, False, True, "conflict"),
        (True, False, True, "true"),
        (False, False, "partial", "unknown"),
        (False, False, "error", "unknown"),
        (False, False, "pooled", "false"),
    ],
)
def test_explicit_classification_is_independent_of_role_and_content(native_read, role, control, content, extra, expected):
    raw = observation("windows")
    raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["value"]))
    child = uia_node("value", role, "Amount", (10, 10, 40, 20), "root", [], IsContentElement=content)
    raw["nodes"].append(child)
    if control is not None:
        flag = property_row("windows.uia", "IsControlElement", provider_value(control))
        if extra == "partial":
            flag["read"] = {"complete": False}
        if extra == "error":
            flag = property_row("windows.uia", "IsControlElement", None, state="error")
        if extra == "pooled":
            raw["propertyPool"] = [flag]
            flag = {"property": 0}
        child["properties"].append(flag)
        if isinstance(extra, bool):
            child["properties"].append(property_row("windows.uia", "IsControlElement", provider_value(extra)))
    evidence, body = reports(native_read, raw)
    assert "Amount" in body
    assert "Amount" not in json.dumps(evidence)
    assert evidence["value"]["control"] == expected
    assert evidence["value"]["content"] == str(content).lower()


@pytest.mark.parametrize(
    ("size", "shape"),
    [(None, "Missing"), ((0, 12), "ZeroWidth"), ((2, 0), "ZeroHeight"), ((15, 20), "Positive"), ((-1, 4), "Negative")],
)
def test_original_geometry_and_independent_commands_survive_presentation(native_read, size, shape):
    raw = observation("macos")
    box = (12, 30, *size) if size else None
    raw["nodes"] = [
        macos_node("root", "AXWindow", "Editor", children=["bar"]),
        macos_node("bar", "AXToolbar", "Menu", children=["b"], box=box, action="AXShowMenu"),
        macos_node("b", "AXButton", "Save", children=[], box=box, action="AXPress"),
    ]
    evidence, body = reports(native_read, raw)
    assert evidence["b"]["shape"] == shape
    assert evidence["bar"]["shape"] == shape
    assert evidence["bar"]["direct_commands"] == evidence["b"]["direct_commands"] == 1
    assert evidence["b"]["catalogue"] == "complete"
    assert evidence["root"]["catalogue"] == "unavailable"
    assert "Save" in body and "Actions: AXShowMenu" in body
    assert traced_capture(native_read, raw, trace=False).read_evidence() is None
