# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Own the browser, live grounding evidence, and operation budget for one client."""

from __future__ import annotations

import asyncio
import base64
import copy
import threading
from dataclasses import dataclass
from time import monotonic
from typing import TYPE_CHECKING
from uuid import uuid4

from computer_use.errors import ComputerUseError
from computer_use.interaction.requests import BrowserAction
from computer_use.protocol.primitives import is_exact_type
from computer_use.protocol.record_query import valid_query
from computer_use.session.operations import cancellation_scope, current_operation_budget, operation_budget

from .chooser import check_chooser, valid_check
from .delivery import SnapshotDelivery
from .native import Blocked, BrowserDesktop, Frame, capture, dispatch

if TYPE_CHECKING:
    from computer_use_browser.access import BrowserAccess
    from computer_use_browser.browser_driver import BrowserDriver, WebFrame


@dataclass(frozen=True)
class _Handoff:
    ticket: str
    target: str
    document: str
    deadline: float


@dataclass(frozen=True)
class Pending:
    frame: Frame | WebFrame
    route: str
    token: str
    kind: str
    deadline: float
    action_id: str
    attempts: list
    cancel: threading.Event | None


def _matches_snapshot(pending: Pending | None, target: dict) -> bool:
    return pending is not None and pending.kind == "snapshot" and target.get("screenshotRef") == pending.token


def _failed(receipt, status, reason):
    attempts = receipt["attempts"]
    if any(attempt["dispatch"] != "notDispatched" for attempt in attempts):
        status = "unknown"
    return {**receipt, "status": status, "reason": reason}


@dataclass(frozen=True)
class _WriteBlock:
    """A different reference, document, route or action ID is not proof of a different business effect."""

    action_id: str
    reason: str

    @classmethod
    def after(cls, kind, result):
        for step in result["attempts"]:
            if step.get("cleanup") in ("unknown", "failed"):
                route = "native" if step["route"] == "native" else "web"
                return cls(result["actionId"], f"{route}_cleanup_uncertain")
        if result["status"] == "unknown":
            reason = "chooser_state_unknown" if kind == "checkFileChooser" else "unresolved_write"
            return cls(result["actionId"], reason)
        return None

    def permits(self, action, target):
        # Keep an unresolved file picker confined to reads of the original page.
        if action["kind"] == "tabs" and self.reason == "chooser_state_unknown":
            return False
        # inspectImage may scroll. A fresh window image also grants a new input reference.
        return (
            action["kind"] in {"snapshot", "tabs", "locate", "waitFor"}
            and action.get("mode") != "vision"
            and target.get("by") != "vision"
        )

    def mark(self, receipt):
        receipt.update(
            writesBlocked=True,
            uncertainActionId=self.action_id,
            guidance=(
                "A prior input may have taken effect. This session is read-only. "
                "Check the outcome using structured observations and report what is unresolved. "
                "Do not retry, switch mechanisms or start a replacement session."
            ),
        )


@dataclass(frozen=True)
class _CancellationPair:
    original: threading.Event
    current: threading.Event

    def is_set(self):
        return self.original.is_set() or self.current.is_set()


def _valid_reference(action: dict, target: dict) -> bool:
    """Never reinterpret an invalid reference as a named control or a pixel."""
    destination = action.get("to")
    if isinstance(destination, dict) and (
        destination.get("by") == "ref" or not destination.keys().isdisjoint(("ref", "snapshotId"))
    ):
        return False
    if target.get("by") != "ref":
        return action["kind"] != "inspectImage" and "ref" not in target and "snapshotId" not in target
    return (
        action["kind"] in ("locate", "waitFor", "click", "type", "inspectImage", "checkFileChooser")
        and target.keys() == {"by", "snapshotId", "ref"}
        and all(isinstance(target[key], str) and target[key] for key in ("snapshotId", "ref"))
    )


def _valid_observation(action):
    if "recordQuery" in action and (action.get("domWatch") != "records" or not valid_query(action["recordQuery"])):
        return False
    if "focusRefs" not in action and "domWatch" not in action:
        return True
    if action["kind"] != "snapshot" or action.get("mode") == "vision" or "cursor" in action:
        return False
    if "domWatch" in action and action["domWatch"] not in ("start", "read", "stop", "prefetch", "records"):
        return False
    if action.get("domWatch") == "records":
        return "focusRefs" not in action
    if action.get("domWatch") in ("read", "stop"):
        return "focusRefs" not in action and "afterSnapshotId" not in action
    if "focusRefs" not in action:
        return action.get("domWatch") != "prefetch"
    keys = action["focusRefs"]
    return (
        "afterSnapshotId" in action and isinstance(keys, list) and 1 <= len(keys) <= 8
        and all(isinstance(k, str) and 2 <= len(k) <= 9 and k[0] == "e" and k[1] != "0"
                and k[1:].isascii() and k[1:].isdigit() for k in keys)
        and len(set(keys)) == len(keys)
    )


