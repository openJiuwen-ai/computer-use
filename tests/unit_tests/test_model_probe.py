# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the model settings probe at its HTTP boundary."""

import asyncio
import base64
import io
import json
from unittest.mock import AsyncMock

import httpx
import pytest
from PIL import Image

from computer_use_agent.cli import model_probe
from computer_use_agent.cli.models import SelectionError


@pytest.fixture
def probe(monkeypatch):
    sent = []

    def exercise(response, **overrides):
        async def send(self, request):
            sent.append(request)
            if isinstance(response, Exception):
                raise response
            return response

        monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)
        settings = {"api_base": "http://127.0.0.1:8080/custom/v1/", "model": "vision", "api_key": "private-key"}
        return asyncio.run(model_probe.test_connection({**settings, **overrides}))

    return exercise, sent


@pytest.mark.parametrize("protocol", ["chat_completions", "responses"])
def test_probe_streams_synthetic_image_and_text(probe, protocol):
    exercise, sent = probe
    responses = protocol == "responses"
    event = (
        {"type": "response.output_text.delta", "delta": "private-answer"}
        if responses
        else {"choices": [{"delta": {"content": "private-answer"}}]}
    )
    reply = f": keepalive\r\n\r\nevent: message\r\ndata: {json.dumps(event)}\r\n\r\n"
    result = exercise(httpx.Response(200, text=reply), protocol=protocol, unrelated="private-setting")
    assert "成功" in result and "private" not in result
    (request,) = sent
    assert request.url.path == ("/custom/v1/responses" if responses else "/custom/v1/chat/completions")
    assert request.method == "POST" and request.headers["authorization"] == "Bearer private-key"
    assert b"private" not in request.content
    body = json.loads(request.content)
    assert body["stream"] is True and body["model"] == "vision"
    (message,) = body["input" if responses else "messages"]
    text, image = message["content"]
    assert message["role"] == "user" and text["text"]
    assert text["type"] == ("input_text" if responses else "text")
    assert image["type"] == ("input_image" if responses else "image_url")
    url = image["image_url"] if responses else image["image_url"]["url"]
    with Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))) as tile:
        assert tile.width == tile.height and tile.width >= 32
        assert len(tile.getcolors()) == 1


def test_probe_without_key_omits_authorization(probe, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated")
    exercise, sent = probe
    reply = 'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n'
    exercise(httpx.Response(200, text=reply), api_key="")
    assert "Authorization" not in sent[0].headers


@pytest.mark.parametrize("protocol", ["chat_completions", "responses"])
@pytest.mark.parametrize("auth_mode", ["none", "custom_headers", "api_key"])
def test_probe_uses_same_authentication_as_the_agent(monkeypatch, tmp_path, protocol, auth_mode):
    from computer_use_agent.cli.config import build

    pytest.importorskip("openjiuwen")
    requests = []

    async def send(self, request):
        requests.append(request)
        if protocol == "responses":
            data = (
                'data: {"type":"response.output_text.delta","delta":"ok"}\n\n'
                'data: {"type":"response.completed","response":{"status":"completed"}}\n\n'
            )
        else:
            data = (
                'data: {"id":"r","model":"demo","choices":[{"index":0,"finish_reason":"stop",'
                '"delta":{"role":"assistant","content":"ok"}}]}\n\ndata: [DONE]\n\n'
            )
        return httpx.Response(200, text=data, headers={"content-type": "text/event-stream"})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)
    settings = {
        "api_base": "http://127.0.0.1:8080/v1",
        "model": "demo",
        "protocol": protocol,
        "api_key": "fixture" if auth_mode == "api_key" else "",
        "model_client_config": {
            "auth_mode": auth_mode,
            "custom_headers": {"X-Route": "test", "Authorization": "untrusted"},
        },
    }

    async def run():
        model, _ = build(settings, workspace=tmp_path)
        chunks = [chunk.content async for chunk in model.stream([{"role": "user", "content": "hello"}])]
        assert "".join(chunks) == "ok"
        await model_probe.test_connection(settings)

    asyncio.run(run())
    agent, probe = requests
    assert probe.headers.get("authorization") == agent.headers.get("authorization")
    assert probe.headers.get("x-route") == agent.headers.get("x-route") == "test"


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(307, headers={"location": "https://example.invalid/"}), "重定向"),
        (httpx.Response(401, text="private-key"), "API Key"),
        (httpx.Response(404), "地址"),
        (httpx.Response(422), "图片"),
        (httpx.Response(429), "限流"),
        (httpx.ConnectError("private-key"), "连接"),
        (httpx.ReadTimeout("private-key"), "超时"),
        (httpx.Response(200, text='{"choices":[{"message":{"content":"ok"}}]}'), "流式"),
        (httpx.Response(200, text='data: {"choices":[{"delta":{"content":"  "}}]}\n\ndata: [DONE]\n'), "流式"),
        (httpx.Response(200, text='data: {"error":{"message":"private-key"}}\n\n'), "模型"),
        (httpx.Response(200, text="data: private-key\n\n"), "协议"),
    ],
)
def test_probe_reports_safe_errors_and_never_replays(probe, response, message):
    exercise, sent = probe
    with pytest.raises(SelectionError, match=message) as caught:
        exercise(response)
    assert "private-key" not in str(caught.value)
    assert len(sent) == 1


