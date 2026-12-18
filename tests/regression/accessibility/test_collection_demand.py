# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Direct row extents can describe the table without constructing a slot per cell."""

import pytest
from manual.observation_work import table

from regression.accessibility.test_numbered_cell_ranges import page
from regression.accessibility.test_read_target_preservation import delta
from regression.accessibility.test_source_layout import trace_root
from regression.accessibility.test_table_record_presentation import grid


@pytest.mark.parametrize("make,covered", [(lambda: grid(indexed=True), 6), (page, 80)])
def test_cell_coordinates_are_selected_from_original_facts_before_formatting(native_read, make, covered):
    snap, doc, _ = trace_root(native_read, make())
    assert "Records" in doc.text
    work = snap.capture.read_work(details=True)
    counts = work["roots"]["root"]
    assert counts["unused_slots"] == 0
    assert counts["collection_detail_fields"] == covered
    assert counts["consumed_slots"] == counts["slot_builds"] == counts["selected_slots"]
    assert not any(row["slot"] == "rowRange" for row in work["instances"])
    assert "Amount" in doc.text or "Item 19-3" in doc.text


def test_ambiguous_multiline_cell_recovers_its_own_extents_and_commands(native_read):
    normal = trace_root(native_read, page())[:2]
    spanning = trace_root(native_read, page(span=True))[:2]
    snapshot, current = spanning
    assert "Row: 1–2" in current.text
    assert "Row: 1–2" in delta(normal, spanning)
    assert '"structure.row_span": 2' in snapshot.numbered.element_details(snapshot.aliases["c0-0"], [])
    assert normal[0].refs == snapshot.refs
    assert "Row: 1–2" not in delta(spanning, normal)
    assert snapshot.capture.read_work()["roots"]["root"]["unused_slots"] == 0


@pytest.mark.parametrize("columns", [32, 128])
def test_expanded_cells_do_not_repeat_a_generated_heading_for_every_column(native_read, columns):
    snap, doc, _ = trace_root(native_read, table(columns))
    assert "Records:" in doc.text
    assert "Column 1 [cell]" not in doc.text
    assert f"Table columns: {columns}" in doc.text
    assert doc.text.count("Actions: AXPress") == columns * 4
    for i in range(4):
        for j in range(columns):
            ref = snap.aliases[f"cell-{i}-{j}"]
            assert f"{ref} cell Field {j}, Row: {i + 1}, Column: {j + 1}, Value: R{i}C{j}," in doc.text
    counts = snap.capture.read_work()["roots"]["root"]
    assert counts["unused_slots"] == counts["unused_atoms"] == 0


def test_native_heading_and_its_button_survive_expanded_cells(native_read):
    snap, doc, _ = trace_root(native_read, table(32, header="Asset"))
    assert "Asset [cell, Column: 1]" in doc.text
    assert f"{snap.aliases['heading']} button Asset, Actions: AXPress" in doc.text
    assert "Column: 32, Value: R3C31, Actions: AXPress" in doc.text


def test_positional_cells_still_need_the_generated_heading(native_read):
    _, doc, _ = trace_root(native_read, table(4))
    assert "Column 1 [cell]" in doc.text and "Column 4 [cell]" in doc.text