class BrowserSession:
    """One actor per browser session. The host may cancel from another thread via an Event."""

    def __init__(
        self, *, headless=False, executable=None, endpoint=None, target_id=None, native=True, backend="playwright",
        expected_document=None, expected_origin=None, chooser_cancel=False, access: BrowserAccess | None = None,
    ):
        if backend not in ("playwright", "cdp"):
            raise ValueError("backend must be playwright or cdp")
        self._access = access
        if access is not None:
            from computer_use_browser.access import BrowserAccess

            other = (endpoint, executable, target_id, expected_document, expected_origin)
            if not isinstance(access, BrowserAccess) or any(value is not None for value in other):
                raise ValueError("Pass one BrowserAccess without additional connection options.")
            if backend != "cdp" or headless or chooser_cancel:
                raise ValueError("Reading an existing browser requires CDP without desktop input.")
            access.claim()
            native = False
        self._backend = backend
        self._config = {} if access else {
            "headless": headless, "executable": executable, "endpoint": endpoint, "target_id": target_id
        }
        if expected_document is not None or expected_origin is not None:
            if backend != "cdp" or not all((endpoint, target_id, expected_document, expected_origin)):
                raise ValueError("A pinned document requires a CDP endpoint, tab, document and origin.")
            self._config.update(expected_document=expected_document, expected_origin=expected_origin)
        can_cancel = not headless and backend == "cdp"
        if not is_exact_type(chooser_cancel, bool) or (chooser_cancel and not can_cancel):
            raise ValueError("Chooser cancellation requires headed CDP.")
        if chooser_cancel and not endpoint:
            self._config["show_on_launch"] = True
        self._chooser_cancel = chooser_cancel
        self._chooser_used = False
        self._write_block: _WriteBlock | None = None
        self._native = native and not (headless or chooser_cancel or (endpoint and backend == "cdp"))
        self._lock = threading.Lock()
        self._computer = BrowserDesktop()
        self._adapter: BrowserDriver | None = None
        self._pending = None
        self._previous: Pending | None = None
        self._cancel: threading.Event | _CancellationPair | None = None
        self._used = set()
        self._delivery = SnapshotDelivery()
        self._handoff: _Handoff | None = None
        self._closed = False

    def subscribe_scene(self, snapshot, records, final, ref):
        """Return a cancellable scene check for an active, privately owned browser."""
        if self._closed or self._handoff or self._access is not None:
            return None
        if self._config["endpoint"] or not self._adapter:
            return None
        return self._computer.subscribe(self._adapter.wait_scene(snapshot, records, final=final, ref=ref))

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
            if self._access:
                self._access.revoke()
            self._handoff = None
            self._pending = None
            try:
                if self._adapter is not None:
                    self._computer.run_on_session(self._adapter.close)
            finally:
                self._computer.close()

    def _site_control(self, operation, *args, timeout=2):
        """Internal bounded check on the owning event loop. Never open a replacement tab."""
        if not self._lock.acquire(blocking=False):
            return None
        try:
            if self._closed or self._handoff:
                return None
            if self._access is None or self._adapter is None:
                return None
            self._access.check()
            callback = getattr(self._adapter, operation, None)
            if callback is None:
                return None
            return self._computer.run_on_session(lambda: asyncio.wait_for(callback(*args), timeout))
        except (ValueError, RuntimeError, TimeoutError, OSError):
            return None
        finally:
            self._lock.release()

    def input_pending(self) -> bool | None:
        """Host-only check of task-page input before changing routes. None means inconclusive."""
        return self._site_control("input_pending")

    def resume_after_input(self) -> bool:
        """Host-only acknowledgement. Never replay input or change the underlying grant."""
        return self._site_control("resume_after_input", timeout=5) is True

    def pause(self, *, target_id: str, document_id: str, ttl_ms: int = 300000) -> dict:
        """Host only. Freeze an idle actor at the last trusted observation and revoke visual leases."""
        if not all(isinstance(value, str) and value for value in (target_id, document_id)):
            raise ValueError("target_id and document_id are required")
        if not is_exact_type(ttl_ms, int) or ttl_ms < 1:
            raise ValueError("ttl_ms must be a positive integer")
        if not self._lock.acquire(blocking=False):
            return {"status": "blocked", "reason": "session_busy"}
        try:
            if self._closed:
                return {"status": "blocked", "reason": "session_closed"}
            if self._adapter is None:
                return {"status": "blocked", "reason": "session_not_started"}
            if self._handoff is not None:
                return {"status": "blocked", "reason": "session_paused"}
            # Verify ownership before handing over. Never read the page's form or screenshot here.
            try:
                current = self._computer.run_on_session(lambda: asyncio.wait_for(self._adapter.identity(), timeout=5))
            except (Exception, asyncio.CancelledError):  # noqa: BLE001 - keep page details out of diagnostics.
                return {"status": "blocked", "reason": "identity_unavailable"}
            if current.get("targetId") != target_id or current.get("documentId") != document_id:
                return {"status": "blocked", "reason": "page_changed"}
            self._pending = None
            ticket = uuid4().hex
            self._handoff = _Handoff(ticket, target_id, document_id, monotonic() + ttl_ms / 1000)
            return {"status": "paused", "ticket": ticket}
        finally:
            self._lock.release()

    def resume(self, ticket: str, *, timeout_ms=15000, cancel=None) -> dict:
        """Host only. A fresh observation does not clear an unresolved write."""
        if not is_exact_type(timeout_ms, int) or timeout_ms < 1:
            raise ValueError("timeout_ms must be a positive integer")
        receipt = {"actionId": uuid4().hex, "attempts": []}
        if not self._lock.acquire(blocking=False):
            return _failed(receipt, "blocked", "session_busy")
        try:
            if self._closed:
                return _failed(receipt, "blocked", "session_closed")
            if self._write_block:
                self._write_block.mark(receipt)
            handoff = self._handoff
            if not handoff or not is_exact_type(ticket, str) or ticket != handoff.ticket:
                return _failed(receipt, "blocked", "invalid_handoff")
            if monotonic() >= handoff.deadline:
                return _failed(receipt, "blocked", "handoff_expired")
            deadline = min(handoff.deadline, monotonic() + timeout_ms / 1000)
            action = {"kind": "snapshot", "targetId": handoff.target, "documentId": handoff.document}
            self._cancel = cancel
            self._used.add(receipt["actionId"])
            result = self._computer.run_on_session(lambda: self._run(action, receipt, deadline))
            if result["status"] != "ok":
                return result
            if cancel is not None and cancel.is_set():
                return _failed(receipt, "cancelled", "cancelled")
            if monotonic() >= deadline:
                return _failed(receipt, "timeout", "budget_exhausted")
            if result.get("targetId") != handoff.target or result["value"].get("documentId") != handoff.document:
                return _failed(receipt, "blocked", "page_changed")
            self._handoff = None
            return result
        finally:
            self._cancel = None
            self._lock.release()

    def perform(self, action: dict, *, timeout_ms=15000, cancel=None) -> dict:
        """Execute one intent. Visual continuations retain their original deadline and ID.

        When writesBlocked is set, use structured reads to reconcile the outcome and close
        this session. No action can clear the block or authorize automatic replay.
        """
        if not is_exact_type(timeout_ms, int) or timeout_ms < 1:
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
            if self._handoff is not None:
                return _failed(receipt, "blocked", "session_paused")
            if not isinstance(action_id, str) or not action_id or not isinstance(action.get("kind"), str):
                return _failed(receipt, "error", "invalid_action")
            if self._access:
                try:
                    self._access.allow(action)
                except ValueError as error:
                    return _failed(receipt, "blocked", str(error))
            target = action.get("target", {})
            mode = action.get("mode")
            if not isinstance(target, dict) or mode not in (None, "dom", "vision"):
                return _failed(receipt, "error", "invalid_action")
            if self._write_block:
                self._write_block.mark(receipt)
                if not self._write_block.permits(action, target):
                    return _failed(receipt, "blocked", self._write_block.reason)
            if "_picker" in action:
                return _failed(receipt, "error", "invalid_action")
            if action["kind"] == "checkFileChooser":
                if not self._chooser_cancel or self._chooser_used:
                    return _failed(receipt, "blocked", "chooser_unavailable")
                if not valid_check(action):
                    return _failed(receipt, "error", "invalid_target")
            if not _valid_observation(action):
                return _failed(receipt, "error", "invalid_action")
            if "cursor" in action and "afterSnapshotId" in action:
                return _failed(receipt, "error", "invalid_action")
            if "cursor" in action or "afterSnapshotId" in action:
                cursor = action.get("cursor", action.get("afterSnapshotId"))
                if action["kind"] != "snapshot" or mode == "vision" or not isinstance(cursor, str):
                    return _failed(receipt, "error", "invalid_action")
                if len(cursor) != 32 or any(c not in "0123456789abcdef" for c in cursor):
                    return _failed(receipt, "error", "invalid_action")
            if not _valid_reference(action, target):
                return _failed(receipt, "error", "invalid_target")
            if "within" in target and target.get("by") != "intent":
                return _failed(receipt, "error", "invalid_target")
            if target.get("by") == "intent" and action["kind"] != "click":
                return _failed(receipt, "error", "invalid_target")
            if "entry" in action:
                text = action.get("text")
                if action["kind"] != "type" or action["entry"] != "keys":
                    return _failed(receipt, "error", "invalid_key_entry")
                if not isinstance(text, str) or not 1 <= len(text) <= 128 or not text.isprintable():
                    return _failed(receipt, "error", "invalid_key_entry")
                if target.get("by") not in {"ref", "role", "selector", "text"}:
                    return _failed(receipt, "error", "invalid_key_entry")
            if action["kind"] == "type" and action.get("sensitive", False) is not False:
                return _failed(receipt, "blocked", "grant_required")
            visual = target.get("by") == "vision" or action["kind"] == "continue"
            if mode == "dom" and visual:
                return _failed(receipt, "blocked", "conflicting_mode")
            if mode == "vision" and not visual and action["kind"] != "snapshot":
                return _failed(receipt, "blocked", "conflicting_mode")
            pending = self._pending
            if action["kind"] == "discard":
                if not pending or pending.kind == "snapshot" or action.get("continuation") != pending.token:
                    return _failed(receipt, "blocked", "stale_continuation")
                if action.get("actionId", pending.action_id) != pending.action_id:
                    return _failed(receipt, "blocked", "action_changed")
                self._pending = None
                return {
                    "status": "ok",
                    "value": {"discarded": True},
                    "attempts": pending.attempts,
                    "actionId": pending.action_id,
                    "targetId": pending.frame.identity["targetId"],
                    "remainingMs": max(0, int((pending.deadline - monotonic()) * 1000)),
                }
            if action["kind"] == "continue":
                if not pending or pending.kind == "snapshot" or action.get("continuation") != pending.token:
                    return _failed(receipt, "blocked", "stale_continuation")
                if action.get("actionId", pending.action_id) != pending.action_id:
                    return _failed(receipt, "blocked", "action_changed")
                if "target" in action or (pending.route == "web" and mode == "vision"):
                    return _failed(receipt, "blocked", "conflicting_mode")
                if pending.kind != "drag" and "to" in action:
                    return _failed(receipt, "error", "invalid_target")
                deadline = min(deadline, pending.deadline)
                receipt.update(actionId=pending.action_id, attempts=pending.attempts)
                if pending.cancel:
                    if cancel is None:
                        cancel = pending.cancel
                    elif cancel is not pending.cancel:
                        cancel = _CancellationPair(pending.cancel, cancel)
            elif action_id in self._used:
                return _failed(receipt, "blocked", "duplicate_action")
            elif pending and pending.route == "web":
                # A separately requested screenshot would turn one unresolved regional
                # choice into unrestricted window input with a new action deadline.
                remaining = int((pending.deadline - monotonic()) * 1000)
                if remaining > 0 and not (pending.cancel and pending.cancel.is_set()):
                    receipt.update(pendingActionId=pending.action_id, remainingMs=remaining)
                    return _failed(receipt, "blocked", "grounding_pending")
            if action["kind"] != "continue" and visual and not _matches_snapshot(pending, target):
                return _failed(receipt, "blocked", "stale_screenshot")
            self._pending = None
            self._used.add(receipt["actionId"])
            self._previous, self._cancel = pending, cancel
            return self._perform_locked(action, receipt, deadline)
        finally:
            self._previous = self._cancel = None
            self._lock.release()

    def _perform_locked(self, action, receipt, deadline):
        try:
            result = self._computer.run_on_session(lambda: self._run(action, receipt, deadline))
        except (Exception, asyncio.CancelledError):  # noqa: BLE001 - never echo driver or executor details.
            # The executor may lose its reply after input. The original receipt still records dispatch.
            result = _failed(receipt, "error", "browser_worker_failed")
        if result["status"] == "ok" and any(
            step["dispatch"] in {"partial", "unknown"} for step in result["attempts"]
        ):
            result = _failed(receipt, "unknown", "dispatch_uncertain")
        # Commit while the session lock is held, even if a cancelled MCP caller
        # will never consume this receipt. A later read cannot clear this fact.
        if self._write_block is None:
            self._write_block = _WriteBlock.after(action["kind"], result)
            if self._write_block:
                self._pending = None
                self._write_block.mark(result)
        result["remainingMs"] = max(0, int((deadline - monotonic()) * 1000))
        return result

    async def _run(self, action, receipt, deadline):
        cancel = self._cancel
        try:
            remaining = int((deadline - monotonic()) * 1000)
            if remaining < 1:
                raise TimeoutError()
            with cancellation_scope(cancel.is_set if cancel else None), operation_budget(remaining) as budget:
                budget.checkpoint()
                request = BrowserAction(self, action, receipt)
                task = asyncio.create_task(self._computer.submit(request))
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
        if self._access and self._access.shared_cards is not None:
            from computer_use_browser.cards import shared_snapshot
            from computer_use_browser.protocols import Rejected

            receipt["attempts"].append({"route": "shared_cards", "phase": "observe", "dispatch": "notDispatched"})
            try:
                value = await shared_snapshot(self._access)
                budget.checkpoint()
                self._access.check()
            except Rejected as error:
                return _failed(receipt, "blocked", str(error))
            return {**receipt, "status": "ok", "value": value}
        if self._adapter is None:
            # Backend selection belongs to the host and stays fixed for this actor.
            if self._access:
                from computer_use_browser.backends.cdp.reading import ReadingDriver

                adapter = ReadingDriver(self._access)
            elif self._backend == "cdp":
                from computer_use_browser.backends.cdp.driver import DirectDriver

                adapter = DirectDriver()
            else:
                from computer_use_browser import BrowserAdapter

                adapter = BrowserAdapter()
            from computer_use_browser.protocols import Rejected

            try:
                await adapter.start(**self._config)
            except Rejected as error:
                raise Blocked(str(error)) from error
            self._adapter = adapter
        kind = action["kind"]
        target = action.get("target") or {}
        if kind == "checkFileChooser":
            try:
                return await check_chooser(self._computer, self._adapter, action, receipt, budget)
            except ComputerUseError as error:
                # Surface only these driver enums, never raw AX errors or panel contents.
                if error.code == "stale_target" and error.detail in (
                    "panel_origin_mismatch", "panel_already_present", "panel_disappeared", "panel_changed",
                    "panel_ticket_invalid", "panel_focus_lost", "panel_focus_unavailable", "panel_window_changed",
                    "panel_child_unavailable", "panel_not_owned", "panel_button_changed", "panel_receiver_changed",
                ):
                    raise Blocked(error.detail) from error
                raise
            finally:
                if receipt["attempts"] and receipt["attempts"][0]["dispatch"] != "notDispatched":
                    self._chooser_used = True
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
        if kind == "click" and self._chooser_cancel:
            action = {**action, "_picker": "deny"}
        scoped = target.get("by") == "intent"
        visual_allowed = action.get("mode") != "dom" and (scoped or self._native)
        fallback = kind in {"click", "drag"} and target.get("by") != "ref" and visual_allowed
        original = None
        if fallback:
            try:
                original = await self._adapter.identity()
            except Exception:  # noqa: BLE001 - unavailable window evidence must not disable valid DOM operations.
                fallback = False
        reading = kind in {"snapshot", "locate", "waitFor", "tabs", "inspectImage"}
        attempt = {"route": "dom", "dispatch": "notDispatched" if reading else "unknown"}
        if kind == "inspectImage":
            attempt.update(route="web", phase="observe")
        receipt["attempts"].append(attempt)
        try:
            result = await self._adapter.perform(action, timeout_ms=budget.remaining(), checkpoint=budget.checkpoint)
        except asyncio.CancelledError as error:
            attempt["dispatch"] = getattr(error, "dispatch", attempt["dispatch"])
            self._record_cleanup(attempt, getattr(error, "cleanup", None))
            raise
        self._record_cleanup(attempt, result.get("cleanup"))
        attempt.update(dispatch=result["dispatch"], reason=result.get("reason"))
        receipt["targetId"] = result.get("targetId")
        if self._access:
            try:
                self._access.check()
            except ValueError as error:
                return _failed(receipt, "blocked", str(error))
        if result["status"] == "ok":
            if kind == "snapshot":
                return {**receipt, "status": "ok", "value": self._delivery.present(action, result.get("value"))}
            if kind == "inspectImage":
                image = dict(result["value"])
                png = image.pop("png")
                return {
                    **receipt, **image, "status": "ok", "coordinateSpace": "image_only",
                    "imageBase64": base64.b64encode(png).decode("ascii"),
                }
            return {**receipt, "status": "ok", "value": result.get("value")}
        if result.get("obstruction"):
            receipt["obstruction"] = result["obstruction"]
        missing_control = result["status"] == "unavailable" and result["reason"] == "no_dom"
        if fallback and missing_control and attempt["dispatch"] == "notDispatched":
            return await self._observe(kind, receipt, original, target["within"] if scoped else None)
        status = {"timeout": "timeout", "cancelled": "cancelled"}.get(result.get("reason"), "error")
        return _failed(receipt, status, result["reason"])

    async def _observe(self, kind, receipt, original, region=None):
        if not region and not self._native:
            raise Blocked("native_unavailable")
        budget = current_operation_budget()
        budget.checkpoint()
        route = "web" if region else "native"
        attempt = {"route": route, "phase": "observe", "dispatch": "notDispatched"}
        receipt["attempts"].append(attempt)
        if region:
            from computer_use_browser.protocols import Rejected

            try:
                frame = await self._adapter.observe_region(region, original)
                if frame.identity.get("layout") != original.get("layout"):
                    attempt["preparation"] = "scroll"
            except Rejected as error:
                attempt["reason"] = str(error)
                raise Blocked(str(error)) from error
        else:
            frame = await capture(self._computer, self._adapter, original)
        token = uuid4().hex
        budget.checkpoint()
        self._pending = Pending(
            frame,
            route,
            token,
            kind,
            budget.deadline,
            receipt["actionId"],
            copy.deepcopy(receipt["attempts"]),
            self._cancel,
        )
        result = dict(
            receipt,
            targetId=frame.identity["targetId"],
            documentId=frame.identity["documentId"],
            coordinateSpace="region_css" if region else "window_image",
            screenshotRef=token,
            imageBase64=base64.b64encode(frame.png).decode("ascii"),
        )
        if region:
            left, top, right, bottom = frame.crop
            result["imageSize"] = {"width": right - left, "height": bottom - top}
            result["next"] = ["continue", "discard"]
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
            if kind not in {"click", "drag"} or not _matches_snapshot(pending, source):
                raise Blocked("stale_screenshot")
        target_id = pending.frame.identity["targetId"]
        document = pending.frame.identity["documentId"]
        if action.get("documentId", document) != document or action.get("targetId", target_id) != target_id:
            raise Blocked("target_changed")
        receipt["targetId"] = target_id
        receipt["documentId"] = document
        attempt = {"route": pending.route, "phase": "input", "dispatch": "notDispatched"}
        receipt["attempts"].append(attempt)
        if pending.route == "web":
            return await self._web_click(receipt, pending.frame, source, attempt)
        result = await dispatch(self._computer, self._adapter, pending.frame, kind, source, action.get("to"), attempt)
        return {**receipt, **result}

    @staticmethod
    def _record_cleanup(attempt, cleanup):
        if cleanup:
            attempt["cleanup"] = cleanup

    async def _web_click(self, receipt, frame, source, attempt):
        budget = current_operation_budget()
        budget.checkpoint()
        attempt.update(mechanism="cdp.Input.dispatchMouseEvent", dispatch="unknown")
        try:
            result = await self._adapter.click_region(
                frame, source.get("x"), source.get("y"), budget.remaining(), checkpoint=budget.checkpoint
            )
            attempt.update(dispatch=result["dispatch"], reason=result.get("reason"))
            self._record_cleanup(attempt, result.get("cleanup"))
        except asyncio.CancelledError as error:
            attempt["dispatch"] = getattr(error, "dispatch", "unknown")
            self._record_cleanup(attempt, getattr(error, "cleanup", None))
            raise
        if result["status"] != "ok":
            status = {"timeout": "timeout", "cancelled": "cancelled"}.get(result.get("reason"), "blocked")
            return _failed(receipt, status, result["reason"])
        return {**receipt, "status": "ok", "value": result["value"]}
