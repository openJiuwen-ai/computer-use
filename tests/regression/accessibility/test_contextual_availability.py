# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Losing a report on an actionable label must be distinguishable from a steady interface."""

import asyncio
import json

import pytest
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from manual.observation_replay import replay

from regression.accessibility.test_contextual_actions import layered_control
from regression.accessibility.test_enabled_reports import control, state
from regression.accessibility.test_mobile_snapshot import SOURCES, mobile, node
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field


def spilled(pair):
    snap, document = pair
    baseline = ComparisonDocument.capture(document)
    restored = ComparisonDocument.from_spill_data(baseline.spill_data())
    assert baseline.to_data() == restored.to_data()
    assert baseline.estimated_bytes == restored.estimated_bytes
    return snap, restored


@pytest.mark.parametrize(
    "platform,role,command",
    [
        ("macos", "AXStaticText", "AXPress"),
        ("macos", "AXStaticText", "AXShowMenu"),
        ("windows", "ControlType.TreeItem", "ExpandCollapse.Expand"),
        ("linux", "column header", "click"),
    ],
)
def test_missing_enabled_on_a_direct_command_survives_the_round_trip(native_read, platform, role, command):
    def frame(value):
        return control(native_read, platform, value, role=role, actions=command)

    yes, missing, no = frame(True), frame(None), frame(False)
    assert state(yes) is True and state(missing) is None and state(no) is False
    assert yes[0].refs == missing[0].refs == no[0].refs
    assert command in missing[0].numbered.element_details("0", [])
    for before in (yes, spilled(yes)):
        update = delta(before, missing)
        assert "Enabled [elements 0]: <unknown>" in update and "disabled" not in update and "deferred" not in update
    assert "Enabled [elements 0]: true" in delta(spilled(missing), yes)
    assert "Enabled [elements 0]: true" not in delta(missing, no)
    assert "disabled" in delta(missing, no)
    assert delta(missing, missing) == "Tree: unchanged"


@pytest.mark.parametrize(
    "platform,role,command",
    [
        ("macos", "AXStaticText", False),
        ("windows", "ControlType.Text", "ScrollItem.ScrollIntoView"),
    ],
)
def test_missing_report_on_passive_text_has_no_actionable_change(native_read, platform, role, command):
    def frame(value):
        return control(native_read, platform, value, role=role, actions=command)

    yes, missing = frame(True), frame(None)
    assert state(yes) is True and state(missing) is None
    assert delta(yes, missing) == delta(missing, yes) == "Tree: unchanged"


def test_a_focusable_label_contributes_more_than_a_positioning_command(native_read):
    def frame(value, focusable):
        return control(
            native_read,
            "windows",
            value,
            role="ControlType.Text",
            actions="ScrollItem.ScrollIntoView",
            extra=(("IsKeyboardFocusable", focusable),),
        )

    assert "Enabled [elements 0]: <unknown>" in delta(frame(True, True), frame(None, True))
    assert delta(frame(True, False), frame(None, False)) == "Tree: unchanged"


def test_explicit_partial_and_disabled_reports_keep_their_own_meaning(native_read):
    def frame(value, report=""):
        return control(native_read, "macos", value, report, role="AXStaticText", actions="AXPress")

    yes, missing, partial, disabled = frame(True), frame(None), frame(True, "partial"), frame(False)
    for after, expected in [(partial, "enabled unknown [partial report true]"), (disabled, "disabled")]:
        update = delta(missing, after)
        assert expected in update and "Enabled [elements" not in update
        assert "Enabled [elements 0]: <unknown>" in delta(after, missing)
        assert "Enabled [elements 0]: true" in delta(after, yes)


@pytest.mark.parametrize("platform", SOURCES)
def test_reported_mobile_action_only_gets_a_change_notice(native_read, platform):
    def capture(known):
        android = platform == "android"
        props = (
            {"className": "android.widget.TextView", "text": "Help"}
            if android
            else {"elementType": "staticText", "label": "Help"}
        )
        if known:
            props["isEnabled"] = True
        commands = [{"name": "ACTION_CLICK" if android else "More details"}]
        text = node(platform, "root", props, edges={"children": []}, actions=commands)
        return trace_root(native_read, mobile(platform, [text]))[:2]

    yes, missing = capture(True), capture(False)
    assert "Reported actions:" in yes[1].text
    assert yes[1].text == missing[1].text
    assert "Enabled [elements 0]: <unknown>" in delta(yes, missing)
    assert "Enabled [elements 0]: true" in delta(spilled(missing), yes)


def layer_reports(*keys):
    raw = layered_control()
    for source in raw["nodes"]:
        if source["id"] in keys:
            source["properties"].append(ax_field("AXEnabled", True))
    return raw


def test_switches_in_a_shared_menu_reference_the_real_recipients(native_read):
    before, after = [
        trace_root(native_read, raw)[:2] for raw in (layer_reports("holder", "mark"), layer_reports("center"))
    ]
    assert before[0].aliases == after[0].aliases
    assert "AXShowMenu on each" in before[1].text
    assert before[1].text == after[1].text
    update = delta(spilled(before), after)
    assert "Enabled [elements 2, 4]: <unknown>" in update
    assert "Enabled [elements 3]: true" in update
    assert "Enabled [elements 1" not in update and "Enabled [elements 5" not in update


@pytest.mark.parametrize("budget", [100, 150_000])
def test_the_client_receives_a_change_even_when_full_rows_are_identical(tmp_path, budget):
    files = []
    for i, frame in enumerate([layer_reports("center"), layer_reports(), layer_reports(), layer_reports("center")]):
        path = tmp_path / f"layer-{i}.json"
        path.write_text(json.dumps(frame))
        files.append(path)

    rows = asyncio.run(replay(files, detail_digests=True, history_budget=budget))
    assert len({r["full"] for r in rows}) == 1
    assert [r["context"][0]["mode"] for r in rows] == ["full", "diff", "unchanged", "diff"]
    assert "Enabled [elements 3]: <unknown>" in rows[1]["client"]
    assert "Enabled [elements 3]: true" in rows[3]["client"]
    if budget == 100:
        assert rows[0]["client"] not in rows[1]["retained"]
        assert all("full=True" in row["client"] for row in rows[1:])
    else:
        assert rows[-1]["retained"] == [r["client"] for r in rows]
