# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Route panel commands through the configured model catalog without opening any network or desktop connections."""

import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.cli import live, realtime


def frame(**data):
    return json.dumps(data).encode() + b"\n"


def switch(model_id, generation=None):
    return frame(action="switch_model", request="pick-" + model_id, modelId=model_id, generation=generation)


@pytest.fixture
def panel(tmp_path, monkeypatch):
    for key in ("MODEL_NAME", "OPENAI_MODEL", "MODEL_PROVIDER", "API_BASE", "API_KEY", "OPENAI_BASE_URL"):
        monkeypatch.delenv(key, raising=False)
    for key in ("WORK_KEY", "DASHSCOPE_API_KEY", "OPENAI_API_KEY", "OPENAI_REALTIME_API_KEY"):
        monkeypatch.setenv(key, "secret-" + key)
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "workspace")
    work = {"provider": "openai", "protocol": "chat_completions", "model": "ordinary", "api_key_env": "WORK_KEY"}
    models = {
        "work": dict(work, label="Work"),
        "review": dict(work, model="reviewer", label="Review"),
        "voice": {"provider": "dashscope", "protocol": "realtime", "model": "qwen-voice"},
        "other": {"provider": "openai", "protocol": "realtime", "model": "gpt-realtime"},
    }
    path = tmp_path / "catalog.json"
    settings = {
        "default_model": "work",
        "models": models,
        "allow_global_input": True,
        "input_mode": "foreground",
        "mcp": {"command": "custom"},
    }
    path.write_text(json.dumps(settings), encoding="utf-8")
    events, sessions, requests, starts = [], [], [], []
    finished = asyncio.Queue()
    connect = AsyncMock()
    monkeypatch.setattr("websockets.asyncio.client.connect", connect)

    @asynccontextmanager
    async def ordinary(settings, send):
        config = SimpleNamespace(allow_global_input=False, mcp=None)
        agent = SimpleNamespace(toolkit=SimpleNamespace(config=config))
        session = SimpleNamespace(agent=agent, busy=False, settings=settings, inputs=[])
        session.submit = session.inputs.append
        sessions.append(session)
        yield session

    async def turn(args, *_args, **_kwargs):
        requests.append((args.profile.provider, args.model, args.task))

    monkeypatch.setattr(live, "_ordinary", ordinary)
    monkeypatch.setattr(realtime, "run_turn", turn)

    def receive(data):
        event = json.loads(data)
        events.append(event)
        if event.get("type") == "done":
            finished.put_nowait(event["id"])

    async def wait_done(token):
        assert await asyncio.wait_for(finished.get(), 2) == token

    def run(commands, *options):
        @asynccontextmanager
        async def channel(*, realtime=False):
            starts.append(realtime)
            yield commands(), receive

        monkeypatch.setattr(live, "_panel_channel", channel)
        assert live.main(["--config", str(path), *options]) == 0
        connect.assert_not_called()
        assert "secret-" not in str(events)

    return SimpleNamespace(
        run=run, events=events, sessions=sessions, requests=requests, starts=starts, wait_done=wait_done
    )


def test_panel_switches_models_within_and_across_protocols(panel):
    async def commands():
        yield frame(type="text", text="first")
        yield switch("review")
        review = panel.events[-1]["generation"]
        yield frame(type="text", text="stale")
        yield frame(type="text", text="second", generation=review)
        yield switch("voice", review)
        voice = panel.events[-1]["generation"]
        yield frame(action="start", id="a", kind="text", text="third", generation=voice)
        await panel.wait_done("a")
        yield switch("other", voice)
        other = panel.events[-1]["generation"]
        for generation in (voice, other):
            yield frame(action="start", id="b", kind="text", text="last", generation=generation)
        await panel.wait_done("b")

    panel.run(commands)
    first = panel.events[0]
    assert first["type"] == "status" and first["modelId"] == "work"
    catalog = {entry["id"]: entry for entry in first["models"]}
    assert catalog["work"] == {
        "id": "work",
        "label": "Work",
        "mode": "normal",
        "model": "ordinary",
        "protocol": "chat_completions",
        "baseUrl": "",
        "provider": "openai",
        "region": "",
        "workspaceId": "",
        "hasKey": True,
        "editable": True,
    }
    assert {name: item["mode"] for name, item in catalog.items()} == {
        "work": "normal",
        "review": "normal",
        "voice": "realtime",
        "other": "realtime",
    }
    changes = [event for event in panel.events if event["type"] == "mode"]
    assert [event["modelId"] for event in changes] == ["review", "voice", "other"]
    assert len({event["generation"] for event in changes}) == 3
    assert all(event["models"] == first["models"] for event in changes)
    assert [(s.settings["model"], s.inputs) for s in panel.sessions] == [
        ("ordinary", ["first"]),
        ("reviewer", ["second"]),
    ]
    for session in panel.sessions:
        assert session.settings["allow_global_input"] and session.settings["input_mode"] == "foreground"
        assert session.settings["mcp"] == {"command": "custom"}
    assert panel.requests == [("dashscope", "qwen-voice", "third"), ("openai", "gpt-realtime", "last")]


