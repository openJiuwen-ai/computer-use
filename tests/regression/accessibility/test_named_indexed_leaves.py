# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Disabled indexed leaves keep every caption, own ID and action boundary."""

import pytest
from computer_use.identity import Record
from computer_use_mcp.output import ObservationPresenter

from regression.accessibility.test_read_incremental_context import captured
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation


def albums(engine, source, *, change=None, offset=190, count=8):
    raw = observation("macos")
    children = [f"b{i}" for i in range(count)]
    root = macos_node("root", "AXWindow", "Gallery", box=(0, 0, 720, 600), children=["scroll"])
    scroll = macos_node("scroll", "AXScrollArea", "Scroller", box=(0, 10, 450, 150), children=["list"])
    scroll["properties"].append(ax_relation("AXParent", ["root"]))
    parent = macos_node("list", "AXList", "Albums", box=(0, 20, 420, 145), children=children)
    parent["properties"].append(ax_relation("AXParent", ["scroll"]))
    raw["nodes"] = [root, scroll, parent]
    for i, child in enumerate(children):
        exception = change if i == 4 else None
        active = exception == "active"
        item = macos_node(
            child, "AXButton", "", box=(0, offset + 26 * i, 350, 24), children=[], action="AXPress" if active else None
        )
        props = item["properties"]
        props.extend([ax_relation("AXParent", ["list"]), ax_field("AXEnabled", active)])
        if exception != "missing":
            props.append(ax_field("AXIndex", 100 if exception == "jump" else i + 40))
        if exception != "empty":
            props.append(ax_field("AXDescription", "Renamed" if exception == "name" else f"Album {i}"))
        if exception == "help":
            props.append(ax_field("AXHelp", "Requires consent"))
        raw["nodes"].append(item)
    aliases = {item["id"]: str(i) for i, item in enumerate(raw["nodes"])}
    return captured(engine, source, raw, aliases)


def test_named_disabled_runs_keep_caption_context_in_both_directions(native_read):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        initial = albums(native_read, source)
        text = presenter.text(initial)
        assert "outside: 3–10" in text
        assert text.count("button (disabled)") == 1
        assert all(f"{ref} Album {ref - 3}" in text for ref in range(3, 11))
        assert "Action list: incomplete" in next(line for line in text.splitlines() if "3–10" in line)
        assert "3–10" in text and "40–47" in text
        presenter.delivered(initial)
        for change, caption in [("name", "Renamed"), (None, "Album 4")]:
            frame = albums(native_read, source, change=change)
            assert frame["refs"] == initial["refs"]
            text = presenter.text(frame)
            assert f"7 {caption}" in text and "button (disabled)" in text
            assert "3–10" in text and "40–47" in text and "Album 3" not in text
            presenter.delivered(frame)
            assert "Tree: unchanged" in presenter.text(frame)
    finally:
        presenter.close()


@pytest.mark.parametrize("change, evidence", [
    ("active", "7 button Album 4"), ("missing", "7 button (disabled) Album 4"), ("jump", "100"),
    ("help", "Requires consent"), ("empty", "7 button (disabled) Index"),
])
def test_irregular_members_keep_local_fields_and_leave_other_runs_intact(native_read, change, evidence):
    source = Record()
    presenter = ObservationPresenter(max_bytes=0, max_scopes=0)
    try:
        initial = albums(native_read, source)
        presenter.delivered(initial)
        current = albums(native_read, source, change=change)
        for text in [current["state"].text, presenter.text(current)]:
            assert evidence in text
            headings = [line for line in text.splitlines() if "button (disabled)" in line]
            assert any("3–6" in line and "40–43" in line for line in headings)
            assert any("8–10" in line and "45–47" in line for line in headings)
            assert not any("3–10" in line and "button (disabled)" in line for line in text.splitlines())
        if change == "active":
            assert "AXPress" in current["document"].parts[0].prepared.snapshot.numbered.element_details("7", [])
        presenter.delivered(current)
        restored = presenter.text(initial)
        assert "button (disabled)" in restored and "3–10" in restored
    finally:
        presenter.close()


def test_visible_and_short_runs_keep_individual_control_roles(native_read):
    for options in [{"offset": 22, "count": 4}, {"count": 2}]:
        frame = albums(native_read, Record(), **options)
        assert frame["state"].text.count("button (disabled)") == options["count"]
