# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local command spelling for a measured set of markers with distinct identities."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_contextual_members import commands
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_read_work import numbered
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation


def markers(
    platform="macos",
    *,
    extra=None,
    complete=True,
    move=0,
    shape=30,
    role=None,
    count=6,
    disabled=False,
    interactive=False,
    focus=True,
    press=True,
    last=True,
):
    raw = observation(platform)
    keys = [f"point{i}" for i in range(count)]
    box = (-90, 40, 380, 300)
    if platform == "macos":
        parent = macos_node("canvas", "AXImage", "Plan", box=box, children=keys)
        parent["properties"].append(ax_relation("AXParent", ["root"]))
        raw["nodes"] = [macos_node("root", "AXWindow", "Design", children=["canvas"]), commands(parent)]
    else:
        raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["canvas"]))
        raw["nodes"].append(commands(uia_node("canvas", "Image", "Plan", box, "root", keys)))
    for i, key in enumerate(keys):
        x, y = [(0, 88), (58, 146), (217, 79), (-43, 171), (31, 265), (223, 125)][i]
        bounds = (x + (move if i == 2 else 0), y, shape if i == 2 else 30, 30)
        name = f"Station {i}" if last or i != count - 1 else ""
        enabled = not (disabled and i == 2)
        focusable = interactive and (i != 2 or focus)
        if platform == "macos":
            node = macos_node(key, role or "AXUnknown", name, box=bounds, children=[])
            node["properties"].extend([ax_relation("AXParent", ["canvas"]), ax_field("AXEnabled", enabled)])
            actions = ["AXCancel", "AXShowMenu"]
            if interactive:
                node["properties"].append(ax_field("settable.AXFocused", focusable))
                if press or i != 2:
                    actions.insert(0, "AXPress")
        else:
            node = uia_node(
                key, role or "Image", name, bounds, "canvas", [], IsEnabled=enabled, IsKeyboardFocusable=focusable
            )
            actions = ["Invoke.Invoke", "Toggle.Toggle"]
        if i == 2 and extra:
            actions.append(extra)
        raw["nodes"].append(commands(node, *actions, complete=i != 2 or complete))
    return raw


@pytest.mark.parametrize(
    "platform, label, keys",
    [("macos", "Actions", "AXCancel, AXShowMenu"), ("windows", "Secondary Actions", "Invoke.Invoke, Toggle.Toggle")],
)
def test_identical_marker_catalogues_are_declared_once_with_their_own_numbers(native_read, platform, label, keys):
    snap, doc, _ = trace_root(native_read, markers(platform))
    assert f"{label} [elements 2–7]: {keys}" in doc.text
    assert doc.text.count(keys) == 1
    for index in range(6):
        ref = snap.aliases[f"point{index}"]
        assert f"Station {index}" in doc.text and ref in doc.parts[0].prepared.refs
        assert all(key in snap.numbered.element_details(ref, []) for key in keys.split(", "))
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize("opts", [{"complete": False}, {"extra": "Route"}, {"disabled": True}])
def test_a_marker_with_a_different_report_keeps_its_own_command_and_availability(native_read, opts):
    before = trace_root(native_read, markers())[:2]
    current = trace_root(native_read, markers(**opts))[:2]
    for text in [current[1].text, delta(before, current)]:
        assert "Actions [elements 2, 3, 5–7]: AXCancel, AXShowMenu" in text
        line = next(line for line in text.splitlines() if "Station 2" in line)
        if "disabled" in opts:
            assert "disabled" in line
        else:
            assert "AXShowMenu" in line and ("Route" if "extra" in opts else "incomplete") in line
    assert "Actions [elements 2–7]: AXCancel, AXShowMenu" in delta(current, before)


@pytest.mark.parametrize("opts", [{"move": 150}, {"shape": 80}, {"role": "AXButton"}, {"count": 2}])
def test_command_lists_are_local_without_a_consistent_marker_layout(native_read, opts):
    _, doc, _ = trace_root(native_read, markers(**opts))
    assert "Actions [elements" not in doc.text
    assert doc.text.count("Actions: AXCancel, AXShowMenu") == opts.get("count", 6)


def pointer_view(engine, platform="macos", **params):
    raw = markers(platform, interactive=True, **params)
    frame = engine.open_read_frame("json", json.dumps(raw).encode(), 65536)
    features = ["nativeActionIntents", "nativeActuators", "nativeElementPointer", "nativeKeyboardIntents"]
    snap = numbered(frame.capture("window", features))
    return snap, DisplayDocument.tree(prepare_snapshot(snap, public_api=True)).scoped(("window",))


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_common_marker_input_stays_explicit_even_for_an_unnamed_target(native_read, platform):
    snap, doc = pointer_view(native_read, platform, last=False)
    if platform == "macos":
        assert "Actions [elements 2–7]: AXCancel, AXPress, AXShowMenu" in doc.text
    assert "Capabilities [elements 2–7]: clickable, focusable" in doc.text
    assert doc.text.count("clickable, focusable") == 1
    last = next(line.strip() for line in doc.text.splitlines() if line.strip().startswith("7 "))
    assert last == ("7 unknown" if platform == "macos" else "7 image")
    assert "Station 4" in doc.text and "Station 5" not in doc.text
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(("attr", "remaining"), [("focus", "clickable"), ("press", "focusable")])
def test_one_changed_capability_is_not_recovered_from_neighbouring_markers(native_read, attr, remaining):
    complete = pointer_view(native_read)
    reduced = pointer_view(native_read, **{attr: False})
    for text in (reduced[1].text, delta(complete, reduced)):
        assert "Capabilities [elements 2, 3, 5–7]: clickable, focusable" in text
        assert f"4 unknown ({remaining}) Station 2" in text
    assert "Capabilities [elements 4]: no longer shared" in delta(complete, reduced)
    assert "Capabilities [elements 2–7]: clickable, focusable" in delta(reduced, complete)
    if attr == "press":
        assert "Actions [elements 2, 3, 5–7]: AXCancel, AXPress, AXShowMenu" in reduced[1].text
        line = next(s for s in reduced[1].text.splitlines() if "Station 2" in s)
        assert "AXPress" not in line and "AXShowMenu" in line
