# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The UI never needs a credential or a network call for protocol discovery."""

import pytest

from computer_use_agent.cli import config
from computer_use_agent.cli.async_session import AsyncModels
from computer_use_agent.cli.model_store import inspect_profile
from computer_use_agent.cli.models import SelectionError


def test_first_run_distinguishes_missing_and_empty_config(tmp_path, monkeypatch):
    path = tmp_path / "config.yaml"
    monkeypatch.setattr(config, "config_path", lambda: path)
    store = AsyncModels()
    assert not path.exists()
    path.touch()
    with pytest.raises(SelectionError):
        store.set_reasoning("high", False)
    assert path.read_bytes() == b""
    with pytest.raises(SelectionError):
        AsyncModels()


@pytest.mark.parametrize(("url", "model", "protocol", "vendor"), [
    ("https://api.deepseek.com", "deepseek-flash", "chat_completions", "deepseek"),
    ("https://api.openai.com/v1/responses", "gpt-5.4", "responses", "openai"),
    ("https://api.deepseek.com.evil.invalid/v1", "deepseek-flash", "chat_completions", "custom"),
])
def test_catalog_round_trip(tmp_path, monkeypatch, url, model, protocol, vendor):
    monkeypatch.setattr(config, "config_path", lambda: tmp_path / "profiles.json")
    draft = {"baseUrl": url, "model": model, "protocol": "auto", "apiKey": "do-not-echo"}
    caps = inspect_profile(draft)
    assert caps["vendor"] == vendor and "do-not-echo" not in str(caps)
    store = AsyncModels()
    key = store.save(dict(draft, apiKey=""))
    store.set_default(key)
    reopened = AsyncModels()
    assert reopened.catalog.default == key
    profile = reopened.panel(key)["models"][0]
    assert profile["protocol"] == protocol and profile["capabilities"] == caps
    spec, secret = reopened.connection(reopened.catalog.ordinary(key))
    assert spec.protocol == protocol and not secret
    assert inspect_profile(profile) == caps


@pytest.mark.parametrize(("protocol", "url"), [
    ("anthropic", "https://api.anthropic.com/v1/messages"),
    ("gemini", "https://generativelanguage.googleapis.com/v1beta"),
])
def test_desktop_preserves_but_does_not_select_native_profiles(tmp_path, monkeypatch, protocol, url):
    import json

    path = tmp_path / "profiles.json"
    monkeypatch.setattr(config, "config_path", lambda: path)
    native = {"model": "test", "api_base": url, "protocol": protocol}
    path.write_text(json.dumps({"models": {"native": native}, "default_model": "native"}))
    store = AsyncModels()
    assert not store.catalog
    for mode in (protocol, "auto"):
        with pytest.raises(SelectionError):
            store.preview({"baseUrl": url, "model": "test", "protocol": mode})
    store.save({"baseUrl": "https://example.org/v1", "model": "test", "protocol": "auto"})
    assert json.loads(path.read_text())["models"]["native"] == native


def test_mismatch_not_silently_rewritten():
    with pytest.raises(SelectionError):
        inspect_profile({"baseUrl": "https://gateway.test/v1/responses", "protocol": "anthropic", "model": "m"})


def test_slow_notice_distinguishes_streaming(monkeypatch):
    import asyncio
    from unittest.mock import Mock

    from computer_use_agent.cli import async_session

    async def scenario():
        events = []
        session = async_session.AsyncSession(events.append, "custom", "")
        session.agent = Mock()
        session.worker = asyncio.current_task()
        call = {}
        session.agent.journal.trace.log = {"calls": [call], "events": []}
        session.event("request", call=0)
        await asyncio.sleep(.025)
        assert events[-1]["phase"] == "slowLink"
        call["body_sent"] = 10
        await asyncio.sleep(.025)
        assert events[-1]["phase"] == "slowModel"
        session.event("model_progress", phase="reasoning")
        call["last_delta"] = session.agent.journal.trace.now.return_value = 3200
        await asyncio.sleep(.025)
        assert events[-1]["phase"] == "thinking"
        session.event("receipt")
        session.agent.journal.trace.log["events"].append({"kind": "screen_upload", "error": "TimeoutError"})
        session.event("request", call=0)
        assert events[-1]["uploadSlow"]
        session._stop()
        assert not session.timer

    monkeypatch.setattr(async_session, "_SLOW_SECONDS", .01)
    asyncio.run(scenario())


def test_reasoning_choices_persist_and_reject_unrelated_edits(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    monkeypatch.setattr(config, "config_path", lambda: path)
    store = AsyncModels()
    assert store.panel("")["reasoning"] == {"high": True, "fast": False}
    store.set_reasoning("high", False)
    store.set_reasoning("fast", True)
    assert AsyncModels().panel("")["reasoning"] == {"high": False, "fast": True}
    original = path.read_bytes()
    for stage, value in [("background", True), ("high", 1), ([], False)]:
        with pytest.raises(SelectionError):
            store.set_reasoning(stage, value)
    assert path.read_bytes() == original
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(SelectionError):
        store.set_reasoning("high", True)
    assert path.read_text() == "{}"
    assert not store.reasoning["high"]


@pytest.mark.parametrize(("base", "name", "on", "off"), [
    ("https://api.deepseek.com", "deepseek-flash",
     {"thinking": {"type": "enabled"}, "reasoning_effort": "high"}, {"thinking": {"type": "disabled"}}),
    ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen4-35b-a3b",
     {"reasoning_effort": "high"}, {"reasoning_effort": "none"}),
    ("https://api.openai.com/v1/responses", "gpt-5",
     {"reasoning": {"effort": "high"}}, {"reasoning": {"effort": "minimal"}}),
    ("https://api.openai.com/v1", "o3", {"reasoning_effort": "high"}, {"reasoning_effort": "low"}),
    ("https://gateway.invalid/v1", "deployment", {"reasoning_effort": "high"}, {"reasoning_effort": "none"}),
    ("https://api.openai.com/v1", "gpt-4o", {}, {}),
])
def test_reasoning_switches_map_to_provider_controls(base, name, on, off):
    from dataclasses import replace

    from computer_use_agent.async_agent.providers import reasoning
    from computer_use_agent.cli.background_session import background_settings

    value = {"api_base": base, "model": name, "api_key": "saved",
             "model_request_config": {"temperature": 0.4, "enable_thinking": False}}
    spec, _ = AsyncModels.connection(value)
    default = replace(spec, reasoning_modes=(True, False))
    reversed_modes = replace(spec, reasoning_modes=(False, True))
    assert reasoning(default, False) == reasoning(reversed_modes, True) == on
    assert reasoning(default, True) == reasoning(reversed_modes, False) == off
    options = background_settings(value)["model_request_config"]
    assert options == {"temperature": 0.4, "reasoning": None, "extra_body": on}
