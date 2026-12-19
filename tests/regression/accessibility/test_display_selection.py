# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Selection must be independently inspectable before any materialized display object."""

from collections import Counter

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument
from manual.observation_work import controls

from regression.accessibility.test_compound_caption_delivery import uia_node, wrapper_frame
from regression.accessibility.test_control_display_text import button_frame
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_read_work import numbered, traced_capture
from regression.test_migrated_read_projection import ax_field, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import PROVIDERS, observation, property_row, provider_value


def render(snapshot):
    return DisplayDocument.tree(prepare_snapshot(snapshot, trace=True, public_api=True)).text


def inventory(cap):
    work = cap.read_work(details=True)
    planned = Counter(
        (item["plan"], item["owner"], item["source"], item["slot"])
        for item in work["demands"]
    )
    built = Counter(
        (item["plan"], item["owner"], item["source"], item["slot"])
        for item in work["instances"]
    )
    assert planned == built and set(built.values()) == {1}
    root = work["roots"]["root"]
    assert root["atom_rebuilds"] == root["slot_rebuilds"] == 0
    assert root["unplanned_atoms"] == root["unplanned_slots"] == 0
    assert root["unused_slots"] == root["unused_atoms"] == 0
    return work


@pytest.mark.parametrize("platform", ["macos", "windows"])
@pytest.mark.parametrize("action", ["empty", "missing", "independent", "partial"])
def test_shared_parent_title_never_allocates_a_discarded_slot(native_read, platform, action):
    cap = traced_capture(native_read, wrapper_frame(platform, action, help_text="Check permission"))
    snap = numbered(cap)
    text = render(snap)
    assert "Parent [1 container" in text and "2 button Save" in text
    assert "Check permission" in text and "Save" in snap.numbered.element_details("1", [])
    assert text.count("Save") == (1 if action == "empty" else 2)
    work = cap.read_work(details=True)
    assert work["roots"]["root"]["unused_slots"] == 0
    names = {item["owner"] for item in inventory(cap)["demands"] if item["slot"] == "name"}
    assert (1 in names) == (action != "empty")
    assert 2 in names


def links(count, conflict=False):
    raw = observation("macos")
    ids = [str(i) for i in range(count)]
    raw["nodes"] = [macos_node("root", "AXWindow", "Sensitive title", children=ids)]
    for token in ids:
        child = macos_node(token, "AXLink", "Open", children=[], action="AXPress")
        tail = "other" if conflict and token == ids[-1] else "one"
        child["properties"].append(ax_field("AXURL", "https://example.test/" + tail))
        raw["nodes"].append(child)
    return raw


@pytest.mark.parametrize("conflict", [False, True])
def test_field_selection_is_complete_even_if_cancelled_before_first_atom(native_read, conflict):
    cap = traced_capture(native_read, links(128, conflict))
    snap = numbered(cap)

    def at_boundary():
        if cap.read_work()["roots"].get("root", {}).get("display_plans"):
            raise TimeoutError("stop after selection")

    with pytest.raises(TimeoutError, match="stop after selection"):
        snap.numbered.prepare(checkpoint=at_boundary, trace=True)
    work = cap.read_work(details=True)
    assert not work["instances"] and "Sensitive title" not in repr(work)
    assert Counter(row["slot"] for row in work["demands"]) == {
        None: 129, "name": 129, **({"url": 128} if conflict else {}),
    }
    assert all(row["owner"] == row["source"] for row in work["demands"])
    assert render(snap).count("URL: https://example.test/") == (128 if conflict else 0)
    again = cap.read_work(details=True)
    assert again["roots"]["root"]["display_plans"] == 2
    assert {row["plan"] for row in again["instances"]}.isdisjoint(row["plan"] for row in work["demands"])


@pytest.mark.parametrize("conflict", [False, True])
def test_url_peers_are_trace_only_references_and_do_not_change_the_document(native_read, conflict):
    bodies = []
    for trace in (False, True):
        cap = traced_capture(native_read, links(4, conflict), trace=trace)
        snap = numbered(cap, 99)
        prepared = prepare_snapshot(snap, trace=trace, public_api=True)
        bodies.append(DisplayDocument.tree(prepared).text)
        (root,) = prepared.handle.presentation_evidence()
        if trace:
            assert root["url_peers"] == ([] if conflict else [["100", "101", "102", "103"]])
        else:
            assert root.get("url_peers") is None
        assert "https://example.test/one" in snap.numbered.element_details("100", [])
        assert bodies[-1].count("URL: https://example.test/") == (4 if conflict else 0)
    assert bodies[0] == bodies[1]


