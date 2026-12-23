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


def test_read_failure_does_not_inherit_input_uncertainty_from_a_visible_label():
    from unittest.mock import Mock

    from computer_use_agent.cli.terminal import Terminal

    result = {
        "isError": True,
        "content": [
            {"type": "text", "text": "Tree: full\nEffect: possible"},
            {"type": "text", "text": "ComputerUseError: unreadable\nEffect: none"},
        ],
        "_meta": {"computer-use": {"progress": {"receiptCount": 0, "failure": {"effect": "none"}}}},
    }
    terminal = Terminal(console=Mock())
    terminal.line = Mock()
    terminal.event("tool_result", {"result": result})
    assert "执行返回错误" in terminal.line.call_args_list[0].args[0]
    result["_meta"]["computer-use"]["progress"]["dispatchCount"] = 1
    terminal.line.reset_mock()
    terminal.event("tool_result", {"result": result})
    assert "执行返回未确认" in terminal.line.call_args_list[0].args[0]


def test_mixed_blocks_remain_displayable_on_failure():
    from unittest.mock import Mock

    from computer_use_agent.cli.terminal import Terminal

    terminal = Terminal(console=Mock())
    terminal.line = Mock()
    terminal.event("tool_result", {"result": {
        "isError": True, "content": ["non-block", {"type": "image"}, {"type": "text", "text": "Failed"}],
    }})
    assert any(line.args[0] == "Failed" for line in terminal.line.call_args_list)
