# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A retained source group and its sole text are independently addressable on the same line."""

import pytest
from computer_use.identity import Record
from computer_use_mcp.output import ObservationPresenter

from regression.accessibility.test_local_menu import HINT
from regression.accessibility.test_read_incremental_context import captured
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node, uia_relation
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value

CLOSED_ENTRY = (
    "4 container (collapsed) Actions: AXShowMenu > "
    "5 static text (collapsed) Value: Entry 1, Actions: AXShowMenu"
)


def wrapped(engine, source, change=None, *, label=None, reported=True, inset=None, leading=None, level=False):
    raw = observation("macos")
    root = macos_node("root", "AXWindow", "Viewer", children=["row"])
    row = macos_node("row", "AXGroup", "", children=["a", "b", "c"], action="AXShowMenu")
    row["properties"].extend([ax_relation("AXParent", ["root"]), ax_field("AXExpanded", False)])
    raw["nodes"] = [root, row]
    for index, key in enumerate(("a", "b", "c")):
        mode = change if index == 1 else None
        box = None if inset is None else (20, 28 + 45 * index, 220, 24)
        group = macos_node(key, "AXGroup", "", box=box, children=[f"text{key}"], action="AXShowMenu")
        group["properties"].append(ax_relation("AXParent", ["row"]))
        if reported:
            group["properties"].append(ax_field("AXExpanded", False))
        if mode == "partial":
            read = group["properties"][2]["read"]
            read["complete"] = False
            for field, value in read["details"]:
                if field in ("state", "total"):
                    value["data"] = "partial" if field == "state" else 2
        if mode == "role":
            group["properties"].append(ax_field("AXRoleDescription", "panel Value: Draft"))
        if mode == "help":
            group["properties"].append(ax_field("AXHelp", "Container only"))
        action = {"press": "AXPress", "missing": None}.get(mode, "AXShowMenu")
        if inset is not None and index in inset:
            box = (23, 31 + 45 * index, 136, 16)
        text = macos_node(f"text{key}", "AXStaticText", "", box=box, children=[], action=action)
        value = label if label is not None and index == 1 else f"Entry {index}"
        if leading is not None and index == 0:
            value = leading
        text["properties"].extend([
            ax_relation("AXParent", ["a" if mode == "conflict" else key]),
            ax_field("AXValue", "Renamed" if mode == "name" else value),
        ])
        if level and index == 0:
            text["properties"].extend([ax_field("AXExpanded", True), ax_field("AXDisclosureLevel", 0)])
        elif reported and mode != "unknown":
            text["properties"].append(ax_field("AXExpanded", mode == "expanded"))
        raw["nodes"].extend([group, text])
    return captured(engine, source, raw, {node["id"]: str(i) for i, node in enumerate(raw["nodes"])})


def test_paired_menu_keeps_a_literal_field_in_the_role_quoted(native_read):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        first = wrapped(native_read, source)
        current = wrapped(native_read, source, "role")
        presenter.delivered(first)
        for text in [current["state"].text, presenter.text(current)]:
            assert (
                '4 "panel Value: Draft" (collapsed) Actions: AXShowMenu > '
                '5 static text (collapsed) Value: Entry 1, Actions: AXShowMenu'
            ) in text
    finally:
        presenter.close()


def test_static_value_and_menu_retain_the_exact_native_pair_on_first_and_later_reads(native_read):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        for change, label in [(None, "Entry 1"), ("name", "Renamed"), (None, "Entry 1")]:
            frame = wrapped(native_read, source, change)
            out = presenter.text(frame)
            assert (
                "4 container (collapsed) Actions: AXShowMenu > "
                f"5 static text (collapsed) Value: {label}, Actions: AXShowMenu"
            ) in out
            assert HINT not in out
            native = frame["document"].parts[0].prepared.snapshot.numbered
            for ref, name in [("4", "b"), ("5", "textb")]:
                assert frame["refs"][ref] == name
                assert "AXShowMenu" in native.element_details(ref, [])
            presenter.delivered(frame)
            assert "Tree: unchanged" in presenter.text(frame)
    finally:
        presenter.close()


