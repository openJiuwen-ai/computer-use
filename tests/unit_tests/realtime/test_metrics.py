# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Timings are local tool-start timings, never inferred desktop success."""

from computer_use_agent.realtime import Response, metrics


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
