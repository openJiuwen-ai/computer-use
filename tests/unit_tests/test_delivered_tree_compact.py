# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Delivered trees stay short when a line is huge or the script already printed the needed lines."""

from computer_use_mcp.output import compact_delivered_tree, observation_stdout, script_selected_view


def test_delivered_tree_caps_oversized_lines_and_keeps_short_lines():
    long_value = '151 container Value: "' + ("Welcome " * 80) + '"'
    text = 'Window 0: "Untitled-3 - Visual Studio Code"\n' + long_value + "\n162 选项卡项目 Untitled-3\n"
    compacted = compact_delivered_tree(text)
    assert 'Window 0: "Untitled-3 - Visual Studio Code"' in compacted
    assert "162 选项卡项目 Untitled-3" in compacted
    assert long_value not in compacted
    assert max(len(line) for line in compacted.splitlines()) <= 240


def test_script_print_of_tree_lines_replaces_the_full_observation():
    tree = (
        'Window 0: "async_cua_test.txt - Visual Studio Code"\n'
        "162 选项卡项目 Untitled-3\n"
        "336 选项卡项目 async_cua_test.txt selected\n"
        + "other control\n" * 20
    )
    printed = "162 选项卡项目 Untitled-3\n336 选项卡项目 async_cua_test.txt selected\n"
    selected = script_selected_view(printed, tree)
    assert selected is not None
    assert "async_cua_test.txt" in selected
    assert "other control" not in selected
    assert script_selected_view("ctrl+n: dispatched available\n", tree) is None
    assert script_selected_view("", tree) is None
    assert script_selected_view(printed, "") is None
    assert script_selected_view(None, tree) is None


def test_observation_stdout_keeps_each_capture_separate():
    entries = [
        {"kind": "block", "stdout": True, "observationSerial": 1, "block": {"text": "printed from the first capture"}},
        {"kind": "observation", "observation": {"deliverySerial": 1}},
        {"kind": "block", "stdout": True, "observationSerial": 2, "block": {"text": "printed from the later capture"}},
        {"kind": "observation", "observation": {"deliverySerial": 2}},
    ]
    assert observation_stdout(entries, 1) == "printed from the first capture"
    assert observation_stdout(entries, 3) == "printed from the later capture"
