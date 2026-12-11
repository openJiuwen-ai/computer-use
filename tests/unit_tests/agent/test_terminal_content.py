# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A tool result's content is not always a block list.

``route_task`` is an in-process tool and returns a plain string, while MCP
tools return ``[{type: text, ...}]``.  Assuming blocks made the event emitter
raise ``'str' object has no attribute 'get'`` on the first tool result of a run,
and the terminal then printed only a timestamp with no text -- which is exactly
where the new unconfirmed marker has to show up.
"""

from computer_use_agent.cli.terminal import content_blocks, content_text


def test_string_content_survives_as_one_block():
    result = {"content": "Action [dispatched] - read to verify its effect.", "isError": True}
    assert content_blocks(result) == [
        {"type": "text", "text": "Action [dispatched] - read to verify its effect."}
    ]
    assert "dispatched" in content_text(result)


def test_block_list_is_unchanged():
    result = {"content": [{"type": "text", "text": "Effect: possible"}, {"type": "image"}]}
    assert content_text(result) == "Effect: possible"
    assert len(content_blocks(result)) == 2


def test_mixed_and_missing_content_do_not_raise():
    assert content_blocks({}) == []
    assert content_text({}) == ""
    assert content_blocks({"content": None}) == []
    assert content_text({"content": ["plain string inside a list"]}) == ""


def test_empty_string_content_is_not_reported_as_text():
    assert content_blocks({"content": ""}) == []
    assert content_text({"content": ""}) == ""
