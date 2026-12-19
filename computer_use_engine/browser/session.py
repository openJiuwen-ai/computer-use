# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Own the browser, live grounding evidence, and operation budget for one client."""

import asyncio
import base64
import copy
import threading
from dataclasses import dataclass
from time import monotonic
from uuid import uuid4

from computer_use.client.computer import Computer
from computer_use.interaction.requests import BrowserAction
from computer_use.session.operations import cancellation_scope, current_operation_budget, operation_budget

from .native import Blocked, Frame, capture, dispatch


@dataclass(frozen=True)
class Pending:
    frame: Frame
    token: str
    kind: str
    deadline: float
    action_id: str
    attempts: list
    cancel: threading.Event | None


def _failed(receipt, status, reason):
    attempts = receipt["attempts"]
    if attempts and attempts[-1]["dispatch"] != "notDispatched":
        status = "unknown"
    return {**receipt, "status": status, "reason": reason}


@dataclass(frozen=True)
class _CancellationPair:
    original: threading.Event
    current: threading.Event

    def is_set(self):
        return self.original.is_set() or self.current.is_set()


class BrowserSession:
    """One actor per browser session. The host may cancel from another thread via an Event."""

    def __init__(self, *, headless=False, executable=None, endpoint=None, target_id=None, native=True):
        self._config = {"headless": headless, "executable": executable, "endpoint": endpoint, "target_id": target_id}
        self._native = native and not headless
        self._lock = threading.Lock()
        self._computer = Computer(allow_global_input=False)
        self._adapter = None
        self._pending = None
        self._used = set()
        self._closed = self._cleanup_uncertain = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        """Disconnect attached browsers. Shut down private Chrome and the native driver."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._pending = None
            try:
                if self._adapter is not None:
                    self._computer._executor.run(self._adapter.close)
            finally:
                self._computer.close()

    def perform(self, action: dict, *, timeout_ms=15000, cancel=None) -> dict:
        """Execute one intent. A visual continuation consumes its original deadline and ID."""
        if type(timeout_ms) is not int or timeout_ms < 1:
            raise ValueError("timeout_ms must be a positive integer")
        deadline = monotonic() + timeout_ms / 1000
        if not isinstance(action, dict):
            raise TypeError("action must be a dictionary")
        action = copy.deepcopy(action)
        action_id = action.get("actionId", uuid4().hex)
        receipt = {"actionId": action_id, "attempts": []}
        if not self._lock.acquire(blocking=False):
            return _failed(receipt, "blocked", "session_busy")
        try:
            if self._closed:
                return _failed(receipt, "blocked", "session_closed")
            if not isinstance(action_id, str) or not action_id or not isinstance(action.get("kind"), str):
                return _failed(receipt, "error", "invalid_action")
            target = action.get("target", {})
            mode = action.get("mode")
            if not isinstance(target, dict) or mode not in (None, "dom", "vision"):
                return _failed(receipt, "error", "invalid_action")
            visual = target.get("by") == "vision" or action["kind"] == "continue"
            if (mode == "dom" and visual) or (mode == "vision" and not visual and action["kind"] != "snapshot"):
                return _failed(receipt, "blocked", "conflicting_mode")
            pending = self._pending
            if action["kind"] == "continue":
                if not pending or pending.kind == "snapshot" or action.get("continuation") != pending.token:
                    return _failed(receipt, "blocked", "stale_continuation")
                if action.get("actionId", pending.action_id) != pending.action_id:
                    return _failed(receipt, "blocked", "action_changed")
                deadline = min(deadline, pending.deadline)
                receipt.update(actionId=pending.action_id, attempts=pending.attempts)
                if pending.cancel:
                    if cancel is None:
                        cancel = pending.cancel
                    elif cancel is not pending.cancel:
                        cancel = _CancellationPair(pending.cancel, cancel)
            elif action_id in self._used:
                return _failed(receipt, "blocked", "duplicate_action")
            elif visual and (not pending or pending.kind != "snapshot" or target.get("screenshotRef") != pending.token):
                return _failed(receipt, "blocked", "stale_screenshot")
            self._pending = None
            self._used.add(receipt["actionId"])
            self._previous, self._cancel = pending, cancel
            result = self._computer._executor.run(lambda: self._run(action, receipt, deadline))
            result["remainingMs"] = max(0, int((deadline - monotonic()) * 1000))
            return result
        finally:
            self._previous = self._cancel = None
            self._lock.release()

    async def _run(self, action, receipt, deadline):
        cancel = self._cancel
        try:
            remaining = int((deadline - monotonic()) * 1000)
            if remaining < 1:
                raise TimeoutError
            with cancellation_scope(cancel.is_set if cancel else None), operation_budget(remaining) as budget:
                budget.checkpoint()
                request = BrowserAction(self, action, receipt)
                task = asyncio.create_task(self._computer._controller.run(request))
                try:
                    while not task.done():
                        await asyncio.wait([task], timeout=min(0.05, budget.remaining() / 1000))
                        if not task.done():
                            budget.checkpoint()
                    return task.result()
                finally:
                    if not task.done():
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
        except Blocked as error:
            return _failed(receipt, "blocked", str(error))
        except ModuleNotFoundError:
            return _failed(receipt, "error", "browser_dependency_missing")
        except asyncio.CancelledError:
            return _failed(receipt, "cancelled", "cancelled")
        except TimeoutError:
            return _failed(receipt, "timeout", "budget_exhausted")
        except Exception as error:  # noqa: BLE001 - raw exception messages may include form values or URLs.
            return _failed(receipt, "blocked", getattr(error, "code", None) or type(error).__name__)

    async def execute(self, action, receipt):
        """SessionPipeline branch. A fresh structured operation always starts with the DOM."""
        budget = current_operation_budget()
        if self._adapter is None:
            from computer_use_browser import BrowserAdapter

            adapter = BrowserAdapter()
            await adapter.start(**self._config)
            self._adapter = adapter
        kind = action["kind"]
        target = action.get("target") or {}
        if kind == "continue" or target.get("by") == "vision":
            return await self._resume(action, receipt)
        if kind == "snapshot" and action.get("mode") == "vision":
            if not self._native:
                raise Blocked("native_unavailable")
            original = await self._adapter.identity()
            for key in ("targetId", "documentId"):
                if action.get(key, original[key]) != original[key]:
                    raise Blocked("page_changed")
            return await self._observe(kind, receipt, original)
        fallback = kind in {"click", "drag"} and self._native and action.get("mode") != "dom"
        original = None
        if fallback:
            try:
                original = await self._adapter.identity()
            except Exception:  # noqa: BLE001 - unavailable window evidence must not disable valid DOM operations.
                fallback = False
        reading = kind in {"snapshot", "locate", "waitFor", "tabs"}
        attempt = {"route": "dom", "dispatch": "notDispatched" if reading else "unknown"}
        receipt["attempts"].append(attempt)
        try:
            result = await self._adapter.perform(action, timeout_ms=budget.remaining(), checkpoint=budget.checkpoint)
        except asyncio.CancelledError as error:
            attempt["dispatch"] = getattr(error, "dispatch", attempt["dispatch"])
            raise
        attempt.update(dispatch=result["dispatch"], reason=result.get("reason"))
        receipt["targetId"] = result.get("targetId")
        if result["status"] == "ok":
            return {**receipt, "status": "ok", "value": result.get("value")}
        if (
            fallback
            and result["status"] == "unavailable"
            and result["reason"] == "no_dom"
            and attempt["dispatch"] == "notDispatched"
        ):
            return await self._observe(kind, receipt, original)
        status = {"timeout": "timeout", "cancelled": "cancelled"}.get(result.get("reason"), "error")
        return _failed(receipt, status, result["reason"])

    async def _observe(self, kind, receipt, original):
        if not self._native:
            raise Blocked("native_unavailable")
        budget = current_operation_budget()
        budget.checkpoint()
        receipt["attempts"].append({"route": "native", "phase": "observe", "dispatch": "notDispatched"})
        frame = await capture(self._computer, self._adapter, original)
        token = uuid4().hex
        budget.checkpoint()
        self._pending = Pending(
            frame, token, kind, budget.deadline, receipt["actionId"], copy.deepcopy(receipt["attempts"]), self._cancel
        )
        result = dict(
            receipt,
            targetId=frame.identity["targetId"],
            screenshotRef=token,
            imageBase64=base64.b64encode(frame.png).decode("ascii"),
        )
        if kind == "snapshot":
            return {**result, "status": "ok"}
        return {**result, "status": "needs_grounding", "continuation": token, "remainingMs": budget.remaining()}

    async def _resume(self, action, receipt):
        pending = self._previous
        source = action if action["kind"] == "continue" else action["target"]
        if action["kind"] == "continue":
            kind = pending.kind
        else:
            kind = action["kind"]
            if (
                kind not in {"click", "drag"}
                or not pending
                or pending.kind != "snapshot"
                or source.get("screenshotRef") != pending.token
            ):
                raise Blocked("stale_screenshot")
        target_id = pending.frame.identity["targetId"]
        if self._cleanup_uncertain:
            raise Blocked("native_cleanup_uncertain")
        document = pending.frame.identity["documentId"]
        if action.get("documentId", document) != document or action.get("targetId", target_id) != target_id:
            raise Blocked("target_changed")
        receipt["targetId"] = target_id
        attempt = {"route": "native", "phase": "input", "dispatch": "notDispatched"}
        receipt["attempts"].append(attempt)
        try:
            result = await dispatch(
                self._computer, self._adapter, pending.frame, kind, source, action.get("to"), attempt
            )
        finally:
            if attempt.get("cleanup") in ("unknown", "failed"):
                self._cleanup_uncertain = True
        return {**receipt, **result}
