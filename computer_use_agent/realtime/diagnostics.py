# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bounded, local failure records. Never persist exception text, raw events or user inputs."""

import asyncio
import json
import os
import re
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from computer_use import ComputerUseError

from .executor import UserStopped
from .report import FAILURE_KINDS

# Provider messages and even arbitrary string-valued codes can echo request data.
_CODES = {
    "context_length_exceeded",
    "input_too_long",
    "invalid_request_error",
    "invalid_value",
    "invalid_api_key",
    "insufficient_quota",
    "rate_limit_exceeded",
    "server_error",
    "max_output_tokens",
    "content_filter",
    "conversation_already_has_active_response",
    "input_audio_buffer_commit_empty",
    "InvalidParameter",
    "InvalidApiKey",
    "AccessDenied",
    "DataInspectionFailed",
    "InputTokenExceeded",
    "Throttling",
    "RequestTooLarge",
    "InvalidRequest",
    "InternalError",
    "ServiceUnavailable",
    "ModelNotFound",
}
_VISION_REASONS = {
    "No visible windows for the selected application": "no_visible_windows",
    "The selected window did not provide a screenshot": "missing_window_image",
    "The original window disappeared or was replaced during capture": "window_replaced",
    "Window image size changed since the reference frame": "window_resized",
    "Window catalogue incomplete, cannot verify unique target": "incomplete_catalogue",
    "Expected exactly one window with the requested title": "window_not_unique",
    "Native window identity is unavailable": "window_identity_unavailable",
}
_CAPTURE_STAGES = ("pin", "catalogue", "read", "encode", "capture", "fallback")
_CAPTURE_CLASSES = (ComputerUseError, PermissionError, TimeoutError, OSError, RuntimeError, ValueError, TypeError)
_CAPTURE_REASONS = {
    *_VISION_REASONS.values(),
    "capture_failed",
    "no_foreground_window",
    "panel_foreground",
    "window_list_unavailable",
    "foreground_changed",
    "timeout",
    "stale_target",
    "outside_window_scope",
    "snapshot_expired",
    "ambiguous_target",
    "blocked_by_modal",
    "element_not_found",
    "observation_incomplete",
    "input_unavailable",
    "permission_required",
    "unsupported_operation",
    "desktop_unavailable",
    "invalid_request",
    "execution_failed",
    "execution_unknown",
}
_REASONS = {
    **_VISION_REASONS,
    "Incomplete realtime function call": "incomplete_call",
    "Inconsistent realtime function calls": "inconsistent_calls",
    "Invalid realtime function call": "invalid_call",
    "Missing or repeated tool call ID": "invalid_call_id",
    "Repeated realtime response": "duplicate_response",
    "Unrelated realtime response": "unrelated_response",
    "Unexpected realtime acknowledgement": "unexpected_ack",
    "Realtime agent stopped before a verified decision": "agent_stopped",
}
_PHASES = {
    "__aenter__": "connect",
    "_wait": "ack",
    "_read_wire": "receive",
    "_send": "send",
    "response": "response",
    "_completed": "response",
    "send_tool_result": "tool_result",
    "dispatch": "tool",
    "execute": "tool",
    "check_target": "target",
    "_sample": "capture",
    "capture": "capture",
    "sample": "capture",
    "_audio": "audio",
    "_read_chunks": "audio",
    "close": "close",
}
_COUNTS = (
    "elapsed_ms",
    "frames_sent",
    "tool_calls",
    "responses",
    "input_tokens",
    "last_input_tokens",
    "peak_input_tokens",
    "last_video_tokens",
    "peak_video_tokens",
    "output_tokens",
    "uploaded_audio_ms",
    "corrections",
    "tool_source_chars",
    "tool_sent_chars",
    "tool_sent_bytes",
    "tool_context_reductions",
    "tool_image_frames",
)
_EVENTS = {
    "speech_start",
    "typed",
    "cut",
    "end",
    "frame",
    "response_requested",
    "output_started",
    "response_done",
    "dispatch",
    "tool_returned",
    "revision",
    "input_receipt",
}
_KEEP = 128


def _code(*values):
    for value in values:
        if isinstance(value, str) and value in _CODES:
            return value
        if isinstance(value, (str, int)) and re.fullmatch(r"[1-5][0-9]{2}", str(value)):
            return str(value)
    return "unknown"


def _mapping(value):
    return value if isinstance(value, dict) else {}


class ServiceError(RuntimeError):
    """Only retain protocol categories from an unsuccessful service event."""

    def __init__(self, event):
        response = _mapping(event.get("response")) or event
        details = _mapping(response.get("status_details"))
        error = _mapping(event.get("error") or details.get("error") or response.get("error"))
        kind = event.get("type")
        self.event = kind if kind in ("error", "response.failed", "response.done") else "unknown"
        self.code = _code(
            error.get("code"), response.get("code"), event.get("code"), details.get("reason"), error.get("type")
        )
        status = response.get("status")
        self.status = status if status in ("failed", "incomplete", "cancelled") else "unknown"
        super().__init__(f"Realtime error: {self.code}")

    @property
    def message(self):
        if self.code in ("context_length_exceeded", "input_too_long", "InputTokenExceeded"):
            return "实时模型上下文超出限制。"
        if self.code in ("rate_limit_exceeded", "Throttling", "429"):
            return "实时模型请求受限，请稍后再试。"
        return f"实时模型响应未完成（{self.code}）。" if self.code != "unknown" else "实时模型响应未完成。"


