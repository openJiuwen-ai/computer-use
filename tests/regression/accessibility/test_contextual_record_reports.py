# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A stack of single-cell records can report one repeated field on different targets."""

import pytest

from regression.accessibility.test_contextual_actions import catalogued
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation


def buttons(*, focus=None, column=None, offset=0, enable=None, partial=None, count=5, gap=0, selected=None):
    raw = observation("macos")
    titles = ["Network", "Keyboard", "Languages", "Security", "About"]
    root = macos_node("root", "AXWindow", "Settings", children=["list"], box=(0, 0, 400, 900))
    outline = macos_node(
        "list", "AXOutline", "Sidebar", children=[f"r{i}" for i in range(count)], box=(4, 10, 275, 850)
    )
    outline["properties"].append(ax_relation("AXParent", ["root"]))
    raw["nodes"] = [root, catalogued(outline, [])]
    for i in range(count):
        y = 20 + i * 32 + (gap if i >= 4 else 0)
        title = titles[i] if i < len(titles) else f"Item {i}"
        row = macos_node(f"r{i}", "AXRow", "", box=(5, y, 240, 32), children=[f"c{i}"])
        row["properties"].extend(
            [ax_relation("AXParent", ["list"]), ax_field("AXIndex", i), ax_field("AXSelected", i == selected)]
        )
        cell = macos_node(f"c{i}", "AXCell", "", box=(12, y, 220, 32), children=[f"t{i}"])
        flag = ax_field("AXFocused", i != focus)
        if i == partial:
            flag["read"] = {"complete": False}
        cell["properties"].extend(
            [
                ax_relation("AXParent", [f"r{i}"]),
                flag,
                ax_field("AXColumnIndexRange", {"location": int(i == column), "length": 1}),
                ax_field("AXRowIndexRange", {"location": i, "length": 1}),
                ax_field("AXEnabled", True),
                ax_field("AXDescription", title),
                ax_field("AXSelected", i == selected),
            ]
        )
        box = (5 + (offset if i == 2 else 0), y, 240, 32)
        button = macos_node(f"t{i}", "AXButton", title, children=[], box=box)
        button["properties"].append(ax_relation("AXParent", [f"c{i}"]))
        if enable is not None and i == 2:
            button["properties"].append(ax_field("AXEnabled", enable))
        raw["nodes"].extend(
            [catalogued(row, []), catalogued(cell, [{"name": "AXPress"}]), catalogued(button, [{"name": "AXPress"}])]
        )
    return raw


def test_stacked_records_identify_both_kinds_of_receivers_without_repeating_reports(native_read):
    snap, doc, _ = trace_root(native_read, buttons())
    assert "Cell reports [elements 3, 6, 9, 12, 15]: Column 1, each reports focus" in doc.text
    assert "Enabled [elements 4, 7, 10, 13, 16]: <unknown>" in doc.text
    assert doc.text.count("reports focus") == 1 and "Column: 1" not in doc.text
    assert "3 cell Row: 1, Description: Network, AXPress" in doc.text
    assert "4 button Network, AXPress" in doc.text
    assert doc.text.count("AXPress") == 10 and "Enabled: ?" not in doc.text
    for id in ("9", "10"):
        assert "AXPress" in snap.numbered.element_details(id, [])
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


@pytest.mark.parametrize("option", [{"focus": 2}, {"column": 2}, {"partial": 2}])
def test_one_unconfirmed_report_returns_locally_and_other_buttons_are_not_affected(native_read, option):
    before = trace_root(native_read, buttons())[:2]
    after = trace_root(native_read, buttons(**option))[:2]
    for text in [after[1].text, delta(before, after)]:
        assert "Cell reports [elements 3, 6, 12, 15]" in text
        assert ("Column: 2" if "column" in option else "Column: 1") in text
    assert "Cell reports [elements 9]: no longer shared" in delta(before, after)
    assert "Cell reports [elements 3, 6, 9, 12, 15]" in delta(after, before)
    assert "Enabled [elements 4, 7, 10, 13, 16]: <unknown>" in after[1].text


@pytest.mark.parametrize("value", [True, False])
def test_enablement_is_local_to_the_command_even_when_its_cell_reports_focus(native_read, value):
    before = trace_root(native_read, buttons())[:2]
    after = trace_root(native_read, buttons(enable=value))[:2]
    assert "Enabled [elements 4, 7, 13, 16]: <unknown>" in after[1].text
    assert "Cell reports [elements 3, 6, 9, 12, 15]" in after[1].text
    change = delta(before, after)
    assert ("Enabled [elements 10]: true" if value else "10 button (disabled)") in change
    assert "Enabled [elements 4, 7, 10, 13, 16]: <unknown>" in delta(after, before)


def test_unaligned_button_cannot_borrow_a_report_from_the_cell(native_read):
    _, doc, _ = trace_root(native_read, buttons(offset=130))
    assert "10 button Languages, AXPress, Enabled: ?" in doc.text
    assert "Cell reports [elements 3, 6, 9, 12, 15]" in doc.text


@pytest.mark.parametrize("contested", ["t2", "c2"])
def test_conflicting_native_parent_keeps_the_affected_reports_local(native_read, contested):
    raw = buttons()
    node = next(n for n in raw["nodes"] if n["id"] == contested)
    node["properties"] = [
        ax_relation("AXParent", ["r1"]) if prop["key"][-1] == "AXParent" else prop for prop in node["properties"]
    ]
    _, doc, _ = trace_root(native_read, raw)
    assert "Enabled [elements 4, 7, 13, 16]: <unknown>" in doc.text
    assert "10 button Languages, AXPress, Enabled: ?" in doc.text
    if contested == "t2":
        assert "Cell reports [elements 3, 6, 9, 12, 15]" in doc.text
    else:
        assert "Cell reports [elements 3, 6, 12, 15]" in doc.text
        assert "9 cell (reports focus)" in doc.text


def test_long_lists_repeat_the_reports_at_their_own_rows_and_keep_the_selected_state(native_read):
    snap, doc, _ = trace_root(native_read, buttons(count=16, selected=9))
    later = "Cell reports [elements 27, 30, 33, 36, 39, 42, 45, 48]"
    assert doc.text.index("Item 7") < doc.text.index(later) < doc.text.index("Item 8")
    assert "30 cell (selected) Row: 10" in doc.text
    assert doc.text.count("reports focus") == 2 and doc.text.count("Enabled [elements") == 2
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


def test_a_real_break_in_row_geometry_begins_a_new_scope(native_read):
    _, doc, _ = trace_root(native_read, buttons(count=8, gap=76))
    assert (
        doc.text.index("Security") < doc.text.index("Cell reports [elements 15, 18, 21, 24]") < doc.text.index("About")
    )
    assert doc.text.index("Security") < doc.text.index("Enabled [elements 16, 19, 22, 25]") < doc.text.index("About")
