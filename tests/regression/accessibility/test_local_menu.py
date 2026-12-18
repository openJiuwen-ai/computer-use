# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Menu actions stay explicit at any density, including in small deltas."""

import json

import pytest
from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.presentation.document import DisplayDocument

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value

HINT = "+menu means this element lists AXShowMenu."


def menu_page(engine, title, *, has_menu=False, expanded=None, count=5, packed=False, complete=True):
    raw = observation("macos")
    keys = [f"cell{i}" for i in range(9)]
    raw["nodes"] = [macos_node("root", "AXWindow", "Actions", children=keys)]
    for index, key in enumerate(keys):
        command = has_menu if index == 0 else index <= count
        node = macos_node(
            key,
            "AXButton",
            title if index == 0 else f"Sort {index}",
            action="AXShowMenu" if command else None,
            children=[],
            box=(120 * index, 0, 112, 28) if packed else None,
        )
        if command and not complete:
            catalogue = next(prop for prop in node["properties"] if prop["key"] == ["toolkit", "actions"])
            catalogue["read"]["complete"] = False
        node["properties"].append(ax_relation("AXParent", ["root"]))
        if expanded is not None:
            node["properties"].append(ax_field("AXExpanded", expanded))
        raw["nodes"].append(node)
    return document(engine, raw)


@pytest.mark.parametrize("title", ["+menu", "(collapsed)+menu", "Tuning +menu", HINT])
def test_literal_menu_text_does_not_advertise_a_command(native_read, title):
    change = delta(menu_page(native_read, "Old"), menu_page(native_read, title))
    assert title in change
    assert HINT not in change.splitlines()


def test_literal_hint_does_not_replace_a_real_action(native_read):
    before = menu_page(native_read, "Old", has_menu=True, expanded=False)
    after = menu_page(native_read, HINT, has_menu=True, expanded=False)
    change = delta(before, after)
    assert f'button (collapsed) "{HINT}", Actions: AXShowMenu' in change
    assert HINT not in change.splitlines()


def test_adding_a_fourth_menu_only_changes_its_own_action(native_read):
    change = delta(menu_page(native_read, "Keep", count=3), menu_page(native_read, "Keep", count=4))
    assert "Sort 4, Actions: AXShowMenu" in change
    assert "Sort 3" not in change and "+menu" not in change


def test_menu_command_does_not_split_input_state_from_the_displayed_name(native_read):
    raw = observation("macos")
    keys = ["editor", "first", "second", "third"]
    raw["nodes"] = [macos_node("root", "AXWindow", "Letters", children=keys)]
    for key in keys:
        node = macos_node(key, "AXTextField", key.title(), action="AXShowMenu", children=[])
        node["properties"].extend([
            ax_relation("AXParent", ["root"]),
            ax_field("AXExpanded", False),
            ax_field("AXValue", "Memo"),
            ax_field("settable.AXFocused", True),
            ax_field("AXEnabled", True),
        ])
        raw["nodes"].append(node)
    payload = json.dumps(raw).encode()
    frame = native_read.open_read_frame("json", payload, len(payload))
    capture = frame.capture("window", ["nativeTextInput", "nativeActuators"])
    snapshot = NativeSnapshot.number(capture, {key: str(i) for i, key in enumerate(capture.source_tokens)})
    body = DisplayDocument.tree(prepare_snapshot(snapshot)).text
    assert HINT not in body
    assert "text field (text-input, collapsed) Editor, Value: Memo, Actions: AXShowMenu" in body


def test_removing_a_fourth_menu_leaves_other_actions_unchanged(native_read):
    change = delta(menu_page(native_read, "Keep", count=4), menu_page(native_read, "Keep", count=3))
    assert "Sort 4" in change and "Sort 3" not in change
    assert "Previous tree body lines 1:" not in change
    assert HINT not in change


def test_packed_action_recovery_keeps_actions_on_their_own_controls(native_read):
    def page(complete):
        return menu_page(native_read, "Keep", has_menu=True, expanded=False, count=8, packed=True, complete=complete)

    change = delta(page(False), page(True))
    assert HINT not in change.splitlines()
    assert "Added line 1." not in change
    assert "Action lists complete" in change
    for index in range(1, 9):
        assert f"Sort {index}, Actions: AXShowMenu" in change


