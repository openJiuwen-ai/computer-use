# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A table declaration enumerates original controls. Partial pages do not stand for the whole table."""

import pytest

from regression.accessibility.test_read_target_preservation import delta, document
from regression.accessibility.test_table_command_context import commands
from regression.accessibility.test_table_record_presentation import body, replace
from regression.accessibility.test_table_visible_rows import ax_table
from regression.test_migrated_read_provider_facts import property_row, provider_value

COMMANDS = ("AXPress", "AXShowMenu")


def catalogues():
    raw = ax_table(["r1"], partial=True)
    for i in range(3):
        for token in (f"r{i}", f"c{i}0", f"c{i}1"):
            actions = provider_value([{"name": key, "description": f"local {key}"} for key in COMMANDS])
            replace(raw, token, property_row("toolkit", "actions", actions, read={"complete": True}))
    return raw


def test_table_declares_only_numbered_members_and_keeps_native_command_keys(native_read):
    original = document(native_read, catalogues())
    snapshot, _ = original
    text = body(original)
    assert "3 of 20" in text and "Reported visible rows (partial)" in text and "(selected)" in text
    assert "Actions [elements 3, 4, 6, 7, 9, 10]: AXPress, AXShowMenu" in text
    assert text.count("AXShowMenu") <= 4
    for ref in range(2, 11):
        detail = snapshot.numbered.element_details(str(ref), [])
        assert all(key in detail for key in COMMANDS)
    unchanged = delta(original, original)
    assert unchanged.startswith("Tree: unchanged") and "coverage remains incomplete" in unchanged


@pytest.mark.parametrize("complete", [False, True])
def test_changed_cell_keeps_its_own_catalogue_in_both_directions(native_read, complete):
    raw = catalogues()
    original = document(native_read, raw)
    commands(raw, "c11", COMMANDS[:1], complete=complete)
    changed = document(native_read, raw)
    for text in (body(changed), delta(original, changed)):
        assert "Actions [elements 3, 4, 6, 9, 10]: AXPress, AXShowMenu" in text
        row = next(line for line in text.splitlines() if "Field 1-1" in line)
        assert "7 Field 1-1" in row and "AXPress" in row and "AXShowMenu" not in row
        assert ("Action list: incomplete" in row) is not complete
    assert "Actions [elements 7]: no longer shared" in delta(original, changed)
    assert "Actions [elements 3, 4, 6, 7, 9, 10]: AXPress, AXShowMenu" in delta(changed, original)


def test_one_different_provider_description_or_command_never_joins_the_others(native_read):
    raw = catalogues()
    commands(raw, "c01", COMMANDS)
    commands(raw, "c21", ("AXPress", "AXConfirm"))
    pair = document(native_read, raw)
    text = body(pair)
    assert "Actions [elements 3, 6, 7, 9]: AXPress, AXShowMenu" in text
    assert "AXPress, AXShowMenu" in next(line for line in text.splitlines() if "4 Field 0-1" in line)
    assert "AXConfirm" in next(line for line in text.splitlines() if "10 Field 2-1" in line)
    assert "AXConfirm" in pair[0].numbered.element_details("10", [])
