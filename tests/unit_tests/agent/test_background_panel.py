# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise panel routing and the original Agent against a loopback model, without desktop input."""

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.cli import config, live
from computer_use_agent.cli.async_session import AsyncModels

from .conftest import answer, tool_call


@pytest.fixture
def models(monkeypatch, isolated_realtime, tmp_path, model_server):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.delenv("COMPUTER_USE_MACOS_PASSIVE_WINDOW", raising=False)
    server = model_server([answer("ASK 是否继续？"), answer("DONE")])
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"model": "test-model", "api_base": server.api_base, "api_key": "private-key"}
    entries = {"lab": entry, "other": dict(entry, model="other-model")}
    path.write_text(json.dumps({"models": entries, "mcp": {"command": "wrong"}, "allow_global_input": True}))
    return AsyncModels(), server


def test_ordinary_agent_is_lazy_scoped_and_resumable_in_the_same_panel(models, monkeypatch):
    from mcp.types import CallToolResult, ImageContent, TextContent

    store, server = models
    server.replies.appendleft(tool_call('app.read(window=w, view="both")'))
    sent, foreground, background = [], [], []
    ordinary = live._ordinary

    @asynccontextmanager
    async def normal(*args, **kwargs):
        async with store.open(*args, **kwargs) as session:
            foreground.append(session)
            yield session

    @asynccontextmanager
    async def record(*args, **kwargs):
        async with ordinary(*args, **kwargs) as session:
            background.append(session)
            yield session

    monkeypatch.setattr(live, "_ordinary", record)
    switch = {"action": "switch_execution", "request": "mode", "executionMode": "background"}

    async def commands():
        assert len(foreground) == 1 and not background
        assert sent[-1]["asyncAgent"]
        assert sent[-1]["executionMode"] == "foreground" and sent[-1]["globalInput"]
        yield switch
        assert sent[-1]["success"]
        assert sent[-1]["executionMode"] == "background" and not sent[-1]["globalInput"]
        (panel,) = background
        toolkit = panel.agent.toolkit
        assert not toolkit.config.allow_global_input and toolkit.config.input_mode == "default"
        assert toolkit.config.continuous_observation and toolkit.config.mcp is None
        assert "--no-allow-global-input" in toolkit.connection.config.args
        assert panel.conversation in toolkit.connection.config.env["COMPUTER_USE_LOG_DIR"]
        toolkit.connection.call = AsyncMock(
            return_value=CallToolResult(
                content=[
                    TextContent(type="text", text="AXButton label=synthetic"),
                    ImageContent(type="image", mimeType="image/png", data="AAAA"),
                ]
            )
        )
        yield {"type": "text", "text": "开始后台"}
        yield dict(switch, executionMode="foreground")
        assert not sent[-1]["success"] and sent[-1]["executionMode"] == "background"
        await asyncio.wait_for(panel.worker, 12)
        toolkit.connection.call.assert_awaited_once()
        assert sent[-1]["id"] == "1" and sent[-1]["text"] == "是否继续？"
        assert sent[-1]["outcome"] == "needs_input" and panel.require_completion
        yield dict(switch, executionMode="foreground")
        assert sent[-1]["success"] and sent[-1]["globalInput"]
        assert panel.conversation != foreground[0].conversation
        assert len(foreground) == 1 and foreground[0].revision == 1
        yield {"action": "new_session", "request": "fresh"}
        generation = sent[-1]["generation"]
        assert len(foreground) == 2 and foreground[0].closed and not panel.closed
        yield dict(switch, generation=generation)
        assert len(background) == 1 and sent[-1]["conversation"] == panel.conversation
        yield {"type": "text", "text": "继续", "generation": generation}
        await asyncio.wait_for(panel.worker, 12)
        assert sent[-1]["text"] == "" and sent[-1]["generation"] == generation
        assert sent[-1]["id"] == "1"
        yield {"action": "switch_model", "modelId": "other", "request": "change", "generation": generation}
        assert sent[-1]["success"] and sent[-1]["executionMode"] == "background"
        assert panel.closed and foreground[-1].closed and len(background) == 2
        assert not background[-1].closed and background[-1].conversation != panel.conversation
        assert not sent[-1]["globalInput"] and sent[-1]["asyncAgent"]

    async def lines():
        async for event in commands():
            yield json.dumps(event).encode() + b"\n"

    asyncio.run(live.serve(lines(), lambda line: sent.append(json.loads(line)), store=store, normal=normal))
    assert all(session.closed for session in [*foreground, *background])
    assert "private-key" not in str(sent)
    steps = [(e["phase"], e["text"]) for e in sent if e.get("phase") in ("acting", "checking")]
    assert steps == [("acting", "Test operation"), ("checking", "正在核对操作结果…")]
    assert "AXButton label=synthetic" in str(server.requests[1]["messages"])
    assert "data:image/png;base64,AAAA" in str(server.requests[1]["messages"])
    assert "ASK 是否继续？" in str(server.requests[-1]["messages"])
    system = server.requests[0]["messages"][0]["content"]
    assert live._COMMANDS in system
    assert "For this background panel" not in system
    tool = next(t["function"] for t in server.requests[0]["tools"] if t["function"]["name"] == "computer_use")
    assert "title" in tool["parameters"]["properties"]
    assert tool["parameters"]["required"] == ["code"]
    folder = background[0].activity.folder
    assert all((folder / f"{turn}.json").is_file() for turn in (1, 2))
    assert json.loads((folder / "1.json").read_text("utf-8"))["mode"] == "background"