def vision_error(error):
    """Classify recoverable sampling errors without retaining titles, messages or tracebacks."""
    if isinstance(error, PermissionError):
        return "permission_required"
    if isinstance(error, TimeoutError):
        return "timeout"
    if isinstance(error, ComputerUseError):
        return error.code if isinstance(error.code, str) and error.code in _CAPTURE_REASONS else "capture_failed"
    if isinstance(error, str) and error in _CAPTURE_REASONS:
        return error
    if isinstance(error, Exception) and len(error.args) == 1 and isinstance(error.args[0], str):
        return _VISION_REASONS.get(error.args[0], "capture_failed")
    return "capture_failed"


def capture_failure(stage, error):
    """Only fixed stages, exception base types and reason codes can enter the local log."""
    category = next((cls.__name__ for cls in _CAPTURE_CLASSES if isinstance(error, cls)), "Exception")
    return (stage if stage in _CAPTURE_STAGES else "unknown", category, vision_error(error))


def _stage(error):
    # Classify known frame names only. No source lines, locals, paths or traceback dumps.
    stage = "session"
    frame = error.__traceback__
    while frame:
        if frame.tb_frame.f_globals.get("__name__", "").startswith("computer_use_agent."):
            stage = _PHASES.get(frame.tb_frame.f_code.co_name, stage)
        frame = frame.tb_next
    return stage


def _fields(error):
    if isinstance(error, ServiceError):
        return {"exception": "ServiceError", "event": error.event, "provider_code": error.code, "status": error.status}
    with suppress(ImportError):
        from websockets.exceptions import ConnectionClosed, InvalidStatus

        if isinstance(error, ConnectionClosed):
            return {"exception": "ConnectionClosed", "websocket_code": int(error.rcvd.code) if error.rcvd else 1006}
        if isinstance(error, InvalidStatus):
            return {"exception": "InvalidStatus", "http_status": int(error.response.status_code)}
    if isinstance(error, OSError):
        transport = (TimeoutError, ConnectionResetError, ConnectionRefusedError, BrokenPipeError, OSError)
        category = next(cls for cls in transport if isinstance(error, cls))
        fields = {"exception": category.__name__}
        if isinstance(error.errno, int):
            fields["errno"] = error.errno
        return fields
    for category in (ImportError, json.JSONDecodeError, ValueError, RuntimeError, TypeError):
        if isinstance(error, category):
            return {"exception": category.__name__}
    return {"exception": "Exception"}


def transport_status(error):
    fields = _fields(error)
    if "websocket_code" in fields:
        return f"WebSocket {fields['websocket_code']}"
    if "http_status" in fields:
        return f"HTTP {fields['http_status']}"
    return None


def _record(error, metrics, args, *, outcome="error"):
    now = datetime.now(UTC)
    key = uuid4().hex[:12]
    summary = metrics.summary(completed=False)
    row = {"time": now.isoformat(timespec="milliseconds"), "id": key}
    if error is not None:
        row.update(stage=_stage(error), **_fields(error))
    if outcome in {
        "completed",
        "answered",
        "blocked",
        "partial",
        "needs_input",
        "unverified",
        "cancelled",
        "error",
        "ended",
    }:
        row["outcome"] = outcome
    if metrics.failure_kind in FAILURE_KINDS:
        row["failure_kind"] = metrics.failure_kind
    if metrics.vision_mode in {"auto", "pinned", "off"}:
        row["vision_mode"] = metrics.vision_mode
    if metrics.vision_state in {"waiting", "capturing", "sent", "unavailable", "off"}:
        row["vision_state"] = metrics.vision_state
    if metrics.last_vision_error in _CAPTURE_REASONS:
        row["last_vision_error"] = metrics.last_vision_error
    row["detail_frames"] = sum(item["event"] == "detail" for item in metrics.timeline)
    row.update(metrics.vision_summary())
    reason = _REASONS.get(str(error)) if type(error) in (ValueError, RuntimeError) else None
    if reason:
        row["reason"] = reason
    if args.provider in ("dashscope", "openai"):
        row["provider"] = args.provider
    if args.interaction_mode in ("manual", "continuous", "incremental"):
        row["interaction_mode"] = args.interaction_mode
    for name in _COUNTS:
        if type(summary.get(name)) in (float, int):
            row[name] = summary[name]
    if metrics.timeline and metrics.timeline[-1]["event"] in _EVENTS:
        row["last_event"] = metrics.timeline[-1]["event"]
    _save(row, now, key, metrics, "failure" if error is not None else "session")


def _save(row, now, key, metrics, prefix):
    directory = Path(os.environ.get("COMPUTER_USE_LOG_DIR") or Path.home() / ".computer-use/logs") / "realtime"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / f"{prefix}-{now:%Y%m%dT%H%M%S%fZ}-{key}.jsonl"
    data = json.dumps(row, allow_nan=False) + "\n"
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as output:
        output.write(data)
    metrics.diagnostic_id = key
    owned = sorted(
        p
        for p in directory.glob(f"{prefix}-*.jsonl")
        if re.fullmatch(r"(?:failure|session)-\d{8}T\d{12}Z-[0-9a-f]{12}\.jsonl", p.name)
    )
    for old in owned[:-_KEEP]:
        old.unlink(missing_ok=True)


@asynccontextmanager
async def failure_record(args, metrics):
    """Exactly one record at the turn boundary. Failed diagnostics must not hide the exception."""
    metrics.diagnostic_id = None
    try:
        yield
    except (UserStopped, asyncio.CancelledError):
        if getattr(args, "panel", False):
            with suppress(Exception):
                _record(None, metrics, args, outcome="cancelled")
        raise
    except Exception as error:
        with suppress(Exception):
            _record(error, metrics, args)
        raise
    else:
        if getattr(args, "panel", False):
            with suppress(Exception):
                _record(None, metrics, args, outcome=metrics.outcome or "ended")
