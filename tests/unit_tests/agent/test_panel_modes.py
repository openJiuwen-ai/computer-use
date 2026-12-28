# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""One pipe, isolated tasks and permissions, no provider access on a switch."""

import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from computer_use_agent.cli import live

pytestmark = pytest.mark.usefixtures("isolated_realtime")


def frame(**kw):
    return json.dumps(kw).encode() + b"\n"


def test_roundtrip_switch_blocks_old_input_and_restricted_execution(monkeypatch):
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "fixture")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "private-value")
    calls, events = [], []

    @asynccontextmanager
    async def normal(send):
        session = SimpleNamespace(busy=False, submit=calls.append)
        calls.append("enter")
        yield session
        calls.append("exit")

    async def commands():
        yield frame(action="switch_mode", mode="realtime", request="r")
        switched = events[-1]
        assert switched["mode"] == "realtime" and switched["restricted"] and switched["request"] == "r"
        token = switched["generation"]
        assert calls == ["enter", "exit"]
        yield frame(type="text", text="stale")
        yield frame(action="start", id="a", kind="text", text="click", execute=True, generation=token)
        assert events[-1]["type"] == "error" and events[-1]["id"] == "a"
        yield frame(action="switch_mode", mode="normal", request="n", generation=token)
        assert events[-1]["mode"] == "normal" and events[-1]["request"] == "n"
        current = events[-1]["generation"]
        assert token != current
        yield frame(type="text", text="stale", generation=token)
        yield frame(type="text", text="valid", generation=current)
        yield frame(action="start", kind="text", text="wrong mode", generation=current)

    asyncio.run(live.serve(commands(), lambda b: events.append(json.loads(b)), normal=normal, restricted=True))
    assert calls == ["enter", "exit", "enter", "valid", "exit"]
    assert "private-value" not in str(events)


def test_switch_failures_do_not_close_the_active_mode(monkeypatch):
    monkeypatch.delenv("DASHSCOPE_WORKSPACE_ID", raising=False)
    events = []
    session = SimpleNamespace(busy=True, submit=events.append)

    @asynccontextmanager
    async def normal(send):
        yield session
        events.append("exit")

    async def commands():
        for busy in (True, False):
            session.busy = busy
            yield frame(action="switch_mode", mode="realtime", request="s")
            assert events[-1]["mode"] == "normal" and events[-1]["text"]
            assert "generation" not in events[-1]
        yield frame(type="text", text="still normal")

    asyncio.run(live.serve(commands(), lambda b: events.append(json.loads(b)), normal=normal))
    assert events[-2:] == ["still normal", "exit"]


def test_realtime_launch_loads_ordinary_settings_only_when_requested(monkeypatch):
    calls, events = [], []

    def missing(args):
        assert args.config is None
        calls.append("config")
        raise ValueError("private-value")

    monkeypatch.setattr(live, "settings_for", missing)

    async def commands():
        assert not calls
        yield frame(action="switch_mode", mode="normal", request="m")
        assert events[-1]["mode"] == "realtime" and events[-1]["text"]

    asyncio.run(live.serve(commands(), lambda b: events.append(json.loads(b))))
    assert calls == ["config"] and "private-value" not in str(events)


def test_ordinary_voice_followup_reaches_same_conversation_once_without_control_request(monkeypatch):
    requests, events = [], []
    closed = asyncio.Event()

    class FakeAgent:
        toolkit = SimpleNamespace(on_event=None, config=SimpleNamespace(allow_global_input=False, mcp=None))

        async def stream(self, message):
            requests.append(message)
            yield SimpleNamespace(type="answer", payload={"content": "DONE"})

    @asynccontextmanager
    async def create(model, **kwargs):
        assert not kwargs["config"].allow_global_input
        yield FakeAgent()
        closed.set()

    def build(settings, **kwargs):
        assert not settings["allow_global_input"] and settings["mcp"] is None
        assert settings["input_mode"] == "default"
        return object(), SimpleNamespace(allow_global_input=False, mcp=None)

    monkeypatch.setattr("computer_use_agent.ordinary.create_cli_agent", create)
    monkeypatch.setattr(live, "build", build)
    monkeypatch.setattr(
        live,
        "settings_for",
        lambda _: {"allow_global_input": True, "mcp": {"command": "other"}, "input_mode": "foreground"},
    )

    async def wait_for_answer(count):
        async with asyncio.timeout(2):
            while sum(e.get("busy") is False and e.get("text") == "" for e in events) < count:
                await asyncio.sleep(0)

    async def commands():
        yield frame(action="switch_mode", mode="normal", request="n")
        token = events[-1]["generation"]
        assert "禁止全局" in events[-1]["text"]
        yield frame(type="text", text="打开表单", generation=token)
        await wait_for_answer(1)
        task = events[-1]["id"]
        followup = frame(
            type="speech",
            text="先别提交",
            id=task,
            utterance="phrase",
            generation=token,
            capture="a",
            seq=1,
            version=1,
            event="final",
        )
        yield followup
        yield followup
        yield frame(action="end_listening", id=task, generation=token)
        await wait_for_answer(2)

    asyncio.run(live.serve(commands(), lambda b: events.append(json.loads(b))))
    assert closed.is_set()
    first, second = requests
    assert first["conversation_id"] == second["conversation_id"]
    assert second["query"].count("先别提交") == 1
    assert [e["accepted"] for e in events if e["type"] == "speech"] == [True]


def test_switch_to_external_mcp_reports_server_input_policy():
    config = SimpleNamespace(allow_global_input=False, mcp={"command": "external"})
    active = SimpleNamespace(agent=SimpleNamespace(toolkit=SimpleNamespace(config=config)))
    hint = live._scope_hint(active, "normal", False)
    assert "MCP" in hint and "禁止全局" not in hint


def test_new_session_replaces_ordinary_agent_and_conversation_only_after_ack(monkeypatch):
    requests, events, closed = [], [], []

    class Agent:
        def __init__(self):
            self.toolkit = SimpleNamespace(on_event=None)

        async def stream(self, message):
            requests.append((self, message))
            yield SimpleNamespace(type="answer", payload={"content": "DONE"})

    @asynccontextmanager
    async def create(*args, **kwargs):
        agent = Agent()
        try:
            yield agent
        finally:
            closed.append(agent)

    monkeypatch.setattr("computer_use_agent.ordinary.create_cli_agent", create)
    monkeypatch.setattr(live, "build", lambda *_args, **_kwargs: (object(), object()))

    async def wait_for_answer(count):
        async with asyncio.timeout(2):
            while sum(e.get("busy") is False and e.get("text") == "" for e in events) < count:
                await asyncio.sleep(0)

    async def commands():
        yield frame(type="text", text="第一项")
        yield frame(action="new_session", request="busy")
        assert events[-1]["request"] == "busy" and events[-1]["text"] and "generation" not in events[-1]
        await wait_for_answer(1)
        yield frame(action="new_session", request="fresh")
        assert events[-1]["type"] == "session" and events[-1]["request"] == "fresh"
        token = events[-1]["generation"]
        assert closed == [requests[0][0]]
        yield frame(type="text", text="过期指令")
        yield frame(type="text", text="第二项", generation=token)
        await wait_for_answer(2)

    asyncio.run(live.serve(commands(), lambda b: events.append(json.loads(b)), normal=lambda s: live._ordinary({}, s)))
    assert [item["query"] for _, item in requests] == ["第一项", "第二项"]
    assert len({item["conversation_id"] for _, item in requests}) == 2
    assert len(set(closed)) == 2
