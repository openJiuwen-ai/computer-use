# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Tests for observation membership across real stdio and model history."""

import asyncio
import hashlib
import inspect
import os
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openjiuwen.core.foundation.llm import ToolMessage

from computer_use_agent.history import compact_observations, remember_observations, trim_tool_text


def tree(index, body):
    return {"index": index, "sha256": hashlib.sha256(body.encode()).hexdigest()}


def message(blocks, marks):
    payload = {
        "content": [{"type": "text", "text": body} for body in blocks],
        "_meta": {"computer-use": {"observationBlocks": marks}},
    }
    msg = ToolMessage(content="\n\n".join(blocks), tool_call_id="1")
    remember_observations(msg, payload)
    return msg


def test_element_tree_follows_history_budget_but_not_printed_lookalike_or_effects():
    body = "Element 23:\nTree: full\n23 text Editable\n" + "known " * 600
    similar = 'Window 4, App: "Test".\nTree: full\nuser output\n' + "keep " * 600
    sent = "Action [dispatched]: #1 Window 0 / Element 23 / click."
    err = "Effect: possible\nInspect state."
    old = message([similar, sent, body, err], [tree(2, body)])
    current = message([body + "changed"], [tree(0, body + "changed")])
    messages = [old, current]
    assert trim_tool_text(messages, budget=2000, head=80)
    assert body not in messages[0].content
    assert "Element 23:" in messages[0].content
    assert similar in messages[0].content
    assert sent in messages[0].content and err in messages[0].content
    assert messages[1].content == body + "changed"


def test_history_spends_the_remaining_budget_on_recent_trees_inside_a_single_reply():
    left = 'Window 1, App: "Demo".\nTree: full\n' + "older " * 200
    right = 'Window 2, App: "Demo".\nTree: full\n' + "recent " * 180
    receipt = "Action [dispatched]: #1 Window 2 / Element 12 / click."
    evidence = "Effect: possible\nInspect state."
    delta = 'Window 2, App: "Demo".\nTree: diff\n~12 button Apply'
    messages = [
        message([left, receipt, right, evidence], [tree(0, left), tree(2, right)]),
        message([delta], [tree(0, delta)]),
    ]
    assert trim_tool_text(messages, budget=1800, head=80)
    assert left not in messages[0].content
    assert messages[0].content.endswith(f"{receipt}\n\n{right}\n\n{evidence}")
    assert messages[1].content == delta
    assert not trim_tool_text(messages, budget=1800, head=80)

    # The surviving span must move with the shortened prefix.
    assert trim_tool_text(messages, budget=1000, head=80)
    assert right not in messages[0].content
    assert messages[0].content.count("dropped from the model's history") == 2
    assert receipt in messages[0].content and messages[0].content.endswith(evidence)
    assert not trim_tool_text(messages, budget=1000, head=80)


def test_history_accounts_for_older_receipts_before_allocating_tree_space():
    receipt = "Action [dispatched]: " + "done " * 150
    body = 'Window 2, App: "Demo".\nTree: full\n' + "value " * 200
    latest = "No new action."
    messages = [message([receipt], []), message([body], [tree(0, body)]), message([latest], [])]
    assert trim_tool_text(messages, budget=1600, head=80)
    assert sum(len(msg.content) for msg in messages) <= 1600
    assert messages[0].content == receipt and messages[-1].content == latest
    assert "full=True" in messages[1].content


@pytest.mark.parametrize("marks", [[], None, [None], [{"index": 0, "sha256": "stale"}]])
def test_wrong_or_empty_index_cannot_discard_a_printed_tree(marks):
    body = 'Window 4, App: "Demo".\nTree: full\n' + "do not trim " * 180
    before = message([body], marks)
    messages = [before, message(["next"], [])]
    trim_tool_text(messages, budget=1000, head=80)
    assert messages[0].content == body


def test_identical_element_blocks_are_not_deduplicated_across_unknown_scopes():
    # The header carries a local element reference but no app or window.
    body = "Element 2:\nTree: full\n2 text Same"
    messages = [message([body], [tree(0, body)]) for _ in range(2)]
    assert not compact_observations(messages)
    assert messages[0].content == body


@pytest.mark.usefixtures("native_read")
def test_mark_only_published_observation_block_across_stdio(tmp_path):
    asyncio.run(_call(tmp_path))


async def _call(tmp_path):
    from regression.compatibility.test_mcp_default_diff_delivery import fixture

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "computer_use_mcp"],
        cwd=Path(__file__).resolve().parents[3],
        env={**os.environ, "COMPUTER_USE_LOG_DIR": str(tmp_path)},
    )
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write, read_timeout_seconds=timedelta(seconds=20)) as client,
    ):
        await client.initialize()
        setup = inspect.getsource(fixture) + "\nobserve, write = fixture()\n"
        result = await client.call_tool(
            "computer_use",
            {
                "code": setup
                + 'print("Element 23:\\nTree: full\\nPrinted")\nstate=observe("Initial")\nraise ValueError("after")'
            },
        )
        assert result.isError
        texts = [a.text for a in result.content]
        assert "Printed" in texts[0] and "Initial" in texts[1] and "after" in texts[-1]
        assert result.meta["computer-use"]["observationBlocks"] == [tree(1, texts[1])]


def test_ambiguous_block_marks_cannot_discard_a_printed_tree():
    body = 'Window 4, App: "Demo".\nTree: full\n' + "do not trim " * 180
    before = message([body], [{"index": 0, "sha256": "mismatch"}, tree(0, body)])
    messages = [before, message(["next"], [])]
    trim_tool_text(messages, budget=1000, head=80)
    assert messages[0].content == body


@pytest.mark.parametrize("mode", ["diff", "unchanged", "partial (some fields were unavailable)"])
def test_captured_tree_label_cannot_turn_a_delta_or_partial_block_into_a_full_baseline(mode):
    body = f'Window 4, App: "Demo".\nLaunch: Notes\nTree: full\nActual mode follows\nTree: {mode}\n~2 text Same'
    messages = [message([body], [tree(0, body)]) for _ in range(2)]
    assert not compact_observations(messages)
    assert all(item.content == body for item in messages)
