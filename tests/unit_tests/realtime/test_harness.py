# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline, with the installed openJiuwen Harness and no desktop or provider."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

pytest.importorskip("openjiuwen")

from mcp.types import CallToolResult, TextContent
from openjiuwen.core.foundation.llm import AssistantMessage, Model, ModelClientConfig, ModelRequestConfig, UserMessage
from openjiuwen.core.foundation.llm.schema.message_chunk import AssistantMessageChunk
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall
from openjiuwen.core.foundation.tool.schema import ToolOutput
from openjiuwen.harness.rails.context_engineer.context_processor_rail import ContextProcessorRail
from peer import Peer, stream_fixture

from computer_use_agent import AgentConfig, ComputerUseAgent, ComputerUseToolkit, create_agent
from computer_use_agent.cli import realtime
from computer_use_agent.connection import McpConnection
from computer_use_agent.rails import ComputerUseRail
from computer_use_agent.realtime import DashScopeRealtime, FunctionCall, Response, harness
from computer_use_agent.realtime_context import Scope, open_session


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

    usage = {"input_tokens": 10, "output_tokens": 2}

    async def run():
        args = realtime.parse_args(["--task", "read", "--mode", "execute"])
        async with asyncio.timeout(10):
            job = asyncio.create_task(realtime.run_turn(args, metrics))
            await peer.requests.get()
            assert sum(item["type"] == "input_audio_buffer.commit" for item in peer.outgoing) == 1
            peer.complete(("computer_use", "a", {"code": "read()"}), usage=usage)
            await peer.requests.get()
            assert peer.outputs()["a"]["content"] == "Value: confirmed"
            peer.complete(
                ("finish_task", "b", {"status": "completed", "evidence": "confirmed", "message": "OK"}), usage=usage
            )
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


@pytest.fixture(params=["text", "voice"])
def run_harness(monkeypatch, request):
    rail_outputs = []
    rendered = []
    original = ComputerUseRail.after_tool_call

    async def after_tool_call(self, ctx):
        rail_outputs.append(ctx.inputs.tool_result.data)
        await original(self, ctx)
        rendered.append(ctx.inputs.tool_msg.content)

    monkeypatch.setattr(ComputerUseRail, "after_tool_call", after_tool_call)

    async def run(*calls):
        peer, stream, emit, events = stream_fixture(monkeypatch)
        async with asyncio.timeout(10):
            await emit("start", kind=request.param, text="check", execute=True)
            if request.param == "voice":
                await emit("audio", pcm="YWI=")
                await emit("finish")
            await peer.requests.get()
            peer.complete(*calls)
            await peer.requests.get()
            peer.complete(("finish_task", "done", {"status": "blocked", "message": "Please check the window."}))
            await stream.job
        assert events[-1]["outcome"] == "blocked"
        assert len(rendered) == len(calls)
        assert "LOCAL_" not in json.dumps(rendered)
        assert "LOCAL_" not in json.dumps(peer.outgoing)
        return events[-1]["calls"], peer.outputs(), rail_outputs

    return run


def test_real_rail_receives_receipts_without_expanding_provider_output(monkeypatch, run_harness):
    progress = {
        "executionId": 9,
        "completion": "finished",
        "isError": True,
        "receipts": [{"intent": "click", "status": "dispatched"}],
        "failure": {"code": "execution_unknown", "effect": "partial"},
    }
    receipt = {**progress["receipts"][0], "detail": "LOCAL_DETAIL"}
    failure = {**progress["failure"], "target": "LOCAL_TARGET"}
    metadata = {"receipts": [receipt], "failure": failure, "terminalDiagnostic": "LOCAL_DIAGNOSTIC"}
    raw = {"_meta": {"computer-use": metadata}, "content": [{"type": "image", "data": "LOCAL_PIXELS"}]}
    sent = []

    async def call(self, name, inputs, *, before_dispatch):
        assert before_dispatch()
        sent.append(inputs["code"])
        data = {
            "content": "Check the window",
            "execution_progress": progress,
            "mcp_result": raw,
            "multimodal": [{"type": "image", "data_url": "data:image/png;base64,LOCAL_PIXELS"}],
        }
        return ToolOutput(success=False, data=data, error="Check the window")

    monkeypatch.setattr(ComputerUseToolkit, "call", call)
    count, outputs, (first, skipped) = asyncio.run(
        run_harness(
            ("computer_use", "first", {"code": "click()"}),
            ("computer_use", "skipped", {"code": "next_click()"}),
        )
    )
    assert count == 1 and sent == ["click()"]
    assert outputs["skipped"]["dispatched"] is False
    result = outputs["first"]
    assert "task" not in result and "result" not in result
    assert result["execution_progress"] == progress and "mcp_result" not in result
    assert first["execution_progress"] == progress
    assert "multimodal" not in first
    assert "content" not in first["mcp_result"]
    facts = first["mcp_result"]["_meta"]["computer-use"]
    assert facts["receipts"] == [receipt] and facts["failure"] == failure
    assert "terminalDiagnostic" not in facts
    assert skipped["script_dispatched"] is False
    assert "execution_progress" not in skipped