@pytest.mark.parametrize("change, evidence", [
    ("partial", "Children: 1/2"), ("help", "Container only"), ("press", "AXPress"),
    ("missing", "Action list: incomplete"), ("unknown", "Value: Entry 1, Actions: AXShowMenu"),
    ("expanded", "(expanded) Value: Entry 1"), ("conflict", "Entry 1"),
])
def test_exceptions_do_not_inherit_commands_or_states_from_their_parent(native_read, change, evidence):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        initial = wrapped(native_read, source)
        presenter.delivered(initial)
        current = wrapped(native_read, source, change)
        for text in [current["state"].text, presenter.text(current)]:
            assert evidence in text
            assert CLOSED_ENTRY not in text
            assert "Presentation fallback" not in text
        presenter.delivered(current)
        assert CLOSED_ENTRY in presenter.text(initial)
    finally:
        presenter.close()


def test_a_neighbouring_wrapper_changing_size_does_not_reformat_local_commands(native_read):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        initial = wrapped(native_read, source, inset=[0, 1])
        changed = wrapped(native_read, source, inset=[0, 1, 2])
        presenter.delivered(initial)
        assert "Tree: unchanged" in presenter.text(changed)
        assert initial["state"].text == changed["state"].text
    finally:
        presenter.close()


def test_wrap_long_fields_under_the_correct_group_without_disturbing_other_pairs(native_read):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        initial = wrapped(native_read, source, reported=False)
        presenter.delivered(initial)
        short = "4 container Actions: AXShowMenu > 5 static text Value: Entry 1, Actions: AXShowMenu"
        assert any(line.strip() == short for line in initial["state"].text.splitlines())
        assert CLOSED_ENTRY not in initial["state"].text
        label = "甲乙📌" * 19
        long = wrapped(native_read, source, label=label, reported=False)
        for text in [long["state"].text, presenter.text(long)]:
            assert f"5 static text Value: {label}, Actions: AXShowMenu" in text
            assert text.index("4 container Actions: AXShowMenu") < text.index(label)
            assert short not in text
        presenter.delivered(long)
        restored = presenter.text(initial)
        assert short in restored and "Entry 2" not in restored
    finally:
        presenter.close()


def test_leading_invisible_text_keeps_its_own_group_and_literal_mixed_text(native_read):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        for raw in ["\u200b", "U+200B", "A\u200bB", "\u200b"]:
            frame = wrapped(native_read, source, reported=False, leading=raw)
            text = presenter.text(frame)
            if raw == "U+200B":
                assert "Tree: diff" in text
            if raw == "\u200b":
                assert "2 container Actions: AXShowMenu [3 static text Value: U+200B, Actions: AXShowMenu]" in text
            else:
                assert f"2 container Actions: AXShowMenu > 3 static text Value: {raw}, Actions: AXShowMenu" in text
            assert not any(line.strip() == "2 container Actions: AXShowMenu" for line in text.splitlines())
            presenter.delivered(frame)
        closed = wrapped(native_read, source, leading="\u200b")
        assert (
            "2 container (collapsed) Actions: AXShowMenu "
            "[3 static text (collapsed) Value: U+200B, Actions: AXShowMenu]"
        ) in presenter.text(closed)
        expanded = wrapped(native_read, source, leading="\u200b", level=True)
        text = presenter.text(expanded)
        assert (
            "2 container (collapsed) Actions: AXShowMenu "
            "[3 static text (expanded) Outline level: 0, Value: U+200B, Actions: AXShowMenu]"
        ) in text
    finally:
        presenter.close()


