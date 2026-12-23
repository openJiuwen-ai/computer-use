# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A visible state distinguishes choices when its peers report a different status."""

import pytest

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_contextual_actions import catalogued
from regression.accessibility.test_contextual_availability import spilled
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation


def keys(
    platform="windows",
    *,
    reports=(False, False, True, True, True, False),
    gap=None,
    partial=None,
    vertical=False,
    bend=None,
):
    raw = observation(platform)
    mac = platform == "macos"
    names = [f"k{i}" for i in range(len(reports))]
    if mac:
        raw["nodes"] = [macos_node("root", "AXWindow", "Tools", box=(0, 0, 1200, 1200), children=names)]
    else:
        raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", names))
    for i, (name, report) in enumerate(zip(names, reports, strict=True)):
        x = 20 + 60 * i + (130 if gap is not None and i >= gap else 0)
        box = (20, x, 52, 52) if vertical else (x, 20, 52, 52)
        if bend is not None and i >= bend:
            box = (20 + (bend - 1) * 60, 20 + 60 * (i - bend + 1), 52, 52)
        title = f"Tool {i}"
        if mac:
            item = macos_node(name, "AXButton", title, box=box, children=[])
            item["properties"].append(ax_relation("AXParent", ["root"]))
            if report is not None:
                item["properties"].append(ax_field("AXEnabled", report))
        else:
            enabled = {} if report is None else {"IsEnabled": report}
            item = uia_node(name, "Button", title, box, "root", [], **enabled)
        if i == partial:
            field = next(p for p in item["properties"] if p["key"][-1] in {"AXEnabled", "IsEnabled"})
            field["read"] = {"complete": False}
        raw["nodes"].append(catalogued(item, [{"name": "AXPress" if mac else "Invoke.Invoke"}]))
    return raw


@pytest.mark.parametrize("platform", ["windows", "macos"])
@pytest.mark.parametrize("vertical", [False, True])
def test_contrast_in_a_short_strip_applies_to_the_middle_control_too(native_read, platform, vertical):
    snap, doc, evidence = trace_root(native_read, keys(platform, vertical=vertical))
    for i in range(6):
        unavailable = "reported disabled" if platform == "windows" else "disabled"
        state = "enabled" if 2 <= i <= 4 else unavailable
        assert f"{i + 1} button ({state}) Tool {i}" in doc.text
    assert snap.refs["4"] == "k3"
    assert any(
        f["source"] == "4" and f["attribute"] == "enabled" and f["slot"] == "state:enabled" for f in evidence["fields"]
    )


def test_uniform_or_unrelated_controls_do_not_get_an_extra_state(native_read):
    for params in [
        {"reports": [True] * 5},
        {"reports": [False] + [True] * 12},
        {"reports": [False] + [True] * 8},
        {"reports": [False, True, True, True], "bend": 2},
        {"reports": [False, False, True, True], "gap": 2},
        {"reports": [None, True]},
    ]:
        _, doc, _ = trace_root(native_read, keys(**params))
        assert "(enabled)" not in doc.text


def test_the_last_member_of_an_eight_button_strip_is_included(native_read):
    _, doc, _ = trace_root(native_read, keys(reports=[False] + [True] * 7))
    assert doc.text.count("(enabled)") == 7
    assert "8 button (enabled) Tool 7" in doc.text


@pytest.mark.parametrize("unknown", ["missing", "partial"])
def test_contrast_cannot_turn_an_unsupported_report_into_a_positive(native_read, unknown):
    partial = unknown == "partial"
    reports = [False, True, True if partial else None, True]
    before = trace_root(native_read, keys(reports=[False, True, True, True]))[:2]
    after = trace_root(native_read, keys(reports=reports, partial=2 if partial else None))[:2]
    change = delta(spilled(before), after)
    assert "3 button (enabled)" not in after[1].text
    assert ("enabled unknown [partial report true]" if partial else "Enabled: ?") in change
    assert "3 button (enabled)" in delta(spilled(after), before)
    assert delta(spilled(before), before) == "Tree: unchanged"
