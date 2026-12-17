# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An independently actionable cell can expose the displayed text through other cells at the same position."""

from copy import deepcopy

import pytest

from regression.accessibility.test_flat_table_commands import flat_table
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_record_presentation import body, properties, replace
from regression.test_migrated_read_provider_facts import property_row, provider_value, value


def refs(name, targets):
    details = {"relation": True, "certainty": "confirmed", "state": "complete", "total": len(targets)}
    items = [value({"ref": target}, "AtspiAccessible") for target in targets]
    return property_row(
        "linux.atspi",
        name,
        value({"items": items}, "AtspiAccessible[]"),
        read={"complete": True, "details": [[key, value(item)] for key, item in details.items()]},
    )


def put(raw, target, name, report):
    replace(raw, target, property_row("linux.atspi", name, provider_value(report)))


def nested_table(name="Delta 08"):
    raw = flat_table()
    cell = next(node for node in raw["nodes"] if node["id"] == "r1-item")
    for target in ("icon", "filename"):
        raw["nodes"].append({**deepcopy(cell), "id": target})
        replace(raw, target, refs("parent", ["r1-item"]))
    replace(raw, "r1-item", refs("children", ["icon", "filename"]))
    for target in ("icon", "r1-item"):
        put(raw, target, "name", "")
        fields = properties(raw, target)
        fields[:] = [field for field in fields if not field["key"][1].startswith("Text.")]
    put(raw, "filename", "name", name)
    put(raw, "filename", "Text.text", name)
    put(raw, "filename", "Text.characterCount", len(name))
    return raw


def test_native_cell_children_remain_adjacent_to_the_exact_row_and_column(native_read):
    pair = document(native_read, nested_table())
    text = body(pair)
    lines = text.splitlines()
    index = next(i for i, line in enumerate(lines) if "Row 2:" in line)
    assert "6 cell (selected" in lines[index] and "7 cell" in lines[index]
    children = lines[index + 1]
    assert "Column 1 (children of 6)" in children
    assert "10 cell (selected" in children and "11 cell (selected" in children
    assert children.count("Delta 08") == 1
    assert "Secondary Actions [elements 4–11]" in text and "Actions:" not in children
    assert "Selected children of 1: 6" in text
    for ref in ("6", "7", "10", "11"):
        assert ref in pair[1].parts[0].prepared.refs
        assert "activate" in pair[0].numbered.element_details(ref, [])
    assert delta(pair, pair) == "Tree: unchanged"


def test_a_changed_nested_value_includes_only_its_own_record_context(native_read):
    old = document(native_read, nested_table())
    new = document(native_read, nested_table("Cobalt 17"))
    text = delta(old, new)
    assert "Column 1 Item [element 2]" in text and "Row 2:" in text
    assert "Column 1 (children of 6)" in text and "11 cell (selected" in text and "Cobalt 17" in text
    assert "Row 1:" not in text and "Row 3:" not in text


def test_a_child_keeps_its_own_state_and_different_action(native_read):
    raw = nested_table()
    put(raw, "filename", "selected", False)
    put(raw, "filename", "enabled", False)
    actions = provider_value([{"name": "inspect", "description": "Inspect metadata"}])
    replace(raw, "filename", property_row("toolkit", "actions", actions, read={"complete": True}))
    text = body(document(native_read, raw))
    assert "6 cell (selected" in text and "Selected children of 1: 6" in text
    line = next(line for line in text.splitlines() if "11 cell (reported disabled" in line)
    assert "Column 1 (children of 6)" in line and "inspect" in line and "Click: deferred" in line
    assert "Secondary Actions [elements 4–10]" in text


@pytest.mark.parametrize("case", ["another_table", "different_column", "no_position", "different_parent", "not_a_cell"])
def test_a_nested_control_with_independent_or_unconfirmed_coordinates_keeps_its_native_branch(native_read, case):
    raw = nested_table()
    if case == "another_table":
        replace(raw, "filename", refs("TableCell.table", ["root"]))
    elif case == "different_column":
        put(raw, "filename", "TableCell.rowColumnSpan", {"row": 1, "column": 1, "rowSpan": 1, "columnSpan": 1})
    elif case == "no_position":
        fields = properties(raw, "filename")
        fields[:] = [field for field in fields if field["key"][1] != "TableCell.rowColumnSpan"]
    elif case == "different_parent":
        replace(raw, "filename", refs("parent", ["table"]))
    elif case == "not_a_cell":
        put(raw, "filename", "role", "push button")
    pair = document(native_read, raw)
    text = body(pair)
    assert "Column 1 (children of 6)" not in text and "Delta 08" in text
    assert "Presentation fallback" not in text
    assert "11" in pair[1].parts[0].prepared.refs
    assert "activate" in pair[0].numbered.element_details("11", [])


def selectable_children(name):
    raw = nested_table(name)
    for node in raw["nodes"]:
        fields = node.get("properties") or []
        fields[:] = [field for field in fields if field["key"][1] != "readOnly"]
    return raw


def test_nested_filename_value_goes_next_to_its_own_reference_not_the_icon(native_read):
    pair = document(native_read, selectable_children("Delta 08"))
    text = body(pair)
    assert 'Column 1 (children of 6): 10 cell (selected) | 11 "Delta 08" cell (selected)' in text
    assert "Secondary Actions [elements 4–11]" in text
    assert "Selected children of 1: 6" in text
    assert "Delta 08" in pair[0].numbered.element_details("11", [])
    assert "Delta 08" not in pair[0].numbered.element_details("10", [])
    assert delta(pair, pair) == "Tree: unchanged"


def test_child_value_with_cell_syntax_remains_a_single_quoted_value_in_the_changed_row(native_read):
    pair = document(native_read, selectable_children("Delta 08"))
    changed = document(native_read, selectable_children('Report "A" | 10 cell (selected)'))
    text = delta(pair, changed)
    assert r'10 cell (selected) | 11 "Report \"A\" | 10 cell (selected)" cell (selected)' in text
    assert "Column 1 (children of 6)" in text and "Row 2:" in text
    assert "Row 1:" not in text and "Row 3:" not in text
    assert '11 "Delta 08" cell (selected)' in delta(changed, pair)


def test_nested_cell_with_an_independent_caption_keeps_both_name_and_value(native_read):
    raw = selectable_children("Checked content")
    put(raw, "filename", "name", "Independent caption")
    text = body(document(native_read, raw))
    line = next(line for line in text.splitlines() if "children of 6" in line)
    assert "11 cell (selected)" in line and "Independent caption" in line and "Value: Checked content" in line


def test_filename_text_cannot_hide_the_loss_of_its_own_name(native_read):
    raw = selectable_children("Delta 08")
    named = document(native_read, raw)
    put(raw, "filename", "name", "")
    unnamed = document(native_read, raw)
    for text in (body(unnamed), delta(named, unnamed)):
        assert "Column 1 (children of 6): 10 cell (selected) | 11 cell (selected) Value: Delta 08" in text
    assert '11 "Delta 08" cell (selected)' in delta(unnamed, named)
    assert "Delta 08" not in unnamed[0].numbered.element_details("10", [])
