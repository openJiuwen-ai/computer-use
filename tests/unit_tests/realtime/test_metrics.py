# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Timings are local tool-start timings, never inferred desktop success."""

import asyncio
import base64
import hashlib
import json
from contextlib import nullcontext
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from peer import Peer
from PIL import Image

from computer_use_agent.cli import realtime, realtime_ui
from computer_use_agent.cli.realtime_config import profile_from_settings
from computer_use_agent.realtime import Response, diagnostics, metrics
from computer_use_agent.realtime.websocket_session import _completed


def test_time_origins_and_usage(monkeypatch):
    clock = iter([1, 3, 4, 5.5, 6])
    monkeypatch.setattr(metrics, "monotonic", lambda: next(clock))
    counters = metrics.RealtimeMetrics()
    counters.frame_sent(2.75)
    counters.commit_started()
    counters.record(Response(input_tokens=8, output_tokens=5))
    counters.tool_started()
    counters.tool_started()
    counters.record(Response(input_tokens=12, output_tokens=4))
    assert counters.summary(completed=True) == {
        "completed": True,
        "elapsed_ms": 5000,
        "first_tool_ms": 1000,
        "frames_sent": 1,
        "tool_calls": 2,
        "tool_intervals_ms": [1500],
        "frame_ages_ms": [1250, 2750],
        "responses": 2,
        "input_tokens": 20,
        "last_input_tokens": 12,
        "peak_input_tokens": 12,
        "output_tokens": 9,
    }


def test_missing_usage_and_uncertain_execution():
    counters = metrics.RealtimeMetrics()
    counters.record(Response(input_tokens=12, output_tokens=5))
    counters.record(Response(output_tokens=1))
    counters.frame_sent()
    counters.tool_started()
    summary = counters.summary(completed=False)
    assert summary["input_tokens"] is None
    assert summary["output_tokens"] == 6
    assert summary["frame_ages_ms"] == [None]
    assert not summary["completed"]
    assert summary["first_tool_ms"] is None


def test_per_request_usage_is_not_cumulative_context_occupancy():
    counters = metrics.RealtimeMetrics()
    counters.mark("typed")
    counters.record(Response(input_tokens=7000))
    counters.record(Response(input_tokens=3400))
    summary = counters.summary(completed=False)
    assert summary["input_tokens"] == 10400
    assert summary["last_input_tokens"] == 3400
    assert summary["peak_input_tokens"] == 7000
    counters.record(Response())
    summary = counters.summary(completed=False)
    assert summary["last_input_tokens"] is None and summary["peak_input_tokens"] == 7000


def _video(details):
    usage = {"input_tokens": 3000, "input_tokens_details": details}
    return _completed({"status": "completed", "usage": usage}, {})


def test_video_usage_is_a_per_request_measurement_including_zero():
    counters = metrics.RealtimeMetrics()
    for index, n in enumerate((915, 330, 0)):
        counters.record(_video({"video_tokens": n}))
        counters.mark("response_done", decision=index)
        summary = counters.summary(completed=True)
        assert summary["last_video_tokens"] == counters.timeline[-1]["video_tokens"] == n
        assert summary["peak_video_tokens"] == 915
    counters.record(Response())
    counters.mark("response_done", decision=3)
    summary = counters.summary(completed=True)
    assert summary["last_video_tokens"] is None and summary["peak_video_tokens"] == 915
    assert "video_tokens" not in counters.timeline[-1]


@pytest.mark.parametrize("invalid", [-1, True, False, 2.0, 2**53, None, "3", ["PRIVATE"], {}])
def test_invalid_or_absent_video_usage_is_unknown(invalid):
    counters = metrics.RealtimeMetrics()
    for details in (invalid, {"video_tokens": invalid}):
        response = _video(details)
        assert response.video_tokens is None
        counters.record(response)
    assert "peak_video_tokens" not in counters.summary(completed=True)