def test_compact_menu_still_distinguishes_unknown_collapsed_and_open(native_read):
    def page(expanded):
        return menu_page(native_read, "More", has_menu=True, expanded=expanded)

    unknown, closed, opened = (page(expanded) for expanded in (None, False, True))
    assert "More, Actions: AXShowMenu" in unknown[1].text and "collapsed" not in unknown[1].text
    assert "button (collapsed) More, Actions: AXShowMenu" in closed[1].text
    assert "button (expanded) More, Actions: AXShowMenu" in opened[1].text
    for old, new, expected in (
        (unknown, closed, "button (collapsed) More, Actions: AXShowMenu"),
        (closed, opened, "button (expanded) More, Actions: AXShowMenu"),
        (opened, unknown, "button More, Actions: AXShowMenu"),
    ):
        change = delta(old, new)
        assert HINT not in change.splitlines()
        assert expected in change


def command_page(engine, commands, *, title="Sort", complete=True):
    raw = observation("macos")
    button = macos_node("sort", "AXButton", title, children=[])
    button["properties"].extend([
        ax_relation("AXParent", ["root"]),
        ax_field("AXExpanded", False),
        property_row("toolkit", "actions", provider_value([{"name": name} for name in commands]),
                     read={"complete": complete}),
    ])
    raw["nodes"] = [macos_node("root", "AXWindow", "Actions", children=["sort"]), button]
    return document(engine, raw)


@pytest.mark.parametrize("key", ["AXCancel", "AXConfirm", "AXPress"])
def test_distinct_native_commands_stay_local_in_small_deltas(native_read, key):
    pair = command_page(native_read, ["AXShowMenu", key])
    assert f"1 button (collapsed) Sort, Actions: {key}, AXShowMenu" in pair[1].text
    assert pair[0].refs["1"] == "sort"
    details = pair[0].numbered.element_details("1", [])
    assert key in details and "AXShowMenu" in details
    assert HINT not in pair[1].text
    single = command_page(native_read, ["AXShowMenu"])
    update = delta(pair, single)
    assert "Sort, Actions: AXShowMenu" in update and key not in update
    assert f"Sort, Actions: {key}, AXShowMenu" in delta(single, pair)


def test_literal_pair_and_partial_or_custom_commands_keep_their_boundaries(native_read):
    pair = command_page(native_read, ["AXShowMenu", "AXCancel"], title="")
    literal = command_page(native_read, [], title="AXCancel, AXShowMenu")
    assert 'button "AXCancel, AXShowMenu"' in delta(pair, literal)
    assert "button (collapsed) Actions: AXCancel, AXShowMenu" in delta(literal, pair)
    partial = command_page(native_read, ["AXShowMenu", "AXCancel"], complete=False)
    assert "Actions: AXCancel, AXShowMenu, Action list: incomplete" in partial[1].text
    custom = command_page(native_read, ["AXShowMenu", "Pin"])
    assert "Sort, Actions: AXShowMenu, Pin" in custom[1].text


def test_a_partial_list_still_exposes_the_returned_commands_and_recovers_without_a_retry(native_read):
    partial = command_page(native_read, ["AXShowMenu", "AXCancel"], complete=False)
    complete = command_page(native_read, ["AXShowMenu", "AXCancel"])
    assert partial[0].refs == complete[0].refs
    for text in (partial[1].text, delta(complete, partial)):
        assert "Actions: AXCancel, AXShowMenu, Action list: incomplete" in text
        assert "Secondary Actions: <unavailable>" not in text
    for text in (complete[1].text, delta(partial, complete)):
        (button,) = (line for line in text.splitlines() if "1 button " in line)
        assert "Action list: incomplete" not in button and "Actions: AXCancel, AXShowMenu" in button
        assert "0 window Actions, Action list: incomplete" in text
    assert "Element 1: Action list complete." in delta(partial, complete)
    assert delta(partial, partial) == "Tree: unchanged"


def test_action_keys_cannot_absorb_a_caption_or_a_cell_invoke(native_read):
    three = command_page(native_read, ["AXCancel", "AXPress", "AXShowMenu"], title="")
    named = command_page(native_read, ["AXPress", "AXShowMenu"], title="AXCancel")
    assert "Actions: AXCancel, AXPress, AXShowMenu" in delta(named, three)
    assert "button (collapsed) AXCancel, Actions: AXPress, AXShowMenu" in delta(three, named)
    ordinary = command_page(native_read, ["AXCancel", "AXPress"], title="")
    assert "Actions: AXCancel, AXPress" in ordinary[1].text