def test_background_uses_the_same_endpoint_and_auth_as_foreground():
    from computer_use_agent.cli.background_session import background_settings
    from computer_use_agent.cli.models import SelectionError

    value = {
        "api_base": "https://example.org/gateway/v1/responses",
        "model": "test-model",
        "api_key": "ignore-me",
        "model_client_config": {"auth_mode": "none", "custom_headers": {"X-Route": "private"}},
        "mcp": {"command": "unrelated"},
        "input_mode": "foreground",
    }
    settings = background_settings(value)
    assert settings["protocol"] == "responses" and settings["api_base"] == "https://example.org/gateway/v1"
    assert not settings["api_key"] and settings["model_client_config"] == {"auth_mode": "none"}
    assert settings.get("mcp") is None and settings["input_mode"] == "default"
    for protocol in ("anthropic", "gemini"):
        with pytest.raises(SelectionError, match="后台操作"):
            background_settings(dict(value, protocol=protocol, api_base="https://example.org/"))


def test_background_agent_creation_cannot_enable_global_input_or_custom_mcp(models):
    store, _ = models
    value = dict(
        store.catalog.ordinary("lab"), allow_global_input=True, input_mode="foreground", mcp={"command": "wrong"}
    )

    async def run():
        async with live._ordinary(value, lambda _: None, background=True) as panel:
            toolkit = panel.agent.toolkit
            assert toolkit.config.mcp is None and toolkit.config.input_mode == "default"
            assert not toolkit.config.allow_global_input
            assert toolkit.connection.session is None

    asyncio.run(run())


def test_background_supplements_use_model_boundary_and_stop_prevents_late_output(models):
    from types import SimpleNamespace

    from computer_use_agent.cli.background_session import BackgroundSession
    from computer_use_agent.cli.panel_session import _STOPPED
    from computer_use_agent.connection import turn_updates

    async def run():
        entered, finish = asyncio.Event(), asyncio.Event()
        events, updates = [], []

        async def stream(_request):
            entered.set()
            try:
                await finish.wait()
                updates.append(turn_updates.get().take())
                result = "完成"
            except asyncio.CancelledError:
                result = "已过期"
            yield SimpleNamespace(type="answer", payload={"output": result})

        toolkit = SimpleNamespace(connection=SimpleNamespace(config=SimpleNamespace(env={})))
        agent = SimpleNamespace(toolkit=toolkit, stream=stream)

        def publish(text, busy, step=False):
            events.append({"type": "status", "id": str(panel.revision), "text": text, "busy": busy, "step": step})

        panel = BackgroundSession(
            agent,
            publish,
            settings=models[0].catalog.ordinary("lab"),
            model=None,
            report=events.append,
            stream_text=False,
        )
        panel.set_reasoning({"high": False, "fast": False})
        panel.submit("开始")
        await asyncio.wait_for(entered.wait(), 2)
        first = panel.current
        panel.submit("补充文字")
        phrase = {
            "type": "speech",
            "event": "final",
            "id": "2",
            "capture": "c",
            "utterance": "u",
            "seq": 1,
            "version": 1,
            "text": "语音",
        }
        for _ in range(2):
            await panel.receive(phrase)
        panel.submit("最后一步")
        assert panel.current is first and not first.cancelling()
        finish.set()
        await panel.worker
        (update,) = updates
        assert update.count("语音") == 1 and update.index("补充文字") < update.index("语音") < update.index("最后一步")
        assert events[-1]["id"] == "3" and events[-1]["text"] == "完成"
        entered.clear()
        finish.clear()
        panel.submit("再做一次")
        await asyncio.wait_for(entered.wait(), 2)
        panel.submit(None)
        await panel.worker
        assert events[-1]["id"] == "5" and events[-1]["text"] == _STOPPED
        assert "已过期" not in str(events)
        assert all(event["type"] != "desktop_input" for event in events)
        await panel.close()

    asyncio.run(run())