def test_rebindings_belong_to_separate_selections_not_rebuilds(native_read):
    cap = traced_capture(native_read, controls(100, 4, menu=True))
    for offset in (0, 99):
        snap = numbered(cap, offset)
        assert "AXShowMenu" in render(snap)
        assert "AXShowMenu" in render(snap)
    work = inventory(cap)
    assert len({row["plan"] for row in work["demands"]}) == 2
    root = work["roots"]["root"]
    assert root["layout_builds"] == 1 and root["display_plans"] == 2
    assert root["atom_builds"] == root["selected_atoms"] == 204
    assert root["slot_builds"] == root["selected_slots"] == 202


@pytest.mark.parametrize("members", [2, 11, 12])
def test_blocked_window_materializes_inline_recovery_only_for_a_possible_overview(native_read, members):
    raw = button_frame("DEG", name="Angle")
    extra = [f"item{i}" for i in range(members - 2)]
    raw["nodes"][0]["properties"][-1] = uia_relation("RawViewChildren", ["button", *extra])
    for i, token in enumerate(extra):
        item = uia_node(
            token, "Button", f"Select document {i} " + "Long title " * 16,
            (20, 60 + 40 * i, 100, 36), "root", [], IsEnabled=True,
        )
        item["properties"].append(raw["nodes"][1]["properties"][-1])
        raw["nodes"].append(item)

    cap = traced_capture(native_read, raw)
    snap = numbered(cap)
    view = snap.numbered.prepare(window=(5, False, None, [3], True, True), trace=True).render(False)
    caption = '1 button Angle [text 2: "DEG"], Secondary Actions: Invoke.Invoke'
    if members < 12:
        assert caption in view.text() and view.content_directory() is None
    else:
        assert "Blocked background overview: window 5" in view.text()
        directory, recovered = view.content_directory()
        assert "elements 1–12" in directory
        assert caption in recovered and '"native":"label"' in recovered and "Select document 9" in recovered
    root = inventory(cap)["roots"]["root"]
    assert root["inline_sources"] == 1
    assert root["recovery_atoms"] == (1 if members == 12 else 0)
    assert root["selected_atoms"] == members + root["recovery_atoms"]


@pytest.mark.parametrize("compact, public", [(True, True), (False, True), (True, False), (False, False)])
@pytest.mark.parametrize("platform, role, current, changed, attribute, reports, incorrect", [
    ("macos", "AXSlider", 25, 26, "AXValue", {"AXMaxValue": 100}, "100"),
    ("linux", "slider", 25, 26, "Value.currentValue", {"Value.maximumValue": 100, "Value.minimumIncrement": 2}, "2"),
    ("windows", "ControlType.Slider", 25, 26, "RangeValue.Value", {"RangeValue.Maximum": 100}, "100"),
    ("windows", "ControlType.Edit", "Project A", "Project B", "Value.Value", {"IsOffscreen": False}, "false"),
    ("windows", "ControlType.CheckBox", "region", "country", "Value.Value",
     {"Toggle.ToggleState": "On", "ItemStatus": "pending"}, "pending"),
])
def test_auxiliary_fields_cannot_overwrite_the_value_or_its_change(
    native_read, compact, public, platform, role, current, changed, attribute, reports, incorrect,
):
    def view(value):
        raw = observation(platform)
        source = PROVIDERS[platform][0]
        props = raw["nodes"][0]["properties"]
        props[0]["value"] = provider_value(role)
        props.append(property_row(source, attribute, provider_value(value)))
        props.extend(property_row(source, key, provider_value(data)) for key, data in reports.items())
        snapshot = numbered(traced_capture(native_read, raw))
        prepared = prepare_snapshot(snapshot, compact=compact, public_api=public)
        return snapshot, DisplayDocument.tree(prepared).scoped(("window",))

    before, after = view(current), view(changed)
    for value, (snapshot, document) in ((current, before), (changed, after)):
        line = document.text.splitlines()[0]
        scalar = line.split("Value: ", 1)[1].split(", ", 1)[0]
        assert scalar == str(value) and scalar != incorrect
        assert str(value) in snapshot.numbered.element_details("0", [])
        if role in ("slider", "AXSlider", "ControlType.Slider"):
            assert "Maximum: 100" in line
        if platform == "linux":
            assert "Small step: 2" in line
        if role == "ControlType.CheckBox":
            assert "Item status: pending" in line and "(on)" in line
    assert f"Value: {changed}" in delta(before, after)


@pytest.mark.parametrize("compact, public", [(True, True), (False, True), (True, False), (False, False)])
def test_missing_input_value_stays_unknown_even_with_a_valid_item_status(native_read, compact, public):
    raw = observation("windows")
    props = raw["nodes"][0]["properties"]
    props[0]["value"] = provider_value("ControlType.Edit")
    props.append(property_row("windows.uia", "ItemStatus", provider_value("pending")))
    snap = numbered(traced_capture(native_read, raw))
    line = DisplayDocument.tree(prepare_snapshot(snap, compact=compact, public_api=public)).text.splitlines()[0]
    assert "Item status: pending" in line and "Value: <unavailable>" in line
