# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A synthetic record title can repeat the value on an independent receiver."""

import pytest

from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def sidebar(
    *, text="Keyboard", more=False, rename=None, shift=0, tip="", no_menu=False, parent_command=False, independent=False
):
    raw = observation("macos")
    labels = ["Network", text, "Keyboard layouts", "Language", "Sound"]
    rows = [f"r{i}" for i in range(len(labels))]

    def entry(key, role, parent, children, box, actions=(), name="", **props):
        item = macos_node(key, role, name, box=box, children=children)
        item["properties"].extend(
            [
                ax_relation("AXParent", [parent]),
                property_row(
                    "toolkit", "actions", provider_value([{"name": k} for k in actions]), read={"complete": True}
                ),
                *[ax_field(k, v) for k, v in props.items()],
            ]
        )
        raw["nodes"].append(item)
        return item["properties"]

    raw["nodes"] = [macos_node("root", "AXWindow", "Settings", children=["list"], box=(2, 2, 390, 460))]
    p = entry(
        "list", "AXOutline", "root", rows, (5, 20, 250, 320), name="Sidebar", AXColumnCount=1, AXRowCount=len(rows)
    )
    p.extend([ax_relation("AXRows", rows), ax_relation("AXVisibleRows", rows)])
    for i, (row, title) in enumerate(zip(rows, labels)):
        y = i * 32 + 20
        cell = f"c{i}"
        label = f"t{i}"
        own = rename if i == 1 else None
        receiver = ("AXPress",) if i == 1 and parent_command else ()
        entry(
            row,
            "AXRow",
            "list",
            [cell],
            (5, y, 240, 32),
            receiver,
            own or "",
            AXSelected=False,
            AXIndex=i,
            AXDisclosureLevel=1,
        )
        entry(
            cell,
            "AXCell",
            row,
            [label],
            (12, y, 220, 32),
            AXSelected=False,
            AXColumnIndexRange={"location": 0, "length": 1},
            AXRowIndexRange={"location": i, "length": 1},
        )
        commands = ["AXShowMenu"]
        if i == 1 and more:
            commands.append("AXPress")
        if i == 1 and no_menu:
            commands = []
        attrs = {"AXValue": title, "AXEnabled": True}
        if i == 1 and tip:
            attrs["AXHelp"] = tip
        if i == 1 and independent:
            attrs["AXSelected"] = True
        entry(label, "AXStaticText", cell, [], (20, y + 3 + (shift if i == 1 else 0), 170, 22), commands, **attrs)
    return raw


def test_synthetic_row_caption_is_not_another_item_name(native_read):
    before = trace_root(native_read, sidebar())[:2]
    after = trace_root(native_read, sidebar(text="Typing"))[:2]
    assert "5 row  [7 static text Value: Keyboard, Actions: AXShowMenu]" in before[1].text
    assert before[1].text.count("Network") == 1
    assert before[0].refs["5"] == "r1" and before[0].refs["7"] == "t1"
    assert "AXShowMenu" in before[0].numbered.element_details("7", [])
    change = delta(before, after)
    assert "5 row  [7 static text Value: Typing, Actions: AXShowMenu]" in change
    assert "Network" not in change and "Language" not in change
    assert delta(after, after) == "Tree: unchanged"


@pytest.mark.parametrize("options", [{"rename": "Keyboard"}, {"shift": 32}, {"rename": "Input"}])
def test_independent_name_or_contradictory_geometry_keeps_both_fields(native_read, options):
    own = trace_root(native_read, sidebar(**options))[:2]
    title = options.get("rename", "Keyboard")
    assert f"5 {title}" in own[1].text
    assert "7 static text Value: Keyboard, Actions: AXShowMenu" in own[1].text
    derived = trace_root(native_read, sidebar())[:2]
    assert f"5 {title}" in delta(derived, own)
    assert "5 row  [7 static text Value: Keyboard" in delta(own, derived)


@pytest.mark.parametrize(
    ("options", "fact"),
    [
        ({"more": True}, "7 static text Value: Keyboard, Actions: AXPress, AXShowMenu"),
        ({"parent_command": True}, "Actions: AXPress"),
        ({"tip": "Choose input method"}, "Help: Choose input method"),
        ({"independent": True}, "7 static text (selected) Value: Keyboard"),
    ],
)
def test_receiver_state_and_independent_action_survive_caption_reuse(native_read, options, fact):
    before = trace_root(native_read, sidebar())[:2]
    after = trace_root(native_read, sidebar(**options))[:2]
    for text in (after[1].text, delta(before, after)):
        assert fact in text
    assert "7 static text" in after[1].text and "AXShowMenu" in after[1].text
    assert before[0].refs == after[0].refs
