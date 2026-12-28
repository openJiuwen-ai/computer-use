# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the real CLI and panel failure boundaries, without any network or media capture."""

import asyncio
import json
import os
from unittest.mock import AsyncMock

import pytest
from peer import Peer
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosedError, InvalidStatus
from websockets.frames import Close
from websockets.http11 import Response as HTTPResponse

from computer_use_agent.cli import realtime, realtime_ui
from computer_use_agent.realtime import diagnostics
from computer_use_agent.realtime.session import Response

PRIVATE = "sensitive_marker"


@pytest.fixture
def connect(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "fixture")
    monkeypatch.setenv("DASHSCOPE_API_KEY", PRIVATE)

    def make(last):
        peer = Peer(monkeypatch)
        monkeypatch.setenv("DASHSCOPE_API_KEY", PRIVATE)
        peer.on_request = lambda: peer.incoming.put_nowait(last)

    return make


def single_record(tmp_path, output):
    (path,) = (tmp_path / "realtime").glob("*.jsonl")
    content = path.read_text(encoding="utf-8")
    # Windows st_mode does not represent the access control list.
    if os.name == "posix":
        assert not path.stat().st_mode & 0o077
        assert not path.parent.stat().st_mode & 0o077
    assert PRIVATE not in output + content and str(tmp_path) not in output + content
    record = json.loads(content)
    assert record["id"] in output and record["id"] in path.name
    return record


def panel_error(*, dev=True):
    events = []

    async def run():
        bridge = realtime_ui.Stream(events.append)
        bridge.dev = dev
        await bridge.receive({"action": "start", "id": "a", "kind": "text", "text": PRIVATE})
        await bridge.job

    asyncio.run(run())
    assert events[-1]["type"] == "error"
    return events[-1]["text"]


@pytest.mark.parametrize("kind", ["error", "response.failed", "response.done"])
@pytest.mark.usefixtures("panel_protocol")
def test_panel_service_failure_has_one_safe_reference(connect, kind, tmp_path):
    service = {"code": "context_length_exceeded", "message": PRIVATE}
    response = {"status": "failed", "status_details": {"error": service}}
    event = {"error": service} if kind == "error" else {"response": response}
    connect(json.dumps({"type": kind, **event}))
    message = panel_error()
    record = single_record(tmp_path, message)
    assert record["provider_code"] == "context_length_exceeded"
    assert record["event"] == kind
    assert record["provider"] == "dashscope"
    assert "上下文" in message


@pytest.mark.usefixtures("panel_protocol")
def test_release_error_omits_reference_but_retains_diagnostic(connect, tmp_path):
    connect(json.dumps({"type": "error", "error": {"code": "context_length_exceeded", "message": PRIVATE}}))
    message = panel_error(dev=False)
    (path,) = (tmp_path / "realtime").glob("*.jsonl")
    record = json.loads(path.read_text())
    assert "上下文" in message and record["id"] not in message
    assert record["id"] in path.name and PRIVATE not in message + path.read_text()


def test_cli_closed_transport_redacts_reason(connect, tmp_path, capsys):
    connect(ConnectionClosedError(Close(1009, PRIVATE), None))
    assert realtime.cli(["--task", PRIVATE]) == 1
    message = capsys.readouterr().err
    record = single_record(tmp_path, message)
    assert "1009" in message
    assert record["websocket_code"] == 1009 and record["stage"] == "receive"


@pytest.mark.usefixtures("panel_protocol")
def test_panel_handshake_rejection(monkeypatch, connect, tmp_path):
    error = InvalidStatus(HTTPResponse(401, PRIVATE, Headers({"Authorization": PRIVATE})))
    monkeypatch.setattr("websockets.asyncio.client.connect", AsyncMock(side_effect=error))
    message = panel_error()
    record = single_record(tmp_path, message)
    assert "401" in message
    assert record["stage"] == "connect" and record["http_status"] == 401


def test_incremental_reader_failure(connect, tmp_path, capsys):
    connect(json.dumps({"type": "error", "code": "InvalidParameter", "message": PRIVATE}))
    assert realtime.cli(["--task", PRIVATE]) == 1
    record = single_record(tmp_path, capsys.readouterr().err)
    assert "interaction_mode" not in record
    assert record["provider_code"] == "InvalidParameter"


def test_untrusted_error_code_not_stored(connect, tmp_path, capsys):
    connect(json.dumps({"type": "error", "error": {"code": PRIVATE, "message": PRIVATE}}))
    assert realtime.cli(["--task", PRIVATE]) == 1
    assert single_record(tmp_path, capsys.readouterr().err)["provider_code"] == "unknown"


@pytest.mark.usefixtures("panel_protocol")
def test_partial_tool_call_logged_without_arguments(connect, tmp_path):
    item = {"type": "function_call", "status": "incomplete", "arguments": PRIVATE}
    connect(json.dumps({"type": "response.done", "response": {"status": "completed", "output": [item]}}))
    record = single_record(tmp_path, panel_error())
    assert record["reason"] == "incomplete_call" and record["tool_calls"] == 0


