# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import pytest
from openjiuwen.core.foundation.llm import ToolMessage

from computer_use_agent.history import compact_observations, remember_observations, trim_tool_text
from computer_use_agent.outcome import (
    INPUT_UNSENT_MARKER,
    LAST_STEP_UNSENT_MARKER,
    MARKER,
    SCOPE_MARKER,
    UNSENT_MARKER,
)


def _result(*texts):
    return {"isError": True, "content": [{"type": "text", "text": text} for text in texts]}


def _message(result, prefix="", suffix=""):
    return ToolMessage(
        content=prefix + "\n\n".join(block["text"] for block in result["content"]) + suffix,
        tool_call_id="test",
    )


@pytest.mark.parametrize("marker", [MARKER, SCOPE_MARKER, UNSENT_MARKER, LAST_STEP_UNSENT_MARKER, INPUT_UNSENT_MARKER])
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


@pytest.mark.parametrize("mode", ["full", "diff"])
def test_text_budget_trims_registered_trees_without_losing_surrounding_evidence(mode):
    tree = f'Window 0, App: "Notes".\nTree: {mode}\n' + "1 text field: long observation\n" * 400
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


def test_identical_diffs_are_not_full_tree_deduplication_candidates():
    tree = 'Window 0, App: "Notes".\nTree: diff\n~1 text field: Changed'
    result = _result(tree, "Action [dispatched]: #1 click")
    messages = [_message(result), _message(result)]
    for message in messages:
        remember_observations(message, result)
    assert not compact_observations(messages)
    assert all(tree in message.content for message in messages)


def test_diff_budget_keeps_evidence_after_full_tree_was_deduplicated():
    full = 'Window 0, App: "Notes".\nTree: full\n1 text field: Original'
    delta = 'Window 0, App: "Notes".\nTree: diff\n' + "~1 text field: Changed\n" * 400
    receipt = "Action [dispatched]: #1 click"
    error = "ComputerUseError: failure\nEffect: possible"
    result = _result(full, delta, receipt, error)
    later_result = _result(full)
    first, later = _message(result, MARKER), _message(later_result)
    remember_observations(first, result)
    remember_observations(later, later_result)
    messages = [first, later]

    assert compact_observations(messages)
    assert delta in messages[0].content
    assert trim_tool_text(messages, budget=100, head=80)
    assert "dropped from the model's history" in messages[0].content
    for evidence in (MARKER, receipt, error):
        assert evidence in messages[0].content
    trimmed = messages[0].content
    assert not compact_observations(messages)
    assert not trim_tool_text(messages, budget=100, head=80)
    assert messages[0].content == trimmed


def test_mapped_mcp_reply_without_trees_keeps_evidence_under_text_budget():
    printed = "Printed evidence: " + "important value\n" * 100
    receipt = "Action [dispatched]: #1 click"
    error = "ComputerUseError: failure\nEffect: possible"
    result = _result(printed, receipt, error)
    first = _message(result, MARKER)
    remember_observations(first, result)
    messages = [first, ToolMessage(content="Latest observation", tool_call_id="latest")]

    assert not trim_tool_text(messages, budget=100, head=80)
    assert messages[0].content == first.content


def test_earlier_post_survives_exact_tree_compaction_and_final_refusal():
    from computer_use_agent.outcome import annotate_result

    tree = 'Window 0, App: "Notes".\nTree: full\n1 text field: Original title'
    refusal = "ComputerUseError: current click unavailable\nEffect: none"
    result = _result(tree, refusal)
    step = {
        "number": 1, "completion": "finished", "failure": {"effect": "possible"},
        "nativeRequest": {"inputEventPosted": True},
    }
    progress = {"completion": "finished", "isError": True, "steps": [step]}
    result["_meta"] = {"computer-use": {"progress": progress, "failure": {"inputRefusal": "outsideViewport"}}}
    data, _ = annotate_result(
        {"mcp_result": result, "execution_progress": progress, "content": tree + "\n\n" + refusal}, refusal
    )
    messages = [ToolMessage(content=data["content"], tool_call_id=str(i)) for i in range(2)]
    for message in messages:
        remember_observations(message, result)
    assert compact_observations(messages)
    assert "Original title" not in messages[0].content and tree in messages[1].content
    for message in messages:
        assert message.content.startswith(LAST_STEP_UNSENT_MARKER)
        assert message.content.count("input event was posted") == 1 and refusal in message.content


