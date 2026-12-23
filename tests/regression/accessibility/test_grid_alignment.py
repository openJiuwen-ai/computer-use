# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An aligned column can get wider without another control changing."""

import pytest
from computer_use.interaction.read.delivery.coverage import document_coverage
from computer_use.interaction.read.delivery.diff.baseline import ComparisonDocument
from computer_use.interaction.read.delivery.diff.formatting import plan_document_diff
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, ax_relation, keypad_observation, macos_node
from regression.test_migrated_read_provider_facts import observation, provider_value


def keypad(engine, caption):
    raw = keypad_observation({})
    props = next(node["properties"] for node in raw["nodes"] if node["id"] == "5")
    next(field for field in props if field["key"][-1] == "Name")["value"] = provider_value(caption)
    return document(engine, raw)


def buttons(engine, *, missing=None, swap=False):
    raw = observation("macos")
    keys = [f"k{i}" for i in range(12)]
    raw["nodes"] = [macos_node("root", "AXWindow", "Panel", children=keys)]
    for i, key in enumerate(keys):
        position = {4: 5, 5: 4}.get(i, i) if swap else i
        row, column = divmod(position, 3)
        item = macos_node(key, "AXButton", f"Key{i + 1}", box=(column * 100, row * 50, 98, 41), children=[])
        item["properties"].append(ax_relation("AXParent", ["root"]))
        if i != missing:
            item["properties"].append(ax_field("AXEnabled", True))
        raw["nodes"].append(item)
    return document(engine, raw)


@pytest.mark.parametrize("caption", ["Key-55", " Key-5 ", "中5", "Key-5 | Alt"])
def test_grid_padding_is_visible_but_only_changed_buttons_need_a_new_row(native_read, caption):
    original = keypad(native_read, "Key-5")
    edited = keypad(native_read, caption)
    assert original[0].refs == edited[0].refs
    if caption == "Key-55":
        assert "Key-8  | 10 button" in render_document(edited[1], public_api=True)
    for old, new, text in ((original, edited, caption), (edited, original, "Key-5")):
        change = delta(old, new)
        assert all(s in change for s in ("Key-4", "6 button", text, "Key-6"))
        assert "Key-1" not in change and "Key-8" not in change
        assert delta(new, new) == "Tree: unchanged"


def test_grid_caption_space_beside_literal_separator_is_content(native_read):
    old = keypad(native_read, "Key-5  |  Message")
    new = keypad(native_read, "Key-5 |  Message")
    assert '"Key-5 |  Message"' in delta(old, new)
    assert '"Key-5  |  Message"' in delta(new, old)


def test_ax_grid_state_change_keeps_neighboring_actions_and_omits_only_padding_edits(native_read):
    yes, missing = buttons(native_read), buttons(native_read, missing=4)
    assert yes[0].refs == missing[0].refs
    for change in (delta(yes, missing), delta(missing, yes)):
        assert all(f"{i} button Key{i}" in change for i in (4, 5, 6))
        assert "Key2" not in change and "Key8" not in change
    assert "Enabled: ?" in delta(yes, missing)
    assert "Enabled: ?" not in delta(missing, yes)


def test_detached_grid_keeps_a_real_position_change_beside_a_padding_change(native_read):
    old, before = buttons(native_read)
    new, after = buttons(native_read, missing=5, swap=True)
    assert old.refs == new.refs
    baseline = ComparisonDocument.from_spill_data(ComparisonDocument.capture(before).spill_data())
    plan = plan_document_diff(
        baseline, after, old.refs, new.refs, coverage=(document_coverage(before), document_coverage(after))
    )
    change = render_document(after, plan, public_api=True)
    assert change == delta((old, before), (new, after))
    assert change.index("4 button Key4") < change.index("6 button Key6, Enabled: ?") < change.index("5 button Key5")
    assert "Key2" not in change and "Key8" not in change
