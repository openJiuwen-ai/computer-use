# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check the local time actually supplied to each ordinary task."""

import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

from computer_use.short_commands import DataRef

from computer_use_agent import AgentConfig, ordinary
from computer_use_agent.cli.panel_session import Session


def _clock(monkeypatch):
    clock = Mock()
    clock.now.return_value.astimezone.side_effect = [
        datetime.fromisoformat("2026-12-27T23:59:59+08:00"),
        datetime.fromisoformat("2026-12-28T00:01:02-03:30"),
    ]
    monkeypatch.setattr(ordinary, "datetime", clock, raising=False)
    return clock


def test_local_clock_follows_the_fixed_prefix_and_refreshes_only_for_a_new_task(monkeypatch):
    clock = _clock(monkeypatch)
    literal = "明早十点\n重复到一月一日"
    query = f"填写提醒〔{literal}〕"
    calls = []
    outputs = iter(["read", '"已查看"', '"完成"'])
    device = Mock()
    device.bind_text.return_value = DataRef(1)

    async def stream(messages, **kwargs):
        calls.append(messages)
        yield SimpleNamespace(content=next(outputs))

    async def run():
        async with ordinary.DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(), executor=device
        ) as agent:
            prefix = agent.desktop_prompt
            clock.now.assert_not_called()
            panel = Session(agent, Mock())
            assert await panel.run(query) == "已查看"
            assert await panel.run("现在呢") == "完成"
            assert agent.desktop_prompt == prefix
            return prefix

    prefix = asyncio.run(run())
    assert "2026-12-" not in prefix
    prompts = [m[0].content for m in calls]
    assert all(p.startswith(prefix) for p in prompts)
    first, second, third = [p.removeprefix(prefix) for p in prompts]
    assert "2026-12-27 23:59 星期日 UTC+08:00" in first.splitlines()[0]
    assert "相对" in first.splitlines()[0]
    assert first.splitlines()[0] == second.splitlines()[0]
    assert "$1" in first.splitlines()[1]
    assert "2026-12-28 00:01 星期一 UTC-03:30" in third
    assert clock.now.call_count == 2
    device.bind_text.assert_called_once_with(literal)
    assert [m.content for m in calls[-1][1:]] == [query, "已查看", "现在呢"]


def test_voice_revision_after_midnight_reuses_the_same_task_clock(monkeypatch):
    clock = _clock(monkeypatch)
    prompts = []
    outputs = iter(["WAIT", "DONE", "DONE"])

    async def stream(messages, **kwargs):
        prompts.append(messages[0].content)
        yield SimpleNamespace(content=next(outputs))

    async def run():
        async with ordinary.DeepCommandAgent(
            SimpleNamespace(stream=stream), config=AgentConfig(), executor=Mock(), compact_panel=True
        ) as agent:
            panel = Session(agent, Mock())
            event = {"type": "speech", "id": "1", "capture": "a", "utterance": "1"}
            await panel.receive(dict(event, start=True, event="update", seq=1, version=1, text="明早"))
            await panel.worker
            await panel.receive(dict(event, event="final", seq=2, version=2, text="明早十点"))
            await panel.worker
            panel.submit("下一个任务")
            await panel.worker
            await panel.close()

    asyncio.run(run())
    assert len(prompts) == 3
    assert "2026-12-27 23:59" in prompts[0] and prompts[0] == prompts[1]
    assert "2026-12-28 00:01" in prompts[2]
    assert clock.now.call_count == 2