def test_failed_selections_preserve_the_active_conversation(panel, monkeypatch):
    monkeypatch.delenv("OPENAI_REALTIME_API_KEY")

    async def commands():
        yield switch("review")
        generation = panel.events[-1]["generation"]
        yield frame(type="text", text="before", generation=generation)
        yield switch("unknown", generation)
        yield switch("other", generation)
        panel.sessions[-1].busy = True
        yield switch("voice", generation)
        panel.sessions[-1].busy = False
        yield frame(type="text", text="after", generation=generation)

    panel.run(commands)
    selected, *failures = [event for event in panel.events if event["type"] == "mode"]
    assert [event["request"] for event in failures] == ["pick-unknown", "pick-other", "pick-voice"]
    for event in failures:
        assert event["modelId"] == "review" and event["generation"] == selected["generation"] and event["text"]
    assert len(panel.sessions) == 2 and panel.sessions[-1].inputs == ["before", "after"]


def test_model_id_opens_the_selected_realtime_model_directly(panel, monkeypatch):
    monkeypatch.delenv("WORK_KEY")

    async def commands():
        yield frame(action="start", id="a", kind="text", text="hello")
        await panel.wait_done("a")

    panel.run(commands, "--model-id", "voice")
    first = panel.events[0]
    assert first["type"] == "config" and first["configured"] and first["modelId"] == "voice"
    assert first["models"] and panel.starts == [True] and not panel.sessions
    assert panel.requests == [("dashscope", "qwen-voice", "hello")]


def test_new_session_ignores_model_overrides_and_preserves_previous_session_on_failure(panel, monkeypatch):
    async def commands():
        yield switch("review")
        current = panel.events[-1]["generation"]
        yield frame(type="text", text="before", generation=current)
        monkeypatch.delenv("WORK_KEY")
        yield frame(action="new_session", request="failed", generation=current)
        assert panel.events[-1]["generation"] == current and panel.events[-1]["text"]
        yield frame(type="text", text="retained", generation=current)
        monkeypatch.setenv("WORK_KEY", "secret-WORK_KEY")
        yield frame(action="new_session", request="fresh", modelId="voice", generation=current)
        fresh = panel.events[-1]["generation"]
        assert fresh != current
        yield frame(type="text", text="stale", generation=current)
        yield frame(type="text", text="after", generation=fresh)

    panel.run(commands)
    assert [(s.settings["model"], s.inputs) for s in panel.sessions] == [
        ("ordinary", []),
        ("reviewer", ["before", "retained"]),
        ("reviewer", ["after"]),
    ]


def test_early_legacy_switch_is_acknowledged_before_the_menu_is_ready(panel):
    async def commands():
        yield frame(action="switch_mode", mode="realtime", request="early")
        yield frame(type="text", text="still on work")

    panel.run(commands)
    reply = panel.events[-1]
    assert reply["type"] == "mode" and reply["request"] == "early"
    assert reply["mode"] == "normal" and reply["modelId"] == "work"
    assert "generation" not in reply and panel.sessions[0].inputs == ["still on work"]


@pytest.mark.parametrize("options", [("--realtime",), ("--model-id", "voice")])
def test_realtime_start_cannot_enable_global_input_or_external_mcp_on_switch(panel, options):
    async def commands():
        yield switch("work")

    panel.run(commands, *options)
    assert panel.starts == [True] and panel.events[-1]["modelId"] == "work"
    settings = panel.sessions[0].settings
    assert not settings["allow_global_input"] and settings["input_mode"] == "default" and settings["mcp"] is None
