# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Use the real DeepAgent loop with loopback responses, never a user desktop."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.session.results import displayed_read

from computer_use_agent import AgentConfig, ComputerUseToolkit, create_agent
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


def test_developer_rail_observes_real_calls_without_an_extra_request(model_server, tmp_path):
    from computer_use_agent.cli.panel_trace import ordinary_trace

    server = model_server([tool_call("print(42)"), answer("四十二")])
    frames = []
    trace, rail = ordinary_trace(frames.append)

    async def run():
        async with create_agent(server.model(), config=AgentConfig(workspace=str(tmp_path)), rails=[rail]) as agent:
            panel = live.Session(agent, Mock(), trace=trace)
            panel.submit("计算")
            await panel.worker

    asyncio.run(run())
    assert len(server.requests) == 2
    assert [(f["kind"], f["round"]) for f in frames] == [
        ("model_start", 1),
        ("output", 1),
        ("call", 1),
        ("tool_start", 1),
        ("result", 1),
        ("model_start", 2),
        ("output", 2),
    ]
    assert 0 <= frames[0]["atMs"] < frames[1]["atMs"] <= frames[3]["atMs"] < frames[4]["atMs"]
    assert frames[4]["atMs"] <= frames[5]["atMs"] < frames[6]["atMs"]
    assert frames[2]["callId"] == frames[3]["callId"] == frames[4]["callId"]
    assert "print(42)" in frames[2]["text"] and "42" in frames[4]["text"]
    assert frames[-1]["text"] == "四十二"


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
        panel = live.Session(
            SimpleNamespace(stream=stream), lambda text, busy, step=False: updates.append((text, busy))
        )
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


def test_panel_marks_the_current_step_apart_from_streamed_text():
    async def run():
        updates = []
        started = asyncio.Event()

        async def stream(_request):
            started.set()
            yield SimpleNamespace(type="llm_output", payload={"content": "正在保存文件"})
            await asyncio.Future()

        panel = live.Session(
            SimpleNamespace(stream=stream),
            lambda text, busy, step=False: updates.append((text, busy, step)),
        )
        panel.submit("保存")
        await started.wait()
        async with asyncio.timeout(2):
            while ("正在保存文件", True, False) not in updates:
                await asyncio.sleep(0)
        panel.event("tool_call", {"arguments": {"title": "查看当前桌面应用"}})
        panel.event("tool_result", {"result": {}})
        await panel.close()
        assert ("正在处理…", True, True) in updates
        assert ("正在保存文件", True, False) in updates
        assert ("查看当前桌面应用", True, True) in updates
        assert ("正在核对操作结果…", True, True) in updates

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


def test_retired_window_scope_cannot_fall_through_to_desktop():
    with pytest.raises(TypeError, match="window_scope"):
        create_agent(Mock(), window_scope=object())
    with pytest.raises(TypeError, match="window_scope"):
        ComputerUseToolkit(window_scope=object())


@pytest.mark.parametrize("text", [None, "  打开腾讯会议  "])
def test_live_entries_start_one_general_agent_without_demo(monkeypatch, text):
    from unittest.mock import AsyncMock, MagicMock

    model, config = object(), AgentConfig(allow_global_input=False)
    build = Mock(return_value=(model, config))
    monkeypatch.setattr(live, "build", build)
    agent = MagicMock()
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = agent
    monkeypatch.setattr("computer_use_agent.ordinary.create_cli_agent", factory)
    panel = MagicMock()
    incoming = MagicMock()
    incoming.__aiter__.return_value = []
    panel.return_value.__aenter__.return_value = incoming, Mock()
    run = AsyncMock(return_value="完成")
    monkeypatch.setattr(live, "_panel_channel", panel)
    monkeypatch.setattr(live.Session, "run", run)
    monkeypatch.setattr(live, "_preload_ordinary_agent", lambda: factory)

    result = asyncio.run(live.launch(SimpleNamespace(text=text), {"model_timeout": 42}))

    extra = {"output_instructions": live._SPEECH, "compact_panel": True} if text is None else {}
    factory.assert_called_once_with(model, config=config, completion_timeout=42, **extra)
    if text is None:
        panel.assert_called_once()
        panel.return_value.__aenter__.assert_awaited_once()
        run.assert_not_awaited()
        assert result is None
    else:
        panel.assert_not_called()
        run.assert_awaited_once_with("打开腾讯会议")
        assert result == "完成"


