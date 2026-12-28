# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise speech input across desktop turns without touching the desktop."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from computer_use_agent.cli.panel_session import Session


def answer(text):
    return SimpleNamespace(type="answer", payload={"content": text})


async def say(panel, text, key="u"):
    await panel.receive(
        {
            "type": "speech",
            "text": text,
            "utterance": key,
            "id": str(panel.revision),
            "capture": "a",
            "seq": 1,
            "version": 1,
            "event": "final",
        }
    )


async def until(condition):
    async with asyncio.timeout(2):
        while not condition():
            await asyncio.sleep(0)


def test_speech_is_queued_once_and_persists_after_microphone_closes():
    async def run():
        calls, reports = [], []
        finish = asyncio.Event()

        async def stream(request):
            calls.append(request)
            if len(calls) == 1:
                await finish.wait()
                yield answer("已有结果")
            else:
                yield answer("已核对")

        panel = Session(SimpleNamespace(stream=stream), Mock(), report=reports.append)
        panel.submit("制作海报")
        await until(lambda: calls)
        original = panel.current
        await say(panel, "调整标题")
        await say(panel, "调整标题")
        await say(panel, "改颜色", "v")
        await panel.receive({"action": "end_listening", "id": str(panel.revision)})
        assert [e["accepted"] for e in reports] == [True, True]
        assert not original.cancelling()
        finish.set()
        await panel.worker
        assert len(calls) == 2 and calls[0]["conversation_id"] == calls[1]["conversation_id"]
        query = calls[1]["query"]
        assert query.count("调整标题") == 1 and query.index("调整标题") < query.index("改颜色")
        assert "已有结果" in query and "核对" in query
        panel.publish.assert_called_with("已核对", False)
        await panel.close()

    asyncio.run(run())


def test_after_completion_same_agent_context_and_mcp_interpreter(model_server, tmp_path):
    from computer_use_agent import AgentConfig, create_agent

    from .conftest import answer as model_answer
    from .conftest import tool_call

    server = model_server(
        [
            tool_call("counter = 627"),
            model_answer("第一次结果"),
            tool_call("print(counter + 1)"),
            model_answer("已核对"),
        ]
    )

    async def run():
        async with create_agent(server.model(), config=AgentConfig(workspace=str(tmp_path))) as agent:
            panel = Session(agent, Mock(), report=Mock())
            agent.toolkit.on_event = panel.event
            panel.submit("设置计数器")
            await panel.worker
            await say(panel, "再加一")
            await panel.worker
            panel.publish.assert_called_with("已核对", False)
            await panel.close()

    asyncio.run(run())
    requests = [r for r in server.requests if r.get("tools")]
    assert len(requests) == 4
    assert "第一次结果" in str(requests[2]["messages"])
    assert "628" in str([m["content"] for m in requests[-1]["messages"] if m["role"] == "tool"])


def test_after_tool_return_real_harness_takes_queued_speech_before_next_model_call(model_server, tmp_path):
    from mcp.types import CallToolResult, TextContent

    from computer_use_agent import AgentConfig, create_agent

    from .conftest import answer as model_answer
    from .conftest import tool_call

    async def run():
        batch = tool_call("first()")
        second = tool_call("stale()")["tool_calls"][0]
        batch["tool_calls"].append({**second, "id": "another"})
        server = model_server([batch, model_answer("新结果")])
        started, release = asyncio.Event(), asyncio.Event()
        dispatched, reports = [], []

        async def call(name, inputs, *, before_dispatch):
            assert before_dispatch()
            dispatched.append(inputs["code"])
            started.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                dispatched.append("cancelled")
                raise
            return CallToolResult(
                content=[TextContent(type="text", text="已完成")],
                _meta={"computer-use": {"receipts": [{"intent": "保存文件", "status": "verified"}]}},
            )

        async with create_agent(server.model(), config=AgentConfig(workspace=str(tmp_path))) as agent:
            panel = Session(agent, Mock(), report=reports.append)
            agent.toolkit.on_event = panel.event
            agent.toolkit.connection.call = call
            panel.submit("制作海报")
            try:
                await asyncio.wait_for(started.wait(), 8)
                original = panel.current
                await say(panel, "调整标题")
                assert reports[0]["accepted"] is True
                assert dispatched == ["first()"]
                release.set()
                await asyncio.wait_for(panel.worker, 8)
                assert not original.cancelling()
                assert dispatched == ["first()"]
                panel.publish.assert_called_with("新结果", False)
                requests = [r for r in server.requests if r.get("tools")]
                assert len(requests) == 2
                latest = str(requests[-1]["messages"])
                assert "调整标题" in latest and "保存文件" in latest
            finally:
                release.set()
                await panel.close()

    asyncio.run(run())


def test_stop_rejects_late_output_and_pending_utterances():
    async def run():
        turns, updates, reports = [], [], []
        started = asyncio.Event()

        async def stream(request):
            turns.append(request)
            started.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                yield SimpleNamespace(type="llm_output", payload={"content": "迟到的旧结果"})

        panel = Session(
            SimpleNamespace(stream=stream), lambda text, busy, step=False: updates.append(text), report=reports.append
        )
        panel.submit("旧任务")
        await started.wait()
        original = panel.revision
        await say(panel, "追加")
        await say(panel, " ", "empty")
        assert reports[-1]["accepted"] is False
        panel.submit(None)
        await panel.worker
        await panel.receive({"type": "speech", "text": "过期", "id": str(original), "utterance": "late"})
        assert len(turns) == 1 and "迟到的旧结果" not in updates and not panel.busy
        await panel.close()

    asyncio.run(run())


def test_provider_ignoring_cancel_cannot_dispatch_old_non_mcp_route():
    from computer_use_agent import ComputerUseToolkit

    async def run():
        started = asyncio.Event()
        async with ComputerUseToolkit() as toolkit:
            toolkit.route_task = AsyncMock()

            async def stream(request):
                if not started.is_set():
                    started.set()
                    try:
                        await asyncio.Future()
                    except asyncio.CancelledError:
                        await toolkit.call("route_task", {"task": "旧操作"})
                yield answer("新结果")

            panel = Session(SimpleNamespace(stream=stream), Mock())
            panel.submit("旧要求")
            await started.wait()
            panel.submit(None)
            await until(lambda: not panel.busy)
            toolkit.route_task.assert_not_awaited()
            await panel.close()

    asyncio.run(run())
