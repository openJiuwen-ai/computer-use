# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A measured chain can be visually empty even when a provider reports a generic read-only flag."""

import pytest

from regression.accessibility.test_nested_flat_cells import put, refs, replace
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_shared_action_descriptions import node
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_provider_facts import observation


def place_row(*, inset=14, measure=True, command=False, incomplete=False, extra=None, scale=1, identifier=True):
    raw = observation("linux")
    specs = [
        ("root", "frame", "Places", 0, None, ["recent"]),
        ("recent", "list item", "Recent files", 0, "root", ["border"]),
        ("border", "panel", "", 0, "recent", ["inset"]),
        ("inset", "panel", "", inset, "border", ["item"]),
        ("item", "panel", "", 14, "inset", ["unknown"]),
    ]
    raw["nodes"] = []
    for key, role, name, margin, parent, children in specs:
        commands = {"open": "Reveal"} if command and key == "inset" else {}
        raw["nodes"].append(node(key, role, children, None if incomplete and key == "inset" else commands))
        if parent:
            replace(raw, key, refs("parent", [parent]))
        values = {
            "name": name,
            "visible": True,
            "showing": True,
            "enabled": True,
            "editable": False,
            "readOnly": False,
            "focusable": key == "recent",
            "selectable": key == "recent",
        }
        if identifier:
            values["identifier"] = ""
        if measure or key != "inset":
            values["Component.extents"] = {
                "x": (100 + margin) * scale,
                "y": 50 * scale,
                "width": (156 - 2 * margin) * scale,
                "height": 36 * scale,
            }
        if key == "inset" and extra:
            values.update(extra)
        for prop, val in values.items():
            put(raw, key, prop, val)
    raw["nodes"].append({**node("unknown", "label", []), "properties": None})
    return raw


@pytest.mark.parametrize("scale,identifier", [(1, True), (3, True), (1, False)])
def test_empty_frames_do_not_separate_a_row_from_its_unread_subtree(native_read, scale, identifier):
    snap, doc, trace = trace_root(native_read, place_row(scale=scale, identifier=identifier))
    assert "2 container" not in doc.text and "3 container" not in doc.text
    assert "Recent files\n\t\t4 container" in doc.text
    assert doc.text.count("partial: child facts have not been collected") == 1
    assert doc.text.count("app.element(4).read()") == 1
    for ref in ("2", "3"):
        assert ref in snap.refs and '"role": "group"' in snap.numbered.element_details(ref, [])
    if identifier:
        assert {f["source"] for f in trace["fields"] if f["attribute"] == "role" and f["kind"] == "details"} == {
            "2",
            "3",
        }
        assert [b["primary"] for b in trace["layout"]] == ["0", "1", "2", "3", "4"]
    unchanged = delta((snap, doc), (snap, doc))
    assert unchanged.startswith("Tree: unchanged\nChild coverage remains incomplete for elements 4 ")


@pytest.mark.parametrize(
    "options,marker",
    [
        ({"inset": 38}, "3 container"),
        ({"measure": False}, "3 container"),
        ({"command": True}, "Reveal"),
        ({"incomplete": True}, "Action list: incomplete"),
        ({"extra": {"name": "Separate area"}}, "Separate area"),
        ({"extra": {"enabled": False}}, "disabled"),
        ({"extra": {"focusable": True}}, "3 container"),
        ({"extra": {"editable": True}}, "editable"),
        ({"extra": {"showing": False}}, "3 container"),
        ({"extra": {"description": "Recent location"}}, "Recent location"),
    ],
)
def test_a_change_to_an_intermediate_frame_still_belongs_to_that_frame(native_read, options, marker):
    before = trace_root(native_read, place_row())[:2]
    after = trace_root(native_read, place_row(**options))[:2]
    line = next(line for line in after[1].text.splitlines() if "3 container" in line)
    assert marker in line
    assert "app.element(4).read()" in after[1].text
    if marker != "3 container":
        assert marker in delta(before, after)
        restored = delta(after, before)
        assert "replace 3–6" in restored and "4 container" in restored
        assert "app.element(4).read()" in restored and marker not in restored
        if options.get("incomplete"):
            assert "Element 3: Action list complete." in restored