def test_panel_launch_preloads_the_agent_while_the_window_starts(monkeypatch):
    import threading
    from contextlib import asynccontextmanager
    from unittest.mock import MagicMock

    order = []
    started = threading.Event()
    release = threading.Event()

    def preload():
        order.append("preload-start")
        started.set()
        assert release.wait(2)
        order.append("preload-done")
        return object()

    @asynccontextmanager
    async def panel(**kwargs):
        assert await asyncio.to_thread(started.wait, 2)
        order.append("panel")
        release.set()
        incoming = MagicMock()
        incoming.__aiter__.return_value = []
        yield incoming, Mock()

    async def serve(*args, **kwargs):
        order.append("serve")

    monkeypatch.setattr(live, "_preload_ordinary_agent", preload)
    monkeypatch.setattr(live, "_panel_channel", panel)
    monkeypatch.setattr(live, "serve", serve)
    asyncio.run(live.launch(SimpleNamespace(text=None), {}))
    assert order[:2] == ["preload-start", "panel"]
    assert "serve" in order


@pytest.mark.parametrize("linked, expected", [("15:30", "edits []"), ("16:00", "edits ['15:30']")])
def test_one_general_script_checks_linked_field_before_writing(model_server, tmp_path, linked, expected):
    """A planned local decision costs no second tool call and never replays the first edit."""
    code = f"""
from types import SimpleNamespace
edits = []
class Field:
    def __init__(self, value):
        self.value = value
    def read_text(self):
        return SimpleNamespace(text=self.value, next=None)
    def type_text(self, value, *, replace):
        assert replace
        edits.append(value)
        self.value = value

end = Field({linked!r})
page = end.read_text()
if page.next is None and page.text != '15:30':
    end.type_text('15:30', replace=True)
print('edits', edits, 'final', end.read_text().text)
"""
    server = model_server([tool_call(code), answer("done")])

    async def run():
        config = AgentConfig(workspace=str(tmp_path), continuous_observation=True)
        async with create_agent(server.model(), config=config) as agent:
            await live.Session(agent, Mock()).run("Set the ending time")

    asyncio.run(run())
    assert len(server.requests) == 2
    results = [m["content"] for m in server.requests[-1]["messages"] if m["role"] == "tool"]
    assert len(results) == 1 and expected + " final 15:30" in results[0]


def test_release_only_requests_commands_and_exposes_clarification(model_server, tmp_path, monkeypatch):
    server = model_server([answer("ASK 要打开哪个文件？"), answer("wait 1"), answer("DONE")])
    config = AgentConfig(workspace=str(tmp_path))
    monkeypatch.setattr(live, "build", lambda *_args, **_kwargs: (server.model(), config))
    desktop = Mock()
    desktop.read.side_effect = displayed_read(lambda **kwargs: SimpleNamespace(text="等待后的界面", screenshot=None))
    monkeypatch.setattr("computer_use_agent.ordinary.Computer", Mock(return_value=desktop))
    events = []

    async def run():
        async with live._ordinary({}, events.append) as session:
            session.submit("打开文件")
            await session.worker
            assert events[-1]["text"] == "要打开哪个文件？"
            assert events[-1]["outcome"] == "needs_input"
            await session.receive(
                {
                    "type": "speech",
                    "id": "1",
                    "utterance": "u",
                    "text": "改成计算六乘七",
                    "capture": "a",
                    "seq": 1,
                    "version": 1,
                    "event": "final",
                }
            )
            await session.worker
            assert not events[-1]["busy"] and not events[-1]["text"]
            assert not any("ASK " in e.get("text", "") or "DONE" in e.get("text", "") for e in events)

    asyncio.run(run())
    requests = server.requests
    assert len(requests) == 3 and all(not r.get("tools") for r in requests)
    desktop.read.assert_called_once()
    feedback = str(requests[-1]["messages"][-1]["content"])
    assert "逐项核对" not in feedback and "逐项核对" in str(requests[-1]["messages"][0]["content"])
    assert "等待后的界面" in feedback and "task" in feedback and "改成计算六乘七" in feedback
    for request in requests:
        system = str([m["content"] for m in request["messages"] if m["role"] == "system"])
        assert "ASK " in system and "DONE" in system
        assert "一行纯文本短命令" in system and "不输出工具调用标签、代码" in system
        assert "自动反馈" in system and "read" in system
