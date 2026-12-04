# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify that the public read reports each gap in its observation scope."""

import json
from types import SimpleNamespace

from computer_use.interaction.read.accessibility.preparation import prepare_snapshot
from computer_use.interaction.read.accessibility.snapshot import NativeSnapshot
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.presentation.content import render_text
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.views.publication import publish
from computer_use.interaction.read.views.window_parts import WindowPart, _part_gap_lines
from computer_use.native.contracts import Binding
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observation_data import observation_data


def test_directory_header_and_window_part_share_same_app_gap():
    reason = "attached surface children unavailable: AXError -25202"
    current = {"session": "session", "application": "app", "stopReasons": [reason]}
    earlier = {**current, "observed": {"id": "earlier"}}
    gap = ObservationGap("directory", "observation_incomplete", reason)
    older_only = ObservationGap("directory", "observation_incomplete", "Window hierarchy unavailable")
    part = WindowPart(
        Binding("session", "app", "window", "surface", "root"),
        gaps=(gap, older_only),
        source=SimpleNamespace(directory=earlier),
    )

    reported = set(current["stopReasons"])
    lines = [render_text(line) for line in _part_gap_lines(part, current, reported)]
    assert lines == ["Directory incomplete: Window hierarchy unavailable."]
    assert part.gaps == (gap, older_only)
    assert list(_part_gap_lines(part, current, reported)) == []

    part.source.directory = {**earlier, "application": "other"}
    assert any(reason in render_text(line) for line in _part_gap_lines(part, current, reported))


def test_selected_item_receipt_points_to_its_own_window_only():
    selected = ObservationGap(
        "tree", "observation_incomplete", "Selected item observed. Other window content was not expanded.",
    )
    timeout = ObservationGap("tree", "observation_incomplete", "Collection timed out.")
    part = WindowPart(Binding("session", "app", "window", "surface", "selection"), gaps=(selected, timeout))
    lines = [render_text(line) for line in _part_gap_lines(part, {}, set(), window_ref=0)]
    assert lines == [
        "AX scope: selected item only. For current content elsewhere in this window, use app.read(window=0).",
        "tree: observation_incomplete: Collection timed out.",
    ]
    assert all("app.read" not in render_text(line) for line in _part_gap_lines(part, {}, set()))
    assert part.gaps == (selected, timeout)


def _captured_tree(engine, root, role, children, *, scope="window", reason=None, titles=None):
    def value(kind, data):
        return {"nativeType": kind, "data": data}

    def element(token, element_role, items, total):
        complete = len(items) == total
        return {
            "id": token, "source": "macos.ax", "kind": "element", "nativeType": "AXUIElement",
            "properties": [
                {"key": ["macos.ax", "AXRole"], "value": value("CFString", element_role)},
                {
                    "key": ["macos.ax", "AXChildren"],
                    "value": value("CFArray", {"items": [value("AXUIElement", {"ref": item}) for item in items]}),
                    "read": {
                        "complete": complete,
                        "details": [
                            [key, value("provider", item)] for key, item in {
                                "relation": True, "certainty": "confirmed", "offset": 0, "total": total,
                                "state": "complete" if complete else "partial",
                            }.items()
                        ],
                    },
                },
            ],
        }

    items, total = children
    nodes = [element(root, role, items, total), *[element(item, "AXMenuBarItem", [], 1) for item in items]]
    for item in nodes:
        if titles and item["id"] in titles:
            item["properties"].append({"key": ["macos.ax", "AXTitle"], "value": value("CFString", titles[item["id"]])})
    frame = json.dumps({
        "kind": "observation", "session": "session", "platform": "macos", "roots": [root],
        "nodes": nodes,
        "read": {
            "intervalNs": [1, 2], "complete": reason is None,
            "details": [["surface", value("CFString", root)], ["observation_id", value("CFString", root)]],
            "issues": [] if reason is None else [{"reason": reason}],
        },
    }).encode()
    capture = engine.open_read_frame("json", frame, len(frame)).capture(scope, [])
    start = 10 if scope == "applicationMenu" else 0
    return NativeSnapshot.number(capture, {token: str(i) for i, token in enumerate(capture.source_tokens, start)})


def _publish_window_and_menu(window, menu):
    document = DisplayDocument.join((
        DisplayDocument.tree(prepare_snapshot(window)),
        "Application menu:",
        DisplayDocument.tree(prepare_snapshot(menu)),
    ))
    return publish(
        None, None, document, trees=(
            (Binding("session", "app", "window", "window", "window"), window),
            (Binding("session", "app", None, "menu", "menu"), menu),
        ),
        window_coverage=({"window": "window", "surface": "window", "instance": "app", "included": ("tree",)},),
        member_trees={WindowIdentity("window", "window", "app"): window},
        on_observation=lambda _: None,
    )


def test_shallow_menu_coverage_stays_in_its_section(native_read):
    window = _captured_tree(native_read, "window", "AXWindow", ([], 0))
    menu = _captured_tree(
        native_read, "menu", "AXMenuBar", (["edit"], 1), scope="applicationMenu",
        reason="partial native relation: AXChildren",
    )
    observation = _publish_window_and_menu(window, menu)
    body = observation["text"]
    assert body.split("Application menu:")[1].count("Menus unexpanded:") == 1
    assert "partial native relation" not in body
    retained = observation_data(observation)
    assert retained["gaps"][0].detail.endswith("partial native relation: AXChildren")
    assert not retained["window_coverage"][0].get("partial")


def test_menu_path_expression_is_local_to_named_unexpanded_application_bar_items(native_read):
    window = _captured_tree(native_read, "window", "AXWindow", (["in-window"], 1), titles={"in-window": "Edit"})
    menu = _captured_tree(
        native_read, "menu", "AXMenuBar", (["edit"], 1), scope="applicationMenu", titles={"edit": "Edit"},
    )
    body, menu_body = _publish_window_and_menu(window, menu)["text"].split("Application menu:")
    assert "menu_path=" not in body
    assert menu_body.count('app.read(view="tree", menu_path=[title])') == 1
    other = _captured_tree(
        native_read, "menu", "AXMenu", (["edit"], 1), scope="applicationMenu", titles={"edit": "Edit"},
    )
    assert "menu_path=" not in _publish_window_and_menu(window, other)["text"]


def test_real_collection_gaps_are_scoped_to_each_tree(native_read):
    window = _captured_tree(native_read, "window", "AXWindow", ([], 0), reason="collection time budget")
    menu = _captured_tree(
        native_read, "menu", "AXMenuBar", ([], 1), scope="applicationMenu",
        reason="partial native relation: AXChildren",
    )
    observation = _publish_window_and_menu(window, menu)
    window_body, menu_body = observation["text"].split("Application menu:")
    assert "Window tree partial: collection time budget" in window_body
    assert "Application menu tree partial: partial native relation: AXChildren" in menu_body
    assert "collection time budget" not in menu_body
    assert observation_data(observation)["window_coverage"][0]["treeCollection"]["observation"] == "window"
