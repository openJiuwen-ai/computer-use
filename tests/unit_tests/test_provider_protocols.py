"""Offline provider regression tests. Never send an image or use an account."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from computer_use_agent.async_agent.common import PROVIDERS, client, pack, resolve_provider
from computer_use_agent.async_agent.wire import Trace, View, completion


def custom(host, model, protocol=None):
    return resolve_provider(base_url="https://" + host, model=model, protocol=protocol)


@pytest.mark.parametrize("path", ["", "/v1/", "/beta", "/chat/completions", "/v1/chat/completions"])
def test_custom_deepseek_matches_preset_body_only(path, monkeypatch):
    spec = resolve_provider("custom", base_url="https://api.deepseek.com" + path, model="deepseek-flash")
    assert spec.name == "custom" and spec.key_env is None
    monkeypatch.setenv("DEEPSEEK_API_KEY", "do-not-inherit")
    assert "authorization" not in client(spec).headers
    for actor in ("fast", "think", "supervisor", "summary"):
        assert completion(spec, actor, []) == completion(PROVIDERS["deepseek"], actor, [])


@pytest.mark.parametrize("host", ["api.deepseek.com.example.net", "relay.invalid/proxy/api.deepseek.com/v1"])
def test_lookalikes_do_not_gain_vendor_extensions(host):
    spec = custom(host, "deepseek-flash")
    assert completion(spec, "think", []) == {"model": "deepseek-flash", "stream": True, "messages": []}


def test_complete_responses_url_is_not_a_chat_base():
    spec = resolve_provider(base_url="https://relay.invalid/custom/responses", model="gpt-5.4")
    assert spec.endpoint == "https://relay.invalid/custom/responses"
    assert spec.protocol == "responses"
    assert completion(spec, "think", []) == {"model": "gpt-5.4", "stream": True, "input": []}


FILE = {"type": "file", "file_id": "file-1"}
INLINE = {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AQ=="}}
AX = {"type": "text", "text": "AX: press West"}
MESSAGES = [
    {"role": "system", "content": "system"},
    {"role": "user", "content": [FILE, AX]},
    {"role": "assistant", "content": "click 2"},
    {"role": "user", "content": [INLINE, AX]},
]


@pytest.mark.parametrize(
    "host,model,protocol,auth,image",
    [
        ("api.anthropic.com", "claude-sonnet-4-6", "anthropic", "x-api-key", {"type": "image", "source": FILE}),
        (
            "generativelanguage.googleapis.com",
            "gemini-2.5-flash",
            "gemini",
            "x-goog-api-key",
            {"fileData": {"mimeType": "image/jpeg", "fileUri": "file-1"}},
        ),
        (
            "api.openai.com/v1/responses",
            "gpt-5.4",
            "responses",
            "authorization",
            {"type": "input_image", "file_id": "file-1"},
        ),
        (
            "ark.cn-beijing.volces.com",
            "doubao-seed-2-0-pro",
            "chat_completions",
            "authorization",
            {"type": "image_url", "image_url": {"file_id": "file-1"}},
        ),
        ("api.deepseek.com", "deepseek-v4-flash", "chat_completions", "authorization", FILE),
    ],
)
def test_native_images_roles_and_endpoint_round_trip(host, model, protocol, auth, image):
    spec = custom(host, model)
    assert spec.protocol == protocol
    assert resolve_provider(base_url=spec.endpoint, model=model) == spec
    headers = client(spec, "test").headers
    assert [h for h in ("x-api-key", "x-goog-api-key", "authorization") if h in headers] == [auth]
    assert headers[auth].endswith("test")
    original = pack(MESSAGES)
    body = completion(spec, "fast", MESSAGES)
    field = {"responses": "input", "gemini": "contents"}.get(protocol, "messages")
    turns = body[field][-3:]
    key = "parts" if protocol == "gemini" else "content"
    assert turns[0][key][0] == image
    assert turns[0][key][-1]["text"] == turns[-1][key][-1]["text"] == AX["text"]
    assert turns[1]["role"] == ("model" if protocol == "gemini" else "assistant")
    assert "click 2" in pack(turns[1]) and "AQ==" in pack(turns[2])
    assert completion(spec, "think", MESSAGES[:2])[field] == body[field][:-2]
    assert pack(MESSAGES) == original


@pytest.mark.parametrize(
    "host,model,path,fast,high",
    [
        ("api.deepseek.com/responses", "deepseek-flash", "reasoning.effort", "none", "high"),
        ("dashscope.aliyuncs.com", "qwen3.5-plus", "enable_thinking", False, True),
        ("dashscope-intl.aliyuncs.com", "qwen4-max", "reasoning_effort", "none", "high"),
        ("api.openai.com", "gpt-5-mini", "reasoning_effort", "minimal", "high"),
        ("api.openai.com/v1", "gpt-5.4", "reasoning_effort", "none", "high"),
        ("api.openai.com/v1/responses", "o3", "reasoning.effort", "low", "high"),
        ("api.anthropic.com", "claude-opus-4-7", "thinking.type", "disabled", "adaptive"),
        ("api.anthropic.com/v1", "claude-sonnet-4-5", "thinking.type", "disabled", "enabled"),
        ("api.anthropic.com/v1", "claude-sonnet-4-20250514", "thinking.type", "disabled", "enabled"),
        ("openrouter.ai", "openai/gpt-5.4", "reasoning.effort", "none", "high"),
        ("openrouter.ai", "anthropic/claude-sonnet-4.6", "reasoning.effort", "none", "high"),
        ("ark.cn-beijing.volces.com/api/v3", "doubao-seed-2-0-pro", "thinking.type", "disabled", "enabled"),
        ("ark.cn-beijing.volces.com/api/v3/responses", "doubao-seed-2-1-lite", "reasoning.effort", "minimal", "high"),
        (
            "generativelanguage.googleapis.com",
            "gemini-2.5-flash",
            "generationConfig.thinkingConfig.thinkingBudget",
            0,
            8192,
        ),
        (
            "generativelanguage.googleapis.com",
            "gemini-2.5-pro",
            "generationConfig.thinkingConfig.thinkingBudget",
            128,
            8192,
        ),
        (
            "generativelanguage.googleapis.com",
            "gemini-3-pro-preview",
            "generationConfig.thinkingConfig.thinkingLevel",
            "LOW",
            "HIGH",
        ),
    ],
)
def test_effort_mapping_uses_actor_and_protocol(host, model, path, fast, high):
    spec = custom(host, model)
    for actor in ("think", "fast", "supervisor", "summary"):
        field = completion(spec, actor, [])
        for key in path.split("."):
            field = field[key]
        assert field == (fast if actor == "fast" else high)


_STREAMS = {
    "api.openai.com/v1/responses": [
        {"type": "response.reasoning_summary_text.delta", "delta": "PRIVATE"},
        {"type": "response.output_text.delta", "delta": "done ok"},
        {
            "type": "response.completed",
            "response": {
                "status": "completed",
                "usage": {
                    "input_tokens": 100,
                    "input_tokens_details": {"cached_tokens": 24},
                    "output_tokens": 12,
                    "output_tokens_details": {"reasoning_tokens": 3},
                },
            },
        },
    ],
    "api.anthropic.com": [
        {
            "type": "message_start",
            "message": {"usage": {"input_tokens": 70, "cache_read_input_tokens": 24, "cache_creation_input_tokens": 6}},
        },
        {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "PRIVATE"}},
        {"type": "content_block_delta", "delta": {"type": "signature_delta", "signature": "PRIVATE"}},
        {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "done ok"}},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 12}},
        {"type": "message_stop"},
    ],
    "generativelanguage.googleapis.com": [
        {"candidates": [{"content": {"parts": [{"thought": True, "text": "PRIVATE"}]}}]},
        {"candidates": [{"content": {"parts": [{"text": "done ok", "thoughtSignature": "PRIVATE"}]}}]},
        {
            "candidates": [{"finishReason": "STOP"}],
            "usageMetadata": {
                "promptTokenCount": 100,
                "cachedContentTokenCount": 24,
                "candidatesTokenCount": 12,
                "thoughtsTokenCount": 3,
            },
        },
    ],
    "openrouter.ai": [
        {"choices": [{"delta": {"reasoning": "PRIVATE"}}]},
        {"choices": [{"delta": {"content": "done ok"}}]},
        {
            "choices": [{"finish_reason": "stop"}],
            "usage": {"prompt_tokens": 100, "prompt_tokens_details": {"cached_tokens": 24}, "completion_tokens": 12},
        },
    ],
}


def _call(spec, handler, files=None):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            trace = Trace(http, spec)
            trace.screen_files = files
            frame = SimpleNamespace(seq=1, observed_ms=0, view=SimpleNamespace(image=SimpleNamespace(jpeg=b"\1")))
            journal = Mock()
            result = await trace.call(journal, View("think", 1, frame, MESSAGES[-1:]))
            assert "PRIVATE" not in pack(trace.log) and "PRIVATE" not in str(journal.mock_calls)
            return result

    return asyncio.run(run())


def _sse(events):
    return httpx.Response(200, content="".join(f"data: {pack(event)}\n\n" for event in events))


@pytest.mark.parametrize("host", _STREAMS)
def test_native_stream_needs_final_marker_and_keeps_reasoning_private(host):
    spec = custom(host, "model")
    meta = _call(spec, lambda _: _sse(_STREAMS[host]))
    assert meta["text"] == "done ok" and meta["reasoning_chunks"] == 1
    assert meta["prompt_tokens"] == 100 and meta["prompt_cache_hit_tokens"] == 24
    assert meta["prompt_cache_miss_tokens"] == 76 and meta["completion_tokens"] == 12
    with pytest.raises(RuntimeError, match="Incomplete"):
        _call(spec, lambda _: _sse(_STREAMS[host][:-1]))
    with pytest.raises(ValueError):
        _call(spec, lambda _: _sse([*_STREAMS[host], {"error": {"message": "private"}}]))


@pytest.mark.parametrize("code", ["invalid_file_id", "not_authorized"])
def test_only_actual_file_rejections_retry_inline_once(code):
    files = Mock()
    files.request.side_effect = lambda trace, view: View(view.actor, 1, view.frame, MESSAGES[1:2])
    sent = []

    def answer(request):
        sent.append(json.loads(request.content))
        if len(sent) == 1:
            return httpx.Response(400, json={"error": {"code": code}})
        return _sse(_STREAMS["openrouter.ai"])

    if code == "invalid_file_id":
        result = _call(PROVIDERS["deepseek"], answer, files)
        assert result["file_rejected"]["code"] == code
        assert result["image_usage"]["current_bytes"] and len(sent) == 2
        assert sent[0]["messages"] == MESSAGES[1:2] and sent[1]["messages"] == MESSAGES[-1:]
        files.reject.assert_called_once()
    else:
        with pytest.raises(RuntimeError, match="HTTP 400"):
            _call(PROVIDERS["deepseek"], answer, files)
        assert len(sent) == 1
        files.reject.assert_not_called()


@pytest.mark.parametrize(
    "host,model,vision",
    [
        ("api.openai.com", "o1-mini", "unsupported"),
        ("api.openai.com", "o3-mini", "unsupported"),
        ("api.deepseek.com", "deepseek-v4-pro", "unsupported"),
        ("ark.cn-beijing.volces.com", "ep-123", "unknown"),
        ("api.anthropic.com/v1/chat/completions", "claude-sonnet-4-6", "supported"),
        ("gateway.invalid/v1", "claude-sonnet-4-6", "unknown"),
    ],
)
def test_unavailable_reasoning_keeps_default(host, model, vision):
    from computer_use_agent.async_agent.providers import capabilities

    spec = custom(host, model)
    assert capabilities(spec)["vision"] == vision
    assert capabilities(spec)["effort"] == "default"
    assert completion(spec, "fast", []) == completion(spec, "think", [])


@pytest.mark.parametrize(
    "event",
    [
        {"type": "response.output_item.added", "item": {"type": "function_call"}},
        {"type": "response.failed"},
        {"type": "response.incomplete"},
    ],
)
def test_responses_tool_and_truncation_reject_partial_commands(event):
    host = "api.openai.com/v1/responses"
    with pytest.raises(ValueError):
        _call(custom(host, "gpt-5.4"), lambda _: _sse([event, *_STREAMS[host]]))


def test_only_dashscope_oss_references_need_the_resolve_header():
    name = "x-dashscope-ossresourceresolve"
    headers = []

    def answer(req):
        headers.append(req.headers.get(name))
        return _sse(_STREAMS["openrouter.ai"])

    part = {"type": "image_url", "image_url": {"url": "oss://test/object"}}
    files = Mock()
    files.request.side_effect = lambda t, v: View(v.actor, 1, v.frame, [{"role": "user", "content": [part, AX]}])
    _call(PROVIDERS["bailian"], answer, files)
    _call(PROVIDERS["bailian"], answer)
    assert headers == ["enable", None]


def test_responses_accepts_optional_status_of_reasoning_items():
    host = "api.openai.com/v1/responses"
    complete = {
        "type": "response.completed",
        "response": {
            "status": "completed",
            "output": [{"type": "reasoning", "status": None}, {"type": "message", "status": "completed"}],
        },
    }
    result = _call(custom(host, "gpt-5.4"), lambda _: _sse([*_STREAMS[host][:-1], complete]))
    assert result["text"] == "done ok"