def location_chain(*, child="list", flags=None, moved=False, extra=False):
    raw = place_row()
    put(raw, "recent", "role", "scroll pane")
    put(raw, "recent", "selectable", False)
    put(raw, "item", "role", child)
    put(raw, "item", "name", "Files")
    if flags:
        for name, val in flags.items():
            put(raw, "inset", name, val)
    if moved:
        put(raw, "item", "Component.extents", {"x": 190, "y": 74, "width": 84, "height": 29})
    if extra:
        replace(raw, "inset", refs("children", ["item", "second"]))
        raw["nodes"].append(node("second", "push button", [], {"click": "Sort"}))
        replace(raw, "second", refs("parent", ["inset"]))
    return raw


@pytest.mark.parametrize("child", ["list", "panel", "scroll pane"])
def test_an_inert_chain_also_leads_directly_to_its_only_region(native_read, child):
    snap, doc, trace = trace_root(native_read, location_chain(child=child))
    assert "2 container" not in doc.text and "3 container" not in doc.text
    assert "1 scroll area Recent files" in doc.text and "Files" in doc.text
    assert "app.element(4).read()" in doc.text
    assert {row["source"] for row in trace["fields"] if row["attribute"] == "role" and row["kind"] == "details"} >= {
        "2",
        "3",
    }
    for key in ["2", "3"]:
        assert key in snap.refs
    assert "Child coverage remains incomplete for elements 4 " in delta((snap, doc), (snap, doc))


@pytest.mark.parametrize(
    "options,marker",
    [
        ({"flags": {"name": "Shelf"}}, "Shelf"),
        ({"flags": {"description": "Downloads"}}, "Downloads"),
        ({"flags": {"focusable": True}}, "3 container"),
        ({"moved": True}, "3 container"),
        ({"extra": True}, "Sort"),
    ],
)
def test_the_matching_inner_region_does_not_subsume_a_distinct_or_uncertain_frame(native_read, options, marker):
    before, after = [trace_root(native_read, location_chain(**changes))[:2] for changes in ({}, options)]
    assert "3 container" in after[1].text and marker in after[1].text and "Files" in after[1].text
    assert marker in delta(before, after)
    assert "app.element(4).read()" in delta(after, before)


def sidebar(*, smaller=False, command=False, labelled=False):
    raw = location_chain(child="list", flags={"name": "Important"} if labelled else None)
    replace(raw, "border", refs("children", ["inset", "tools"]))
    raw["nodes"].append(node("tools", "push button", [], {"click": "Show tools"}))
    replace(raw, "tools", refs("parent", ["border"]))
    put(raw, "tools", "name", "More")
    if smaller:
        put(raw, "item", "Component.extents", {"x": 130, "y": 50, "width": 100, "height": 36})
    if command:
        p = node("inset", "panel", [], {"click": "Reveal"})["properties"][-1]
        replace(raw, "inset", p)
    return raw


def test_a_sibling_outside_the_wrapper_does_not_change_its_only_child(native_read):
    first = trace_root(native_read, sidebar())[:2]
    assert "2 container" in first[1].text and "3 container" not in first[1].text
    assert "4 list Files" in first[1].text and "More" in first[1].text and "Show tools" in first[1].text
    assert "app.element(4).read()" in first[1].text
    for option, marker in [("command", "Reveal"), ("labelled", "Important"), ("smaller", "3 container")]:
        other = trace_root(native_read, sidebar(**{option: True}))[:2]
        assert marker in other[1].text and marker in delta(first, other)
        assert "3 container" in other[1].text and "More" in other[1].text
        assert "app.element(4).read()" in delta(other, first)
