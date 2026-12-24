# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Timings are local tool-start timings, never inferred desktop success."""

import json
from types import SimpleNamespace

import pytest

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
    args = SimpleNamespace(provider="dashscope", interaction_mode="incremental")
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


def test_manual_usage_has_request_sequence_without_stream_events():
    counters = metrics.RealtimeMetrics()
    counters.vision_mode = "pinned"
    counters.frame_sent()
    counters.record(Response(video_tokens=256))
    counters.record(Response())
    rows = counters.summary(completed=True)["vision_requests"]
    assert [(r["decision"], r["new_frame"], r["video_tokens"]) for r in rows] == [(1, True, 256), (2, False, None)]
