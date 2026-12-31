# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Desktop host only. Keep window ownership and local metrics out of the agent loop."""

import asyncio
import platform
import re
import sys
import threading
import time
from uuid import uuid4

from computer_use_agent.async_agent.archive import failure_details
from computer_use_agent.async_agent.common import pack

from .desktop_logs import (
    activity_root,
    clean_logs,
    complete_sdk_logs,
    ensure_conversation,
    export_activity,
    log_stats,
    private_file,
    sdk_log_root,
    seal,
)
from .desktop_trace import ARCHIVE_POOL, DesktopTrace, call_info, labels, metrics, scrub, timing_events

__all__ = [
    "Activity",
    "BackgroundActivity",
    "DesktopInput",
    "activity_root",
    "clean_logs",
    "complete_sdk_logs",
    "export_activity",
    "log_stats",
    "sdk_log_root",
]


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
            def wait_for_input(self, cancel):
                # Only the SDK worker can wait, never the event loop or the stop channel.
                if not owner.ready.is_set():
                    deadline = time.monotonic() + 5
                    while not owner.ready.wait(0.025):
                        if cancel and cancel.is_set():
                            break
                        if not owner.editing and time.monotonic() >= deadline:
                            raise TimeoutError("Window input ownership was not confirmed")

            def execute(self, line, *, frame, cancel=None):
                self.wait_for_input(cancel)
                return super().execute(line, frame=frame, cancel=cancel)

        return DesktopRuntime(*args, **kwargs)


def _save(folder, revision, record, log, files, secret):
    from computer_use import __version__

    ensure_conversation(folder)
    path = folder / f"{revision}.json"
    record.update(
        system=platform.release(),
        machine=platform.machine(),
        python=platform.python_version(),
        sdk_version=__version__,
        calls=[call_info(call, output=record["start_revision"] is None) for call in log.get("calls", ())],
        events=list(timing_events(log)),
    )
    with private_file(path) as stream:
        stream.write(pack(scrub(record, secret)).encode())
    seal(folder, str(revision), [path, *files])
    clean_logs(folder.parent)


