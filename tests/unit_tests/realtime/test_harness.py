# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline, with the installed openJiuwen Harness and no desktop or provider."""

import asyncio
import json

import pytest

pytest.importorskip("openjiuwen")

from openjiuwen.core.foundation.tool.schema import ToolOutput

from computer_use_agent import ComputerUseAgent, ComputerUseToolkit
from computer_use_agent.cli import realtime
from computer_use_agent.realtime import FunctionCall, Response


def test_execution_uses_one_agent_and_checks_the_readback(monkeypatch):
    events = []
    original = ComputerUseAgent.stream

    async def stream(self, *args, **kwargs):
        events.append("agent")
        async for item in original(self, *args, **kwargs):
            yield item

    async def call(self, name, inputs, *, before_dispatch):
        assert not self.config.allow_global_input
        assert before_dispatch()
        events.append((name, inputs["code"]))
        content = "Value: confirmed"
        raw = {
            "content": [{"type": "text", "text": content}],
            "_meta": {"computer-use": {"readback": [[0, 0, len(content)]]}},
        }
        return ToolOutput(success=True, data={"content": content, "mcp_result": raw})

    class Server:
        def __init__(self, **kwargs):
            self.calls = iter(
                [
                    FunctionCall("a", "computer_use", {"code": "read()"}),
                    FunctionCall("b", "finish_task", {"status": "completed", "evidence": "confirmed", "message": "OK"}),
                ]
            )

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            events.append("close")

        async def push_audio(self, chunk):
            events.append("audio")

        async def commit(self):
            events.append("commit")

        async def response(self):
            yield Response((next(self.calls),), 10, 2)

        async def submit_results(self, results):
            assert json.loads(results["a"])["result"]["content"] == "Value: confirmed"
            events.append("receipt")

    monkeypatch.setattr("computer_use_agent.realtime.dashscope_realtime.DashScopeRealtime", Server)
    monkeypatch.setattr(ComputerUseAgent, "stream", stream)
    monkeypatch.setattr(ComputerUseToolkit, "call", call)
    metrics = realtime.RealtimeMetrics()
    args = realtime.parse_args(["--task", "read", "--mode", "execute"])
    message = asyncio.run(realtime.run_turn(args, metrics))
    assert "confirmed" in message and metrics.input_tokens == 20
    assert events == ["commit", "agent", ("computer_use", "read()"), "receipt", "close"]


@pytest.mark.parametrize("cancel_during_tool", [False, True])
def test_cancel_never_dispatches_a_late_call(monkeypatch, cancel_during_tool):
    calls = []
    entered = asyncio.Event()
    stopped = asyncio.Event()

    async def call(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        calls.append(inputs["code"])
        entered.set()
        await asyncio.Event().wait()

    class Server:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def push_audio(self, pcm):
            pass

        async def commit(self):
            pass

        async def interrupt(self):
            stopped.set()

        async def response(self):
            if not cancel_during_tool:
                entered.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    # A late provider event is still possible while unwinding a cancelled stream.
                    pass
            yield Response(tuple(FunctionCall(x, "computer_use", {"code": x}) for x in ("first", "second")))

    async def run():
        args = realtime.parse_args(["--task", "test", "--mode", "execute"])
        job = asyncio.create_task(realtime.run_turn(args, realtime.RealtimeMetrics()))
        await asyncio.wait_for(entered.wait(), 5)
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(job, 5)
        await asyncio.sleep(0.03)
        assert stopped.is_set()
        assert calls == (["first"] if cancel_during_tool else [])

    monkeypatch.setattr("computer_use_agent.realtime.dashscope_realtime.DashScopeRealtime", Server)
    monkeypatch.setattr(ComputerUseToolkit, "call", call)
    asyncio.run(run())