def test_connection_refusal_is_not_counted_or_rendered_as_a_dispatched_error(monkeypatch, run_harness):
    async def refuse(self, name, inputs, *, before_dispatch=None):
        # Rejected inside the MCP lock before reaching the actual dispatch boundary.
        return CallToolResult(
            isError=True,
            content=[TextContent(type="text", text="Superseded")],
            _meta={"computer-use": {"scriptDispatched": False}},
        )

    monkeypatch.setattr(McpConnection, "call", refuse)
    count, outputs, (refused,) = asyncio.run(run_harness(("computer_use", "stale", {"code": "read()"})))
    assert count == 0
    assert outputs["stale"]["dispatched"] is False
    assert refused["script_dispatched"] is False
    assert "execution_progress" not in refused


def test_auto_summary_does_not_consume_a_realtime_decision(monkeypatch, tmp_path):
    # Trigger the real processor threshold with a small local context window.
    def small_config(**kwargs):
        return AgentConfig(context_window=256, workspace=str(tmp_path), **kwargs)

    monkeypatch.setattr(harness, "AgentConfig", small_config)
    args = realtime.parse_args(["--task", "test", "--mode", "execute"])
    turn = harness.RealtimeTurn(args, realtime.RealtimeMetrics(), None, None, None, None)
    turn.next_message = AsyncMock(return_value=AssistantMessageChunk(content="reserved desktop decision"))

    async def run():
        async with turn.agent as agent:
            await agent.ensure_initialized()
            react = agent.react_agent
            context = await react.context_engine.create_context(
                processors=react.config.context_processors,
                history_messages=[
                    UserMessage(content="first"),
                    AssistantMessage(content="old action and observation " * 500),
                    UserMessage(content="follow-up"),
                    AssistantMessage(content="current observation " * 500),
                ],
            )
            tools = await agent.ability_manager.list_tool_info()
            assert tools
            token = harness._active.set(turn)
            try:
                await context.get_context_window(tools=tools)
            finally:
                harness._active.reset(token)
            turn.next_message.assert_not_awaited()
            # The rail still repairs interrupted tool pairs locally.
            (rail,) = agent.find_rails_by_type((ContextProcessorRail,))
            call = ToolCall(id="unfinished", type="function", name="computer_use", arguments="{}")
            await context.add_messages(AssistantMessage(content="", tool_calls=[call]))
            await rail.before_invoke(SimpleNamespace(context=context))
            assert context.get_messages()[-1].tool_call_id == call.id

    asyncio.run(run())


@pytest.mark.parametrize("legacy", [False, True])
def test_regular_and_host_projected_history_still_use_summarizers(legacy, tmp_path):
    model = Model(
        model_client_config=ModelClientConfig(client_provider="OpenAI", api_key="unused", api_base="http://127.0.0.1"),
        model_config=ModelRequestConfig(model="test-model"),
    )
    session = open_session("board", scope=Scope("local", "board", 1)) if legacy else None

    async def run():
        async with create_agent(model, config=AgentConfig(workspace=str(tmp_path)), realtime=session) as agent:
            await agent.ensure_initialized()
            processors = dict(agent.react_agent.config.context_processors)
            for name in ("DialogueCompressor", "CurrentRoundCompressor", "RoundLevelCompressor"):
                assert processors[name].model_client.client_provider == "OpenAI"

    asyncio.run(run())
