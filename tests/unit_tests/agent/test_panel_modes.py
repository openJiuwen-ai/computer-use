# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""One pipe, isolated tasks and permissions, no provider access on a switch."""

import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.cli import live


def test_transcript_classification_is_stateless_text_only():
    from computer_use_agent.voice import classify, decisions

    async def run():
        assert decisions(idle=False) == ("ignore", "progress", "append", "correct", "stop")
        model = SimpleNamespace(invoke=AsyncMock())
        for label in decisions(idle=True):
            model.invoke.return_value = SimpleNamespace(content=label, tool_calls=[])
            assert await classify(model, "听写终稿", idle=True) == label
            kwargs = model.invoke.await_args.kwargs
            assert not kwargs["tools"] and len(kwargs["messages"]) == 2
            assert kwargs["messages"][1] == {"role": "user", "content": "听写终稿"}
        for answer in ["new_task", "append stop", "STOP", None, "stop\nignore"]:
            model.invoke.return_value = SimpleNamespace(content=answer, tool_calls=[])
            with pytest.raises(ValueError):
                await classify(model, "正在说话", idle=False)
        model.invoke.return_value = SimpleNamespace(content="stop", tool_calls=[{}])
        with pytest.raises(ValueError):
            await classify(model, "含糊回复", idle=False)

    asyncio.run(run())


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
        assert args.desktop and args.config is None
        calls.append("config")
        raise ValueError("private-value")

    monkeypatch.setattr(live, "settings_for", missing)

    async def commands():
        assert not calls
        yield frame(action="switch_mode", mode="normal", request="m")
        assert events[-1]["mode"] == "realtime" and events[-1]["text"]

    asyncio.run(live.serve(commands(), lambda b: events.append(json.loads(b))))
    assert calls == ["config"] and "private-value" not in str(events)
