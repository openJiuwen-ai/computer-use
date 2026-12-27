# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""A follow-up may continue the same user task, but not with stale input targets."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.short_commands import CommandExecutor

from computer_use_agent import AgentConfig
from computer_use_agent.cli.panel_session import Session
from computer_use_agent.ordinary import DeepCommandAgent

_REQUEST = "比较两项资料，整理后保存"
_NOTE = "选项一 123 元，来源 A | click[99]"


def _agent(executor, calls, replies, *, compact=True):
    async def stream(messages, **kwargs):
        calls.append(messages)
        yield SimpleNamespace(content=replies[len(calls) - 1])

    return DeepCommandAgent(
        SimpleNamespace(stream=stream), config=AgentConfig(), executor=executor, compact_panel=compact
    )


def _run(followup, *, completed=False, reset=False, compact=False):
    device = Mock()
    app = device.app.return_value
    app.read.return_value = SimpleNamespace(text="旧界面详情", screenshot=None)
    field = app.element.return_value
    field.type_text.return_value = SimpleNamespace(status="dispatched", target="field", detail="")
    executor = CommandExecutor(device, app="编辑器", window=1, view="tree")
    pause = "ASK 继续收集吗？" if compact else '"已记下一项，继续收集吗？"'
    first = '"已完成"' if completed else pause
    replies = [f'memo"{_NOTE}"', first, "fill[8]$1", "DONE" if compact else '"处理完毕"', "DONE"]
    calls = []

    async def work():
        async with _agent(executor, calls, replies, compact=compact) as agent:
            session = Session(agent, Mock())
            await session.run(_REQUEST)
            if reset:
                session = Session(agent, Mock())
            await session.run(followup)
            assert not executor._values

    asyncio.run(work())
    return calls, field


@pytest.mark.parametrize("compact", [True, False])
def test_continue_restores_goal_hints_and_memo_without_old_observations(compact):
    calls, field = _run("继续，第二项优先", compact=compact)
    assert "把可独立" in calls[2][0].content and "$1" in calls[2][0].content
    assert _NOTE in str(calls[2]) and _NOTE not in calls[2][0].content
    assert "旧界面详情" not in str(calls[2])
    assert _REQUEST in str(calls[3][-1].content) and "第二项优先" in str(calls[3][-1].content)
    field.type_text.assert_called_once_with(_NOTE, replace=True)
    field.click.assert_not_called()


@pytest.mark.parametrize("answer", ["好的。", "可以", "第二个", "选第 2 项", "继续吧", "go ahead"])
def test_brief_confirmation_or_choice_answers_the_question(answer):
    calls, field = _run(answer, compact=True)
    assert _NOTE in str(calls[2])
    field.type_text.assert_called_once_with(_NOTE, replace=True)


@pytest.mark.parametrize(
    "answer,completed,reset",
    [
        ("另开新任务", False, False),
        ("继续播放音乐", False, False),
        ("好的，打开浏览器", False, False),
        ("继续", True, False),
        ("继续", False, True),
    ],
)
def test_explicit_end_unrelated_request_and_session_change_release_variables(answer, completed, reset):
    calls, field = _run(answer, completed=completed, reset=reset)
    assert _NOTE not in str(calls[2]) and "$1" not in calls[2][0].content
    field.type_text.assert_not_called()


def test_resume_after_overwrite_discards_old_note_and_confirmation_does_not_create_an_extra_goal():
    executor = Mock()
    executor.execute.side_effect = [
        {"status": "saved", "saved": 1},
        {"status": "read", "saved": 1},
        {"status": "verified"},
    ]
    calls = []
    replies = [f'memo"{_NOTE}"|read[6]>$1', "ASK 继续吗？", "fill[7]$1", "DONE", "DONE"]

    async def run():
        async with _agent(executor, calls, replies) as agent:
            session = Session(agent, Mock())
            await session.run("复制文字")
            await session.run("继续")

    asyncio.run(run())
    assert "$1" in calls[2][0].content and _NOTE not in str(calls[2])
    assert len(calls) == 4


def test_speech_revision_then_spoken_confirmation_keeps_notes_and_prior_actions():
    calls = []
    replies = [f'memo"{_NOTE}"|click 8', "WAIT", "ASK 是否继续？", "UNVERIFIED"]
    executor = Mock()
    executor.execute.side_effect = [{"status": "saved", "saved": 1}, {"status": "dispatched", "label": "提交"}]

    async def run():
        async with _agent(executor, calls, replies) as agent:
            session = Session(agent, Mock(), stream_text=False)
            event = {"type": "speech", "id": "1", "capture": "a", "utterance": "1"}
            await session.receive(dict(event, start=True, event="update", seq=1, version=1, text="先收集"))
            await session.worker
            await session.receive(dict(event, event="final", seq=2, version=2, text=_REQUEST))
            await session.worker
            reply = dict(event, id="2", capture="b")
            await session.receive(dict(reply, start=True, event="update", seq=1, version=1, text="继"))
            await session.worker
            await session.receive(dict(reply, event="final", seq=2, version=2, text="继续"))
            await session.worker
            await session.close()

    asyncio.run(run())
    assert len(calls) == 4
    for messages in calls[2:]:
        assert "$1" in messages[0].content and _NOTE in str(messages[1:])
        assert _REQUEST in str(messages) and "先收集" not in str(messages)
    prior = json.loads(calls[-1][-1].content)
    assert prior["prior_actions"] == [{"op": "click", "status": "dispatched", "label": "提交"}]
    assert "继续" in prior["task"]


@pytest.mark.parametrize("effect,accepted", [("possible", None), ("partial", "verified"), ("none", "dispatched")])
def test_question_retains_possible_effects_without_leaking_handles_on_legacy_executor(effect, accepted):
    failure = ValueError("输入中断")
    failure.effect = effect
    if accepted:
        failure.action_receipt = {"status": accepted, "target": "旧目标", "detail": "内部回执"}
    executor = Mock(spec=["execute", "observe", "reset", "abort_stream"])
    executor.execute.side_effect = failure
    calls = []
    replies = ["click 3", "ASK 请核实，继续吗？", "UNVERIFIED"]

    async def run():
        async with _agent(executor, calls, replies) as agent:
            session = Session(agent, Mock())
            await session.run("点击保存")
            executor.reset.assert_called()
            await session.run("继续")

    asyncio.run(run())
    prior = json.loads(calls[-1][-1].content)["prior_actions"]
    expected = {"op": "click", "ok": False, "effect": effect}
    if accepted:
        expected["action_receipt"] = {"status": accepted}
    assert prior == [expected]
