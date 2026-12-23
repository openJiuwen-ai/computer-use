# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An aligned stack of one-control toolbars still has two independent targets per item."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_contextual_actions import catalogued
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_read_work import numbered
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation


def strip(
    platform="macos",
    *,
    count=9,
    horizontal=False,
    scale=1,
    shifted=None,
    checked=None,
    lower=None,
    missing=None,
    partial=None,
    help_text=None,
    extra=None,
    step=32,
    displaced=None,
    unlabelled=False,
    interactive=None,
):
    raw = observation(platform)
    mac = platform == "macos"
    bars = [f"bar{i}" for i in range(count)]

    def box(i=0, w=32, h=32, *, move=False):
        x, y = 48 if move else 0, i * step
        if horizontal:
            x, y, w, h = y, x, h, w
        return (scale * x - 100, scale * y + 60, w * scale, h * scale)

    bounds = box(0, 100, 600)
    if mac:
        group = macos_node("holder", "AXGroup", "Sidebar", box=bounds, children=bars)
        group["properties"].append(ax_relation("AXParent", ["root"]))
        raw["nodes"] = [macos_node("root", "AXWindow", "Review", box=bounds, children=["holder"]), group]
    else:
        raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["holder"]))
        raw["nodes"].append(uia_node("holder", "Group", "Sidebar", bounds, "root", bars))
    for i, key in enumerate(bars):
        name = f"Panel {i}"
        hint = name if help_text != i else "Panel shortcuts"
        ref = f"control{i}"
        outer = box(i, move=i == shifted)
        inner = box(i, move=i in (shifted, displaced))
        if mac:
            bar = macos_node(key, "AXToolbar", "", box=outer, children=[ref])
            bar["properties"].extend(
                [
                    ax_relation("AXParent", ["holder"]),
                    ax_field("AXHelp", hint),
                    ax_field("AXEnabled", True),
                    ax_field("AXFocused", False),
                    ax_field("settable.AXFocused", True),
                ]
            )
            control = macos_node(ref, "AXCheckBox", name, box=inner, children=[])
            control["properties"].extend(
                [
                    ax_relation("AXParent", [key]),
                    ax_field("AXEnabled", True),
                    ax_field("AXValue", int(i == checked)),
                    ax_field("AXMinValue", -1 if i == lower else 0),
                ]
            )
            if i != missing:
                control["properties"].append(ax_field("AXMaxValue", 1))
            commands = [{"name": "AXPress"}]
            if i == extra:
                commands.append({"name": "AXShowMenu"})
        else:
            bar = uia_node(key, "ToolBar", "", outer, "holder", [ref], HelpText=hint, IsKeyboardFocusable=True)
            control = uia_node(
                ref,
                "CheckBox",
                name,
                inner,
                key,
                [],
                IsEnabled=True,
                **{"Toggle.ToggleState": "On" if i == checked else "Off"},
            )
            commands = [{"name": "Toggle.Toggle"}]
        if unlabelled:
            bar["properties"] = [p for p in bar["properties"] if p["key"][-1] not in ("AXHelp", "HelpText")]
        own = [{"name": "AXShowMenu" if mac else "ExpandCollapse.Expand"}] if i == interactive else []
        raw["nodes"].extend([catalogued(bar, own, complete=i != partial), catalogued(control, commands)])
    return raw


@pytest.mark.parametrize("horizontal,scale", [(False, 1), (True, 2.5), (False, 0.5)])
def test_side_by_side_miniature_toolbars_publish_a_single_pair_of_bounds(native_read, horizontal, scale):
    snap, doc, evidence = trace_root(native_read, strip(horizontal=horizontal, scale=scale, checked=1, extra=2))
    assert "Range [elements 3, 5, 7, 9, 11, 13, 15, 17, 19]: Minimum: 0, Maximum: 1" in doc.text
    assert doc.text.count("Minimum:") == doc.text.count("Maximum:") == 1
    assert doc.text.count('perform_action("AXPress")') == 1
    assert doc.text.count("AXPress") == 9 and doc.text.count("AXShowMenu") == 1
    for i in range(9):
        control = 3 + 2 * i
        state = "on" if i == 1 else "off"
        line = next(text.strip() for text in doc.text.splitlines() if f"Panel {i}" in text)
        assert line.startswith(f"{control} check box ({state}) Panel {i}, Activate:")
        assert line.endswith(f"Parent [{control - 1} toolbar]")
        assert '"kind":"focus","available":true' in snap.numbered.element_details(str(control - 1), [])
        assert ("AXShowMenu" in line) == (i == 2)
        assert snap.refs[str(control)] == f"control{i}" and snap.refs[str(control - 1)] == f"bar{i}"
        assert "AXPress" in snap.numbered.element_details(str(control), [])
        assert any(f["source"] == str(control) and f["attribute"] == "rangeMaximum" for f in evidence["fields"])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


