# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the real CLI and panel failure boundaries, without any network or media capture."""

import asyncio
import json
import os
from unittest.mock import AsyncMock, Mock

import pytest
from peer import Peer, stream_fixture
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosedError, InvalidStatus
from websockets.frames import Close
from websockets.http11 import Response as HTTPResponse

from computer_use_agent.cli import realtime, realtime_ui
from computer_use_agent.realtime import diagnostics
from computer_use_agent.realtime.session import Response
from computer_use_agent.realtime.wire_diagnostics import WireDiagnostics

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
    service = {"code": "context_length_exceeded", "type": "invalid_request_error", "message": PRIVATE}
    response = {"status": "failed", "status_details": {"error": service}}
    event = {"error": service} if kind == "error" else {"response": response}
    connect(json.dumps({"type": kind, **event}))
    message = panel_error()
    record = single_record(tmp_path, message)
    assert record["provider_code"] == "context_length_exceeded"
    assert record["error_source"] == "model_server"
    assert record["event"] == kind
    assert record["provider"] == "dashscope"
    assert "上下文" in message
    assert record["provider_error"]["type"] == "invalid_request_error"
    assert record["wire"]["reference"] == "absent"
    assert record["wire"]["sent"]["response.create"] == 1
    assert record["wire"]["received"]["input_audio_buffer.committed"] == 1


@pytest.mark.usefixtures("panel_protocol")
@pytest.mark.parametrize("kind", ["error", "response.failed", "response.done"])
def test_server_queue_full_names_the_source_without_replaying_or_disclosing(connect, kind, tmp_path):
    error = {"type": "invalid_request_error", "message": f"Queue overflow {PRIVATE}"}
    response = {"status": "failed", "status_details": {"error": error}}
    fields = {"error": error} if kind == "error" else {"response": response}
    connect(json.dumps({"type": kind, **fields}))
    message = panel_error(dev=False)
    assert "实时模型服务端报告队列已满" in message and "会话已中断" in message
    (path,) = (tmp_path / "realtime").glob("*.jsonl")
    raw = path.read_text()
    assert PRIVATE not in raw + message
    record = json.loads(raw)
    assert record["error_source"] == "model_server" and record["failure_kind"] == "queue_overflow"
    assert record["provider_code"] == "invalid_request_error" and record["event"] == kind
    assert record["wire"]["sent"]["response.create"] == 1


def test_server_queue_full_cli_preserves_code(connect, tmp_path, capsys):
    error = {"type": "invalid_request_error", "message": f"Input queue is full {PRIVATE}"}
    connect(json.dumps({"type": "error", "error": error}))
    assert realtime.cli(["--task", PRIVATE]) == 1
    output = capsys.readouterr().err
    record = single_record(tmp_path, output)
    assert "server" in output and "queue" in output and "invalid_request_error" in output
    assert record["failure_kind"] == "queue_overflow"


def test_queue_error_keeps_prior_desktop_failure_separate(connect, tmp_path):
    metrics = realtime.RealtimeMetrics()
    metrics.failure_kind = "invalid_request"
    connect(json.dumps({"type": "error", "error": {"code": "queue_full"}}))
    with pytest.raises(diagnostics.ServiceError):
        asyncio.run(realtime.run_turn(realtime.parse_args(["--task", PRIVATE]), metrics))
    row = single_record(tmp_path, metrics.diagnostic_id)
    assert row["failure_kind"] == "queue_overflow" and row["desktop_failure_kind"] == "invalid_request"


@pytest.mark.usefixtures("panel_protocol")
def test_local_queue_full_does_not_blame_the_server(connect, tmp_path):
    connect(asyncio.QueueFull(PRIVATE))
    message = panel_error()
    record = single_record(tmp_path, message)
    assert "CUA 本地" in message and "服务端" not in message
    assert record["error_source"] == "cua" and record["failure_kind"] == "queue_overflow"
    assert "provider_error" not in record


