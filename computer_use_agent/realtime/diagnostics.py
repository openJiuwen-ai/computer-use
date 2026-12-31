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
_QUEUE_CODES = {"queue_overflow", "queue_full", "QueueOverflow", "QueueFull"}
_CODES = {
    *_QUEUE_CODES,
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
_PARAMS = {
    "audio",
    "image",
    "call_id",
    "item",
    "item.call_id",
    "item.type",
    "item.output",
    "item.content",
    "session",
    "session.modalities",
    "session.audio",
    "session.instructions",
    "session.tools",
    "session.turn_detection",
    "session.input_audio_format",
    "session.tool_choice",
    "response",
    "response.instructions",
    "response.tools",
    "response.tool_choice",
    "response.modalities",
    "input_audio_buffer",
    "input_image_buffer",
}
_MESSAGE_HINTS = {
    "queue_overflow": ("queue overflow", "queue is full", "queue full", "队列已满", "队列溢出"),
    "empty_audio": ("buffer too small", "empty audio", "audio buffer is empty", "buffer is empty"),
    "active_response": ("active response", "response in progress"),
    "call_id": ("call_id", "call id"),
    "tool_output": ("function_call_output", "function call output", "tool output"),
    "audio_commit": ("input_audio_buffer.commit", "commit audio", "committing input audio"),
    "image_buffer": ("input_image_buffer", "image buffer"),
    "audio_buffer": ("input_audio_buffer", "audio buffer"),
    "context_length": ("context length", "input token limit", "context_length"),
    "payload_size": ("too large", "size limit", "exceeds the maximum"),
    "rate_limit": ("rate limit", "too many requests"),
    "image": ("image", "jpeg", "图片"),
    "audio": ("audio", "音频"),
    "tools": ("function call", "tool"),
    "modalities": ("modalities",),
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
    "missing_desktop_image",
    "missing_tree",
    "observation_unavailable",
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
    "receipt_continuations",
    "input_boundaries",
    "continuations_with_calls",
    "input_tokens",
    "last_input_tokens",
    "peak_input_tokens",
    "last_video_tokens",
    "peak_video_tokens",
    "output_tokens",
    "uploaded_audio_ms",
    "corrections",
    "tool_sent_chars",
    "tool_sent_bytes",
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


def _provider_error(error):
    # A provider can quote arbitrary user input even in a parameter name. Emit fixed labels only.
    param = error.get("param")
    message = error.get("message")
    text = message[:2048].lower() if isinstance(message, str) else ""
    hint = next((key for key, words in _MESSAGE_HINTS.items() if any(word in text for word in words)), "unknown")
    code = error.get("code")
    return {
        "type": _code(error.get("type")),
        "code": code if code in ("COMMON_ERROR", "unknown_parameter", "missing_required_parameter") else _code(code),
        "param": param if isinstance(param, str) and param in _PARAMS else "unknown",
        "message_hint": hint,
    }


class ServiceError(RuntimeError):
    """Only retain protocol categories from an unsuccessful service event."""

    def __init__(self, event, wire=None):
        response = _mapping(event.get("response")) or event
        details = _mapping(response.get("status_details"))
        error = _mapping(event.get("error")) or _mapping(details.get("error")) or _mapping(response.get("error"))
        self.provider_error = _provider_error(error or response)
        self.wire = wire.snapshot(error.get("event_id")) if wire is not None else None
        kind = event.get("type")
        self.event = kind if kind in ("error", "response.failed", "response.done") else "unknown"
        self.code = _code(
            error.get("code"), response.get("code"), event.get("code"), details.get("reason"), error.get("type")
        )
        status = response.get("status")
        self.status = status if status in ("failed", "incomplete", "cancelled") else "unknown"
        self.queue_overflow = self.code in _QUEUE_CODES or self.provider_error["message_hint"] == "queue_overflow"
        description = "reported a full queue" if self.queue_overflow else "returned an error"
        super().__init__(f"Realtime model server {description} ({self.code}).")

    @property
    def message(self):
        if self.queue_overflow:
            return "实时模型服务端报告队列已满。会话已中断，重试前请核对桌面。"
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


class DesktopReadError(RuntimeError):
    """Only the controlled reason and real input count cross the panel boundary."""

    def __init__(self, reason, dispatch_count):
        self.reason = vision_error(reason)
        self.dispatch_count = dispatch_count
        super().__init__(self.reason)


def capture_failure(stage, error):
    """Only fixed stages, exception base types and reason codes can enter the local log."""
    category = next((cls.__name__ for cls in _CAPTURE_CLASSES if isinstance(error, cls)), "Exception")
    return (stage if stage in _CAPTURE_STAGES else "unknown", category, vision_error(error))


def _stage(error):
    # Classify known frame names only. No source lines, locals, paths or traceback dumps.
    if isinstance(error, DesktopReadError):
        return "capture"
    stage = "session"
    frame = error.__traceback__
    while frame:
        if frame.tb_frame.f_globals.get("__name__", "").startswith("computer_use_agent."):
            stage = _PHASES.get(frame.tb_frame.f_code.co_name, stage)
        frame = frame.tb_next
    return stage


def _fields(error):
    if isinstance(error, asyncio.QueueFull):
        return {"exception": "QueueFull", "error_source": "cua", "failure_kind": "queue_overflow"}
    if isinstance(error, DesktopReadError):
        return {"exception": "DesktopReadError", "reason": error.reason, "dispatch_count": error.dispatch_count}
    if isinstance(error, ServiceError):
        fields = {
            "exception": "ServiceError",
            "error_source": "model_server",
            "event": error.event,
            "provider_code": error.code,
            "provider_error": error.provider_error,
            "status": error.status,
        }
        if error.queue_overflow:
            fields["failure_kind"] = "queue_overflow"
        if error.wire is not None:
            fields["wire"] = error.wire
        return fields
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
        if metrics.outcome in ("completed", "answered", "blocked", "partial", "needs_input", "unverified"):
            row["outcome_before_error"] = metrics.outcome
    mode = getattr(args, "input_mode", None)
    if mode in ("foreground", "background"):
        row["execution_mode"] = mode
    if getattr(args, "task", None) is not None:
        row["input_kind"] = "text"
    elif getattr(args, "audio", None) is not None:
        row["input_kind"] = "audio"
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
        # The last desktop receipt can describe an earlier failure, independent of the terminal error.
        row["desktop_failure_kind" if "error_source" in row else "failure_kind"] = metrics.failure_kind
    if metrics.vision_mode in {"auto", "pinned", "desktop", "off"}:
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
                if metrics.local_queue_full:
                    _record(asyncio.QueueFull(), metrics, args)
                else:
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
