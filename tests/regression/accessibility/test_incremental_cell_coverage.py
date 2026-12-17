# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An existing subtree instruction is sufficient only with its own reported coverage."""

from regression.accessibility.test_flat_table_commands import flat_table
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_shared_action_descriptions import node
from regression.accessibility.test_table_record_presentation import replace


def pending_cell(native_read, *, total=None):
    raw = flat_table()
    owner = node("r1-amount", "table cell", ["unread"])
    relation = next(field for field in owner["properties"] if field["key"][1] == "children")
    if total is not None:
        facts = dict(relation["read"]["details"])
        facts["state"]["data"] = "partial"
        facts["total"]["data"] = total
        relation["read"]["complete"] = False
    replace(raw, "r1-amount", relation)
    raw["nodes"].append({**node("unread", "table cell", []), "properties": None})
    return document(native_read, raw)


def test_a_complete_cell_coverage_notice_is_delivered_once_with_its_owner(native_read):
    before = document(native_read, flat_table())
    after = pending_cell(native_read)
    update = delta(before, after)
    assert "Column 2 Amount" in update and "Row 2:" in update and "7 cell" in update
    assert "Secondary Actions [elements 4–9]" in update
    assert "Collection coverage changed for element 7" in update
    assert update.count("child facts have not been collected") == 1
    assert update.count("Inspect subtree: app.element(7).read()") == 1
    reverse = delta(after, before)
    assert "7 cell" in reverse and "Collection coverage changed for element 7" in reverse
    assert "app.element(7).read()" not in reverse


def test_a_partial_change_keeps_the_only_element_specific_retry(native_read):
    update = delta(pending_cell(native_read), pending_cell(native_read, total=2))
    assert "Children: 0/2 read" in update
    assert "Inspect subtree: app.element(7).read()" in update


def test_restored_independent_action_catalogue_is_still_disclosed(native_read):
    before = document(native_read, flat_table(complete=False))
    update = delta(before, pending_cell(native_read))
    assert "Element 7: Action list complete." in update
    assert "Collection coverage changed for element 7" in update
    assert any("7 cell" in line and "Secondary Actions:" in line for line in update.splitlines())
