# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from copy import deepcopy

import pytest
from openjiuwen.core.foundation.llm import ToolMessage

from computer_use_agent.history import compact_observations, remember_observations
from computer_use_agent.outcome import MARKER


def _record(tree, *, diagnostic=""):
    result = {
        "isError": bool(diagnostic),
        "content": [
            {"type": "text", "text": "Action dispatched"},
            {"type": "text", "text": tree + diagnostic},
        ],
    }
    raw = deepcopy(result)
    message = ToolMessage(content=MARKER + "Action dispatched\n\n" + tree + diagnostic, tool_call_id="t")
    remember_observations(message, result)
    assert result == raw
    assert message.content.startswith(MARKER + "Action dispatched\n\n")
    return message


def _tree(mode="full"):
    rows = [f'{i} text field (text-input) "value {i}" | {i + 1} button (collapsed)' for i in range(1, 81, 2)]
    return f'Window 1, App: "Example".\nTree: {mode}\n' + "\n".join(rows)


@pytest.mark.parametrize("mode", ["full", "diff"])
def test_repeated_labels_round_trip_within_tree_and_preserve_diagnostic(mode):
    tree = _tree(mode) + "\n81 button (focused)"
    diagnostic = "\n\nComputerUseError: observation incomplete\n82 button (collapsed)"
    message = _record(tree, diagnostic=diagnostic)
    ((start, end, digest),) = message.metadata["computer_use_observations"]["observations"]
    span = message.content[start:end]
    assert len(span) < len(tree)
    assert message.content[end:] == diagnostic
    assert digest is None
    header, legend, body = span.split("\n", 2)
    for pair in legend.removeprefix("Tree labels: ").split(" | "):
        alias, original = pair.split(" = ")
        body = body.replace(alias, original)
    assert header + "\n" + body == tree


def test_only_identical_full_trees_are_deduplicated():
    tree = _tree()
    diff = _tree("diff")
    messages = [_record(tree), _record(diff), _record(tree), _record(diff)]
    assert compact_observations(messages)
    assert "@field" not in messages[0].content
    assert all("@field" in message.content for message in messages[1:])


@pytest.mark.parametrize("tree", [_tree() + " @field", _tree()[:300], "Plain text\n" + _tree()])
def test_alias_collision_small_tree_and_unscoped_output_stay_unchanged(tree):
    assert _record(tree).content.endswith(tree)