def test_disabled_text_pairs_do_not_inherit_actions_or_state_across_sources(native_read):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)

    def frame(change=None):
        raw = observation("windows")
        groups = [f"g{i}" for i in range(6)]
        raw["nodes"][0]["properties"].append(uia_relation("RawViewChildren", groups))
        for i, group in enumerate(groups):
            target = f"t{i}"
            for token, role, title, parent, children in [
                (group, "Group", "", "root", [target]), (target, "Text", f"Title {i}", group, []),
            ]:
                exception = change if token == "t1" else None
                if change == "sparse" and token == target and i > 0:
                    exception = "missing"
                if exception == "long":
                    title += "甲乙📍" * 21
                props = [
                    property_row("windows.uia", "ControlType", provider_value("ControlType." + role)),
                    property_row("windows.uia", "Name", provider_value(title)),
                    property_row("windows.uia", "IsEnabled", provider_value(exception == "enabled")),
                    uia_relation("RawViewParent", [parent]), uia_relation("RawViewChildren", children),
                ]
                if exception != "missing":
                    actions = [{"name": "Invoke.Invoke"}] if exception == "invoke" else []
                    complete = exception != "partial"
                    props.append(property_row("toolkit", "actions", provider_value(actions), read={"complete": complete}))
                if exception == "flow":
                    props.append(uia_relation("FlowsTo", ["t2"]))
                raw["nodes"].append({
                    "id": token, "source": "windows.uia", "nativeType": "IUIAutomationElement",
                    "kind": "element", "properties": props,
                })
        return captured(native_read, source, raw, {n["id"]: str(i) for i, n in enumerate(raw["nodes"])})

    try:
        initial = frame()
        line = "3 container > 4 static text Title 1, both disabled"
        sparse = frame("sparse")["state"].text
        assert sparse.count("both disabled") == 1
        assert "Elements [static text" in sparse and all(f"Title {i}" in sparse for i in range(6))
        assert presenter.text(initial).count("both disabled") == 6
        presenter.delivered(initial)
        for change in ["missing", "partial", "enabled", "invoke", "long", "flow"]:
            current = frame(change)
            assert current["refs"] == initial["refs"]
            if change == "invoke":
                native = current["document"].parts[0].prepared.snapshot.numbered
                assert "Invoke.Invoke" in native.element_details("4", [])
            for text in [current["state"].text, presenter.text(current)]:
                assert line not in text and "Title 1" in text
                if change == "flow":
                    assert "Title 2, both disabled" not in text
                else:
                    assert text.index("3 container (disabled)") < text.index("4 static text")
                if change in ("missing", "partial"):
                    assert "Title 1, Action list: incomplete" in text
                if change == "invoke":
                    assert "4 static text (reported disabled) Title 1, Click: deferred" in text
                    assert "Secondary Actions: Invoke.Invoke" in text
                if change == "long":
                    assert "甲乙📍" * 21 in text
            presenter.delivered(current)
            assert line in presenter.text(initial)
            presenter.delivered(initial)
    finally:
        presenter.close()


@pytest.mark.parametrize("command", [None, "AXScrollToVisible"])
def test_nested_empty_groups_keep_order_and_individual_disabled_references(native_read, command):
    raw = observation("macos")
    raw["nodes"] = [macos_node("root", "AXWindow", "Viewer", children=["a"])]
    actions = [{"name": command}] if command else []
    for key, parent, child in [("a", "root", "b"), ("b", "a", "c"), ("c", "b", "t"), ("t", "c", None)]:
        item = macos_node(key, "AXGroup" if child else "AXStaticText", "", children=[child] if child else [])
        item["properties"].extend([
            ax_relation("AXParent", [parent]), ax_field("AXEnabled", False),
            property_row("toolkit", "actions", provider_value(actions), read={"complete": True}),
        ])
        if not child:
            item["properties"].append(ax_field("AXValue", "Page name"))
        raw["nodes"].append(item)
    frame = captured(native_read, Record(), raw, {n["id"]: str(i) for i, n in enumerate(raw["nodes"])})
    if command:
        native = frame["document"].parts[0].prepared.snapshot.numbered
        assert all(command in native.element_details(str(ref), []) for ref in range(1, 5))
    assert "1 > 2 > 3 container (all disabled) > 4 static text (disabled) Value: Page name" in frame["state"].text


def test_pane_position_occurs_once_and_tracks_native_number_after_reorder(native_read):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)

    def panes(*, swap=False, rename=False):
        raw = observation("macos")
        raw["nodes"] = [macos_node("root", "AXWindow", "Split", children=["a", "b"], box=(0, 0, 640, 400))]
        for index, name in enumerate(["a", "b"]):
            x = 320 * (1 - index if swap else index)
            group = macos_node(name, "AXGroup", "", box=(x, 0, 318, 400), children=[name + "1"], action="AXShowMenu")
            group["properties"].append(ax_relation("AXParent", ["root"]))
            label = "Updated" if index == 1 and rename else name.upper()
            item = macos_node(name + "1", "AXButton", label, box=(x + 8, 30, 140, 28), children=[], action="AXPress")
            item["properties"].append(ax_relation("AXParent", [name]))
            raw["nodes"].extend([group, item])
        return captured(native_read, source, raw, {n["id"]: str(i) for i, n in enumerate(raw["nodes"])})

    try:
        first, changed, swapped = panes(), panes(rename=True), panes(swap=True)
        for frame, side in [(first, "right"), (changed, "right"), (swapped, "left"), (first, "right")]:
            text = presenter.text(frame)
            assert f"Region [{side}]: 3 container Actions: AXShowMenu" in text
            assert "Position:" not in text
            if frame is changed:
                assert "4 button Updated, Actions: AXPress" in text
            assert frame["refs"] == first["refs"]
            presenter.delivered(frame)
    finally:
        presenter.close()
