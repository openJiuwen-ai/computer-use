# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the live client without a GPU, network access or real credentials."""

import json
from threading import Event, Timer
from types import SimpleNamespace
from unittest.mock import MagicMock

import anyio
import httpx
import pytest

from computer_use_agent.live import cloud


@pytest.fixture
def endpoint(monkeypatch):
    server = SimpleNamespace(model="qwen4-35b-a3b", posted=[], stream=None)
    monkeypatch.setenv("QWEN_BASE_URL", "http://127.0.0.1:18082/v1/")
    monkeypatch.setenv("QWEN_API_KEY", "local-test")

    def respond(request):
        assert request.url.host == "127.0.0.1"
        assert request.headers["Authorization"] == "Bearer local-test"
        match request.url.path:
            case "/health":
                return httpx.Response(200)
            case "/v1/models":
                return httpx.Response(200, json={"data": [{"id": server.model}]})
            case "/v1/chat/completions":
                server.posted.append(json.loads(request.content))
                return httpx.Response(200, stream=server.stream)
        pytest.fail("Unexpected API path")

    original = httpx.AsyncClient

    def make_client(**kwargs):
        assert not kwargs["trust_env"] and not kwargs["follow_redirects"]
        return original(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(cloud.httpx, "AsyncClient", make_client)
    return server


class Stream(httpx.AsyncByteStream):
    def __init__(self, payload, *, block=False):
        self.payload = payload.encode()
        self.block = block
        self.drained = self.closed = False

    async def __aiter__(self):
        for i in range(0, len(self.payload), 3):
            end = i + 3
            yield self.payload[i:end]
        if self.block:
            with anyio.fail_after(1):
                await anyio.sleep_forever()
        self.drained = True

    async def aclose(self):
        self.closed = True


def test_stream_split_utf8_usage_and_connection_reuse(endpoint):
    endpoint.stream = Stream(
        ": keepalive\n\n"
        'data: {"choices":[{"delta":{"role":"assistant","content":""}}]}\n\n'
        'data: {"choices":[{"delta":{"reasoning_content":"ignore"}}]}\n\n'
        'data: {"choices":[{"delta":{"content":"红"}}]}\r\n\r\n'
        'data: {"choices":[{"delta":{"content":"色"},"finish_reason":"stop"}]}\n\n'
        'data: {"choices":[],"usage":{"prompt_tokens":16,"completion_tokens":2,'
        '"prompt_tokens_details":{"cached_tokens":8}}}\n\n'
        "data: [DONE]\n\n"
    )
    messages = [{"role": "user", "content": "颜色"}]
    stats = {}
    with cloud.Cloud() as client:
        assert client.health_ms() >= 0
        assert list(client.stream(messages, stats, Event(), max_tokens=8)) == ["红", "色"]
    assert client.key == "" and "Authorization" not in client._client.headers
    (request,) = endpoint.posted
    assert request["messages"] == messages and request["max_tokens"] == 8
    assert request["stream"] and request["stream_options"]["include_usage"]
    assert request["chat_template_kwargs"] == {"enable_thinking": False}
    assert stats["prompt_tokens"] == 16 and stats["completion_tokens"] == 2 and stats["cached_tokens"] == 8
    assert 0 <= stats["ttft_ms"] <= stats["total_ms"]
    assert stats["finish_reason"] == "stop" and not stats["cancelled"]
    assert endpoint.stream.closed and endpoint.stream.drained


def test_cancel_while_waiting_for_first_text(endpoint):
    endpoint.stream = Stream('data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n', block=True)
    stats, cancel = {}, Event()
    with cloud.Cloud() as client:
        timer = Timer(0.05, cancel.set)
        timer.start()
        try:
            assert not list(client.stream([], stats, cancel))
        finally:
            timer.cancel()
        assert not list(client.stream([], {}, cancel))
    assert len(endpoint.posted) == 1 and endpoint.stream.closed
    assert stats["cancelled"] and stats["ttft_ms"] is None and stats["prompt_tokens"] is None
    assert stats["total_ms"] < 900


def test_stop_after_one_fragment(endpoint):
    endpoint.stream = Stream('data: {"choices":[{"delta":{"content":"x"}}]}\n\n', block=True)
    stats = {}
    with cloud.Cloud() as client:
        stream = client.stream([], stats, Event())
        assert next(stream) == "x"
        stream.close()
    assert endpoint.stream.closed and stats["cancelled"] and stats["cached_tokens"] is None


@pytest.mark.parametrize("payload", ['data: {"error":{"message":"sensitive"}}\n\n', 'data: {"choices":[]}\n\n'])
def test_error_or_truncated_stream_does_not_report_success_or_replay(endpoint, payload):
    endpoint.stream = Stream(payload)
    stats = {}
    with cloud.Cloud() as client, pytest.raises(RuntimeError) as error:
        list(client.stream([], stats, Event()))
    assert "sensitive" not in str(error.value)
    assert len(endpoint.posted) == 1 and stats["total_ms"] is not None


@pytest.mark.parametrize("url", ["", "http://0.0.0.0/v1", "https://example.org/v1", "http://user@127.0.0.1/v1"])
def test_block_non_loopback_and_embedded_credentials(monkeypatch, endpoint, url):
    monkeypatch.setenv("QWEN_BASE_URL", url)
    with pytest.raises(ValueError, match="loopback"), cloud.Cloud():
        pytest.fail("Endpoint should be rejected")


def test_closed_idle_connection_retries_only_read_once():
    live = cloud.Cloud()
    live._portal = MagicMock()
    live._client = MagicMock()
    response = MagicMock()
    reset = httpx.RemoteProtocolError("Server disconnected without sending a response.")
    live._portal.call.side_effect = [reset, response, reset, reset]
    assert live._get("/v1/models") is response.raise_for_status.return_value
    with pytest.raises(httpx.RemoteProtocolError):
        live._get("/health")
    assert live._portal.call.call_count == 4
    assert not live._client.post.called


def test_one_instruction_uses_new_pixels_before_completion(endpoint):
    """Exercise the real CLI controller, planner and SSE transport with a simulated desktop."""
    import io

    from PIL import Image

    from computer_use_agent.cli.live import execute
    from computer_use_agent.live.frames import Sample
    from computer_use_agent.live.window import Control, Window

    def sample(number, color):
        image = Image.new("RGB", (24, 24), color)
        buf = io.BytesIO()
        image.save(buf, "PNG")
        return Sample(number, float(number), color, buf.getvalue(), image)

    def response(text):
        packet = {"choices": [{"delta": {"content": text}, "finish_reason": "stop"}]}
        return Stream("data: " + json.dumps(packet) + "\n\ndata: [DONE]\n\n")

    app, frames = MagicMock(), MagicMock()
    frames.latest = sample(1, "white")
    frames.current.side_effect = lambda **_: frames.latest
    win = Window(app, frames)
    win.ref, win.offset, win.origin = 3, 30, frames.latest
    win.controls = {"预览": Control("预览", 12, (0, 0, 20, 20), False)}
    win.refresh = lambda: frames.latest

    def render(**kwargs):
        frames.latest = sample(2, "blue")
        endpoint.stream = response("DONE 已预览")
        return SimpleNamespace(status="ok", detail="sent")

    endpoint.stream = response("1\n")
    app.click.side_effect = render
    with cloud.Cloud() as client:
        assert execute(client, win, "预览作品", Event(), lambda _: None) == "已预览"
    app.point.assert_called_once_with((10, 40), window=3)
    app.click.assert_called_once_with(at=app.point.return_value, force_pointer=True, observe=False)
    first, second = endpoint.posted
    assert first["model"] == second["model"] == endpoint.model
    assert first["messages"][1]["content"][1] != second["messages"][1]["content"][1]
