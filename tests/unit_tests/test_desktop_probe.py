"""The explicit desktop probe never observes a user's desktop."""

import asyncio
import base64
import io
import json
from time import time

import httpx
import pytest
from PIL import Image

from computer_use_agent.cli import model_probe
from computer_use_agent.cli.models import SelectionError


def probe(monkeypatch, answer, **settings):
    async def send(self, request):
        await request.aread()
        return answer(request)

    monkeypatch.delenv("CUA_SCREEN_IMAGES", raising=False)
    monkeypatch.delenv("CUA_DEEPSEEK_IMAGES", raising=False)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)
    options = {"api_base": "https://api.deepseek.com/v1", "model": "deepseek-flash", "api_key": "test"}
    return asyncio.run(model_probe.test_connection({**options, **settings}, desktop=True))


def reply(color, finish="stop"):
    row = {"choices": [{"delta": {"content": color}, "finish_reason": finish}]}
    return httpx.Response(200, text=f"data: {json.dumps(row)}\n\ndata: [DONE]\n\n")


@pytest.mark.parametrize("finish,text", [("stop", "private-answer"), (None, "蓝")])
def test_probe_does_not_accept_arbitrary_or_unfinished_output(monkeypatch, finish, text):
    with pytest.raises(SelectionError, match="色块|流式") as caught:
        probe(monkeypatch, lambda req: reply(text, finish), api_base="https://relay.invalid", model="unknown")
    assert "private-answer" not in str(caught.value)


def picture(raw):
    with Image.open(io.BytesIO(raw)) as tile:
        assert tile.format == "JPEG" and tile.width == tile.height
        names = {"100": "红", "010": "绿", "001": "蓝", "110": "黄", "000": "黑", "111": "白"}
        return "".join(
            names["".join("1" if c > 128 else "0" for c in tile.getpixel((x, tile.height // 2)))]
            for x in (tile.width // 4, tile.width * 3 // 4)
        )


@pytest.mark.parametrize("reject", [None, "upload", "reference"])
def test_probe_checks_each_effort_and_cleans_up_its_own_receipt(monkeypatch, reject):
    choices, deleted, files = [], [], []

    def answer(req):
        assert req.headers["authorization"] == "Bearer test"
        if req.method == "DELETE":
            deleted.append(req.url.path)
            return httpx.Response(200, json={"deleted": True})
        if req.url.path == "/files":
            if reject == "upload":
                return httpx.Response(403)
            data = req.content
            start = data.index(b"\xff\xd8")
            end = data.index(b"\xff\xd9") + 2
            raw = data[start:end]
            files.append(picture(raw))
            now = int(time())
            receipt = {
                "id": "file-api-probe",
                "purpose": "user_data",
                "bytes": len(raw),
                "created_at": now,
                "expires_at": now + 3600,
            }
            return httpx.Response(200, json=receipt)
        body = json.loads(req.content)
        parts = body["messages"][0]["content"]
        choices.append(body["thinking"]["type"])
        if b"file-api-probe" in req.content:
            if reject == "reference":
                return httpx.Response(400, json={"error": {"code": "invalid_file_id"}})
            return reply(files[0])
        url = next(p["image_url"]["url"] for p in parts if p["type"] == "image_url")
        expected = picture(base64.b64decode(url.split(",")[1]))
        assert expected not in json.dumps(body, ensure_ascii=False)
        return reply(expected)

    result = probe(monkeypatch, answer)
    assert choices == ["disabled", "enabled"] + (["enabled"] if reject == "reference" else [])
    assert deleted == ([] if reject == "upload" else ["/files/file-api-probe"])
    assert "成功" in result and "快慢" in result
    assert ("内联" in result) if reject else ("文件引用通过" in result)


@pytest.mark.parametrize(
    "protocol,path,header",
    [
        ("responses", "/proxy/v1/responses", "authorization"),
        ("anthropic", "/proxy/v1/messages", "x-api-key"),
        ("gemini", "/proxy/v1/models/vision:streamGenerateContent", "x-goog-api-key"),
    ],
)
def test_explicit_gateway_uses_native_protocol_and_no_extra_request(monkeypatch, protocol, path, header):
    sent = []

    def answer(request):
        sent.append(request)
        assert request.url.path == path and request.headers[header].endswith("test")
        body = json.loads(request.content)
        if protocol == "responses":
            part = body["input"][0]["content"][0]
            expected = picture(base64.b64decode(part["image_url"].split(",")[1]))
            events = [
                {"type": "response.output_text.delta", "delta": expected},
                {"type": "response.completed", "response": {"status": "completed"}},
            ]
        elif protocol == "anthropic":
            assert request.headers["anthropic-version"]
            part = body["messages"][0]["content"][0]
            expected = picture(base64.b64decode(part["source"]["data"]))
            events = [
                {"type": "content_block_delta", "delta": {"type": "text_delta", "text": expected}},
                {"type": "message_delta", "delta": {"stop_reason": "end_turn"}},
                {"type": "message_stop"},
            ]
        else:
            assert request.url.params["alt"] == "sse"
            part = body["contents"][0]["parts"][0]
            expected = picture(base64.b64decode(part["inlineData"]["data"]))
            events = [{"candidates": [{"content": {"parts": [{"text": expected}]}, "finishReason": "STOP"}]}]
        return httpx.Response(200, text="".join(f"data: {json.dumps(event)}\n\n" for event in events))

    result = probe(monkeypatch, answer, api_base="https://relay.invalid/proxy/v1", model="vision", protocol=protocol)
    assert "成功" in result and "默认档位" in result and "内联" in result
    assert len(sent) == 1
