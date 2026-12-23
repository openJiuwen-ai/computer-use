# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Compact display must retain every observed target and the original MCP evidence."""

import pytest

from computer_use_agent.compact import compact_blocks, compact_observation

_WINDOW = 'Window 4, App: "Sample" (window scope).\nTree: full\nAX: collected; Image: available.\n'
_ACTION = 'Actions: "AXShowMenu"'


def _rows():
    return "\n".join(
        f"\t\t{n} [x] toggle button (collapsed) 同名, Minimum: 0, Maximum: 0, {_ACTION} | "
        f"{n + 1} menu button 选项, {_ACTION}"
        for n in range(11, 30, 2)
    )


def test_same_name_buttons_references_and_hierarchy_survive_compaction():
    tree = _WINDOW + "0 window 测试\n\tRegion: 9 scroll area\n" + _rows()
    compact = compact_observation(tree)
    assert len(compact) < len(tree)
    first = f"Minimum: 0, Maximum: 0, {_ACTION}"
    expected = _rows().replace(first, "@A").replace(_ACTION, "@B")
    expected = expected.replace("@A", f"@A={first}", 1).replace("@B", f"@B={_ACTION}", 1)
    assert compact == _WINDOW + "0 window 测试\n\tRegion: 9 scroll area\n" + expected
    assert compact_observation(compact) == compact


def test_preserve_delta_markers_metadata_and_table_geometry_without_adding_lines():
    head = 'App: "Example".\nTree: diff\nWindow 8 (current)\nRemoved element IDs: 2, 3\n'
    cells = "\n".join(f"+\t\t{n} Index: 0, Description: {n} 月, Bounds: (12, {n}, 18, 27)" for n in range(50, 60))
    tail = "\n~\t72 text field (reports focus) 新值, Value: abc\nPrevious tree body lines 8–12: replaced below."
    compact = compact_observation(head + cells + tail)
    assert compact.startswith(head) and compact.endswith(tail)
    assert compact.count("Index: 0, Description:") == 1
    assert compact.count("\n") == (head + cells + tail).count("\n")
    for n in range(50, 60):
        assert f"{n} 月, Bounds: (12, {n}, 18, 27)" in compact


def test_details_and_user_text_are_not_rewritten():
    values = "\n".join(f"\t| {n} button user string, {_ACTION}" for n in range(12))
    body = f"\t4 text area, Value:\n{values}\n\t5 combo box (disabled)\n\t6 menu item\n\t7 link 帮助\n{_rows()}"
    ending = "\n\nComputerUseError: invalid operation\nEffect: partial\n" + _rows()
    compact = compact_observation("Element 1:\nTree: full\n" + body + ending)
    assert compact.startswith("Element 1:\nTree: full\n" + body.partition("\t\t11")[0])
    assert compact.endswith(ending)
    assert len(compact) < len("Element 1:\nTree: full\n" + body + ending)


def test_index_keywords_inside_quoted_user_values_stay_literal():
    values = "\n".join(f'{n} text field, Value: "Item 2 Index: 0, Description: Literal"' for n in range(10))
    assert compact_observation(_WINDOW + values) == _WINDOW + values


@pytest.mark.parametrize(
    "text",
    [
        _WINDOW + "1 button Open, " + _ACTION,
        _WINDOW + "1 text @A\n" + _rows(),
        "Action [dispatched]: #1\nTree: full\n" + _rows(),
        "Printed:\n" + _WINDOW + _rows(),
        _WINDOW.replace("Tree: full", "Tree: unchanged") + _rows(),
        _WINDOW.replace("Tree: full", "Tree: unavailable") + _rows(),
        _WINDOW.replace("Tree: full", "Tree: deferred") + _rows(),
    ],
)
def test_no_rewrite_on_ambiguous_or_unrecognized_input(text):
    assert compact_observation(text) == text


def test_secondary_actions_remain_bound_to_their_controls_and_independent_of_image_blocks():
    actions = 'Secondary Actions: "AXIncrement", "AXDecrement"'
    tree = _WINDOW + "\n".join(f"\t{n} stepper 设置, {actions}" for n in range(10))
    image = {"type": "image", "_meta": {"imageId": 3, "observationScope": "scope"}}
    receipt = {"type": "text", "text": "Action [dispatched]: #1"}
    block = {"type": "text", "text": tree, "_meta": {"capturedAfterAction": 1}}
    blocks = [receipt, block, image]
    result = compact_blocks(blocks)
    assert result[0] is receipt and result[2] is image
    assert result[1] is not block and result[1]["_meta"] == block["_meta"]
    assert blocks[1]["text"] == tree and result[1]["text"].count(actions) == 1
    assert result[1]["text"].count("@A") == 10
    assert compact_blocks(result) is result
