# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The UI never needs a credential or a network call for protocol discovery."""

import pytest

from computer_use_agent.cli import config
from computer_use_agent.cli.async_session import AsyncModels
from computer_use_agent.cli.model_store import inspect_profile
from computer_use_agent.cli.models import SelectionError


@pytest.mark.parametrize(("url", "model", "protocol", "vendor"), [
    ("https://api.anthropic.com", "claude-sonnet-4-5", "anthropic", "anthropic"),
    ("https://generativelanguage.googleapis.com", "gemini-2.5-flash", "gemini", "gemini"),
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
