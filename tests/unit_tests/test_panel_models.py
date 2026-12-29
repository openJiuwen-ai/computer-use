# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the actual panel command loop with isolated configuration and an offline agent."""

import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from computer_use_agent.cli import config, live

_real_ordinary = live._ordinary


def command(action, generation=None, **fields):
    return json.dumps(dict(action=action, generation=generation, request=action, **fields)).encode() + b"\n"


def draft(model, **fields):
    return {
        "modelId": "",
        "label": model.title(),
        "baseUrl": "http://127.0.0.1:8181/v1",
        "model": model,
        "protocol": "chat_completions",
        "apiKey": "",
        "clearKey": True,
        **fields,
    }


@pytest.fixture
def panel(tmp_path, monkeypatch):
    for name in (
        "QWEN_BASE_URL",
        "MODEL_NAME",
        "OPENAI_MODEL",
        "MODEL_PROVIDER",
        "API_BASE",
        "OPENAI_BASE_URL",
        "API_KEY",
        "OPENAI_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    path = tmp_path / "config.yaml"
    monkeypatch.setattr(config, "config_path", lambda: path)
    monkeypatch.setattr(live, "_preload_ordinary_agent", lambda: None)
    events, sessions = [], []

    @asynccontextmanager
    async def ordinary(settings, send, **kwargs):
        if settings["model"] == "broken":
            raise RuntimeError("private upstream diagnostic")
        agent = SimpleNamespace(toolkit=SimpleNamespace(config=SimpleNamespace(mcp=None, allow_global_input=False)))
        session = SimpleNamespace(agent=agent, busy=False, settings=settings, inputs=[], closed=False)
        session.submit = session.inputs.append
        sessions.append(session)
        try:
            yield session
        finally:
            session.closed = True

    def run(commands, *args):
        @asynccontextmanager
        async def channel(**kwargs):
            yield commands(), lambda line: events.append(json.loads(line))

        monkeypatch.setattr(live, "_panel_channel", channel)
        assert live.main(list(args)) == 0

    monkeypatch.setattr(live, "_ordinary", ordinary)
    return SimpleNamespace(run=run, events=events, sessions=sessions, path=path)


def test_empty_panel_saves_first_model_and_reuses_it_after_restart(panel):
    async def first():
        setup = panel.events[-1]
        assert setup["manageModels"] and not setup["configured"] and setup["models"] == []
        assert not panel.sessions and not panel.path.exists()
        yield command("save_model", **draft("first"))
        reply = panel.events[-1]
        assert reply["type"] == "mode" and reply["success"] and reply["configured"]
        assert reply["defaultModel"] == reply["modelId"] == reply["models"][0]["id"]
        assert reply["models"][0]["baseUrl"] == draft("first")["baseUrl"]
        yield command("submit", reply["generation"], type="text", text="hello")

    async def again():
        assert panel.events[-1]["models"][0]["model"] == "first"
        assert panel.events[-1].get("configured", True)
        yield command("new_session")

    panel.run(first, "--legacy")
    assert panel.sessions[0].inputs == ["hello"]
    assert config.load()["model"] == "first"
    panel.run(again, "--dev")
    assert panel.sessions[-1].settings["model"] == "first"


def test_manage_models_preserves_the_session_until_activation_succeeds(panel):
    panel.path.write_text("model: first\napi_base: http://localhost:8181/v1\nallow_global_input: false\n")

    async def commands():
        initial = panel.events[-1]
        first = initial["modelId"]
        assert initial["manageModels"]
        yield command("save_model", **draft("broken"))
        assert not panel.events[-1]["success"] and "private" not in str(panel.events)
        assert config.load()["model"] == "first" and not panel.sessions[0].closed
        panel.sessions[0].busy = True
        yield command("save_model", **draft("busy"))
        assert not panel.events[-1]["success"] and len(panel.sessions) == 1
        panel.sessions[0].busy = False
        yield command("save_model", **draft("second", protocol="responses"))
        reply = panel.events[-1]
        assert reply["success"] and panel.sessions[0].closed
        second, gen = reply["modelId"], reply["generation"]
        assert panel.sessions[-1].settings["protocol"] == "responses"
        assert not panel.sessions[-1].settings["allow_global_input"]
        yield command("default_model", gen, modelId=second)
        assert panel.events[-1]["defaultModel"] == second
        assert config.load()["model"] == "second"
        yield command("delete_model", gen, modelId=second)
        assert not panel.events[-1]["success"]
        yield command("save_model", gen, **draft("edited", modelId=second))
        assert panel.events[-1]["modelId"] == second and config.load()["model"] == "edited"
        current = panel.events[-1]["generation"]
        yield command("delete_model", gen, modelId=first)
        assert panel.events[-1]["generation"] == current and len(config.read()["models"]) == 2
        yield command("delete_model", current, modelId=first)
        assert panel.events[-1]["success"] and len(panel.events[-1]["models"]) == 1
        assert not panel.sessions[-1].closed
        yield command("submit", current, type="text", text="after")

    panel.run(commands)
    assert panel.sessions[-1].inputs == ["after"]
    assert len(config.read()["models"]) == 1


def test_missing_environment_key_can_be_repaired_from_the_window(panel):
    panel.path.write_text("models:\n  work:\n    model: old\n    api_key_env: UNSET_UNIT_TEST_MODEL_KEY\n")

    async def commands():
        assert not panel.events[-1]["configured"] and panel.events[-1]["configError"]
        assert not panel.sessions
        yield command("save_model", **draft("repaired", modelId="work"))
        assert panel.events[-1]["success"]

    panel.run(commands)
    assert config.load()["model"] == "repaired"


def test_empty_text_entry_stays_noninteractive(panel):
    assert live.main(["--text", "hello"]) == 1
    assert not panel.path.exists()


def test_invalid_client_configuration_opens_the_editor(panel, monkeypatch):
    pytest.importorskip("openjiuwen")
    panel.path.write_text("model: missing-key\napi_base: https://example.org/v1\n")
    monkeypatch.setattr(live, "_ordinary", _real_ordinary)

    async def commands():
        status = panel.events[-1]
        assert status["manageModels"] and not status["configured"]
        assert "API Key" in status["configError"] and "example.org" not in status["configError"]
        yield command(
            "save_model",
            **draft("live", protocol="realtime", provider="openai", baseUrl="ws://localhost:8080/realtime"),
        )
        assert panel.events[-1]["success"]

    panel.run(commands)


def test_managed_panel_enables_input_while_agent_loads(panel, monkeypatch):
    from threading import Event

    panel.path.write_text("model: first\nallow_global_input: false\n")
    started = Event()
    monkeypatch.setattr(live, "_preload_ordinary_agent", started.set)

    async def commands():
        assert started.is_set()
        assert panel.events[0]["text"] == "请输入或听写指令"
        assert not panel.events[0]["globalInput"]
        yield command("submit", type="text", text="hello")

    panel.run(commands)
    assert panel.sessions[0].inputs == ["hello"]


def test_first_realtime_model_respects_existing_input_scope(panel):
    panel.path.write_text('model: ""\nallow_global_input: true\n')

    async def commands():
        yield command(
            "save_model",
            **draft("live", protocol="realtime", provider="openai", baseUrl="ws://localhost:8080/realtime"),
        )
        assert panel.events[-1]["globalInput"]

    panel.run(commands)


def test_realtime_launch_opens_a_repairable_profile_without_credentials(panel, monkeypatch):
    for name in ("JIUWEN_CUA_REALTIME_CONFIG", "DASHSCOPE_API_KEY", "DASHSCOPE_WORKSPACE_ID"):
        monkeypatch.delenv(name, raising=False)

    async def commands():
        status = panel.events[-1]
        assert status["type"] == "config" and not status["configured"] and status["manageModels"]
        assert status["models"][0]["protocol"] == "realtime"
        yield command(
            "save_model",
            **draft(
                "live",
                modelId=status["modelId"],
                protocol="realtime",
                provider="openai",
                baseUrl="ws://localhost:8080/realtime",
            ),
        )
        assert panel.events[-1]["success"]

    panel.run(commands, "--realtime")
    assert config.read()["models"]["realtime"]["model"] == "live"


def test_flat_model_exposes_configured_realtime_profile(panel, monkeypatch):
    monkeypatch.delenv("JIUWEN_CUA_REALTIME_CONFIG", raising=False)
    panel.path.write_text("model: first\n")
    panel.path.with_name("realtime.json").write_text('{"provider":"openai","model":"voice"}')

    async def commands():
        status = panel.events[-1]
        assert [item["model"] for item in status["models"]] == ["first", "voice"]
        yield command("default_model", modelId="realtime")
        assert panel.events[-1]["success"]

    panel.run(commands)
    assert config.read()["models"]["realtime"]["provider"] == "openai"


def test_realtime_can_be_first_and_edited_without_connecting(panel):
    async def commands():
        fields = draft("live", protocol="realtime", provider="openai", baseUrl="ws://localhost:8080/realtime")
        yield command("save_model", **fields)
        reply = panel.events[-1]
        assert reply["success"] and reply["mode"] == "realtime" and reply["models"][0]["label"] == "Live"
        assert not reply["globalInput"]
        fields.update(modelId=reply["modelId"], model="changed", label="Alias")
        yield command("save_model", reply["generation"], **fields)
        edited = panel.events[-1]
        assert edited["profile"].endswith("changed") and edited["models"][0]["label"] == "Alias"
        yield command("save_model", edited["generation"], **draft("other"))
        ordinary = panel.events[-1]
        assert ordinary["mode"] == "normal" and ordinary["success"]
        yield command("switch_model", ordinary["generation"], modelId=reply["modelId"])
        assert panel.events[-1]["profile"].endswith("changed")

    panel.run(commands, "--legacy")
    assert len(panel.sessions) == 1
