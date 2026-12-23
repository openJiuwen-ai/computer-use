# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Rows can share a policy without becoming one selection target."""

import pytest

from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_record_presentation import grid
from regression.test_migrated_read_provider_facts import property_row, provider_value


def policy_grid(*, first=None, amount="23", multiple=True):
    raw = grid(indexed=True, amount=amount)
    for node in raw["nodes"]:
        if node["id"] not in {"table", "r0", "r1", "r2"}:
            continue
        option = first if node["id"] == "r0" else None
        if option != "missing":
            node["properties"].append(
                property_row(
                    "windows.uia",
                    "Selection.CanSelectMultiple",
                    provider_value(False if option == "single" else multiple),
                    read={"complete": option != "partial"},
                )
            )
        node["properties"].append(property_row("windows.uia", "Selection.IsSelectionRequired", provider_value(False)))
    return raw


def test_a_uniform_record_policy_stays_with_rows_and_out_of_their_values(native_read):
    snap, doc = before = document(native_read, policy_grid())
    assert "Rows [row, Multiple selection: true, Selection required: false]" in doc.text
    assert doc.text.count("Multiple selection: true") == doc.text.count("Selection required: false") == 2
    assert "1 grid Orders, Table rows: 3, Table columns: 2, Multiple selection: true" in doc.text
    for i in range(3):
        detail = snap.numbered.element_details(snap.aliases[f"r{i}"], [])
        assert "can_select_multiple" in detail and "SelectionItem.Select" in detail
    updated = delta(before, document(native_read, policy_grid(amount="115")))
    assert 'Amount: 11 "115"' in updated and "Cedar" in updated and "Orchid" not in updated
    assert "Multiple selection: true" in updated
    assert delta(before, before) == "Tree: unchanged"


@pytest.mark.parametrize("exception", ["single", "missing", "partial"])
def test_a_row_cannot_borrow_the_tables_rule_or_let_its_own_exception_disappear(native_read, exception):
    before = document(native_read, policy_grid())
    after = document(native_read, policy_grid(first=exception))
    heading = next(l for l in after[1].text.splitlines() if "Records:" in l)
    assert "Multiple selection:" not in heading and "Selection required: false" in heading
    assert after[1].text.count("Multiple selection: true") == 3
    first = next(l for l in after[1].text.splitlines() if "Record 0" in l)
    assert ("Multiple selection: false" in first) == (exception == "single")
    assert "Record 0" in delta(before, after) and "Record 0" in delta(after, before)
    assert "Rows [row, Multiple selection: true" in delta(after, before)
    assert delta(after, after) == "Tree: unchanged"


def test_a_policy_change_is_visible_when_every_individual_row_keeps_its_text(native_read):
    before = document(native_read, policy_grid())
    after = document(native_read, policy_grid(multiple=False))
    for pair, value in [((before, after), "false"), ((after, before), "true")]:
        update = delta(*pair)
        assert f"Rows [row, Multiple selection: {value}, Selection required: false]" in update
        assert "Orchid" not in update and "Cedar" not in update
