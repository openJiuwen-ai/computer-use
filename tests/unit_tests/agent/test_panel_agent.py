# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Use the real DeepAgent loop with loopback responses, never a user desktop."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

from computer_use_agent import AgentConfig, create_agent
from computer_use_agent.cli import live

from .conftest import answer, tool_call


def test_panel_runs_standard_harness_and_preserves_conversation(model_server, tmp_path):
    server = model_server(
        [
            tool_call("value = 41; print(value)"),
            answer("四十一"),
            tool_call("value += 1; print(value)"),
            answer("四十二"),
        ]
    )
    events = []

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path)),
            on_event=lambda k, v: events.append((k, v.get("name"))),
        ) as agent:
            panel = live.Session(agent, Mock())
            assert await panel.run("初始化") == "四十一"
            assert await panel.run("加一") == "四十二"

    asyncio.run(run())
    assert events.count(("tool_call", "computer_use")) == events.count(("tool_result", "computer_use")) == 2
    assert "四十一" in str(server.requests[-1]["messages"])


def test_interruption_waits_for_cleanup_and_suppresses_late_output():
    async def run():
        log = []
        started = asyncio.Event()
        closed = asyncio.Event()

        async def stream(inputs):
            text = inputs["query"]
            log.append(text)
            if text == "旧":
                started.set()
                try:
                    await asyncio.Future()
                except asyncio.CancelledError:
                    await asyncio.sleep(0)
                    log.append("清理")
                    yield SimpleNamespace(type="llm_output", payload={"content": "过期"})
            else:
                yield SimpleNamespace(type="llm_output", payload={"content": "完成"})
                closed.set()

        updates = []
        panel = live.Session(SimpleNamespace(stream=stream), lambda text, busy: updates.append((text, busy)))
        panel.submit("旧")
        await started.wait()
        panel.submit("中间")
        panel.submit("新")
        await asyncio.wait_for(closed.wait(), 2)
        await panel.worker
        await panel.close()
        assert log == ["旧", "清理", "新"]
        assert ("完成", False) in updates
        assert all("过期" not in text for text, _ in updates)

    asyncio.run(run())


def test_complete_arguments_are_not_a_committed_tool_call(model_server, tmp_path):
    import threading

    server = model_server([tool_call("print(42)"), answer("完成")])
    delta = threading.Event()
    release = threading.Event()
    sent = []

    def hold(message):
        if message.get("tool_calls"):
            delta.set()
            release.wait(8)

    def event(kind, data):
        if kind == "tool_call" and data["name"] == "computer_use":
            sent.append(release.is_set())

    server.on_delta = hold

    async def run():
        async with create_agent(server.model(), config=AgentConfig(workspace=str(tmp_path)), on_event=event) as agent:
            task = asyncio.create_task(live.Session(agent, Mock()).run("计算"))
            try:
                assert await asyncio.to_thread(delta.wait, 5)
                await asyncio.sleep(0.25)
                assert not sent
            finally:
                release.set()
            assert await task == "完成"

    asyncio.run(run())
    assert sent == [True]


def test_interruption_rejects_delayed_dispatch_even_if_provider_swallows_cancel():
    from unittest.mock import AsyncMock

    from computer_use_agent.connection import McpConnection

    async def run():
        started = asyncio.Event()
        connection = McpConnection(AgentConfig().mcp_config())
        connection.start = AsyncMock()
        connection._invoke = AsyncMock()

        async def stream(inputs):
            async with connection.activity_turn() as turn:
                started.set()
                try:
                    await asyncio.Future()
                except asyncio.CancelledError:
                    await turn.run(connection.call("computer_use", {"code": "print('late')"}))
                yield SimpleNamespace(type="answer", payload={"output": "过期"})

        session = live.Session(SimpleNamespace(stream=stream), Mock())
        session.submit("旧")
        await started.wait()
        session.submit(None)
        await session.worker
        connection._invoke.assert_not_awaited()

    asyncio.run(run())


def test_scoped_tool_cannot_run_model_code_even_with_desktop_syntax(tmp_path):
    from unittest.mock import AsyncMock

    from computer_use_agent import ComputerUseToolkit
    from computer_use_agent.live.scope import WindowScope

    async def run():
        config = AgentConfig(allow_global_input=False, workspace=str(tmp_path))
        toolkit = ComputerUseToolkit(config, window_scope=WindowScope("Editor", "Document"))
        toolkit.connection.call = AsyncMock()
        assert [t.card.name for t in toolkit.tools] == ["computer_use"]
        for data in [{"code": "print(1)"}, {"clicks": ["not observed"]}, {"clicks": [], "code": "print(1)"}]:
            assert not (await toolkit.call("computer_use", data)).success
        toolkit.connection.call.assert_not_awaited()

    asyncio.run(run())


def test_scoped_tool_reuses_validated_clicks_after_async_refresh(tmp_path):
    from unittest.mock import AsyncMock

    from computer_use_agent import ComputerUseToolkit
    from computer_use_agent.live.scope import WindowScope

    async def run():
        config = AgentConfig(allow_global_input=False, workspace=str(tmp_path))
        async with ComputerUseToolkit(config, window_scope=WindowScope("Editor", "Document")) as toolkit:
            inputs = {"clicks": ["打开"]}

            async def refresh(clicks):
                assert clicks == ["打开"]
                await asyncio.sleep(0)
                inputs.clear()
                return "read()"

            toolkit.window_scope.script = refresh
            result = SimpleNamespace(success=True, data={"mcp_result": {"content": []}})
            toolkit.execute = AsyncMock(return_value=result)
            await toolkit.call("computer_use", inputs)
            toolkit.execute.assert_awaited_once_with("computer_use", {"code": "read()", "title": "操作目标窗口"})

    asyncio.run(run())
