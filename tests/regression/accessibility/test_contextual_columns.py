# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""List items can expose stronger grid evidence than their native role suggests."""

import pytest

from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_record_presentation import field, grid, properties, replace
from regression.test_migrated_read_projection import uia_relation


def detailed_list(*, title="Amount", owner="table", editable=False, linked=True, amount="23", label="Amount"):
    raw = grid(indexed=True, amount=amount)
    field(raw, "table", "ControlType", "ControlType.List")
    field(raw, "amount", "Name", label)
    for i in range(3):
        field(raw, f"r{i}", "ControlType", "ControlType.ListItem")
        for j in (0, 1):
            key = f"r{i}c{j}"
            field(raw, key, "ControlType", "ControlType.Edit")
            field(raw, key, "Name", "Item" if j == 0 else title if i == 1 else "Amount")
            if not linked:
                props = properties(raw, key)
                props[:] = [prop for prop in props if prop["key"][-1] != "GridItem.ContainingGrid"]
    field(raw, "r1c1", "Value.IsReadOnly", not editable)
    if linked:
        replace(raw, "r1c1", uia_relation("GridItem.ContainingGrid", [owner]))
    return raw


def test_proven_grid_in_a_list_uses_column_context_without_losing_editors(native_read):
    snap, doc = document(native_read, detailed_list())
    lines = doc.text.splitlines()
    header = next(line for line in lines if "Records:" in line)
    assert f"Item [element {snap.aliases['item']}]" in header
    assert f"Amount [element {snap.aliases['amount']}]" in header
    assert header.count("Input: unavailable") == 1
    assert "Cells in columns 1–2: text field (read-only), Input: unavailable" in header
    assert "Column 1 Item" in header and "Column 2 Amount" in header
    for j, label, value in [(0, "Item", "Cedar"), (1, "Amount", "23")]:
        ref = snap.aliases[f"r1c{j}"]
        row = next(s for s in lines if s.lstrip().startswith(f"{label}: {ref} "))
        assert row.count(label) == 1 and value in row and "Input: unavailable" not in row
        assert label in snap.numbered.element_details(ref, [])
    assert "Details 1" in doc.text and "Presentation fallback" not in doc.text
    updated = document(native_read, detailed_list(amount="0"))
    change = delta((snap, doc), updated)
    assert "Amount:" in change and "Cedar" in change and "0" in change and "Orchid" not in change


@pytest.mark.parametrize("change", [{"linked": False}, {"owner": "root"}])
def test_an_unconfirmed_list_cell_keeps_its_own_structure(native_read, change):
    snap, doc = document(native_read, detailed_list(**change))
    assert "Presentation fallback" not in doc.text
    line = next(s for s in doc.text.splitlines() if "Value: 23" in s)
    assert snap.aliases["r1c1"] in line and "Amount" in line
    assert "Row: 2" in line and "Column: 2" in line


@pytest.mark.parametrize(
    "change, marker",
    [({"title": "Net"}, "Net"), ({"label": "Prices"}, "Prices"), ({"editable": True}, "Value: 23")],
)
def test_a_column_heading_does_not_own_changing_cell_facts(native_read, change, marker):
    before = document(native_read, detailed_list())
    after = document(native_read, detailed_list(**change))
    assert marker in after[1].text and marker in delta(before, after)
    line = next(s for s in after[1].text.splitlines() if "Value: 23" in s)
    if "label" in change:
        assert "Amount" in line
    if "editable" in change:
        assert "read-only" not in line and "Input: unavailable" not in line
        assert "Input: unavailable" in next(s for s in after[1].text.splitlines() if "Value: 17" in s)
        assert "Cedar" in delta(before, after) and "Value: 23" in delta(after, before)
    assert "Presentation fallback" not in after[1].text


def test_same_caption_on_two_targets_keeps_their_roles_by_the_numbers(native_read):
    def render(title, status):
        raw = detailed_list()
        for i in range(3):
            field(raw, f"r{i}c0", "Value.IsReadOnly", False)
        field(raw, "r1", "Name", title)
        field(raw, "r1", "ItemStatus", status)
        return document(native_read, raw)

    snap, doc = first = render("Cedar", "2 of 3")
    item, editor = snap.aliases["r1"], snap.aliases["r1c0"]
    assert f"{item} row Cedar, Item status: 2 of 3" in doc.text
    assert f"Item: {editor} text field Value: Cedar" in doc.text
    assert f"Item: {snap.aliases['r0c0']} Value: Orchid" in doc.text
    status = delta(first, render("Cedar", "2 of 4"))
    assert f"{item} row Cedar, Item status: 2 of 4" in status
    assert "Value: Cedar" not in status
    renamed = delta(first, render("New title", "2 of 4"))
    assert "New title" in renamed and "Value: Cedar" in renamed


def test_status_of_a_self_identifying_row_does_not_resend_its_unchanged_fields(native_read):
    def render(status, amount="23", title="Cedar"):
        raw = detailed_list(amount=amount)
        field(raw, "r1", "Name", title)
        field(raw, "r1", "ItemStatus", status)
        return document(native_read, raw)

    before, after = render("2 of 3"), render("2 of 4")
    update = delta(before, after)
    assert "Cedar" in update and "Item status: 2 of 4" in update
    assert "Value: Cedar" not in update and "Value: 23" not in update
    # A field change still gets the identifying record and the other cells.
    changed = delta(before, render("2 of 4", amount="24"))
    assert "Value: Cedar" in changed and "Value: 24" in changed
    generic = delta(render("2 of 3", title="Entry"), render("2 of 4", title="Entry"))
    assert "Value: Cedar" in generic and "Value: 23" in generic


def test_one_editable_cell_breaks_only_its_column_input_context(native_read):
    before, after = [document(native_read, detailed_list(editable=e)) for e in (False, True)]
    affected = after[0].aliases["r1c1"]
    for text in (after[1].text, delta(before, after)):
        assert "Cells in columns 1–2" not in text
        assert "Item [element 3] [cells: text field (read-only), Column: 1, Input: unavailable]" in text
        line = next(line for line in text.splitlines() if "Value: 23" in line)
        assert affected in line and "Input: unavailable" not in line
    restored = delta(after, before)
    assert "Cells in columns 1–2: text field (read-only), Input: unavailable" in restored
    assert "Value: 23" in restored and "Value: Cedar" in restored


def test_following_a_native_reading_edge_identifies_each_column_and_its_input_state(native_read):
    raw = detailed_list()
    properties(raw, "r1c1").append(uia_relation("FlowsTo", ["r1c0"]))
    snap, doc = document(native_read, raw)
    cells = [line for line in doc.text.splitlines() if "Row 2, Column" in line]
    assert len(cells) == 2
    for line, index, label in zip(cells, [1, 0], ["Amount", "Item"], strict=True):
        assert f"Column {index + 1} {label}" in line and f"= {snap.aliases[f'r1c{index}']} " in line
        assert "Input: unavailable" in line and "read-only" in line