class Activity:
    """Join host timing, public calls and receipts by conversation, turn, call and observation."""

    mode = "foreground"
    trace: dict | None
    writer: DesktopTrace | None
    stage: str
    current: dict
    failure: dict | None

    def __init__(self, conversation, provider, *, secret="", model=None, protocol=None):
        self.folder = activity_root() / conversation
        self.provider = provider
        self.model = model
        self.protocol = protocol
        self._secret = secret
        self.pending = set()
        self.start()

    def start(self, revision=None, *, goal=None):
        self.begin = time.monotonic()
        self.utc = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.trace = self.writer = None
        self.revision = revision
        self.inputs = []
        self.stage = "startup"
        self.current = {}
        self.failure = None
        self.handoffs = []
        self.host = []
        if goal is not None:
            self.archive({}).checkpoint("user", text=goal)

    def archive(self, log):
        self.trace = log
        revision = self.revision or log.get("turn", 1)
        self.writer = DesktopTrace(self.folder / str(revision), log, self._secret)
        self.writer.checkpoint(
            "begin",
            utc=self.utc,
            conversation=self.folder.name,
            revision=revision,
            mode=self.mode,
            provider=self.provider,
            model=log.get("model", self.model),
            protocol=log.get("capabilities", {}).get("protocol", self.protocol),
        )
        return self.writer

    def frontend(self, kind, **data):
        item = {
            **labels({"kind": kind}, "kind"),
            **labels(data, "phase outcome owner reason source"),
            **metrics(data, "status ms wait_ms size_bytes revision call frame busy"),
            "at_ms": round((time.monotonic() - self.begin) * 1000, 3),
        }
        self.host.append(item)
        if self.writer:
            self.writer.checkpoint("host", event=item)

    def observe(self, agent, kind, data):
        if self.trace is None:
            log = getattr(getattr(getattr(agent, "journal", None), "trace", None), "log", None)
            if isinstance(log, dict):
                self.trace = log
        command = data.get("command") or {}
        if self.writer and kind in ("submitted", "receipt", "observation_error", "accepted", "model_progress"):
            self.writer.checkpoint(
                kind,
                at_ms=round((time.monotonic() - self.begin) * 1000, 3),
                **labels(command, "op"),
                **metrics(data, "call frame seq"),
                **labels(data, "actor code effect status phase"),
            )
        if data.get("actor") in {"supervisor", "summary"}:
            return
        if kind == "request":
            self.stage = "model"
            self.current = metrics(data, "call frame")
        elif kind == "submitted":
            self.stage = "execute"
            self.current = {"op": command.get("op"), **metrics(data, "call frame")}
        elif kind == "observation_error":
            self.stage = "observe"
        elif kind == "receipt":
            self.stage = "observe"
            self.inputs.append(
                {
                    "op": command.get("op"),
                    "status": data.get("status"),
                    "code": data.get("code"),
                    "effect": data.get("effect"),
                    **metrics(data, "call frame requested_ms slept_ms remaining_ms semantic"),
                    "at_ms": round((time.monotonic() - self.begin) * 1000, 3),
                }
            )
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
        cause = exc.__cause__
        if cause is not None:
            self.failure["cause"] = failure_details(cause)
            if category == "device":
                self.failure["cause"].update(labels(vars(cause), "code effect"))

    def finish(self, revision, outcome, notify):
        log, self.trace = self.trace or {}, None
        writer, self.writer = self.writer, None
        if writer:
            writer.end({"status": outcome})
        record = {
            "utc": self.utc,
            "conversation": self.folder.name,
            "revision": revision,
            "mode": self.mode,
            "start_revision": self.revision,
            "provider": self.provider,
            "model": log.get("model", self.model),
            "protocol": log.get("capabilities", {}).get("protocol", self.protocol),
            "platform": sys.platform,
            "compact_wait_tokens": log.get("context_limit"),
            "elapsed_ms": round((time.monotonic() - self.begin) * 1000),
            "outcome": outcome,
            "inputs": self.inputs,
            "handoffs": self.handoffs,
            "host": self.host,
            **{
                k: log[k]
                for k in ("policy", "scope", "turn", "observation", "fast_storage", "image_backend", "capabilities")
                if k in log
            },
        }
        if self.failure:
            record["failure"] = self.failure

        async def write():
            files = []
            if writer:
                try:
                    await writer.worker
                    files = writer.files
                except Exception:  # noqa: BLE001 - preserve the summary if a detail write failed
                    notify("diagnostic_error")
            try:
                await asyncio.get_running_loop().run_in_executor(
                    ARCHIVE_POOL,
                    _save,
                    self.folder,
                    record["start_revision"] or revision,
                    record,
                    log,
                    files,
                    self._secret,
                )
            except (OSError, ValueError, TypeError):
                notify("diagnostic_error")

        task = asyncio.create_task(write())
        self.pending.add(task)
        task.add_done_callback(self.pending.discard)

    async def flush(self):
        if self.pending:
            await asyncio.gather(*self.pending)


class BackgroundActivity(Activity):
    """Only the original Agent's public rail events are available. No access to model internals."""

    mode = "background"

    def event(self, event):
        kind = event.get("kind")
        if not self.writer or kind not in {"model_start", "output", "call", "tool_start", "result", "error"}:
            return
        row = dict(metrics(event, "round atMs tokens"), **labels(event, "name callId"))
        self.host.append({"kind": kind, **row})
        if kind == "model_start":
            self.stage = "model"
            self.current = {"call": row.get("round")}
        elif kind == "tool_start":
            self.stage = "execute"
            self.current = {"call": row.get("round"), "op": row.get("name")}
        elif kind in ("result", "error"):
            self.inputs.append({**row, "status": kind})
        if kind in ("output", "call", "result"):
            row["text"] = event.get("text", "")
        self.writer.checkpoint(kind, **row)
