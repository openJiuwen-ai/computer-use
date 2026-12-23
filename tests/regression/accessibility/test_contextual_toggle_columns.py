# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An aligned column of independent controls can share a command list, never its states."""

import pytest

from regression.accessibility.test_compound_caption_delivery import uia_node
from regression.accessibility.test_contextual_actions import catalogued
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation


def column(platform="macos", *, duplicate=False, change=None, count=6):
    raw = observation(platform)
    mac = platform == "macos"
    rows = [f"r{i}" for i in range(count)]
    bounds = (0, 20, 425, 650)
    if mac:
        root = macos_node("root", "AXWindow", "Permissions", box=(0, 0, 480, 720), children=["list"])
        container = macos_node("list", "AXOutline", "Applications", box=bounds, children=rows)
        container["properties"].append(ax_relation("AXParent", ["root"]))
        raw["nodes"] = [root, catalogued(container, [])]
    else:
        raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", ["list"]))
        raw["nodes"].append(catalogued(uia_node("list", "DataGrid", "Applications", bounds, "root", rows), []))
    for i, row_id in enumerate(rows):
        branch = change if i == 2 else None
        title, cid, key = f"App {i}", f"c{i}", f"t{i}"
        y = 25 + i * 40 + (100 if change == "gap" and i >= 3 else 0)
        row_box = (5, y, 400, 40)
        hit = (175 if branch == "shift" else 346 - (i * 3 if change == "drift" else 0), y + 10, 36, 20)
        active = (i % 2 == 0) != (branch == "flip")
        enabled = branch != "disabled"
        if mac:
            row = macos_node(row_id, "AXRow", "", box=row_box, children=[cid])
            row["properties"].extend([ax_relation("AXParent", ["list"]), ax_field("AXIndex", i)])
            cell = macos_node(cid, "AXCell", "", box=row_box, children=[key])
            cell["properties"].append(ax_relation("AXParent", [row_id]))
            control = macos_node(key, "AXCheckBox", title, box=hit, children=[])
            control["properties"].extend(
                [
                    ax_relation("AXParent", [cid]),
                    ax_field("AXValue", int(active)),
                    ax_field("AXSubrole", "AXSwitch"),
                    ax_field("AXEnabled", enabled),
                ]
            )
            raw["nodes"].extend([catalogued(row, []), catalogued(cell, [])])
            actions = [{"name": "AXPress"}, {"name": "AXShowMenu"}]
            if duplicate:
                actions.insert(0, {"name": "AXPress"})
            if branch == "conflict":
                actions[0]["description"] = "Choose another action"
        else:
            row = uia_node(row_id, "DataItem", title, row_box, "list", [key])
            raw["nodes"].append(catalogued(row, []))
            value = {"Toggle.ToggleState": "On" if active else "Off"}
            control = uia_node(key, "CheckBox", title, hit, row_id, [], IsEnabled=enabled, **value)
            actions = [{"name": "Invoke.Invoke"}, {"name": "Toggle.Toggle"}]
        if branch == "missing":
            actions.pop()
        raw["nodes"].append(catalogued(control, actions, complete=branch != "partial"))
    return raw


@pytest.mark.parametrize(
    "platform,duplicate,label,names",
    [
        ("macos", False, "Actions", "AXPress, AXShowMenu"),
        ("macos", True, "Actions", "AXPress, AXShowMenu"),
        ("windows", False, "Secondary Actions", "Invoke.Invoke, Toggle.Toggle"),
    ],
)
def test_aligned_commands_leave_one_exact_receiver_list_and_individual_states(
    native_read, platform, duplicate, label, names
):
    before = trace_root(native_read, column(platform, duplicate=duplicate))[:2]
    snap, doc = before
    ids = [snap.aliases[f"t{i}"] for i in range(6)]
    on, off = ("[x]", "[ ]") if platform == "macos" else ("check box (on)", "check box (off)")
    assert f"{label} [elements {', '.join(ids)}]: {names}" in doc.text
    assert doc.text.count(names) == 1
    for i, ref in enumerate(ids):
        assert f"App {i}" in doc.text
        assert all(key in snap.numbered.element_details(ref, []) for key in names.split(", "))
        assert f"{ref} " + (off if i % 2 else on) in doc.text
    after = trace_root(native_read, column(platform, duplicate=duplicate, change="flip"))[:2]
    assert f"{ids[2]} {off}" in delta(before, after)
    assert f"{ids[2]} {on}" in delta(after, before)
    assert delta(before, before) == "Tree: unchanged"


@pytest.mark.parametrize("change", ["disabled", "partial", "shift", "missing", "conflict", "gap", "drift"])
def test_new_evidence_breaks_only_the_affected_membership(native_read, change):
    before = trace_root(native_read, column(duplicate=True))[:2]
    after = trace_root(native_read, column(duplicate=True, change=change))[:2]
    _, doc = after
    shared = "Actions [elements 4, 7, 10, 13, 16, 19]"
    assert shared in before[1].text and shared not in doc.text
    assert shared in delta(after, before)
    assert delta(before, after) != "Tree: unchanged"
    assert "App 2" in doc.text
    if change == "partial":
        assert "Action list: incomplete" in doc.text
    if change == "disabled":
        assert "disabled" in doc.text
    if change == "conflict":
        assert "Choose another action" in after[0].numbered.element_details("10", [])
        assert 'Choose another action [name: "AXPress"]' in doc.text
        assert "AXPress, AXPress" not in doc.text
