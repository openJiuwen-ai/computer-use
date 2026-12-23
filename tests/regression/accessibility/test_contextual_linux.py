# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Native menu spellings on measured AT-SPI receivers."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_nested_flat_cells import put, refs, replace
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_read_work import numbered
from regression.accessibility.test_shared_action_descriptions import node
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_provider_facts import observation


def linux_controls(*, owner_menu=False, mark="Open", command="show-menu"):
    raw = observation("linux")
    bindings = {"click": "click"}
    if owner_menu:
        bindings[command] = command
    raw["nodes"] = [
        node("root", "frame", ["open"], {}),
        node("open", "push button", ["panel"], bindings),
        node("panel", "panel", ["label"], {command: command}),
        node("label", "label", [], {command: command}),
    ]
    for key, parent, title, box in (
        ("root", None, "Shell", (0, 0, 430, 250)),
        ("open", "root", "Open", (15, 20, 117, 46)),
        ("panel", "open", "", (17, 20, 110, 44)),
        ("label", "panel", mark, (23, 25, 90, 36)),
    ):
        if parent:
            replace(raw, key, refs("parent", [parent]))
        put(raw, key, "name", title)
        for attr in ("visible", "showing", "enabled"):
            put(raw, key, attr, True)
        x, y, w, h = box
        put(raw, key, "Component.extents", {"x": x, "y": y, "width": w, "height": h})
    return raw


@pytest.mark.parametrize("command", ["show-menu", "showmenu"])
def test_grouping_menu_receivers_keeps_the_platforms_action_presentation(native_read, command):
    snap, doc, _ = trace_root(native_read, linux_controls(command=command))
    assert "1 button Open, Secondary Actions: click" in doc.text
    assert f"Container 2, text 3 (same title) — Secondary Actions: {command} on each" in doc.text
    assert "AXShowMenu" not in doc.text
    for num in ("1", "2", "3"):
        details = snap.numbered.element_details(num, [])
        assert ("click" in details) == (num == "1")
        assert (command in details) == (num != "1")
    other = trace_root(native_read, linux_controls(command=command, mark="New"))[:2]
    assert f"3 static text New, Secondary Actions: {command}" in delta((snap, doc), other)
    together = trace_root(native_read, linux_controls(command=command, owner_menu=True))[:2]
    assert f"Secondary Actions: click, {command} [menu also on container 2, text 3 (same title)]" in together[1].text
    assert "menu also on" in delta((snap, doc), together)


def headers(*, rename=False):
    raw = observation("linux")
    keys = ["name", "owner", "units", "size"]
    raw["nodes"] = [node("root", "frame", keys, {})]
    for i, label in enumerate(keys):
        raw["nodes"].append(node(label, "column header", [], {"click": "click"}))
        replace(raw, label, refs("parent", ["root"]))
        put(raw, label, "name", "Length" if rename and i == 3 else label.title())
        for key in ("enabled", "showing", "visible", "focusable"):
            put(raw, label, key, True)
    return raw


def test_shared_role_does_not_restate_capabilities_kept_on_each_member(native_read):
    def render(rename=False):
        data = json.dumps(headers(rename=rename)).encode()
        frame = native_read.open_read_frame("json", data, len(data), trace=True)
        snap = numbered(frame.capture("window", ["nativeActionIntents"]))
        return snap, DisplayDocument.tree(prepare_snapshot(snap, public_api=True)).scoped(("window",))

    first = render()
    assert "Elements [column header]:" in first[1].text
    assert first[1].text.count("clickable") == 4
    for i, label in enumerate(("Name", "Owner", "Units", "Size"), 1):
        assert f"{i} (clickable) {label}" in first[1].text
    edit = delta(first, render(rename=True))
    assert "Elements [column header]:" in edit and "4 (clickable) Length" in edit
    assert "Units" not in edit and edit.count("clickable") == 1
