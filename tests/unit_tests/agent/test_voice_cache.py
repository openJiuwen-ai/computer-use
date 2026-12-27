# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Use the real ordinary Harness with a local streaming endpoint."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from computer_use_agent import AgentConfig
from computer_use_agent.cli import live
from computer_use_agent.cli.voice_cache import Warmup, supported
from computer_use_agent.connection import turn_updates

from .conftest import answer
from .test_voice_versions import host, speech


def test_missing_fixed_prompt_skips_only_warmup(monkeypatch):
    model = SimpleNamespace(stream=Mock())
    monkeypatch.setattr(live, "build", lambda *a, **k: (model, AgentConfig()))

    @asynccontextmanager
    async def create(*args, **kwargs):
        yield SimpleNamespace(toolkit=SimpleNamespace(on_event=None))

    monkeypatch.setattr("computer_use_agent.ordinary.create_cli_agent", create)

    async def run():
        settings = {"model": "qwen4-35b-a3b", "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1"}
        async with live._ordinary(settings, Mock()) as panel:
            await live._normal_command(panel, {"type": "mic_open", "capture": "a"})
            assert panel.warmup is None
            model.stream.assert_not_called()

    asyncio.run(run())


@pytest.mark.parametrize("dev", [False, True])
def test_warmup_matches_real_wire_prefix(model_server, tmp_path, monkeypatch, dev):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    desktop = Mock()
    monkeypatch.setattr("computer_use_agent.ordinary.Computer", desktop)
    replies = [answer('"已完成"')] if dev else [answer("DONE"), answer("DONE")]
    server = model_server([answer('click["must_not_run"]'), *replies])
    model = server.model()
    monkeypatch.setattr(live, "build", lambda *a, **k: (model, AgentConfig(workspace=str(tmp_path))))
    settings = {
        "model": "qwen4-35b-a3b",
        "protocol": "chat_completions",
        "api_base": "https://test.cn-beijing.maas.aliyuncs.com/v1",
    }
    events = []

    async def run():
        async with live._ordinary(settings, events.append, dev=dev) as panel:
            for _ in range(2):
                await live._normal_command(panel, {"type": "mic_open", "capture": "a"})
            for _ in range(100):
                if server.requests:
                    break
                await asyncio.sleep(0.01)
            assert len(server.requests) == 1 and not panel.busy and not events
            await speech(panel, "final", 1, 1, "私人内容示例，按回车", start=True)
            await asyncio.wait_for(panel.worker, 8)
            assert not panel.unconfirmed

    asyncio.run(run())
    warm, real, *review = server.requests
    assert len(review) == (0 if dev else 1)
    if review:
        assert review[0]["messages"][0] == real["messages"][0]
        assert "逐项核对" in str(review[0]["messages"][-1])
    assert not warm.get("tools") and not real.get("tools")
    fixed = warm["messages"][0]["content"]
    assert fixed[0]["cache_control"] == {"type": "ephemeral"}
    assert fixed[0] == real["messages"][0]["content"][0]
    assert "key{Tab}" not in str(warm)
    assert "key{Tab}" in real["messages"][0]["content"][1]["text"]
    assert "homophones" in fixed[0]["text"] and "typed input" in fixed[0]["text"]
    assert sum(block["text"].count(live._SPEECH) for block in real["messages"][0]["content"]) == 1
    assert warm["max_tokens"] == 1
    assert "私人内容示例" not in str(warm) and "私人内容示例" in str(real)
    assert "must_not_run" not in str(events)
    desktop.assert_not_called()
    markers = [e for e in events if e.get("kind") == "cache"]
    if not dev:
        assert not markers
        return
    assert [e["point"] for e in markers][:2] == ["mic_open", "warm_start"]
    assert markers[0]["offsetMs"] < 0 and "私人内容示例" not in str(markers)
    assert any(e["point"] == "cache_use" for e in markers)


def warm_fixture(stream):
    model = SimpleNamespace(stream=stream)
    card = SimpleNamespace(name="test", description="fixed", input_params={"type": "object"})
    toolkit = SimpleNamespace(tools=[SimpleNamespace(card=card)])
    warm = Warmup(model, toolkit, None, prompt="fixed")
    return warm, model


@pytest.mark.parametrize("outcome", ["ready", "failed", "stop", "hold"])
def test_first_phrase_waits_and_uses_latest_version(outcome):
    async def run():
        release, started = asyncio.Event(), asyncio.Event()

        async def stream(**kwargs):
            started.set()
            await release.wait()
            if outcome == "failed":
                raise ConnectionError("offline")
            yield SimpleNamespace(usage_metadata={"cache_read_tokens": 4096})

        panel, queries = host("DONE")
        panel.warmup, _ = warm_fixture(stream)
        await live._normal_command(panel, {"type": "mic_open", "capture": "a"})
        await started.wait()
        await speech(panel, "update", 1, 1, "打开日历", start=True)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert not queries and panel.busy
        if outcome == "stop":
            await live._normal_command(panel, {"type": "stop"})
            await asyncio.wait_for(panel.worker, 0.5)
            assert not queries and panel.warmup.task.cancelled()
        else:
            if outcome == "hold":
                await speech(panel, "hold", 2, 1)
                release.set()
                await asyncio.wait_for(panel.worker, 0.5)
                assert not queries and panel.busy
            await speech(panel, "final", 3, 2, "打开提醒事项")
            release.set()
            await asyncio.wait_for(panel.worker, 0.5)
            assert len(queries) == 1 and "提醒事项" in queries[0] and "日历" not in queries[0]
        await panel.close()

    asyncio.run(run())


