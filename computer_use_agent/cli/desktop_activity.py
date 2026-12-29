# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Desktop host only. Keep window ownership and local metrics out of the agent loop."""

import asyncio
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from uuid import uuid4

from computer_use_agent.async_agent.archive import failure_details


class DesktopInput:
    """Give the panel focus between batches. A single grant covers all SDK inputs in a batch."""

    def __init__(self, publish, activity=None):
        self.publish = publish
        self.activity = activity
        self.handoff = None
        self.requested = 0.0
        self.ready = threading.Event()
        self.ready.set()
        self.claim = ""
        self.editing = False

    def offer(self):
        self.claim = ""
        self.editing = False
        self.ready.set()
        self.publish({"type": "desktop_input", "owner": "user"})

    def acquire(self, call=None):
        if self.claim:
            return
        self.ready.clear()
        self.claim = uuid4().hex
        self.requested = time.monotonic()
        if self.activity:
            self.handoff = {"call": call, "at_ms": round((self.requested - self.activity.begin) * 1000, 2)}
            self.activity.handoffs.append(self.handoff)
        self.publish({"type": "desktop_input", "owner": "device", "claim": self.claim})

    def receive(self, message):
        if not self.claim or message.get("claim") != self.claim or self.ready.is_set():
            return
        self.editing = message.get("editing") is True
        if self.handoff is not None:
            reason = message.get("reason")
            if reason in ("typing", "idle", "blur", "unfocused", "focus_only", "submit", "resume"):
                self.handoff["held" if self.editing else "release"] = reason
            if not self.editing:
                self.handoff["wait_ms"] = round((time.monotonic() - self.requested) * 1000, 2)
        if not self.editing:
            self.ready.set()

    def runtime(self, *args, **kwargs):
        from computer_use.realtime_interface import Runtime

        owner = self

        class DesktopRuntime(Runtime):
            def execute(self, line, *, frame, cancel=None):
                # Only the SDK worker can wait, never the event loop or the stop channel.
                if not owner.ready.is_set():
                    deadline = time.monotonic() + 5
                    while not owner.ready.wait(0.025):
                        if cancel and cancel.is_set():
                            break
                        if not owner.editing and time.monotonic() >= deadline:
                            raise TimeoutError("Window input ownership was not confirmed")
                return super().execute(line, frame=frame, cancel=cancel)

        return DesktopRuntime(*args, **kwargs)


def activity_root():
    return Path.home() / ".computer-use" / "logs" / "desktop"


def _metrics(data, keys):
    return {k: data[k] for k in keys.split() if isinstance(data.get(k), (int, float))}


def _save(folder, revision, record):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / f"{revision}.json"
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, separators=(",", ":"))


class Activity:
    """Local metrics and public model output. Never copy requests, headers or hidden reasoning."""

    trace: dict | None
    stage: str
    current: dict
    failure: dict | None

    def __init__(self, conversation, provider):
        self.folder = activity_root() / conversation
        self.provider = provider
        self.pending = set()
        self.start()

    def start(self):
        self.begin = time.monotonic()
        self.trace = None
        self.inputs = []
        self.stage = "startup"
        self.current = {}
        self.failure = None
        self.handoffs = []

    def observe(self, agent, kind, data):
        if self.trace is None:
            log = getattr(getattr(getattr(agent, "journal", None), "trace", None), "log", None)
            if isinstance(log, dict):
                self.trace = log
        if kind == "request":
            self.stage = "model"
            self.current = _metrics(data, "call frame")
        elif kind == "submitted":
            self.stage = "execute"
            self.current = {"op": (data.get("command") or {}).get("op"), **_metrics(data, "call frame")}
        elif kind == "observation_error":
            self.stage = "observe"
        elif kind == "receipt":
            self.stage = "observe"
            command = data.get("command") or {}
            self.inputs.append({
                "op": command.get("op"), "status": data.get("status"),
                "code": data.get("code"), "effect": data.get("effect"), **_metrics(data, "call frame"),
            })
            if sys.platform == "win32" and command.get("op") in {"type", "paste", "replace"}:
                text = command.get("text")
                if isinstance(text, str):
                    self.inputs[-1].update(
                        drive_path=bool(re.match(r"^[a-zA-Z]:[\\/]", text)),
                        control_chars=bool(re.search(r"[\x00-\x1f]", text)),
                    )
                if data.get("text_channel") in ("type_text", "paste"):
                    self.inputs[-1]["text_channel"] = data["text_channel"]

    def failed(self, exc, category, reason):
        self.failure = dict(failure_details(exc), category=category, reason=reason, stage=self.stage, **self.current)
        if exc.__cause__ is not None:
            self.failure["cause"] = failure_details(exc.__cause__)

    def finish(self, revision, outcome, notify):
        log, self.trace = self.trace or {}, None
        calls = [
            {
                "actor": c["actor"], "error": c.get("error"),
                # Wire text includes partial streams and precedes parsing or history correction.
                "raw_output": c.get("text", ""), "finish": c.get("finish"),
                "image_usage": _metrics(
                    c.get("image_usage", {}),
                    "current_bytes current_files history_files history_inline history_inline_bytes",
                ),
                **_metrics(
                    c,
                    "id frame status start ttft_ms headers_ms first_text_ms request_ms request_bytes "
                    "prompt_tokens prompt_cache_hit_tokens prompt_cache_miss_tokens completion_tokens reasoning_tokens",
                ),
            }
            for c in log.get("calls", ())
        ]
        events = []
        for e in log.get("events", ()):
            if e["kind"] in {"receipt_error", "sdk_error"}:
                events.append({k: e[k] for k in ("kind", "at", "op", "call", "frame", "failure")})
            elif e["kind"] in {"compact_start", "compact_wait", "compact_apply", "compact_error"}:
                events.append({"kind": e["kind"], **_metrics(e, "at estimated pairs retained")})
            elif e["kind"] in ("capture", "dispatch", "screen_upload", "screen_direct", "screen_file"):
                metrics = _metrics(e, "at frame call ms dispatch end read_ms prepare_ms hybrid status")
                events.append({"kind": e["kind"], **metrics})
        record = {
            "utc": log.get("utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
            "provider": self.provider, "model": log.get("model"), "platform": sys.platform,
            "compact_wait_tokens": log.get("context_limit"),
            "elapsed_ms": round((time.monotonic() - self.begin) * 1000), "outcome": outcome,
            "calls": calls, "events": events, "inputs": self.inputs, "handoffs": self.handoffs,
        }

        if self.failure:
            record["failure"] = self.failure

        async def write():
            try:
                await asyncio.to_thread(_save, self.folder, revision, record)
            except (OSError, ValueError, TypeError):
                notify("diagnostic_error")

        task = asyncio.create_task(write())
        self.pending.add(task)
        task.add_done_callback(self.pending.discard)

    async def flush(self):
        if self.pending:
            await asyncio.gather(*self.pending)
