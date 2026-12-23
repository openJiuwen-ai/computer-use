# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One row of literal values is self-contained, even in a one-line update."""

import pytest
from computer_use.interaction.read.presentation.element_details import CapturedElementDetails
from computer_use.interaction.read.presentation.rendering.document import render_document

from regression.accessibility.test_read_target_preservation import delta, document
from regression.test_migrated_read_projection import ax_field, ax_relation, macos_node
from regression.test_migrated_read_provider_facts import observation, property_row, provider_value


def grid(engine, *, edit=None, title=False, value=True, action=None, partial=False, rows=3, target=5):
    raw = observation("macos")
    ids = [f"item-{i}" for i in range(4 * rows)]
    raw["nodes"] = [macos_node("root", "AXWindow", "Cargo", children=ids, box=(0, 0, 900, 500))]
    for i, key in enumerate(ids):
        row, column = divmod(i, 4)
        text = edit if i == target and edit is not None else f"Item {i} | Package {column}"
        command = action if i == target else None
        item = macos_node(
            key,
            "AXStaticText",
            text if title and i == target else "",
            box=(20 + column * 200, 21 + row * 28, 190, 21),
            children=[],
            action=command,
        )
        props = item["properties"]
        props.extend([ax_field("AXRoleDescription", "text"), ax_relation("AXParent", ["root"])])
        if not command:
            props.append(property_row("toolkit", "actions", provider_value([]), read={"complete": True}))
        if value or i != target:
            field = ax_field("AXValue", text)
            if i == target and partial:
                field["read"] = {"complete": False}
            props.append(field)
        raw["nodes"].append(item)
    return document(engine, raw)


def test_grid_values_need_one_field_per_row_and_no_padding_edits_elsewhere(native_read):
    initial = grid(native_read)
    changed = grid(native_read, edit="Edit | Test")
    assert initial[0].refs == changed[0].refs and initial[0].refs["6"] == "item-5"
    before = render_document(initial[1], public_api=True)
    assert 'Elements 1–12 [text]' in before
    assert before.count("Values: ") == 3 and "Value: " not in before
    assert 'Values: 5 "Item 4 | Package 0" | 6 "Item 5 | Package 1" | 7 ' in before
    diff = delta(initial, changed)
    assert 'Values: 5 "Item 4 | Package 0" | 6 "Edit | Test" | 7 ' in diff
    assert "Item 0" not in diff and "Item 10" not in diff
    details = CapturedElementDetails.from_document(changed[1])(6).text
    assert "Edit | Test" in details
    assert delta(changed, changed) == "Tree: unchanged"


@pytest.mark.parametrize(
    "changes,local",
    [
        ({"title": True}, '6 Name and value: "Item 5 | Package 1"'),
        ({"title": True, "value": False}, '6 "Item 5 | Package 1"'),
        ({"edit": ""}, '6 Value: ""'),
        ({"partial": True}, "6 Value: [partial capture"),
        ({"action": "AXShowMenu"}, '6 Value: "Item 5 | Package 1", Actions: AXShowMenu'),
    ],
)
def test_static_grid_exceptions_retain_their_fields_without_rewriting_other_rows(native_read, changes, local):
    before, after = grid(native_read), grid(native_read, **changes)
    text = render_document(after[1], public_api=True)
    assert local in text and text.count("Values: ") == 2
    assert before[0].refs == after[0].refs
    update = delta(before, after)
    assert local in update and "Item 0" not in update and "Item 10" not in update
    assert 'Values: 5 "Item 4 | Package 0" | 6 "Item 5 | Package 1" | 7 ' in delta(after, before)


@pytest.mark.parametrize(
    "changes,marker", [({"action": "AXShowMenu"}, "Actions: AXShowMenu"), ({"partial": True}, "partial capture")]
)
def test_middle_exception_in_long_grid_never_resends_neighbours(native_read, changes, marker):
    before = grid(native_read, rows=8)
    after = grid(native_read, rows=8, target=9, **changes)
    assert before[0].refs == after[0].refs and before[0].refs["10"] == "item-9"
    update, restore = delta(before, after), delta(after, before)
    assert marker in update and marker not in restore
    assert 'Values: 9 "Item 8 | Package 0" | 10 "Item 9 | Package 1"' in restore
    for change in (update, restore):
        assert "Item 0 " not in change and "Item 7 " not in change
        assert "Item 12 " not in change and "Item 31 " not in change
