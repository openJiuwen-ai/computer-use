# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Header text is a property of the column. Each flat cell retains its own role, ID and original value."""

import pytest

from regression.accessibility.test_flat_table_commands import flat_table
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_record_presentation import body, properties, replace
from regression.test_migrated_read_provider_facts import property_row, provider_value


def readings(*, measurement="008", label="Pulse", selected=True):
    raw = flat_table()

    def put(target, key, data):
        replace(raw, target, property_row("linux.atspi", key, provider_value(data)))

    put("item", "name", "Station")
    put("amount", "name", label)
    for row in range(3):
        for column in ("item", "amount"):
            target = f"r{row}-{column}"
            fields = properties(raw, target)
            fields[:] = [field for field in fields if field["key"][1] not in {"selected", "readOnly"}]
            state = selected if target == "r1-amount" else row == 1
            if state is not None:
                put(target, "selectable", True)
                put(target, "selected", state)
    for target, text in (("r1-item", "Delta 08"), ("r1-amount", measurement)):
        put(target, "name", text)
        put(target, "Text.text", text)
        put(target, "Text.characterCount", len(text))
    return raw


def test_displayed_cells_follow_column_order_and_point_to_their_own_controls(native_read):
    old = document(native_read, readings(measurement="018"))
    new = document(native_read, readings())
    for text in (body(new), delta(old, new)):
        assert "Column 1 Station [element 2] | Column 2 Pulse [element 3]" in text
        assert 'Row 2: (shown cells selected) "Delta 08" [element 6] | "008" [element 7]' in text
        assert "Secondary Actions [elements 4–9]" in text
    assert 'Row 3: (shown cells selectable) "Maple" [element 8] | "31" [element 9]' in body(new)
    assert "Order number, Value: Orchid" in body(new)
    assert "Selected children of 1: 6" in body(new)
    assert "activate" in new[0].numbered.element_details("7", [])
    assert "008" in new[0].numbered.element_details("7", [])
    assert "Row 1:" not in delta(old, new) and "Row 3:" not in delta(old, new)
    assert delta(new, new) == "Tree: unchanged"


@pytest.mark.parametrize("label", ["Station", "New measurement", "Detailed measurement " * 10 + "source"])
def test_renaming_a_header_does_not_mark_unchanged_rows_as_changed(native_read, label):
    before = document(native_read, readings())
    after = document(native_read, readings(label=label))
    update = delta(before, after)
    assert "Column 2 " + label + " [element 3]" in update
    assert "Row " not in update and "Row " not in delta(after, before)
    both = delta(before, document(native_read, readings(label=label, measurement="015")))
    assert "Row 2:" in both and '"015" [element 7]' in both
    assert "Row 3:" not in both and "Row 1:" not in both


@pytest.mark.parametrize("selected", [None, False])
def test_a_changed_or_missing_state_restores_the_individual_cell_states(native_read, selected):
    before = document(native_read, readings())
    after = document(native_read, readings(selected=selected))
    for text in (body(after), delta(before, after)):
        row = next(line for line in text.splitlines() if "Delta 08" in line)
        assert "shown cells" not in row and "6 cell (selected)" in row and "7 cell" in row
        assert ("7 cell (selectable)" in row) == (selected is False)
        assert "7 cell (selected)" not in row
    assert "shown cells selected" in delta(after, before)


def assert_selected_amount(pair, value):
    snapshot, _ = pair
    assert snapshot.refs["7"] == "r1-amount"
    details = snapshot.numbered.element_details("7", [])
    assert f'"name": "{value}"' in details and f'"text.content": "{value}"' in details
    assert '"states.selected": true' in details


def test_a_single_placed_cell_keeps_its_column_identity_and_local_state(native_read):
    raw = readings()
    first = properties(raw, "r1-item")
    first[:] = [p for p in first if p["key"][1] != "TableCell.rowColumnSpan"]
    pair = document(native_read, raw)
    assert_selected_amount(pair, "008")
    text = body(pair)
    assert 'Row 2: Column 2 = 7 cell (selected) "008"' in text
    assert "6 cell (selected" in text