@pytest.mark.usefixtures("panel_protocol")
def test_local_speech_backlog_is_logged_as_an_error_instead_of_user_stop(monkeypatch, tmp_path):
    peer, stream, emit, events = stream_fixture(monkeypatch)

    async def run():
        async with asyncio.timeout(5):
            await emit("start", kind="text", text=PRIVATE, listening=True)
            await peer.requests.get()
            await emit("speech_start", utterance=PRIVATE)
            for _ in range(stream.speech.media.maxsize):
                await emit("speech_audio", utterance=PRIVATE, pcm="YWI=")

    asyncio.run(run())
    assert events[-1]["type"] == "error" and "CUA 本地" in events[-1]["text"]
    (path,) = (tmp_path / "logs" / "realtime").glob("*.jsonl")
    row = json.loads(path.read_text())
    assert row["outcome"] == "error" and row["error_source"] == "cua"
    assert row["failure_kind"] == "queue_overflow" and "provider_error" not in row


def test_invalid_request_alone_is_not_a_queue_overflow():
    error = diagnostics.ServiceError({"type": "error", "error": {"type": "invalid_request_error"}})
    assert "队列" not in error.message and "invalid_request_error" in error.message
    assert "failure_kind" not in diagnostics._fields(error)


@pytest.mark.parametrize("mode", ["foreground", "background"])
@pytest.mark.parametrize("provider", ["dashscope", "openai"])
def test_delayed_service_error_correlates_only_a_client_reference(monkeypatch, tmp_path, mode, provider):
    from computer_use_agent.async_agent import agent
    from computer_use_agent.async_agent.tests.fixtures_async import Screen

    if mode == "background":
        pytest.importorskip("openjiuwen")
    monkeypatch.setenv("OPENAI_REALTIME_API_KEY", "local")
    monkeypatch.setattr(agent, "Runtime", Mock(return_value=Screen()))
    peer, stream, emit, events = stream_fixture(monkeypatch, provider=provider)
    stream.input_mode = mode
    stream.allow_global_input = mode == "foreground"
    initial = {}

    def fail():
        initial.update(next(e for e in peer.outgoing if e["type"] == "session.update"))
        error = {
            "type": "invalid_request_error",
            "code": PRIVATE,
            "message": f"Invalid modalities: {PRIVATE}",
            "param": "session.modalities",
            "event_id": initial["event_id"],
        }
        peer.reply("error", error=error, event_id=peer.outgoing[-1]["event_id"])

    async def run():
        peer.on_request = fail
        async with asyncio.timeout(10):
            await emit("start", kind="text", text=PRIVATE)
            await stream.job

    asyncio.run(run())
    assert events[-1]["type"] == "error" and peer.closed
    (path,) = (tmp_path / "logs" / "realtime").glob("failure-*.jsonl")
    raw = path.read_text()
    assert PRIVATE not in raw + str(events)
    assert all(event["event_id"] not in raw for event in peer.outgoing)
    row = json.loads(raw)
    assert row["execution_mode"] == mode and row["input_kind"] == "text"
    assert row["provider_error"]["param"] == "session.modalities"
    assert row["provider_error"]["code"] == "unknown"
    wire = row["wire"]
    assert wire["reference"] == "matched" and wire["related"]["seq"] == 1
    assert wire["related"]["type"] == "session.update"
    assert wire["recent"][-1]["type"] == "response.create"
    if provider == "openai":
        assert wire["recent"][1]["item_type"] == "input_text"
        assert "input_audio_buffer.commit" not in wire["sent"]


