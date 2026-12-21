# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An explicit empty value remains distinct from an unread field on a numbered cell."""

import pytest

from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_record_presentation import body, replace
from regression.accessibility.test_table_visible_rows import ax_table
from regression.test_migrated_read_projection import ax_field


def cells(*, changed=None, sparse=False):
    raw = ax_table(["r1"], partial=True)
    for i in range(3):
        for token in (f"c{i}0", f"c{i}1"):
            if token != "c21" or changed is not None:
                replace(raw, token, ax_field("AXValue", changed if token == "c21" else ""))
    if not sparse:
        raw["nodes"].sort(key=lambda node: node["id"].startswith("c"))
    return raw


def test_empty_cell_values_stay_bound_on_partial_table_reads(native_read):
    original = document(native_read, cells(changed=""))
    text = body(original)
    assert 'Value [elements 5–10]: ""' in text
    assert "3 of 20" in text and "Reported visible rows (partial)" in text
    assert "Selected rows of 1: 3" in text
    for ref in range(5, 11):
        assert '"control_value.value": ""' in original[0].numbered.element_details(str(ref), [])


def test_empty_and_unknown_or_changed_cell_values_are_distinct(native_read):
    original = document(native_read, cells(changed=""))
    for value in ("Updated", None):
        changed = document(native_read, cells(changed=value))
        expected = value or "<unavailable>"
        for text in (body(changed), delta(original, changed)):
            assert 'Value [elements 5–9]: ""' in text
            assert f"10 Field 2-1, Value: {expected}" in text
        assert 'Value [elements 5–10]: ""' in delta(changed, original)


def test_sparse_cell_ids_keep_cheaper_inline_values(native_read):
    text = body(document(native_read, cells(changed="", sparse=True)))
    assert "Value [elements" not in text
    assert text.count('Value: ""') == 6


@pytest.mark.parametrize("key, value", [("AXSelected", True), ("AXFocused", True), ("AXEditable", True), ("AXIndex", 1)])
def test_position_does_not_hide_active_or_independently_indexed_context(native_read, key, value):
    raw = cells(changed="")
    replace(raw, "c21", ax_field(key, value))
    text = body(document(native_read, raw))
    assert 'Value [elements 5–9]: ""' in text
    line = next(line for line in text.splitlines() if "10 " in line and "Field 2-1" in line)
    assert 'Value: ""' in line.split("Field 2-1", 1)[1]
