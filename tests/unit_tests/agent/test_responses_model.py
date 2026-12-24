# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Check what reaches the Responses transport without a live provider."""

import asyncio
import json

import httpx
import pytest
from openjiuwen.core.foundation.llm import ModelClientConfig
from openjiuwen.core.foundation.llm.schema.message import ToolMessage, UserMessage

from computer_use_agent.cli.config import build

pytestmark = pytest.mark.skipif(
    "api_mode" not in ModelClientConfig.model_fields, reason="Requires native Responses API"
)


@pytest.fixture
def requests(monkeypatch):
    sent = []

    async def send(self, request, **kwargs):
        assert request.url.path == "/v1/responses"
        sent.append(json.loads(request.content))
        events = [
            {"type": "response.output_text.delta", "delta": "ok"},
            {"type": "response.completed", "response": {"status": "completed"}},
        ]
        data = "".join(f"data: {json.dumps(event)}\n\n" for event in events)
        return httpx.Response(200, text=data, headers={"content-type": "text/event-stream"}, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    return sent


@pytest.fixture
def model(tmp_path):
    settings = {
        "protocol": "responses",
        "provider": "openai",
        "api_base": "https://example.invalid/v1",
        "api_key": "fixture",
        "model": "demo",
    }
    return build(settings, workspace=tmp_path)[0]


@pytest.mark.parametrize("streaming", [False, True])
def test_responses_preserves_tool_receipt_and_interleaved_desktop_frames(model, requests, streaming):
    first, second = "data:image/png;base64,AA==", "data:image/png;base64,AQ=="
    frame = UserMessage(
        content=[
            {"type": "text", "text": "Before"},
            {"type": "image_url", "image_url": {"url": first, "detail": "low"}},
            {"type": "text", "text": "After"},
            {"type": "image_url", "image_url": {"url": second}},
        ]
    )
    messages = [
        {"role": "system", "content": "Inspect"},
        {"role": "user", "content": "Compare"},
        {
            "role": "assistant",
            "tool_calls": [{"id": "call_1", "response_item_id": "fc_1", "name": "computer_use", "arguments": "{}"}],
        },
        ToolMessage(tool_call_id="call_1", content="Done"),
        frame,
    ]
    options = {
        "tools": [{"type": "function", "name": "computer_use", "parameters": {"type": "object"}}],
        "extra_body": {"metadata": {"tag": "test"}},
    }

    async def run():
        if streaming:
            return "".join([chunk.content async for chunk in model.stream(messages, **options)])
        return (await model.invoke(messages=messages, **options)).content

    assert asyncio.run(run()) == "ok"
    (body,) = requests
    assert body["instructions"] == "Inspect"
    assert body["metadata"] == {"tag": "test"}
    assert body["tools"][0]["name"] == "computer_use"
    goal, call, receipt, observation = body["input"]
    assert goal["content"] == [{"type": "input_text", "text": "Compare"}]
    assert call["type"] == "function_call" and call["id"] == "fc_1" and call["call_id"] == "call_1"
    assert receipt == {"type": "function_call_output", "call_id": "call_1", "output": "Done"}
    assert observation["content"] == [
        {"type": "input_text", "text": "Before"},
        {"type": "input_image", "image_url": first, "detail": "low"},
        {"type": "input_text", "text": "After"},
        {"type": "input_image", "image_url": second},
    ]
    assert frame.content[1]["type"] == "image_url"
    assert "input" not in options["extra_body"]


def test_text_only_uses_native_conversion(model, requests):
    assert asyncio.run(model.invoke("hello")).content == "ok"
    assert requests[0]["input"] == [{"role": "user", "content": [{"type": "input_text", "text": "hello"}]}]


def test_explicit_responses_input_is_preserved(model, requests):
    messages = [
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}}]}
    ]
    asyncio.run(model.invoke(messages, extra_body={"input": "summary only"}))
    assert requests[0]["input"] == "summary only"
