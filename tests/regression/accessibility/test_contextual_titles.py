# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An exact window title can cover its full-size native frames, never arbitrary descendants."""

import pytest

from regression.accessibility.test_contextual_actions import catalogued
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation

TITLE = "云层图像的历史采集记录与分组校验 — 实验记录 2026-06-01 — Project Notebook"


def window_titles(*, title=TITLE, changed=None, offset=0, role="AXWebArea", complete=True, gap=False):
    raw = observation("macos")
    rect = (30, 50, 1100, 600)
    raw["nodes"] = []
    for key, kind, name, parent, children, actions in [
        ("root", "AXWindow", title, None, ["outer", "close"], ["AXRaise"]),
        ("outer", "AXGroup", title, "root", ["page"], ["AXShowMenu"]),
        ("page", role, changed or title, "outer", ["body"], ["AXShowMenu"]),
        ("body", "AXButton", "New entry", "page", [], ["AXPress"]),
        ("close", "AXButton", "Close", "root", [], ["AXPress"]),
    ]:
        box = rect
        if key == "page":
            box = (30 + offset, 50, 1100 - offset, 600)
        if key == "outer" and gap:
            box = None
        if key in ("close", "body"):
            box = (45, 55 if key == "close" else 190, 60, 22)
        node = macos_node(key, kind, name, box=box, children=children)
        if parent:
            node["properties"].append(ax_relation("AXParent", [parent]))
        if key == "page" and not complete:
            next(p for p in node["properties"] if p["key"][-1] == "AXTitle")["read"] = {"complete": False}
        raw["nodes"].append(catalogued(node, [{"name": a} for a in actions]))
    return raw


def test_window_title_does_not_repeat_across_exact_window_sized_frames(native_read):
    snap, doc, _ = trace_root(native_read, window_titles())
    assert doc.text.count(TITLE) == 1
    for part in ("1 container", "2 web area"):
        line = next(l for l in doc.text.splitlines() if part in l)
        assert "same title as window 0" in line and "Actions: AXShowMenu" in line
    assert "Actions: AXRaise" in doc.text
    for ref in ("0", "1", "2"):
        assert TITLE in snap.numbered.element_details(ref, [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize(
    "options",
    [
        {"gap": True},
        {"offset": 55},
        {"complete": False},
        {"role": "AXButton"},
        {"title": "Notes"},
        {"changed": TITLE + " (draft)"},
        {"title": "North\nWest" + TITLE},
    ],
)
def test_short_or_different_headings_and_other_targets_keep_literal_titles(native_read, options):
    before = trace_root(native_read, window_titles())[:2]
    changed = trace_root(native_read, window_titles(**options))[:2]
    line = next(l for l in changed[1].text.splitlines() if "2 " in l and "AXShowMenu" in l)
    assert "same title as window" not in line
    expected = options.get("changed", options.get("title", TITLE)).splitlines()[-1]
    assert expected in changed[1].text
    assert expected in delta(before, changed)
    assert "same title as window 0" in delta(changed, before)


@pytest.mark.parametrize("level,shared", [(0, True), (1, False), (2, False)])
def test_only_the_web_roots_default_level_can_share_a_window_title(native_read, level, shared):
    raw = window_titles()
    raw["nodes"][2]["properties"].append(ax_field("AXDisclosureLevel", level))
    _, doc, _ = trace_root(native_read, raw)
    page = next(l for l in doc.text.splitlines() if "2 web area" in l)
    assert ("same title as window 0" in page) == shared
    if not shared:
        assert TITLE in page and f"Outline level: {level}" in page


@pytest.mark.parametrize("exception", ["disputed", "indexed"])
def test_a_full_size_page_is_still_independent_with_conflicting_parent_or_table_evidence(native_read, exception):
    raw = window_titles()
    page = raw["nodes"][2]
    page["properties"].append(ax_field("AXDisclosureLevel", 0))
    if exception == "disputed":
        page["properties"] = [p for p in page["properties"] if p["key"][1] != "AXParent"]
        page["properties"].append(ax_relation("AXParent", ["close"]))
    else:
        page["properties"].append(ax_field("AXRowIndexRange", {"location": 0, "length": 1}))
    _, doc, _ = trace_root(native_read, raw)
    assert TITLE in next(l for l in doc.text.splitlines() if "2 web area" in l)


def test_a_literal_caption_must_not_look_like_a_title_reference(native_read):
    _, doc, _ = trace_root(native_read, window_titles(changed="same title as window 0"))
    assert '2 web area "same title as window 0"' in doc.text


def test_changing_the_literal_anchor_delivers_its_new_title_to_the_reader(native_read):
    before, after = [trace_root(native_read, window_titles(title=TITLE + s))[:2] for s in (" A", " B")]
    assert after[1].text.count(TITLE + " B") == 1
    assert TITLE + " B" in delta(before, after)
    assert TITLE + " A" in delta(after, before)
