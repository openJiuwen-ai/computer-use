# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the short-command terminal result through the ordinary session."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.ordinary import DeepCommandAgent


def run_session(outputs, receipts, *, compact=False, instructions=""):
    device = Mock()
    device.execute.side_effect = receipts
    requests = []

    async def stream(*, messages, **kwargs):
        requests.append(messages)
        output = outputs[len(requests) - 1]
        for delta in [output] if isinstance(output, str) else output:
            yield SimpleNamespace(content=delta)

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream),
            config=AgentConfig(max_iterations=len(outputs)),
            executor=device,
            compact_panel=compact,
            output_instructions=instructions,
        ) as agent:
            return await Session(agent, Mock()).run("调整时间")

    result = asyncio.run(run())
    assert len(requests) == len(outputs)
    assert device.execute.call_count == len(receipts)
    return result, device


@pytest.mark.parametrize("instructions", ["", "Speech instructions"])
def test_done_reports_only_the_last_action_after_one_automatic_observation(instructions):
    result, device = run_session(
        ["click[147]|key{Right}", "done"],
        [{"status": "dispatched"}, {"status": "dispatched"}],
        instructions=instructions,
    )
    assert result == "按键已派发，效果未确认。"
    device.observe.assert_called_once()


def test_terminal_reports_only_the_current_action_without_copying_private_content():
    result, device = run_session(
        ["click[2]*2", 'fill[3]"隐私正文"', "done"],
        [
            {"status": "dispatched", "target": "隐私目标"},
            {"status": "dispatched"},
            {"status": "verified", "detail": "隐私字段"},
        ],
    )
    assert result == "填写已确认。"
    assert device.observe.call_count == 2


def test_terminal_error_does_not_repeat_previous_actions_or_claim_the_failed_action():
    result, device = run_session(
        ['click[2]|fill[3]"私密"', "done"], [{"status": "dispatched"}, ValueError("输入框不可用")]
    )
    assert "点击" not in result
    assert "操作未完成" in result and "输入框不可用" in result
    assert "私密" not in result and "填写已派发" not in result
    device.observe.assert_called_once()


def test_failure_after_partial_dispatch_does_not_confirm_a_whole_operation():
    failure = ValueError("提交失败")
    failure.effect = "partial"
    failure.action_receipt = {"status": "dispatched", "target": "隐私字段"}
    result, _ = run_session(["open<https://example.org>", "done"], [failure])
    assert "部分" in result and "已派发" in result and "提交失败" in result
    assert "已确认" not in result and "隐私" not in result


@pytest.mark.parametrize(("effect", "expected"), [("partial", "部分影响"), ("possible", "可能")])
def test_error_effect_alone_does_not_prove_dispatch(effect, expected):
    failure = ValueError("输入中断")
    failure.effect = effect
    result, _ = run_session(["click[2]", "done"], [failure])
    assert "点击" in result and expected in result and "请核对" in result
    assert "已派发" not in result and "已确认" not in result


def test_streamed_input_does_not_count_deltas_as_separate_actions():
    result, _ = run_session(
        [('type~"私密', '文本"'), "done"],
        [{"status": "dispatched"}, {"status": "dispatched"}, {"status": "ended"}],
    )
    assert "输入" in result and "已派发" in result
    assert "私密" not in result and "文本" not in result and "次" not in result


@pytest.mark.parametrize(
    ("outputs", "receipts", "compact", "expected"),
    [
        (['"原样答复"'], [], False, "原样答复"),
        (["WAIT"], [], True, "WAIT"),
        (["click[2]", "done"], [{"status": "verified"}], True, "DONE"),
        (["click[2]", "done"], [{"status": "dispatched"}], True, "UNVERIFIED"),
        (["click[2]", "done"], [ValueError("无目标")], True, "BLOCKED"),
        (["read", "done"], [], False, "已读取当前界面。"),
        (["click[3]", "done"], [{"status": "verified"}], False, "点击已确认。"),
        (['wait["提示"]', "done"], [{"status": "verified"}], False, "已确认目标出现。"),
        (["wait 10", "done"], [{"status": "waited"}], False, "等待结束。"),
        (["apps", "done"], [{"status": "observed"}], False, "已读取应用列表。"),
        (["windows", "done"], [{"status": "observed"}], False, "已读取窗口列表。"),
        (["open 5", "done"], [{"status": "observed"}], False, "已进入目标范围并读取界面。"),
        (["read 5", "done"], [{"status": "observed"}], False, "已读取目标。"),
        (["read 5>$1", "done"], [{"status": "read", "saved": 1}], False, "已读取文本。"),
    ],
)
def test_explicit_answers_and_control_lines_keep_their_contract(outputs, receipts, compact, expected):
    result, _ = run_session(outputs, receipts, compact=compact)
    assert result == expected


@pytest.mark.parametrize("reason", ["length", "content_filter", "null"])
def test_incomplete_model_stop_does_not_dispatch_even_a_syntactically_valid_tail(reason):
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    requests = []

    async def stream(*, messages, **kwargs):
        requests.append(messages[-1].content)
        if len(requests) == 1:
            yield SimpleNamespace(content="click 3|click 1", finish_reason="null")
            yield SimpleNamespace(content="", finish_reason=reason)
            yield SimpleNamespace(content="", finish_reason="null")
        else:
            yield SimpleNamespace(content='"输出中断"', finish_reason="stop")
            yield SimpleNamespace(content="", finish_reason="null")

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(max_iterations=2), executor=device
        ) as agent:
            return await Session(agent, Mock()).run("点击两个目标")

    assert asyncio.run(run()) == "输出中断"
    assert "dispatched" in requests[1] and "error" in requests[1]
    device.execute.assert_called_once()
    assert device.execute.call_args.args[0].target.value == 3
    device.observe.assert_called_once()


def test_auto_read_failure_preserves_dispatch_and_does_not_repeat_the_action():
    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    device.observe.side_effect = ValueError("观察失败")
    requests = []

    async def stream(*, messages, **kwargs):
        requests.append(messages[-1].content)
        yield SimpleNamespace(content="click 7" if len(requests) == 1 else '"点击已派发，未能确认。"')

    async def run():
        async with DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(max_iterations=2), executor=device
        ) as agent:
            return await Session(agent, Mock()).run("点击一次")

    assert asyncio.run(run()) == "点击已派发，未能确认。"
    assert "dispatched" in requests[1] and "观察失败" in requests[1]
    device.execute.assert_called_once()
    device.observe.assert_called_once()
