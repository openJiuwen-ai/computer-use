# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep the displayed values inside the logical record, including nested cells."""

from copy import deepcopy

import pytest

from regression.accessibility.test_flat_table_commands import flat_table
from regression.accessibility.test_nested_flat_cells import properties, put, refs, replace, selectable_children
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_shared_action_descriptions import node


def nested_values(label="23", *, other=None, state=True, extra=False, moved=False, filename="Delta 08"):
    raw = selectable_children(filename)
    target = "r1-amount"
    put(raw, target, "selected", True)
    source = next(node for node in raw["nodes"] if node["id"] == target)
    for child in ("first", "second"):
        raw["nodes"].append({**deepcopy(source), "id": child})
        replace(raw, child, refs("parent", [target]))
        text = label if other is None or child == "first" else other
        put(raw, child, "name", text)
        put(raw, child, "Text.text", text)
        put(raw, child, "Text.characterCount", len(text))
    fields = properties(raw, target)
    fields[:] = [field for field in fields if not field["key"][1].startswith("Text.")]
    put(raw, target, "name", "")
    replace(raw, target, refs("children", ["first", "second"]))
    put(raw, "second", "selected", state)
    if extra:
        put(raw, "second", "description", "Estimated")
    if moved:
        put(raw, "second", "TableCell.rowColumnSpan", {"row": 0, "column": 1, "rowSpan": 1, "columnSpan": 1})
    return raw


def test_repeated_state_and_value_are_scoped_to_their_original_children(native_read):
    snap, doc = document(native_read, nested_values())
    record = next(line for line in doc.text.splitlines() if "Row 2:" in line)
    assert (
        '(shown cells selected) 6 [children 10 cell, 11 cell "Delta 08"] | 7 [children 12 and 13 both "23"]' in record
    )
    assert "Column 1 (children of 6)" not in doc.text
    assert "Selected children of 1: 6" in doc.text
    for label in ("10", "11", "12", "13"):
        data = snap.numbered.element_details(label, [])
        assert "activate" in data and ("Delta 08" in data) == (label == "11")
        assert ('"23"' in data) == (label in {"12", "13"})
    assert delta((snap, doc), (snap, doc)) == "Tree: unchanged"


def sized_cells(width=78, height=21):
    raw = nested_values()
    for name, w, h in (("first", 78, 21), ("second", width, height)):
        put(raw, name, "Component.extents", {"x": 200, "y": 105, "width": w, "height": h})
    return raw


def measured_face(*, width=712, icon=28, shift=0, reverse=False, selected=True, scale=1, label="Delta 08"):
    raw = nested_values(filename=label)
    for target, x, top, w in [
        ("r1-item", 251, 119, 736),
        ("icon", 251 if not reverse else 251 + 736 - icon, 119, icon),
        ("filename", 251 + icon if not reverse else 251 + 736 - icon - width, 119 + shift, width),
    ]:
        put(
            raw,
            target,
            "Component.extents",
            {"x": x * scale, "y": top * scale, "width": w * scale, "height": 21 * scale},
        )
    put(raw, "filename", "selected", selected)
    return raw


@pytest.mark.parametrize("reverse,scale", [(False, 1), (True, 1), (False, 3)])
def test_dominant_cell_value_comes_first_and_preserves_the_other_receivers(native_read, reverse, scale):
    def capture(label):
        return document(native_read, measured_face(reverse=reverse, scale=scale, label=label))

    before = capture("Delta 08")
    assert 'Row 2: (shown cells selected) 11 cell "Delta 08" [parent cell 6, sibling cell 10] | 7' in before[1].text
    assert "Selected children of 1: 6" in before[1].text
    for key in ("6", "10", "11"):
        details = before[0].numbered.element_details(key, [])
        assert "activate" in details and ("Delta 08" in details) == (key == "11")
    update = delta(before, capture("Changed | 12"))
    assert '11 cell "Changed | 12" [parent cell 6, sibling cell 10]' in update and "Row 1:" not in update
    assert delta(before, before) == "Tree: unchanged"


@pytest.mark.parametrize(
    "options",
    [
        {"width": 368, "icon": 368},
        {"shift": 45},
        {"width": 729, "icon": 190},
        {"width": 736, "icon": 736, "reverse": True},
        {"selected": False},
    ],
)
def test_ambiguous_cell_ownership_keeps_the_structural_order(native_read, options):
    first = document(native_read, measured_face())
    other = document(native_read, measured_face(**options))
    assert "[parent cell 6" not in other[1].text and "Delta 08" in other[1].text
    assert delta(first, other) != "Tree: unchanged"
    assert '11 cell "Delta 08" [parent cell 6, sibling cell 10]' in delta(other, first)