def test_failed_switch_leaves_foreground_and_log_io_does_not_block_commands(models, monkeypatch):
    store, _ = models
    sent, opened = [], []
    entered, release = asyncio.Event(), asyncio.Event()

    async def logs(op):
        assert op == "stats"
        entered.set()
        await release.wait()

    @asynccontextmanager
    async def normal(*args, **kwargs):
        async with store.open(*args, **kwargs) as session:
            opened.append(session)
            session.activity_logs = logs
            yield session

    def unavailable(*args, **kwargs):
        raise RuntimeError("secret-model-diagnostic")

    async def commands():
        yield {"action": "switch_execution", "request": "back", "executionMode": "background"}
        assert sent[-1]["success"] and not sent[-1]["globalInput"]
        yield {"action": "switch_execution", "request": "front", "executionMode": "foreground"}
        # Changing models closes the standby session, so switching back must create a new one.
        yield {"action": "switch_model", "modelId": "other", "request": "change"}
        assert sent[-1]["success"] and sent[-1]["executionMode"] == "foreground"
        monkeypatch.setattr(live, "_ordinary", unavailable)
        yield {"action": "activity_logs", "op": "stats"}
        await asyncio.wait_for(entered.wait(), 2)
        yield {"action": "frontend_event", "kind": "input", "data": {"source": "keyboard"}}
        assert opened[-1].activity.host[-1]["source"] == "keyboard"
        yield {
            "action": "model_capabilities",
            "request": "cap",
            "model": "local",
            "baseUrl": "https://example.invalid/v1/responses",
        }
        assert sent[-1]["type"] == "model_caps" and sent[-1]["capabilities"]["protocol"] == "responses"
        yield {"action": "switch_execution", "request": "bad", "executionMode": "background"}
        assert not sent[-1]["success"] and sent[-1]["executionMode"] == "foreground"
        assert not opened[-1].closed and len(opened) == 2
        assert "secret-model-diagnostic" not in str(sent)
        release.set()

    async def lines():
        generation = None
        async for event in commands():
            generation = sent[-1].get("generation", generation)
            yield json.dumps(dict(event, generation=generation)).encode() + b"\n"

    async def run():
        async with asyncio.timeout(5):
            await live.serve(lines(), lambda line: sent.append(json.loads(line)), store=store, normal=normal)

    asyncio.run(run())
    assert all(panel.closed for panel in opened)


def test_shared_deep_setting_preserves_both_sessions(models, monkeypatch):
    from computer_use_agent.async_agent.providers import reasoning

    store, _ = models
    panels, sent = {}, []
    ordinary = live._ordinary

    @asynccontextmanager
    async def background(*args, **options):
        async with ordinary(*args, **options) as session:
            panels["background"] = session
            yield session

    @asynccontextmanager
    async def front(*args, **options):
        async with store.open(*args, **options) as session:
            panels["foreground"] = session
            yield session

    monkeypatch.setattr(live, "_ordinary", background)

    def command(action, **fields):
        return json.dumps(dict(action=action, request="test", **fields)).encode() + b"\n"

    async def inputs():
        assert sent[-1]["reasoning"] == {"high": True, "fast": False}
        yield command("switch_execution", executionMode="background")
        model = panels["background"].model
        assert model.model_config.extra_body == {"reasoning_effort": "high"}
        yield command("switch_execution", executionMode="foreground")
        ids = {k: v.conversation for k, v in panels.items()}
        agent = panels["foreground"].agent
        yield command("set_reasoning", stage="high", enabled=False)
        assert sent[-1]["success"]
        assert reasoning(agent._provider, False) == model.model_config.extra_body == {"reasoning_effort": "none"}
        yield command("set_reasoning", stage="fast", enabled=True)
        assert reasoning(agent._provider, True) == {"reasoning_effort": "high"}
        yield command("switch_execution", executionMode="background")
        assert model.model_config.extra_body == {"reasoning_effort": "none"}
        assert {k: v.conversation for k, v in panels.items()} == ids

    asyncio.run(live.serve(inputs(), lambda line: sent.append(json.loads(line)), store=store, normal=front))


def test_background_accepts_missing_title_and_uses_native_step(models):
    from mcp.types import CallToolResult, TextContent

    store, server = models
    call = tool_call("print(1)")
    call["tool_calls"][0]["function"]["arguments"] = json.dumps({"code": "print(1)"})
    server.replies.clear()
    server.replies.extend([call, answer("DONE")])
    events = []

    async def run():
        async with live._ordinary(store.catalog.ordinary("lab"), events.append, background=True) as panel:
            invoke = panel.agent.toolkit.connection.call = AsyncMock(
                return_value=CallToolResult(content=[TextContent(type="text", text="1")])
            )
            panel.submit("运行")
            await asyncio.wait_for(panel.worker, 12)
            invoke.assert_awaited_once()
            assert len(server.requests) == 2

    asyncio.run(run())
    assert [e["text"] for e in events if e.get("step")] == [
        "正在处理…",
        "正在操作…",
        "正在核对操作结果…",
    ]
    assert events[-1]["text"] == "" and not events[-1]["busy"]