def test_video_usage_persists_only_the_two_numeric_counters(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    counters = metrics.RealtimeMetrics()
    counters.record(_video({"video_tokens": 400, "private": "PRIVATE"}))
    counters.record(_video({"video_tokens": 280, "secret": "PRIVATE"}))
    args = SimpleNamespace(provider="dashscope")
    diagnostics._record(None, counters, args, outcome="answered")
    (path,) = (tmp_path / "realtime").glob("session-*.jsonl")
    line = path.read_text()
    assert "PRIVATE" not in line and "input_tokens_details" not in line
    record = json.loads(line)
    assert record["last_video_tokens"] == 280 and record["peak_video_tokens"] == 400


def test_visual_requests_distinguish_sent_reference_context_and_missing_usage():
    counters = metrics.RealtimeMetrics()
    counters.vision_mode = "auto"
    counters.frame_sent(source="live")
    counters.mark("response_requested", decision=1, frame=1, has_frame=True, new_frame=True, frame_source="live")
    # Another upload while the model is responding belongs to the next request.
    counters.frame_sent(source="fallback")
    counters.record(Response(video_tokens=500))
    counters.mark("response_done", decision=1)
    counters.mark("response_requested", decision=2, frame=2, has_frame=True, new_frame=True, frame_source="fallback")
    counters.record(Response(video_tokens=0))
    counters.mark("response_done", decision=2)
    counters.mark("response_requested", decision=3, frame=2, has_frame=True, new_frame=False, frame_source="fallback")
    counters.record(Response())
    counters.mark("response_done", decision=3)
    counters.mark("response_requested", decision=4, frame=2, has_frame=False, new_frame=False)
    summary = counters.summary(completed=False)
    assert summary["frames_by_source"] == {"live": 1, "fallback": 1}
    rows = summary["vision_requests"]
    assert [r["frames_sent"] for r in rows] == [1, 2, 2, 2]
    assert [r["new_frame"] for r in rows] == [True, True, False, False]
    assert [r["has_frame"] for r in rows] == [True, True, True, False]
    assert [r["frame_source"] for r in rows] == ["live", "fallback", "fallback", None]
    assert [r["video_tokens"] for r in rows] == [500, 0, None, None]
    assert [r["completed"] for r in rows] == [True, True, True, False]


def test_protocol_usage_has_request_sequence_without_stream_events():
    counters = metrics.RealtimeMetrics()
    counters.vision_mode = "pinned"
    counters.frame_sent()
    counters.record(Response(video_tokens=256))
    counters.record(Response())
    rows = counters.summary(completed=True)["vision_requests"]
    assert [(r["decision"], r["new_frame"], r["video_tokens"]) for r in rows] == [(1, True, 256), (2, False, None)]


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
    peer.complete((name, key, args), usage={"input_tokens_details": {"video_tokens": video_tokens}})


def _desktop(monkeypatch):
    from manual.qwen_realtime import circle

    from computer_use_agent import ComputerUseToolkit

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
    args = realtime_ui.options(request, profile=profile_from_settings({}))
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
    pytest.importorskip("openjiuwen")
    peer = Peer(monkeypatch)
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    asyncio.run(_run(peer, _desktop(monkeypatch)))
    images = [i for i, item in enumerate(peer.outgoing) if "image" in item]
    requests = [i for i, item in enumerate(peer.outgoing) if item["type"] == "response.create"]
    receipt = next(i for i, item in enumerate(peer.outgoing) if item.get("item", {}).get("call_id") == "open")
    assert len(peer.continuations) == 2
    first, continuation, second, zoom, third, fourth = requests
    assert images[0] < first < receipt < continuation < images[1] < second < zoom < images[2] < third < fourth
    for i, size, channel in zip(images, [(512, 384), (512, 384), (256, 192)], [2, 0, 0], strict=True):
        with Image.open(BytesIO(base64.b64decode(peer.outgoing[i]["image"]))) as image:
            assert image.size == size and image.getpixel((image.width // 2, image.height // 2))[channel] > 240

    (log,) = (tmp_path / "realtime").glob("session-*.jsonl")
    text = log.read_text()
    assert "Private" not in text and "Browser" not in text
    row = json.loads(text)
    assert row["receipt_continuations"] == 1 and row["continuations_with_calls"] == 0 and row["responses"] == 5
    assert row["frames_by_source"] == {"live": 1, "fallback": 1, "detail": 1}
    assert row["detail_frames"] == row["tool_image_frames"] == 1
    assert row["capture_failures"] == [
        {"stage": "catalogue", "exception": "TimeoutError", "reason": "timeout", "count": 1}
    ]
    assert row["vision_requests_total"] == 5 and row["requests_with_frame"] == 4
    rows = row["vision_requests"]
    assert [r["decision"] for r in rows] == [1, 2, 3, 4, 5]
    assert all(r["completed"] for r in rows)
    assert [r["has_frame"] for r in rows] == [True, False, True, True, True]
    assert [r["video_tokens"] for r in rows] == [210, None, 420, 489, 489]
    assert [r["frames_sent"] for r in rows] == [1, 1, 2, 3, 3]
    assert [r["new_frame"] for r in rows] == [True, False, True, True, False]
    assert [r["frame_source"] for r in rows] == ["live", None, "fallback", "detail", "fallback"]