def test_direct_turn_keeps_counts_not_dynamic_data(connect, tmp_path):
    failure = type(PRIVATE, (RuntimeError,), {})
    connect(failure(PRIVATE))
    args = realtime.parse_args(["--task", PRIVATE])
    metrics = realtime.RealtimeMetrics()
    metrics.record(Response(input_tokens=25, output_tokens=2))
    metrics.frame_sent()
    metrics.tool_started()
    metrics.tool_result(PRIVATE, PRIVATE)
    metrics.tool_image_frames += 1
    metrics.mark("tool_returned", code=PRIVATE)
    with pytest.raises(failure):
        asyncio.run(realtime.run_turn(args, metrics))
    record = single_record(tmp_path, metrics.diagnostic_id)
    assert record["exception"] == "RuntimeError" and record["stage"] == "receive"
    assert record["tool_calls"] == record["frames_sent"] == record["responses"] == 1
    assert record["input_tokens"] == 25 and record["last_event"] == "response_requested"
    assert record["tool_sent_chars"] == len(PRIVATE)
    assert record["tool_sent_bytes"] == len(PRIVATE) and record["tool_image_frames"] == 1


def test_recording_error_does_not_hide_original_exception(connect, tmp_path):
    (tmp_path / "realtime").touch()
    connect(ValueError(PRIVATE))
    args = realtime.parse_args(["--task", PRIVATE])
    metrics = realtime.RealtimeMetrics()
    with pytest.raises(ValueError, match=PRIVATE):
        asyncio.run(realtime.run_turn(args, metrics))
    assert not getattr(metrics, "diagnostic_id", None)


def test_retention_applies_only_to_owned_files(connect, tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "_KEEP", 2)
    logs = tmp_path / "realtime"
    logs.mkdir()
    other = logs / "failure-someone-else.jsonl"
    other.touch()
    ids = []
    for _ in range(3):
        connect(RuntimeError(PRIVATE))
        metrics = realtime.RealtimeMetrics()
        with pytest.raises(RuntimeError, match=PRIVATE):
            asyncio.run(realtime.run_turn(realtime.parse_args(["--task", PRIVATE]), metrics))
        ids.append(metrics.diagnostic_id)
    assert other.exists()
    assert sorted(json.loads(path.read_text())["id"] for path in logs.glob("*.jsonl") if path != other) == sorted(
        ids[1:]
    )


def test_user_stop_is_not_an_error(connect, tmp_path):
    connect(realtime.UserStopped())
    with pytest.raises(realtime.UserStopped):
        asyncio.run(realtime.run_turn(realtime.parse_args(["--task", PRIVATE]), realtime.RealtimeMetrics()))
    assert not (tmp_path / "realtime").exists()


def test_capture_failure_has_safe_reason_and_targeted_panel_message(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    args = SimpleNamespace(provider="dashscope")
    metrics = realtime.RealtimeMetrics()
    error = RuntimeError("The selected window did not provide a screenshot")

    async def capture():
        async with diagnostics.failure_record(args, metrics):
            raise error

    with pytest.raises(RuntimeError):
        asyncio.run(capture())
    record = single_record(tmp_path, metrics.diagnostic_id)
    assert record["reason"] == "missing_window_image"
    assert "画面" in realtime_ui.failure(error)


@pytest.mark.usefixtures("panel_protocol")
def test_connect_reset_keeps_category_without_private_endpoint(monkeypatch, connect, tmp_path):
    error = ConnectionResetError(54, PRIVATE)
    monkeypatch.setattr("websockets.asyncio.client.connect", AsyncMock(side_effect=error))
    record = single_record(tmp_path, panel_error())
    assert record["stage"] == "connect" and record["exception"] == "ConnectionResetError"
    assert record["errno"] == 54


@pytest.mark.parametrize("failure", [False, True])
def test_bounded_frame_diagnostics_redact_capture_errors_and_do_not_drop_zero_usage(tmp_path, monkeypatch, failure):
    from types import SimpleNamespace

    from computer_use import ComputerUseError

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    args = SimpleNamespace(provider="dashscope")
    metrics = realtime.RealtimeMetrics()
    metrics.vision_mode = "auto"
    metrics.vision_status("capturing", PRIVATE)
    custom = type(PRIVATE, (RuntimeError,), {})
    metrics.capture_failed(PRIVATE, custom(PRIVATE))
    metrics.capture_failed("pin", "no_foreground_window")
    metrics.capture_failed("fallback", TimeoutError(PRIVATE))
    sdk = ComputerUseError({"code": "permission_required", "detail": PRIVATE, "target": PRIVATE, "effect": "none"})
    for _ in range(9):
        metrics.capture_failed("read", sdk)
    metrics.frame_sent(source="live")
    for i in range(1, 72):
        metrics.mark("response_requested", decision=i, has_frame=True, new_frame=i == 1, frame_source="live")
        metrics.record(Response(video_tokens=0 if i == 71 else 513))
        metrics.mark("response_done", decision=i, private=PRIVATE)
    metrics.frame_sent(source=PRIVATE)
    metrics.mark("response_requested", decision=72, frame_source=PRIVATE, has_frame=False, new_frame=True)
    diagnostics._record(
        RuntimeError(PRIVATE) if failure else None, metrics, args, outcome="error" if failure else "ended"
    )
    row = single_record(tmp_path, metrics.diagnostic_id)
    assert row["requests_with_frame"] == 71 and row["frames_sent"] == 2
    assert row["vision_requests_total"] == 72
    assert [r["decision"] for r in row["vision_requests"]] == list(range(9, 73))
    assert row["vision_requests"][-1]["video_tokens"] is None
    assert row["vision_requests"][-2]["video_tokens"] == 0
    assert row["frames_by_source"] == {"live": 1, "unknown": 1}
    assert row["last_vision_error"] == "permission_required"
    assert row["capture_failures_total"] == 12
    assert len(row["capture_failures"]) == 4
    assert {"stage": "read", "exception": "ComputerUseError", "reason": "permission_required", "count": 9} in row[
        "capture_failures"
    ]