@pytest.mark.parametrize(
    "width,height,shape",
    [(0, 21, "zero width"), (78, 0, "zero height"), (0, 0, "zero area")],
)
def test_matching_values_do_not_hide_different_bounds(native_read, width, height, shape):
    both = document(native_read, sized_cells())
    thin = document(native_read, sized_cells(width, height))
    note = f'12 and 13 ({shape}) both "23"'
    assert note in thin[1].text and note in delta(both, thin)
    assert "disabled" not in next(line for line in thin[1].text.splitlines() if "Row 2:" in line)
    assert '12 and 13 both "23"' in delta(thin, both)
    assert "activate" in thin[0].numbered.element_details("13", [])
    assert delta(thin, thin) == "Tree: unchanged"


def test_only_identical_sibling_values_share_one_literal_and_both_ids(native_read):
    before = document(native_read, nested_values())
    after = document(native_read, nested_values(other='24" | 10 cell'))
    update = delta(before, after)
    assert r'7 [children 12 "23", 13 "24\" | 10 cell"]' in update
    assert "Row 2:" in update and "Row 1:" not in update and "Row 3:" not in update
    assert 'children 12 and 13 both "23"' in delta(after, before)


def pending(*, skip=None, known=None):
    raw = flat_table()
    for index in (0, 1):
        for column in ("item", "amount"):
            key = f"r{index}-{column}"
            if key == skip:
                continue
            token = f"pending-{key}"
            missing = node(key, "table cell", [token])
            field = next(p for p in missing["properties"] if p["key"][1] == "children")
            if key == known:
                values = dict(field["read"]["details"])
                values["state"]["data"] = "partial"
                values["total"]["data"] = 3
                field["read"]["complete"] = False
            replace(raw, key, field)
            raw["nodes"].append({**node(token, "table cell", []), "properties": None})
    return raw


def test_unread_children_share_only_the_explanation_in_their_own_record(native_read):
    pair = document(native_read, pending())
    text = pair[1].text
    assert text.count("child facts have not been collected") == 2
    first = text[text.index("Row 1:") : text.index("Row 2:")]
    second = text[text.index("Row 2:") : text.index("Row 3:")]
    for record, a, b in [(first, 4, 5), (second, 6, 7)]:
        assert f"Children [elements {a}, {b}]: total unknown" in record
        for element in (a, b):
            assert record.count(f"app.element({element}).read()") == 1
    unchanged = delta(pair, pair)
    assert unchanged.startswith("Tree: unchanged\n")
    assert "Child coverage remains incomplete for elements 4–7" in unchanged


@pytest.mark.parametrize("option", [{"known": "r1-item"}, {"skip": "r1-item"}])
def test_partial_coverage_and_completed_reads_cannot_borrow_a_siblings_retry(native_read, option):
    before, after = [document(native_read, pending(**v)) for v in ({}, option)]
    second = after[1].text.split("Row 2:")[1].split("Row 3:")[0]
    assert "Children [elements 6, 7]" not in second
    assert "app.element(7).read()" in second
    assert ("app.element(6).read()" in second) == ("known" in option)
    change = delta(before, after)
    assert "Row 1:" not in change and "Row 2:" in change
    if "known" in option:
        assert "Children: 0/3 read" in change
    restored = delta(after, before)
    assert "Children [elements 6, 7]" in restored
    assert restored.count("app.element(6).read()") == restored.count("app.element(7).read()") == 1
    assert "Collection coverage changed for element 6" in restored
    assert "1 more action" not in restored


@pytest.mark.parametrize("options", [{"state": False}, {"extra": True}, {"moved": True}])
def test_an_exception_restores_independent_fields_and_commands(native_read, options):
    before = document(native_read, nested_values())
    after = document(native_read, nested_values(**options))
    assert "Presentation fallback" not in after[1].text
    assert 'children 12 and 13 both "23"' not in after[1].text
    assert "activate" in after[0].numbered.element_details("13", [])
    if "extra" in options:
        assert "Estimated" in after[1].text
    assert "Tree: unchanged" not in delta(before, after)
    assert 'children 12 and 13 both "23"' in delta(after, before)