def test_probe_limits_unterminated_stream(probe):
    class Oversized(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"x" * 1_000_000
            pytest.fail("The probe continued reading after the size limit")

    exercise, _ = probe
    with pytest.raises(SelectionError, match="过长"):
        exercise(httpx.Response(200, stream=Oversized()))


def test_probe_waits_for_output_across_split_chunks(probe):
    class Split(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\ndat'
            yield b'a: {"choices":[{"delta":{"content":"ok"}}]}\n\n'
            pytest.fail("The probe should close at the first output")

    exercise, _ = probe
    assert "成功" in exercise(httpx.Response(200, stream=Split()))


def test_probe_deadline_includes_keepalives(probe, monkeypatch):
    class Idle(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(100):
                await asyncio.sleep(0.01)
                yield b": heartbeat\n\n"

    monkeypatch.setattr(model_probe, "_TIMEOUT", 0.06)
    exercise, _ = probe
    with pytest.raises(SelectionError, match="超时"):
        exercise(httpx.Response(200, stream=Idle()))


@pytest.fixture
def realtime(monkeypatch):
    socket = AsyncMock()
    connect = AsyncMock(return_value=socket)
    monkeypatch.setattr("websockets.asyncio.client.connect", connect)
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "private-key")

    def run():
        settings = {"protocol": "realtime", "provider": "openai", "model": "voice"}
        return asyncio.run(model_probe.test_connection(settings))

    return run, socket, connect


def test_realtime_only_updates_session_then_disconnects(realtime):
    run, socket, connect = realtime
    socket.recv.side_effect = ['{"type":"session.created"}', '{"type":"session.updated"}']
    assert "成功" in run()
    assert connect.await_args.kwargs["additional_headers"]["Authorization"] == "Bearer private-key"
    assert socket.recv.await_count == 2
    socket.send.assert_awaited_once()
    assert json.loads(socket.send.await_args.args[0])["type"] == "session.update"
    socket.close.assert_awaited_once()


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (TimeoutError("private-key"), "超时"),
        ('{"type":"error","error":{"code":"invalid_api_key","message":"private-key"}}', "API Key"),
        ("private-key", "实时"),
    ],
)
def test_realtime_requires_session_acknowledgement(realtime, reply, message):
    run, socket, _ = realtime
    socket.recv.side_effect = ['{"type":"session.created"}', reply]
    with pytest.raises(SelectionError, match=message) as error:
        run()
    socket.close.assert_awaited_once()
    assert "private-key" not in str(error.value)


def test_realtime_handshake_rejected(realtime):
    from websockets.exceptions import InvalidStatus

    run, socket, connect = realtime
    connect.side_effect = InvalidStatus(httpx.Response(403, text="private-key"))
    with pytest.raises(SelectionError, match="API Key") as error:
        run()
    assert "private-key" not in str(error.value)
    socket.send.assert_not_awaited()
