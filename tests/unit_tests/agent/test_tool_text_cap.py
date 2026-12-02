# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Tool text must not grow without bound either.

Run actual_budget reached 493,882 tool characters (158k estimated tokens)
with only three images in history, so ``trim_screenshots`` alone cannot keep a
text-heavy run under the gateway's payload limit.  ``trim_tool_text`` spends a
character budget newest-first: the observation being acted on stays whole and
older ones keep only their opening lines.
"""

from types import SimpleNamespace

from computer_use_agent.history import MAX_TOOL_CHARS, TOOL_TEXT_HEAD, trim_tool_text


def _tool(content):
    return SimpleNamespace(
        role="tool",
        content=content,
        metadata={},
        model_copy=lambda update: SimpleNamespace(
            role="tool",
            content=update.get("content", content),
            metadata={},
        ),
    )


def _history(sizes):
    return [_tool("x" * size) for size in sizes]


def test_short_history_is_left_alone():
    messages = _history([500, 900])
    assert trim_tool_text(messages) is False
    assert messages[1].content == "x" * 900


def test_the_observation_being_acted_on_is_never_cut():
    messages = _history([120_000, 60_000])
    messages.append(_tool("y" * 90_000))
    assert trim_tool_text(messages) is True
    assert messages[-1].content == "y" * 90_000


def test_only_older_replies_are_cut_and_keep_their_opening():
    long_body = "App: \"OpenNote\"\nTree: full\n" + "line\n" * 20_000
    messages = [_tool(long_body) for _ in range(6)]
    assert trim_tool_text(messages) is True
    assert messages[-1].content == long_body
    cut = messages[0].content
    assert cut.startswith(long_body[:TOOL_TEXT_HEAD])
    assert "dropped from the model's history" in cut
    assert len(cut) < len(long_body)


def test_budget_is_respected_for_the_older_replies():
    messages = _history([60_000] * 5)
    trim_tool_text(messages)
    older = sum(len(message.content) for message in messages[:-1])
    assert older <= MAX_TOOL_CHARS