def test_opening_deadline_bounds_first_phrase_wait(monkeypatch):
    async def run():
        async def stream(**kwargs):
            await asyncio.Event().wait()
            yield "unused"

        panel, queries = host("DONE")
        panel.warmup, _ = warm_fixture(stream)
        monkeypatch.setattr("computer_use_agent.cli.voice_cache.WARM_SECONDS", 0.05)
        await live._normal_command(panel, {"type": "mic_open", "capture": "a"})
        await speech(panel, "final", 1, 1, "打开日历", start=True)
        await asyncio.wait_for(panel.worker, 0.5)
        assert len(queries) == 1 and not panel.busy
        await panel.close()

    asyncio.run(run())


@pytest.mark.parametrize("field", ["cache_read_tokens", "cache_creation_input_tokens"])
def test_explicit_cache_reuse_expiry_and_changed_tools(field, monkeypatch):
    now = [100.0]
    monkeypatch.setattr("computer_use_agent.cli.voice_cache.monotonic", lambda: now[0])
    calls = []

    async def stream(**kwargs):
        calls.append(kwargs)
        yield SimpleNamespace(usage_metadata={field: 4096})

    async def run():
        warm, _ = warm_fixture(stream)
        for capture, at in [("a", 100), ("b", 399), ("c", 401)]:
            now[0] = at
            warm.open(capture, False)
            await warm.task
        assert len(calls) == 2
        warm.prefix.toolkit.tools[0].card.description = "new"
        warm.open("d", False)
        await warm.task
        assert len(calls) == 3
        await warm.close()

    asyncio.run(run())


def test_rejected_marker_falls_back_only_before_first_chunk():
    class Rejected(Exception):
        status_code = 400

    async def run(partial):
        calls = []

        async def stream(**kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                if partial:
                    yield "fragment"
                raise Rejected()
            yield "DONE"

        warm, model = warm_fixture(stream)
        warm.prefix.warm_request()
        inputs = turn_updates.set(SimpleNamespace(phrases={("a", "u"): True}))
        messages = [SimpleNamespace(role="system", content="fixed")]
        try:
            result = model.stream(messages=messages, tools=warm.prefix.tools)
            if partial:
                with pytest.raises(Rejected):
                    _ = [chunk async for chunk in result]
                assert len(calls) == 1
            else:
                assert [chunk async for chunk in result] == ["DONE"]
                assert calls[-1]["messages"] is messages and len(calls) == 2
            assert warm.prefix.disabled
        finally:
            turn_updates.reset(inputs)
            await warm.close()

    asyncio.run(run(False))
    asyncio.run(run(True))


def test_unsupported_modes_keep_their_original_requests():
    config = {"model": "qwen4-35b-a3b", "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1"}
    assert supported(config)
    assert not supported({**config, "api_base": "https://another.example/v1"})
    assert not supported({**config, "protocol": "responses"})
    assert not supported({**config, "model": "another"})


def test_bailian_cache_counts_survive_real_sdk_stream_parser():
    from openai.types.chat import ChatCompletionChunk
    from openjiuwen.core.foundation.llm import Model, ModelClientConfig, ModelRequestConfig

    from computer_use_agent.cli.voice_cache import _counts, capture_creation_tokens

    model = Model(
        model_client_config=ModelClientConfig(
            client_provider="OpenAI", api_key="local-test", api_base="http://localhost:1/v1"
        ),
        model_config=ModelRequestConfig(model="test"),
    )
    capture_creation_tokens(model._client)
    details = {"cached_tokens": 2048, "cache_creation_input_tokens": 2952}
    chunk = ChatCompletionChunk(
        id="local",
        object="chat.completion.chunk",
        created=1234,
        model="test",
        choices=[],
        usage={"completion_tokens": 1, "prompt_tokens": 5000, "total_tokens": 5001, "prompt_tokens_details": details},
    )
    assert _counts(model._client._parse_stream_chunk(chunk)) == details


def test_preheat_rate_limit_backs_off_without_blocking_business(monkeypatch):
    class Limited(Exception):
        status_code = 429
        response = SimpleNamespace(headers={"retry-after": "30"})

    now = [100.0]
    monkeypatch.setattr("computer_use_agent.cli.voice_cache.monotonic", lambda: now[0])
    calls = []

    async def stream(**kwargs):
        calls.append(kwargs)
        if "max_tokens" in kwargs:
            raise Limited()
        yield "DONE"

    async def run():
        warm, model = warm_fixture(stream)
        warm.open("busy", True)
        assert warm.task is None
        warm.open("a", False)
        await warm.task
        now[0] += 20
        warm.open("b", False)
        await warm.task
        assert len(calls) == 1
        assert [chunk async for chunk in model.stream(messages=["typed"])] == ["DONE"]
        assert calls[-1] == {"messages": ["typed"]}
        now[0] += 11
        warm.open("c", False)
        await warm.task
        assert len(calls) == 3
        await warm.close()

    asyncio.run(run())


def test_closing_warmup_preserves_a_replaced_client_parser():
    original = SimpleNamespace(_parse_stream_chunk=str)
    replacement = SimpleNamespace(_parse_stream_chunk=int)
    model = SimpleNamespace(stream=object(), _client=original)
    warm = Warmup(model, None, None, prompt="fixed")
    model._client = replacement
    asyncio.run(warm.close())
    assert original._parse_stream_chunk is str
    assert replacement._parse_stream_chunk is int