def test_rejected_commit_distinguishes_tool_receipt_from_last_image(monkeypatch, tmp_path):
    from computer_use_agent.async_agent import agent
    from computer_use_agent.async_agent.tests.fixtures_async import Screen

    screen = Screen()
    monkeypatch.setattr(agent, "Runtime", Mock(return_value=screen))
    peer, stream, emit, events = stream_fixture(monkeypatch)
    stream.input_mode = "foreground"
    stream.allow_global_input = True
    send = peer.send

    async def reject(data):
        event = json.loads(data)
        if event["type"] == "input_audio_buffer.commit" and screen.sent:
            receipt = next(e for e in peer.outgoing if e["type"] == "conversation.item.create")
            peer.reply("error", error={"event_id": receipt["event_id"], "message": "Invalid call_id " + PRIVATE})
            return
        await send(data)

    async def run():
        peer.send = reject
        peer.on_request = lambda: peer.complete(("computer_use", PRIVATE, {"commands": "key enter"}))
        async with asyncio.timeout(5):
            await emit("start", kind="text", text=PRIVATE)
            await stream.job

    asyncio.run(run())
    assert screen.sent == ["key enter"] and events[-1]["type"] == "error"
    (path,) = (tmp_path / "logs" / "realtime").glob("failure-*.jsonl")
    raw = path.read_text()
    assert PRIVATE not in raw and "key enter" not in raw
    row = json.loads(raw)
    assert row["provider_error"]["message_hint"] == "call_id"
    trace = row["wire"]
    assert trace["sent"]["input_audio_buffer.commit"] == 2
    assert trace["received"]["input_audio_buffer.committed"] == 1
    assert trace["related"]["item_type"] == "function_call_output"
    assert trace["recent"][-1]["type"] == "input_audio_buffer.commit"
    assert any(item["type"] == "input_image_buffer.append" for item in trace["recent"])


def test_wire_correlation_is_bounded_and_never_guesses_from_server_event_id():
    wire = WireDiagnostics()
    for index in range(140):
        entry = wire.sending({"type": "input_audio_buffer.append", "event_id": f"{PRIVATE}{index}"}, 100)
        wire.sent(entry)
    wire.received(PRIVATE)
    current = wire.sending({"type": "response.create", "event_id": PRIVATE}, 50)

    def failure(**fields):
        return diagnostics.ServiceError({"event_id": PRIVATE, "type": "error", "error": fields}, wire)

    error = failure(param=PRIVATE, type=PRIVATE, message=PRIVATE, code=PRIVATE)
    assert error.wire["reference"] == "absent" and "related" not in error.wire
    assert PRIVATE not in json.dumps(diagnostics._fields(error))
    assert len(error.wire["recent"]) == 24
    assert error.wire["sent"] == {"input_audio_buffer.append": 140}
    assert failure(event_id=PRIVATE + "0").wire["reference"] == "unmatched"
    assert failure(event_id=[PRIVATE]).wire["reference"] == "absent"
    pending = failure(event_id=PRIVATE)
    wire.sent(current)
    assert pending.wire["related"]["seq"] == 141 and not pending.wire["related"]["sent"]
    assert not pending.wire["recent"][-1]["sent"]


def test_late_service_error_reports_the_already_confirmed_outcome(monkeypatch, tmp_path):
    from computer_use_agent.async_agent import agent
    from computer_use_agent.async_agent.tests.fixtures_async import Screen

    monkeypatch.setattr(agent, "Runtime", Mock(return_value=Screen()))
    peer, stream, emit, events = stream_fixture(monkeypatch)
    stream.input_mode = "foreground"
    stream.allow_global_input = True
    send = peer.send

    async def reject_final_receipt(data):
        await send(data)
        event = json.loads(data)
        if event.get("item", {}).get("call_id") == PRIVATE:
            peer.reply("error", error={"type": "invalid_request_error", "event_id": event["event_id"]})
            await asyncio.sleep(0)

    async def run():
        peer.send = reject_final_receipt
        async with asyncio.timeout(5):
            await emit("start", kind="text", text=PRIVATE)
            await peer.requests.get()
            peer.complete(("computer_use", "action", {"commands": "key tab"}))
            await peer.requests.get()
            peer.complete(("finish_task", PRIVATE, {"status": "completed", "message": "OK", "evidence": "FRAME: OK"}))
            await stream.job

    asyncio.run(run())
    assert events[-1]["type"] == "error"
    (path,) = (tmp_path / "logs" / "realtime").glob("failure-*.jsonl")
    raw = path.read_text()
    assert PRIVATE not in raw
    row = json.loads(raw)
    assert row["outcome"] == "error" and row["outcome_before_error"] == "completed"
    assert row["wire"]["related"]["item_type"] == "function_call_output"
    assert row["wire"]["received"]["input_audio_buffer.committed"] == 2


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
