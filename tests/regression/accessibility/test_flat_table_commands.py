# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep exact command sets separate from the reading order of flat table values."""

import pytest

from regression.accessibility.test_flat_table_presentation import atspi_table
from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_shared_action_descriptions import COMMANDS
from regression.accessibility.test_table_record_presentation import body, replace
from regression.test_migrated_read_provider_facts import property_row, provider_value


def flat_table(*, exception=COMMANDS, complete=True, change=None):
    raw = atspi_table(change=change)
    for row in range(3):
        for column in ("item", "amount"):
            target = f"r{row}-{column}"
            different = target == "r1-amount"
            actions = exception if different else COMMANDS
            catalogue = [{"name": key, "description": label} for key, label in actions.items()]
            source = property_row(
                "toolkit", "actions", provider_value(catalogue), read={"complete": complete or not different}
            )
            replace(raw, target, source)
    return raw


def test_each_cell_has_the_same_complete_catalogue_without_repeating_it_in_each_column(native_read):
    pair = document(native_read, flat_table())
    text = body(pair)
    (shared,) = [line for line in text.splitlines() if "Secondary Actions [elements 4–9]" in line]
    for name, label in COMMANDS.items():
        assert f'{label} [name: "{name}"]' in shared
        for ref in range(4, 10):
            assert name in pair[0].numbered.element_details(str(ref), [])
    rows = [line for line in text.splitlines() if line.lstrip().startswith("Row ")]
    assert len(rows) == 3 and all("Actions:" not in row for row in rows)
    assert "6 cell (selected" in rows[1] and "Cedar" in rows[1] and "7 cell" in rows[1]
    assert "Column 1 Item" in text and "Column 2 Amount" in text
    assert "Selected children of 1: 6" in text
    assert delta(pair, pair) == "Tree: unchanged"


@pytest.mark.parametrize("complete", [False, True])
def test_one_cell_exception_or_incomplete_catalogue_does_not_claim_shared_commands(native_read, complete):
    original = document(native_read, flat_table())
    exception = {**COMMANDS, "edit": "Requires confirmation"} if complete else COMMANDS
    changed = document(native_read, flat_table(exception=exception, complete=complete))
    for text in (body(changed), delta(original, changed)):
        (shared,) = [line for line in text.splitlines() if "Secondary Actions [elements 4–6, 8, 9]" in line]
        assert COMMANDS["edit"] in shared
        row = next(line for line in text.splitlines() if "Cedar" in line)
        assert "7 cell" in row
        assert ("Requires confirmation" if complete else "Action list: incomplete") in row
    removed = delta(original, changed)
    assert "Secondary Actions [elements 7]: no longer shared" in removed
    assert "Secondary Actions [elements 4–9]" in delta(changed, original)


def test_value_only_change_retains_the_correct_cell_and_column(native_read):
    original = document(native_read, flat_table())
    changed = document(native_read, flat_table(change="98"))
    text = delta(original, changed)
    assert "Column 2 Amount" in text and "Cedar" in text and "7 cell" in text and "98" in text
    assert "Row 1:" not in text and "Row 3:" not in text


def test_only_certified_logical_cells_omit_their_local_keys_in_a_sparse_table(native_read):
    raw = flat_table()
    unplaced = next(node for node in raw["nodes"] if node["id"] == "r1-amount")
    unplaced["properties"] = [p for p in unplaced["properties"] if p["key"][1] != "TableCell.rowColumnSpan"]
    text = body(document(native_read, raw))
    assert "Secondary Actions [elements 4–9]" in text
    local = next(line for line in text.splitlines() if "7 cell" in line)
    assert all(name in local for name in COMMANDS)
    row = next(line for line in text.splitlines() if "Cedar" in line)
    assert "Column 1 = 6 cell" in row and "Secondary Actions:" not in row