def test_a_long_value_keeps_its_control_number_by_the_start_of_the_text(native_read):
    value = "Reading from station at " * 80 + "00:01"
    pair = document(native_read, readings(measurement=value))
    assert_selected_amount(pair, value)
    assert "7 cell (selected) Name and value: " + value in body(pair)


def test_embedded_separators_and_quotes_remain_literal(native_read):
    text = body(document(native_read, readings(measurement='N | "A"')))
    assert r'"N | \"A\"" [element 7]' in text


def test_sparse_multi_cell_records_name_each_actual_position(native_read):
    raw = readings()
    span = {"row": 1, "column": 2, "rowSpan": 1, "columnSpan": 1}
    replace(raw, "table", property_row("linux.atspi", "Table.nColumns", provider_value(3)))
    replace(raw, "r1-amount", property_row("linux.atspi", "TableCell.rowColumnSpan", provider_value(span)))
    member = properties(raw, "r1-amount")
    member[:] = [p for p in member if p["key"][1] != "TableCell.columnHeaderCells"]
    text = body(document(native_read, raw))
    row = next(line for line in text.splitlines() if "Row 2:" in line)
    assert '(shown cells selected) Column 1 = "Delta 08" [element 6] | Column 3 = "008" [element 7]' in row
    assert "Column 2" not in row


def test_one_local_action_preserves_the_whole_record_and_recovery_rejoins_the_catalogue(native_read):
    raw = readings()
    original = document(native_read, readings())
    actions = provider_value([{"name": "inspect", "description": "Inspect this reading"}])
    replace(raw, "r1-amount", property_row("toolkit", "actions", actions, read={"complete": True}))
    changed = document(native_read, raw)
    for text in (body(changed), delta(original, changed)):
        row = next(line for line in text.splitlines() if "Row 2:" in line)
        assert "6 cell (selected)" in row and "7 cell (selected)" in row and "inspect" in row
        assert "shown cells" not in row
    update = delta(changed, original)
    assert "Secondary Actions [elements 4–9]" in update and '"008" [element 7]' in update


def test_matching_partial_cell_value_cannot_replace_the_complete_name(native_read):
    raw = readings()
    complete = document(native_read, raw)
    fields = properties(raw, "r1-amount")
    value = next(p for p in fields if p["key"][1] == "Text.text")
    value["read"] = {"complete": False, "issues": [{"reason": "truncated"}]}
    partial = document(native_read, raw)
    replace(raw, "r1-amount", property_row("linux.atspi", "name", provider_value("")))
    unnamed = document(native_read, raw)
    visible = "7 cell (selected) 008, Value: [partial capture; no continuation] 008"
    assert visible in body(partial) and visible in delta(complete, partial)
    assert visible in delta(unnamed, partial)
    assert "7 cell (selected) Value: [partial capture" in delta(partial, unnamed)
    assert '"008" [element 7]' in delta(partial, complete)
    assert "activate" in partial[0].numbered.element_details("7", [])


@pytest.mark.parametrize("selected", [True, False])
@pytest.mark.parametrize("mode", ["clear", "missing", "partial"])
def test_cell_value_cannot_hide_a_lost_matching_name(native_read, selected, mode):
    raw = readings(selected=selected)
    named = document(native_read, raw)
    fields = properties(raw, "r1-amount")
    name = next(p for p in fields if p["key"][1] == "name")
    if mode == "clear":
        name["value"] = provider_value("")
    elif mode == "missing":
        fields.remove(name)
    else:
        name["read"] = {"complete": False, "issues": [{"reason": "truncated"}]}
    changed = document(native_read, raw)
    assert named[0].refs == changed[0].refs
    assert '"name": "008"' in named[0].numbered.element_details("7", [])
    assert '"text.content": "008"' in changed[0].numbered.element_details("7", [])
    assert body(named) != body(changed)
    update = delta(named, changed)
    state = "selected" if selected else "selectable"
    prefix = "008, " if mode == "partial" else ""
    for text in (body(changed), update):
        row = next(line for line in text.splitlines() if "Row 2:" in line)
        assert f"7 cell ({state}) {prefix}Value: 008" in row
    assert "Row 1:" not in update and "Row 3:" not in update
    assert "Row 2:" in delta(changed, named)
    assert delta(changed, changed) == "Tree: unchanged"
