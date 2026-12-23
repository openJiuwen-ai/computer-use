# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Only a certified logical grid can carry a common per-cell state."""

from copy import deepcopy

import pytest

from regression.accessibility.test_flat_cell_values import readings
from regression.accessibility.test_nested_flat_cells import properties, put, refs, replace
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_shared_action_descriptions import node


def dense(*, exception=None, selected=None, mixed=False, sparse=False):
    raw = readings()
    put(raw, "r0-item", "name", "Orchid")
    children = ["amount", "item"]
    rows = [0, 1, 2, 3, 4, 5, 6]
    put(raw, "table", "Table.nRows", 10 if sparse else len(rows))
    for r in rows:
        for c, column in enumerate(("item", "amount")):
            key = f"r{r}-{column}"
            if r >= 3:
                original = next(row for row in raw["nodes"] if row["id"] == f"r2-{column}")
                raw["nodes"].append({**deepcopy(original), "id": key})
                text = f"Part {r + 1}" if not c else str(7 * r)
                put(raw, key, "name", text)
                put(raw, key, "Text.text", text)
                put(raw, key, "Text.characterCount", len(text))
                put(
                    raw,
                    key,
                    "TableCell.rowColumnSpan",
                    {"row": r + 3 if sparse else r, "column": c, "rowSpan": 1, "columnSpan": 1},
                )
            children.append(key)
            if exception == key:
                props = properties(raw, key)
                props[:] = [p for p in props if p["key"][1] != "selectable"]
            if selected is not None:
                put(raw, key, "selected", r == selected and (not mixed or c == 0))
    replace(raw, "table", refs("children", children))
    if selected is not None:
        replace(raw, "table", refs("Selection.selectedChildren", [f"r{selected}-item"]))
    return raw


def test_shared_capability_and_local_selected_state_are_different_facts(native_read):
    before = document(native_read, dense())
    after = document(native_read, dense(selected=4))
    mixed = document(native_read, dense(selected=4, mixed=True))
    for snap, doc in [before, after, mixed]:
        assert "Records (shown cells selectable): Column 1 Station" in doc.text
        assert 'Row 3: "Maple" [element 8] | "31" [element 9]' in doc.text
        assert "activate" in snap.numbered.element_details("8", [])
        assert "Secondary Actions [elements 4–17]" in doc.text
    assert 'Row 2: (shown cells selected) "Delta 08"' in before[1].text
    update = delta(before, after)
    assert 'Row 2: "Delta 08"' in update and "Row 5: (shown cells selected)" in update
    assert "shown cells selectable" in update and "Row 3:" not in update
    change = delta(after, mixed)
    assert "12 cell (selected)" in change and "13 cell (selectable)" in change
    assert "Row 5: (shown cells selected)" not in change
    assert delta(mixed, mixed) == "Tree: unchanged"


@pytest.mark.parametrize("sparse", [False, True])
def test_missing_cell_capability_only_removes_one_logical_row(native_read, sparse):
    before = document(native_read, dense(sparse=sparse))
    after = document(native_read, dense(sparse=sparse, exception="r3-amount"))
    group = "1–3, 8–10" if sparse else "1–3, 5–7"
    row = 7 if sparse else 4
    for text in [after[1].text, delta(before, after)]:
        assert f"shown cells selectable in rows {group}" in text
        assert f"Row {row}: 10 cell (selectable)" in text
        assert "11 cell (selectable)" not in text and "11 cell" in text
    change = delta(after, before)
    assert "shown cells selectable" in change and "Row 3:" not in change and "Row 1:" not in change
    assert "shown cells selectable in rows" not in change


def test_selected_alone_cannot_supply_selectability(native_read):
    pair = document(native_read, dense(exception="r1-item"))
    assert "shown cells selectable in rows 1, 3–7" in pair[1].text
    assert 'Row 2: (shown cells selected) "Delta 08"' in pair[1].text


def unread_records(missing=("r3-item", "r3-amount", "r4-amount"), *, sparse=False):
    raw = dense(sparse=sparse)
    for token in missing:
        key = "missing-" + token
        child = node(token, "table cell", [key])
        replace(raw, token, next(p for p in child["properties"] if p["key"][1] == "children"))
        raw["nodes"].append({**node(key, "table cell", []), "properties": None})
        put(raw, token, "name", "")
        fields = properties(raw, token)
        fields[:] = [f for f in fields if not f["key"][1].startswith("Text.")]
    return raw


def uniform_gaps(*, rows=(2, 3, 4, 5, 6), except_cell=None, sparse=False):
    missing = [f"r{i}-{key}" for i in rows for key in ("item", "amount")]
    if except_cell is not None:
        missing.remove(except_cell)
    return unread_records(missing, sparse=sparse)


