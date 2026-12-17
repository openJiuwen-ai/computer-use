# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An independent input needs its own reference even when the control has no label."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot

from regression.accessibility.test_enabled_reports import FEATURES, control
from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


@pytest.mark.parametrize(
    "platform,role,evidence,label",
    [
        ("macos", "AXGroup", [("AXEditable", True)], "editable"),
        ("macos", "AXGroup", [("settable.AXFocused", True)], "focusable"),
        ("windows", "ControlType.Group", [("IsKeyboardFocusable", True)], "focusable"),
        ("linux", "panel", [("focusable", True), ("interfaces", ["Component"])], "focusable"),
        ("linux", "panel", [("editable", True)], "editable"),
    ],
)
def test_independent_unnamed_input_survives_recovery(native_read, platform, role, evidence, label):
    options = {"role": role, "title": "", "actions": False}
    absent = control(native_read, platform, True, **options)
    present = control(native_read, platform, True, extra=evidence, **options)
    assert "0" not in absent[1].parts[0].prepared.refs
    assert present[0].refs == absent[0].refs
    assert f"0 container ({label})" in present[1].text
    assert "text-input" not in present[1].text and "clickable" not in present[1].text
    for report in ("conflict", "partial"):
        unresolved = control(native_read, platform, True, report, extra=evidence, **options)
        text = delta(unresolved, present)
        assert f"0 container ({label})" in text and "No longer individually displayed" not in text
        assert "enabled unknown" in delta(present, unresolved)


@pytest.mark.parametrize("child", ["AXGroup", "AXButton"])
def test_focusable_parent_remains_a_wrapper_even_if_its_child_was_pruned(native_read, child):
    raw = observation("macos")
    group = macos_node("root", "AXGroup", "", children=["child"])
    group["properties"].extend([ax_field("AXEnabled", True), ax_field("settable.AXFocused", True)])
    inner = macos_node("child", child, "Apply" if child == "AXButton" else "", children=[])
    raw["nodes"] = [group, inner]
    for item in raw["nodes"]:
        item["properties"].append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
    frame = native_read.open_read_frame("json", json.dumps(raw).encode(), 65536)
    snap = NativeSnapshot.number(frame.capture("window", FEATURES), {"root": "0", "child": "1"})
    prepared = prepare_snapshot(snap)
    assert "0" not in prepared.refs
    assert ("1" in prepared.refs) == (child == "AXButton")


@pytest.mark.parametrize(
    "key,value", [("AXValue", "Current"), ("AXHelp", "Help text"), ("AXIdentifier", "Known control")]
)
def test_compact_group_with_existing_content_needs_no_extra_focus_hint(native_read, key, value):
    options = {"role": "AXGroup", "title": "", "actions": False}
    initial = control(native_read, "macos", True, extra=[(key, value)], **options)
    extra = control(native_read, "macos", True, extra=[(key, value), ("settable.AXFocused", True)], **options)
    assert initial[1].text and initial[1].text == extra[1].text
    assert delta(initial, extra) == "Tree: unchanged"


@pytest.mark.parametrize(
    "platform,role,key",
    [
        ("macos", "AXGroup", "AXEditable"),
        ("linux", "panel", "editable"),
        ("windows", "ControlType.Group", "IsKeyboardFocusable"),
    ],
)
def test_unnamed_input_hints_stay_within_observed_scope(native_read, platform, role, key):
    options = {"role": role, "title": "", "actions": False, "extra": [(key, True)]}
    blocked = control(native_read, platform, True, scope="applicationContent", **options)
    disabled = control(native_read, platform, False, **options)
    for text in (blocked[1].text, disabled[1].text):
        assert "editable" not in text and "focusable" not in text
    assert "disabled" in disabled[1].text


@pytest.mark.parametrize(
    "platform,role,key", [("windows", "ControlType.Group", "IsKeyboardFocusable"), ("linux", "panel", "focusable")]
)
def test_only_a_focus_report_is_not_a_confirmed_focus_route(native_read, platform, role, key):
    options = {"role": role, "title": "", "actions": False, "features": []}
    negative = control(native_read, platform, True, extra=[(key, False)], **options)
    reported = control(native_read, platform, True, extra=[(key, True)], **options)
    assert reported[1].text == "0 container (reported focusable)"
    assert reported[1].text in delta(negative, reported)
    assert "focusable" not in negative[1].text


def test_cleared_editable_group_stays_addressable_alongside_its_button(native_read):
    def read(text):
        raw = observation("macos")
        group = macos_node("input", "AXGroup", "", children=["child"], action="AXScrollToVisible")
        group["properties"].extend([ax_field("AXEditable", True), ax_field("AXValue", text)])
        raw["nodes"] = [
            macos_node("root", "AXWindow", "Form", children=["input"]),
            group,
            macos_node("child", "AXButton", "Choose", children=[], action="AXPress"),
        ]
        return document(native_read, raw)

    previous, current = read("Draft"), read("")
    assert previous[0].refs == current[0].refs
    assert "1 container (editable) Value: Draft" in previous[1].text
    assert "2 button Choose" in current[1].text
    cleared = '1 container (editable) Value: ""'
    assert cleared in current[1].text and cleared in delta(previous, current)
    assert "text-input" not in current[1].text
