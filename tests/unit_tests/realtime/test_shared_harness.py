# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Inspect the real Harness rail and the separate in-memory Qwen connection."""

import asyncio
import json

import pytest

from computer_use_agent.cli import realtime_ui

pytest.importorskip("openjiuwen")
pytest.importorskip("websockets.asyncio.client")

from mcp.types import CallToolResult, TextContent
from openjiuwen.core.foundation.tool.schema import ToolOutput
from test_incremental import Peer

from computer_use_agent import ComputerUseToolkit
from computer_use_agent.connection import McpConnection
from computer_use_agent.rails import ComputerUseRail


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
        peer = Peer(monkeypatch)
        events = []
        stream = realtime_ui.Stream(events.append)
        async with asyncio.timeout(10):
            await stream.receive(
                {"action": "start", "id": "a", "kind": request.param, "text": "check", "execute": True}
            )
            if request.param == "voice":
                await stream.receive({"action": "audio", "id": "a", "pcm": "YWI="})
                await stream.receive({"action": "finish", "id": "a"})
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