def test_focus_is_on_the_parent_with_native_keyboard_capabilities(native_read):
    data = json.dumps(strip()).encode()
    frame = native_read.open_read_frame("json", data, len(data))
    snap = numbered(frame.capture("window", ["nativeActionIntents", "nativeKeyboardIntents"]))
    doc = DisplayDocument.tree(prepare_snapshot(snap, public_api=True)).scoped(("window",))
    line = next(l.strip() for l in doc.text.splitlines() if "Panel 0" in l)
    assert line.startswith("3 check box (off) Panel 0, Activate:")
    assert line.endswith("Parent [2 toolbar (focusable)]")


def test_same_visual_contract_applies_to_uia_without_inventing_button_commands(native_read):
    snap, doc, _ = trace_root(native_read, strip("windows", checked=1))
    row = next(text for text in doc.text.splitlines() if "Panel 1" in text)
    assert "5 " in row and "(on)" in row and "Parent [4 " in row
    assert "AXPress" not in doc.text and "Range [elements" not in doc.text
    assert "Toggle.Toggle" in snap.numbered.element_details("5", [])


@pytest.mark.parametrize("platform", ["macos", "windows"])
def test_absence_of_a_help_field_does_not_change_the_measured_ownership(native_read, platform):
    common = trace_root(native_read, strip(platform, checked=1))
    plain = trace_root(native_read, strip(platform, checked=1, unlabelled=True))
    assert "Parent [4 toolbar" in plain[1].text
    assert common[1].text == plain[1].text
    assert plain[0].refs == common[0].refs
    assert delta(common[:2], plain[:2]) == "Tree: unchanged"


def test_an_unlabelled_toolbar_with_a_distinct_command_stays_independent(native_read):
    _, doc, _ = trace_root(native_read, strip(unlabelled=True, interactive=4))
    own = next(line for line in doc.text.splitlines() if "10 toolbar" in line)
    assert "AXShowMenu" in own and "Panel 4" not in own
    assert "Parent [4 toolbar" in doc.text


@pytest.mark.parametrize("opts", [{"step": 8}, {"step": 70}, {"count": 2}, {"count": 3, "shifted": 1}])
def test_an_overlap_gap_or_pair_does_not_establish_a_strip(native_read, opts):
    _, doc, _ = trace_root(native_read, strip(**opts))
    assert "Range [elements" not in doc.text and "Parent [2 toolbar" not in doc.text
    assert doc.text.count('perform_action("AXPress")') == opts.get("count", 9)


@pytest.mark.parametrize("option", ["partial", "help_text", "displaced"])
def test_an_exception_keeps_its_own_toolbar_and_cannot_supply_a_common_context(native_read, option):
    snap, doc, _ = trace_root(native_read, strip(**{option: 4}))
    assert "Parent [10 toolbar" not in doc.text
    assert snap.refs["11"] == "control4" and "Panel 4" in doc.text
    if option == "help_text":
        assert "Panel shortcuts" in doc.text
    assert not any("11" in row and "Range [elements" in row for row in doc.text.splitlines())


def test_range_exceptions_and_independent_switch_changes_reach_the_next_read(native_read):
    before = trace_root(native_read, strip())[:2]
    after = trace_root(native_read, strip(checked=1, lower=3, missing=6))[:2]
    common = "Range [elements 3, 5, 7, 11, 13, 17, 19]: Minimum: 0, Maximum: 1"
    assert common in after[1].text
    for text in (after[1].text, delta(before, after)):
        assert "5 check box (on) Panel 1" in text
        assert "Minimum: -1" in text
        assert "Maximum: 1" not in next(l for l in text.splitlines() if "Panel 6" in l)
    restored = delta(after, before)
    assert "5 check box (off) Panel 1" in restored
    assert "Minimum: -1" not in restored
    assert "Range [elements 9, 15]: no longer shared in this read." in delta(before, after)


def test_a_single_change_in_a_strip_restates_only_its_own_command(native_read):
    before = trace_root(native_read, strip())[:2]
    after = trace_root(native_read, strip(checked=2))[:2]
    update = delta(before, after)
    assert "7 check box (on) Panel 2, Activate: AXPress, Parent [6 toolbar]" in update
    assert "Maximum: 1" in update and "Panel 3" not in update
    separated = trace_root(native_read, strip(checked=2, step=8))[:2]
    change = delta(after, separated)
    assert "no longer shared in this read." in change and "Parent [6 toolbar" not in change