def test_a_rectangular_gap_shows_one_real_example_and_each_rows_own_receivers(native_read):
    before = document(native_read, dense())
    after = document(native_read, uniform_gaps())
    for text in (after[1].text, delta(before, after)):
        assert text.count("child facts have not been collected") == 1
        assert "Children in rows 3–7, columns 1, 2: total unknown" in text
        assert text.count("app.element(") == 1 and "Inspect by element number, e.g. app.element(8).read()" in text
        for i in range(3, 8):
            body = text.split(f"Row {i}:")[1].split(f"Row {i + 1}:")[0]
            receivers = f"Inspect children of elements {2 * i + 2}, {2 * i + 3}"
            assert text.count(receivers) == 1 and receivers in body
        assert "Inspect children of elements 6, 7" not in text
    recovered = delta(after, before)
    assert "Inspect children" not in recovered and "Inspect subtrees" not in recovered
    assert recovered.count("Children [elements") == 1
    assert "Children [elements 8–17]: no longer shared" in recovered
    assert delta(after, after).startswith("Tree: unchanged")


def test_recovered_flat_values_do_not_repeat_their_coordinate_and_catalogue(native_read):
    missing = document(native_read, uniform_gaps())
    restored = document(native_read, dense())
    change = delta(missing, restored)
    assert "Collection coverage changed for elements 8–17" in change
    assert 'Row 3: "Maple" [element 8] | "31" [element 9]' in change
    assert 'Row 7: "Part 7" [element 16] | "42" [element 17]' in change
    assert "Secondary Actions [elements 4–17]" in change and "activate" in change
    assert change.count("Part 7") == 1 and change.count("Maple") == 1
    assert "10 cell (selectable)" not in change and "Row: 6, Column: 2" not in change


def test_recovery_with_an_independent_child_hint_still_delivers_its_own_call(native_read):
    missing = document(native_read, uniform_gaps())
    partial = document(native_read, unread_records(["r6-amount"]))
    change = delta(missing, partial)
    assert "Inspect subtree: app.element(17).read()" in change
    assert "app.element(16).read()" not in change
    assert "Part 7" in change and "child facts have not been collected" in change


@pytest.mark.parametrize(
    "options", [{"rows": (2, 3, 5, 6)}, {"except_cell": "r4-amount"}, {"sparse": True, "rows": (1, 2, 3, 4)}]
)
def test_a_gap_or_exception_cannot_extend_a_common_reason_across_rows(native_read, options):
    after = document(native_read, uniform_gaps(**options))
    assert "Children in rows" not in after[1].text
    assert after[1].text.count("child facts have not been collected") >= 4
    if "except_cell" in options:
        assert "app.element(13).read()" not in after[1].text
        assert "app.element(12).read()" in after[1].text


def test_an_individual_coverage_recovery_splits_and_restores_only_the_affected_run(native_read):
    all_missing = document(native_read, uniform_gaps())
    changed = document(native_read, uniform_gaps(except_cell="r2-amount"))
    assert "Children in rows 4–7, columns 1, 2" in changed[1].text
    forwards = delta(all_missing, changed)
    assert "Children in rows 4–7" in forwards and "app.element(9).read()" not in forwards
    assert "app.element(10).read()" in forwards and "Inspect children of elements 8, 9" not in forwards
    backwards = delta(changed, all_missing)
    assert "Children in rows 3–7" in backwards and backwards.count("app.element(8).read()") == 1
    assert backwards.count("Inspect children of elements 8, 9") == 1
    assert "Row 1:" not in backwards and "Inspect children of elements 16, 17" not in backwards


@pytest.mark.parametrize("index", [2, 3, 6])
def test_correcting_one_cells_reading_order_keeps_the_other_rows_covered(native_read, index):
    raw = uniform_gaps()
    properties(raw, f"r{index}-amount").append(refs("flows-to", [f"r{index}-item"]))
    snap, doc = document(native_read, raw)
    assert doc.text.index(f"Row {index + 1}, Column 2") < doc.text.index(f"Row {index + 1}, Column 1")
    assert "Children in rows 3–7, columns 1, 2: total unknown" in doc.text
    for ref in range(8, 18, 2):
        if ref == 2 * index + 4:
            # Explicit reading edges unpack the row and restore local calls.
            for member in (ref, ref + 1):
                assert doc.text.count(f"Inspect subtree: app.element({member}).read()") == 1
        else:
            assert doc.text.count(f"Inspect children of elements {ref}, {ref + 1}") == 1
    assert "fallback" not in doc.text and delta((snap, doc), (snap, doc)).startswith("Tree: unchanged")


def test_unread_children_keep_each_subtree_with_the_correct_receiver(native_read):
    before = document(native_read, dense())
    after = document(native_read, unread_records())
    for text in [after[1].text, delta(before, after)]:
        assert "shown cells selectable" in text
        assert "Row 4: 10 cell | 11 cell" in text
        assert 'Row 5: 12 cell "Part 5" | 13 cell' in text
        assert "Children [elements 10, 11]" in text
        for i in [10, 11, 13]:
            assert text.count(f"app.element({i}).read()") == 1
        assert "app.element(12).read()" not in text
    assert "Row 3:" not in delta(before, after)
    assert "Row 5:" in delta(after, before)
