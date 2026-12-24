# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check each visual diagnostic against the actual Qwen requests on a simulated desktop."""

import asyncio
import base64
import hashlib
import json
from contextlib import nullcontext
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

from manual.qwen_realtime import circle
from PIL import Image
from test_incremental import Peer

from computer_use_agent import ComputerUseToolkit
from computer_use_agent.cli import realtime, realtime_ui
from computer_use_agent.cli.realtime_config import profile_from_settings


def _receipt(pixels):
    from openjiuwen.core.foundation.tool.schema import ToolOutput

    image = {
        "type": "image",
        "mimeType": "image/jpeg",
        "data": base64.b64encode(pixels).decode(),
        "_meta": {"computer-use": {"imageId": "1.1"}},
    }
    metadata = {
        "observedWindow": {"app": "Browser", "title": "Private tab", "appId": 2, "windowRef": 5},
        "observedImage": {"index": 0, "imageId": "1.1", "sha256": hashlib.sha256(pixels).hexdigest()},
    }
    raw = {"content": [image], "_meta": {"computer-use": metadata}}
    return ToolOutput(success=True, data={"content": "OK", "mcp_result": raw})


def _complete(peer, name, key, args, video_tokens):
    call = {"type": "function_call", "name": name, "call_id": key, "arguments": json.dumps(args)}
    usage = {"input_tokens_details": {"video_tokens": video_tokens}}
    peer.reply("response.done", response={"status": "completed", "output": [call], "usage": usage})


def _desktop(monkeypatch):
    first = SimpleNamespace(app_id=9, window_ref=8, title="Private draft")
    desktop = Mock()

    def catalogue(*, app_name):
        if app_name == "Browser":
            raise TimeoutError("Private tab")
        assert app_name == "Editor"
        return SimpleNamespace(windows=[first], stop_reasons=())

    desktop.list_windows.side_effect = catalogue
    desktop.app.return_value.read.return_value.screenshot = circle("blue")
    monkeypatch.setattr("computer_use.Computer", lambda **_: nullcontext(desktop))

    async def call(self, name, inputs, *, before_dispatch):
        assert name == "computer_use" and before_dispatch()
        return _receipt(circle("red"))

    monkeypatch.setattr(ComputerUseToolkit, "call", call)
    request = {
        "kind": "text",
        "text": "检查目标窗口",
        "execute": True,
        "autoWindow": True,
        "frontApp": "Editor",
        "frontTitle": first.title,
    }
    args = realtime_ui.options(request, profile=profile_from_settings({"interaction_mode": "incremental"}))
    args.fps = 0.1  # Only the initial and post-tool samples are due during this test.
    return args


async def _run(peer, args):
    metrics = realtime.RealtimeMetrics()
    async with asyncio.timeout(8), asyncio.TaskGroup() as group:
        group.create_task(realtime.run_turn(args, metrics))
        await peer.requests.get()
        _complete(peer, "computer_use", "open", {"code": "read()"}, 210)
        await peer.requests.get()
        assert "inspect_region" in peer.visible_tools()
        _complete(peer, "inspect_region", "zoom", {"box": [250, 250, 750, 750]}, 420)
        await peer.requests.get()
        assert peer.outputs()["zoom"]["success"]
        _complete(peer, "inspect_region", "invalid", {"box": [0, 0, 0, 0]}, 489)
        await peer.requests.get()
        assert not peer.outputs()["invalid"]["success"]
        _complete(
            peer, "finish_task", "done", {"status": "completed", "message": "完成", "evidence": "FRAME: 红色"}, 489
        )
    assert peer.connect.await_count == 1 and metrics.outcome == "completed"


def test_first_frame_receipt_fallback_and_detail_match_the_wire(monkeypatch, tmp_path):
    peer = Peer(monkeypatch)
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    asyncio.run(_run(peer, _desktop(monkeypatch)))
    images = [i for i, item in enumerate(peer.outgoing) if "image" in item]
    requests = [i for i, item in enumerate(peer.outgoing) if item["type"] == "response.create"]
    receipt = next(i for i, item in enumerate(peer.outgoing) if item.get("item", {}).get("call_id") == "open")
    assert images[0] < requests[0] < receipt < images[1] < requests[1] < images[2] < requests[2] < requests[3]
    for i, size, channel in zip(images, [(512, 384), (512, 384), (256, 192)], [2, 0, 0], strict=True):
        with Image.open(BytesIO(base64.b64decode(peer.outgoing[i]["image"]))) as image:
            assert image.size == size and image.getpixel((image.width // 2, image.height // 2))[channel] > 240

    (log,) = (tmp_path / "realtime").glob("session-*.jsonl")
    text = log.read_text()
    assert "Private" not in text and "Browser" not in text
    row = json.loads(text)
    assert row["frames_by_source"] == {"live": 1, "fallback": 1, "detail": 1}
    assert row["detail_frames"] == row["tool_image_frames"] == 1
    assert row["capture_failures"] == [
        {"stage": "catalogue", "exception": "TimeoutError", "reason": "timeout", "count": 1}
    ]
    assert row["vision_requests_total"] == row["requests_with_frame"] == 4
    rows = row["vision_requests"]
    assert [r["decision"] for r in rows] == [1, 2, 3, 4]
    assert all(r["completed"] and r["has_frame"] for r in rows)
    assert [r["video_tokens"] for r in rows] == [210, 420, 489, 489]
    assert [r["frames_sent"] for r in rows] == [1, 2, 3, 3]
    assert [r["new_frame"] for r in rows] == [True, True, True, False]
    assert [r["frame_source"] for r in rows] == ["live", "fallback", "detail", "fallback"]
