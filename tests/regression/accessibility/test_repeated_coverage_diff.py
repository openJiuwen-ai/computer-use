# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Identical coverage lines below unrelated records have no order of their own."""

from regression.accessibility.test_flat_table_commands import flat_table
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_shared_action_descriptions import node
from regression.accessibility.test_table_record_presentation import replace
from regression.test_migrated_read_provider_facts import property_row, provider_value


def test_adding_a_repeated_notice_does_not_move_an_unchanged_neighbor(native_read):
    def table(changed):
        raw = flat_table()
        for row in range(0 if changed else 1, 3):
            item = f"r{row}-item"
            token = f"child-{row}"
            parent = node(item, "table cell", [token])
            replace(raw, item, next(prop for prop in parent["properties"] if prop["key"][1] == "children"))
            raw["nodes"].append({**node(token, "table cell", []), "properties": None})
        if changed:
            replace(raw, "r2-amount", property_row("linux.atspi", "name", provider_value("Total")))
        return document(native_read, raw)

    before, after = table(False), table(True)
    for update, added in ((delta(before, after), True), (delta(after, before), False)):
        assert "Collection coverage changed for element 4" in update
        assert "Child coverage remains incomplete for elements 6, 8" in update
        assert ("app.element(4).read()" in update) == added
        assert "Row 3:" in update and ("Total" in update) == added
        assert "Row 2:" not in update and "Reading order:" not in update