@pytest.mark.parametrize("is_error", [False, True])
def test_element_fallback_budget_trims_only_older_observation_blocks(is_error):
    header = (
        "Element 915:\nTree: full\n"
        'Presentation fallback for 915: uncompressed collected facts (ValueError: "invalid local layout").\n'
    )
    original = header + "915 table cell: collected fact\n" * 3000
    latest = header + "915 table cell: changed fact\n" * 3200
    receipt = "Action [dispatched]: #1 press_key Down"
    printed = "Printed selection evidence: " + "selected row\n" * 200
    error = "ComputerUseError: observation failed after dispatch\nEffect: possible"
    result = _result(receipt, original, printed, error)
    result["isError"] = is_error
    first = _message(result, MARKER)
    latest_result = _result(latest)
    latest_message = _message(latest_result)
    messages = [first, latest_message]
    for message, raw in zip(messages, (result, latest_result)):
        remember_observations(message, raw)

    assert trim_tool_text(messages)
    assert len(messages[0].content) < len(first.content)
    assert header in messages[0].content
    assert "dropped from the model's history" in messages[0].content
    for evidence in (MARKER, receipt, printed, error):
        assert evidence in messages[0].content
    assert messages[-1].content == latest
    assert result["content"] == _result(receipt, original, printed, error)["content"]
    assert not trim_tool_text(messages)


@pytest.mark.parametrize("header", ["Element 7:", 'Window 0, App: "Editor".'])
def test_terminal_error_sharing_the_last_tree_survives_history_compaction(header):
    from computer_use_mcp.output import OutputBuffer

    buffer = OutputBuffer()
    for _ in range(buffer.BLOCK_LIMIT - 1):
        buffer.append({"type": "text", "text": "prior output"})
    tree = header + "\nTree: full\n" + "7 text field: long observation\n" * 100
    buffer.append({"type": "text", "text": tree})
    error = "ValueError: operation failed\n\nKeep the full diagnostic."
    result = {"isError": True, "content": buffer.final_content(error)}
    assert result["content"][-1]["text"] == tree + "\n\n" + error
    messages = [_message(result), _message(result)]
    for message in messages:
        remember_observations(message, result)

    compact_observations(messages)
    assert trim_tool_text(messages, budget=1000, head=80)
    assert header in messages[0].content
    assert "dropped from the model's history" in messages[0].content
    assert all(message.content.endswith(error) for message in messages)
    assert messages[1].content == _message(result).content


def test_identical_element_trees_without_surface_identity_are_not_deduplicated():
    # Element references are local to a driver session. The delivered header
    # does not identify that session or its window, so equality is not scope.
    result = _result("Element 915:\nTree: full\n915 table cell: same text")
    messages = [_message(result), _message(result)]
    for message in messages:
        remember_observations(message, result)
    assert not compact_observations(messages)
    assert all(message.content == messages[0].content for message in messages)


@pytest.mark.parametrize(
    "heading",
    [
        "Printed business evidence:\nElement 915:\nTree: full\n",
        "Element 915: printed business evidence\nTree: full\n",
        "Element 915:\nPrinted business evidence\nTree: full\n",
    ],
)
def test_element_like_business_prints_are_not_registered_as_observations(heading):
    result = _result(heading + "Keep this business fact\n" * 1000)
    first = _message(result)
    remember_observations(first, result)
    messages = [first, ToolMessage(content="Latest observation", tool_call_id="latest")]

    assert not trim_tool_text(messages, budget=100, head=80)
    assert messages[0].content == first.content
