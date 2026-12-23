# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A repeated provider flag should not suggest that the keyboard is focused on every item."""

import pytest

from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_record_focus_reports import four_columns
from regression.accessibility.test_table_record_presentation import replace
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node


def many_records(*, exception=None, count=6, sparse=False, amount=None):
    raw = four_columns()
    ids = [f"r{i}" for i in range(count + 1)]
    for key in ("AXChildren", "AXRows", "AXVisibleRows"):
        replace(raw, "table", ax_relation(key, ids if key != "AXVisibleRows" else ids[1:]))
    replace(raw, "table", ax_field("AXRowCount", count + 1 + int(sparse)))
    for i in range(3, count + 1):
        index = i + int(sparse)
        tokens = [f"c{i}{j}" for j in range(4)]
        row = macos_node(ids[i], "AXRow", f"Record {i}", children=tokens)
        row["properties"].extend(
            [ax_relation("AXParent", ["table"]), ax_field("AXIndex", index), ax_field("AXDisclosureLevel", 1)]
        )
        raw["nodes"].append(row)
        for j, token in enumerate(tokens):
            label = amount if token == "c42" and amount else f"Field {i}-{j}"
            cell = macos_node(token, "AXCell", label, children=[])
            cell["properties"].extend(
                [
                    ax_relation("AXParent", [ids[i]]),
                    ax_field("AXRowIndexRange", {"location": index, "length": 1}),
                    ax_field("AXColumnIndexRange", {"location": j, "length": 1}),
                ]
            )
            state = exception if token == "c42" else None
            if state != "missing":
                focus = ax_field("AXFocused", state != "false")
                if state == "partial":
                    focus["read"] = {"complete": False}
                cell["properties"].append(focus)
            raw["nodes"].append(cell)
    return raw


def test_repeated_focus_is_a_scoped_report_excluding_the_spanning_row(native_read):
    before = document(native_read, many_records())
    snap, doc = before
    assert "Cells in rows 2–7 report focus" in doc.text
    assert doc.text.count("report focus") == 1
    assert "Record 0" in doc.text and "Region" in doc.text
    for key in ["r1", "r4", "c42", "c20"]:
        assert snap.refs[snap.aliases[key]] == key
    changed = delta(before, document(native_read, many_records(amount="180")))
    assert "Record 4" in changed and '"180"' in changed
    assert "Cells in rows 2–7 report focus" in changed
    assert "Field 1-2" not in changed and "Record 5" not in changed


@pytest.mark.parametrize("report", ["missing", "false", "partial"])
def test_one_exception_does_not_change_the_context_of_other_records(native_read, report):
    before = document(native_read, many_records())
    after = document(native_read, many_records(exception=report))
    assert "Cells in rows 2–4, 6, 7 report focus" in after[1].text
    assert after[1].text.count("(reports focus)") == 3
    removed = delta(before, after)
    restored = delta(after, before)
    assert "Cells in rows 2–4, 6, 7 report focus" in removed
    assert "(reports focus)" in removed
    assert "Cells in rows 2–7 report focus" in restored
    for edit in (removed, restored):
        assert "Record 4" in edit and "Field 4-2" in edit
        assert all(f"Record {r}" not in edit for r in [1, 2, 3, 5, 6])
    if report == "partial":
        assert "focus flag unknown" in removed
    assert delta(after, after) == "Tree: unchanged"


def test_gaps_in_native_coordinates_never_acquire_a_report(native_read):
    text = document(native_read, many_records(sparse=True))[1].text
    assert "Cells in rows 2, 3, 5–8 report focus" in text
    assert "Row: 4" not in text and "Row: 5" in text
