# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import pytest
from openjiuwen.core.foundation.llm import ToolMessage

from computer_use_agent.history import compact_observations, remember_observations, trim_tool_text
from computer_use_agent.outcome import LAST_STEP_UNSENT_MARKER, MARKER, SCOPE_MARKER, UNSENT_MARKER


def _result(*texts):
    return {"isError": True, "content": [{"type": "text", "text": text} for text in texts]}


def _message(result, prefix="", suffix=""):
    return ToolMessage(
        content=prefix + "\n\n".join(block["text"] for block in result["content"]) + suffix,
        tool_call_id="test",
    )


@pytest.mark.parametrize("marker", [MARKER, SCOPE_MARKER, UNSENT_MARKER, LAST_STEP_UNSENT_MARKER])
def test_known_outcome_markers_do_not_disable_exact_tree_deduplication(marker):
    tree = 'Window 0, App: "Notes".\nTree: full\n1 text field: Original title'
    error = "ComputerUseError: original failure\nEffect: possible"
    result = _result(tree, error)
    suffix = "\n\nObserve the affected state before retrying."
    first = _message(result, marker, suffix)
    second = _message(result, marker, suffix)
    remember_observations(first, result)
    remember_observations(second, result)
    messages = [first, second]

    assert compact_observations(messages)
    assert "Original title" not in messages[0].content
    assert tree in messages[1].content
    for message in messages:
        assert message.content.startswith(marker)
        assert error in message.content
        assert message.content.endswith(suffix)
    assert result == _result(tree, error)


def test_text_budget_trims_registered_trees_without_losing_surrounding_evidence():
    tree = 'Window 0, App: "Notes".\nTree: full\n' + "1 text field: long observation\n" * 400
    small = 'Window 1, App: "Notes".\nTree: full\n2 button: Keep'
    receipt = "Action [dispatched]: #1 click"
    error = "ComputerUseError: original failure\nEffect: possible"
    result = _result(receipt, tree, small, error)
    suffix = "\n\nObserve the affected state before retrying."
    first = _message(result, MARKER, suffix)
    remember_observations(first, result)
    messages = [first, ToolMessage(content="Latest observation " + "x" * 1000, tool_call_id="latest")]

    assert trim_tool_text(messages, budget=1000, head=80)
    assert len(messages[0].content) < len(first.content)
    assert "dropped from the model's history" in messages[0].content
    for evidence in (MARKER, receipt, small, error, suffix):
        assert evidence in messages[0].content
    assert messages[-1].content == "Latest observation " + "x" * 1000
    assert result == _result(receipt, tree, small, error)
    trimmed = messages[0].content
    assert not trim_tool_text(messages, budget=1000, head=80)
    assert messages[0].content == trimmed

    # An untrimmed small tree still has valid offsets after its preceding tree shrinks.
    latest_result = _result(small)
    latest = _message(latest_result)
    remember_observations(latest, latest_result)
    messages.append(latest)
    assert compact_observations(messages)
    assert "2 button: Keep" not in messages[0].content
    assert small in messages[-1].content

    # Once all full trees are gone, a later budget pass still keeps the evidence.
    compacted = messages[0].content
    trim_tool_text(messages, budget=1, head=80)
    assert messages[0].content == compacted


@pytest.mark.parametrize("prefix", ["Framework wrapper: ", "Business text:\n\n" + MARKER, MARKER + "Unknown wrapper: "])
def test_arbitrary_wrappers_are_not_treated_as_outcome_annotations(prefix):
    tree = 'Window 0, App: "Notes".\nTree: full\n1 text field: Original title'
    result = _result(tree, "ComputerUseError: failure")
    first = _message(result, prefix)
    second = _message(result)
    remember_observations(first, result)
    remember_observations(second, result)
    messages = [first, second]

    assert not compact_observations(messages)
    assert messages[0].content == first.content


def test_text_budget_keeps_evidence_after_all_full_trees_were_deduplicated():
    tree = 'Window 0, App: "Notes".\nTree: full\n' + "1 text field: same observation\n" * 400
    receipt = "Action [dispatched]: #1 click"
    error = "ComputerUseError: original failure\nEffect: possible"
    result = _result(receipt, tree, error)
    first, second = _message(result, MARKER), _message(result, MARKER)
    for message in (first, second):
        remember_observations(message, result)
    messages = [first, second]

    assert compact_observations(messages)
    compacted = messages[0].content
    assert not trim_tool_text(messages, budget=1000, head=80)
    assert messages[0].content == compacted
    for evidence in (MARKER, receipt, error):
        assert evidence in messages[0].content
