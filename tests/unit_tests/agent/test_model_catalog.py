# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline checks for one model catalogue shared by the panel and both CLIs."""

import json
from pathlib import Path

import pytest

from computer_use_agent.cli import config, realtime


@pytest.fixture
def catalog(tmp_path, monkeypatch, isolated_realtime):
    path = tmp_path / "models.json"
    monkeypatch.setenv("MODEL_NAME", "ambient-model")
    monkeypatch.setenv("OPENAI_API_KEY", "ambient-key")
    monkeypatch.setenv("API_BASE", "https://unrelated.invalid/v1")
    monkeypatch.setenv("ACCOUNT_KEY", "selected-key")
    models = {
        "voice": {"protocol": "realtime", "provider": "openai", "model": "voice-model"},
        "chat": {
            "provider": "openai",
            "protocol": "chat_completions",
            "api_key_env": "ACCOUNT_KEY",
            "model": "ordinary-realtime",
        },
        "vision": {"protocol": "responses", "model": "image-model", "api_key_env": "ACCOUNT_KEY"},
    }
    path.write_text(json.dumps({"default_model": "voice", "models": models, "allow_global_input": False}))
    return path


def test_cli_selects_first_matching_protocol_and_isolates_credentials(catalog):
    settings = config.load(catalog)
    assert settings["model"] == "ordinary-realtime" and settings["api_key"] == "selected-key"
    assert not settings["allow_global_input"] and "api_base" not in settings
    assert "models" not in settings and "api_key_env" not in settings
    args = realtime.parse_args(["--config", str(catalog), "--task", "hello"])
    assert (args.provider, args.model) == ("openai", "voice-model")
    with pytest.raises(ValueError):
        config.load(catalog, model_id="voice")
    with pytest.raises(SystemExit):
        realtime.parse_args(["--config", str(catalog), "--model-id", "chat", "--task", "hello"])


@pytest.mark.parametrize(("key", "protocol"), [("chat", "chat_completions"), ("vision", "responses")])
def test_ordinary_protocol_is_forwarded_to_the_native_client(catalog, tmp_path, key, protocol):
    settings = config.load(catalog, model_id=key)
    settings["api_base"] = "https://example.invalid/v1"
    model, agent = config.build(settings, workspace=tmp_path)
    assert model.model_client_config.api_mode == protocol
    assert not agent.allow_global_input


def test_single_protocol_and_legacy_files_coexist(catalog, monkeypatch):
    path = config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    legacy = path.with_name("realtime.json")
    legacy.write_text('{"model":"previous"}')
    path.write_text('{"model":"old"}')
    assert config.load()["model"] == "ambient-model"
    assert realtime.parse_args(["--task", "hello"]).model == "previous"
    path.write_text('{"protocol":"realtime","model":"direct"}')
    assert realtime.parse_args(["--task", "hello"]).model == "direct"
    path.write_bytes(catalog.read_bytes())
    assert config.load()["model"] == "ordinary-realtime"
    assert realtime.parse_args(["--task", "hello"]).model == "voice-model"
    assert realtime.parse_args(["--realtime-config", str(legacy), "--task", "hello"]).model == "previous"


@pytest.mark.parametrize(
    "bad",
    [
        {"models": {}},
        {"model": "work", "protocol": "realtypo"},
        {"models": {"x": {"model": "work", "allow_global_input": True}}},
        {"models": {"x": {"model": "work"}}, "default_model": "missing"},
        {"model": "work", "protocol": "chat_completions", "api_key_env": "MISSING_ACCOUNT_TOKEN"},
    ],
)
def test_invalid_selection_never_uses_the_ambient_model(catalog, bad):
    catalog.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        config.load(catalog)


def test_text_entry_selects_an_ordinary_model_even_when_default_is_realtime(catalog, monkeypatch):
    from unittest.mock import AsyncMock

    from computer_use_agent.cli import live

    launch = AsyncMock(return_value=None)
    monkeypatch.setattr(live, "launch", launch)
    args = ["--config", str(catalog), "--text", "hello"]
    assert live.main(args) == 0
    assert launch.await_args.args[0].model_id == "chat"
    with pytest.raises(SystemExit):
        live.main([*args, "--model-id", "voice"])
    launch.assert_awaited_once()


@pytest.mark.parametrize("name", ["models.yaml", "models.json"])
def test_documented_models_switch_without_network_or_desktop_input(tmp_path, monkeypatch, isolated_realtime, name):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from computer_use_agent.cli import live

    path = Path(__file__).resolve().parents[3] / "docs/examples" / name
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("DASHSCOPE_API_KEY", "fixture")
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "fixture")
    connect = AsyncMock()
    monkeypatch.setattr("websockets.asyncio.client.connect", connect)
    events = []

    async def commands():
        yield b'{"action":"switch_model","modelId":"voice"}\n'
        current = events[-1]["generation"]
        event = {"action": "switch_model", "modelId": "work", "generation": current}
        yield json.dumps(event).encode() + b"\n"

    @asynccontextmanager
    async def channel(*, realtime):
        assert not realtime
        yield commands(), lambda data: events.append(json.loads(data))

    @asynccontextmanager
    async def create(model, *, config, **kwargs):
        assert not config.allow_global_input
        yield SimpleNamespace(toolkit=SimpleNamespace(config=config, on_event=None))

    monkeypatch.setattr("computer_use_agent.create_agent", create)
    monkeypatch.setattr(live, "_panel_channel", channel)
    assert live.main(["--config", str(path)]) == 0
    initial, voice, work = events
    assert initial["modelId"] == work["modelId"] == "work"
    assert voice["mode"] == "realtime" and voice["modelId"] == "voice" and voice["configured"]
    assert work["mode"] == "normal"
    args = realtime.parse_args(["--config", str(path), "--task", "hello"])
    assert args.mode == "observe" and not args.allow_global_input and args.model in voice["profile"]
    connect.assert_not_called()


def test_yaml_catalog_precedence_and_dedicated_realtime_credentials(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("JIUWEN_CUA_REALTIME_CONFIG", raising=False)
    monkeypatch.setenv("ACCOUNT_KEY", "selected-key")
    monkeypatch.setenv("OPENAI_API_KEY", "ambient-key")
    home = tmp_path / ".computer-use" / "agent"
    home.mkdir(parents=True)
    old = home / "config.json"
    old.write_text('{"protocol":"realtime","model":"json-voice"}')
    legacy = home / "realtime.json"
    legacy.write_text('{"model":"legacy-voice"}')
    assert realtime.parse_args(["--task", "hi"]).model == "json-voice"
    current = home / "config.yaml"
    current.write_text("model: ordinary\n")
    assert realtime.parse_args(["--task", "hi"]).model == "legacy-voice"
    current.write_text(
        "default_model: work\nmodels:\n"
        "  work: {model: chat, api_key_env: ACCOUNT_KEY}\n"
        "  voice: {protocol: realtime, provider: openai, model: yaml-voice}\n"
    )
    assert config.load()["api_key"] == "selected-key"
    assert realtime.parse_args(["--task", "hi"]).model == "yaml-voice"
    assert realtime.parse_args(["--task", "hi", "--config", str(old)]).model == "json-voice"
    monkeypatch.setenv("JIUWEN_CUA_REALTIME_CONFIG", str(legacy))
    assert realtime.parse_args(["--task", "hi"]).model == "legacy-voice"
    selected = realtime.parse_args(["--task", "hi", "--model-id", "voice"])
    assert (selected.provider, selected.model) == ("openai", "yaml-voice")
    assert realtime.parse_args(["--task", "hi", "--config", str(current)]).model == "yaml-voice"
