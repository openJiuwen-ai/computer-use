# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline, with the installed openJiuwen Harness and no desktop or provider."""

import asyncio
import json

import pytest

pytest.importorskip("openjiuwen")

from openjiuwen.core.foundation.tool.schema import ToolOutput
from test_incremental import Peer

from computer_use_agent import ComputerUseAgent, ComputerUseToolkit
from computer_use_agent.cli import realtime
from computer_use_agent.realtime import DashScopeRealtime, FunctionCall, Response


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

    peer = Peer(monkeypatch)
    metrics = realtime.RealtimeMetrics()

    def complete(key, name, **arguments):
        item = {"type": "function_call", "name": name, "call_id": key, "arguments": json.dumps(arguments)}
        usage = {"input_tokens": 10, "output_tokens": 2}
        peer.reply("response.done", response={"status": "completed", "output": [item], "usage": usage})

    async def run():
        args = realtime.parse_args(["--task", "read", "--mode", "execute"])
        async with asyncio.timeout(10):
            job = asyncio.create_task(realtime.run_turn(args, metrics))
            await peer.requests.get()
            assert sum(item["type"] == "input_audio_buffer.commit" for item in peer.outgoing) == 1
            complete("a", "computer_use", code="read()")
            await peer.requests.get()
            assert peer.outputs()["a"]["content"] == "Value: confirmed"
            complete("b", "finish_task", status="completed", evidence="confirmed", message="OK")
            return await job

    monkeypatch.setattr(ComputerUseAgent, "stream", stream)
    monkeypatch.setattr(ComputerUseToolkit, "call", call)
    message = asyncio.run(run())
    assert "confirmed" in message and metrics.input_tokens == 20
    assert events == ["agent", ("computer_use", "read()")]
    assert peer.closed and peer.connect.await_count == 1
    assert peer.outputs()["b"] == {"success": True, "status": "completed"}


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

    peer = Peer(monkeypatch)
    interrupt = DashScopeRealtime.interrupt

    async def stop(self):
        stopped.set()
        await interrupt(self)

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
        assert stopped.is_set() and peer.closed
        assert calls == (["first"] if cancel_during_tool else [])

    monkeypatch.setattr(DashScopeRealtime, "response", response)
    monkeypatch.setattr(DashScopeRealtime, "interrupt", stop)
    monkeypatch.setattr(ComputerUseToolkit, "call", call)
    asyncio.run(run())
