# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pause one browser task across tools and model calls while an operator is active."""

import asyncio

from computer_use_mcp.browser import TOOL_NAME as BROWSER_TOOL
from openjiuwen.core.single_agent.rail.base import AgentRail

from .connection import interruption
from .dispatch import not_dispatched

_TAKEOVER = "page_user_intervened"
_PAUSED = "The user took over. Stop and return control. Never retry, switch tools or delegate again."


_CLOSED = frozenset({
    "extension_denied", "extension_unavailable", "debugging_unavailable", "access_revoked", "access_expired",
    "repeated_hidden_target", "access_consumed", "session_lost",
    "page_left_scope", "invalid_access_page", "page_not_approved",
})


def _message(reason):
    if reason == "repeated_hidden_target":
        return "同一页面中的不可见目标被重复请求，未派发点击。请核实当前页面。"
    if reason == "extension_denied":
        return "本次网站授权被拒绝或等待超时，任务已停止。"
    if reason in {"debugging_unavailable", "extension_unavailable"}:
        return "无法连接所需的浏览器。请检查扩展是否已连接。本次未改用其他浏览器。"
    if reason == "session_lost":
        return "任务标签连接已中断，最后一步的结果尚未核实。请检查当前标签，本次不会自动重试。"
    if reason in {"invalid_access_page", "page_not_approved", "page_left_scope"}:
        return "页面已超出获准范围，任务已停止。"
    if reason in _CLOSED:
        return "本次网站授权已失效，任务已停止。"
    return _PAUSED


def _blocked(reason):
    if reason == "fresh_snapshot_required":
        return not_dispatched("The user resumed. Read a fresh browser snapshot before acting. Do not reuse old refs.")
    result = not_dispatched(_message(reason))
    result.data["receipt"] = {"status": "blocked", "reason": reason, "terminal": True, "attempts": []}
    return result


class BrowserHandoff(AgentRail):
    """One gate for the browser and all desktop tools in a single task."""

    def __init__(self, emit, *, scoped=False, idle_worker=None, first_site=None):
        super().__init__()
        self._emit = emit
        self._idle_worker = idle_worker if scoped else None
        self._waiting = False
        self._first_site = first_site
        self._scoped = scoped
        self._reason = None
        self._generation = 0
        self._decision = 0
        self._active = 0
        self._observed = False
        self._hidden_doc = None
        self._reset_hidden()
        self._refresh = False

    def _reset_hidden(self):
        self._hidden_target = None
        self._hidden_retries = 0
        self._hidden_counts = {}

    def _record_hidden(self, target):
        self._hidden_target = target
        if not isinstance(target, dict):
            return False
        # Scoped refs remain stable across observations of this document. Never
        # include the ephemeral snapshot id in this bounded retry budget.
        key = target.get("ref") or target.get("query")
        if not isinstance(key, str):
            return False
        self._hidden_counts[key] = self._hidden_counts.get(key, 0) + 1
        return self._hidden_counts[key] >= 3

    def _after_success(self, inputs, receipt):
        self._hidden_target = None
        self._hidden_retries = 0
        value = receipt.get("value")
        doc = value.get("documentId") if isinstance(value, dict) else None
        if (doc and doc != self._hidden_doc) or inputs.get("kind") in {"navigate", "switch", "type", "click"}:
            self._reset_hidden()
        if doc:
            self._hidden_doc = doc

    @property
    def observed(self):
        return self._observed

    def pause(self, reason="user_intervened"):
        self._generation += 1
        if self._reason is None or self._reason == _TAKEOVER:
            self._reason = reason
            self._emit("browser_paused", {"reason": reason})

    async def resume(self, worker):
        if self._waiting or self._active:
            return False
        if not self._reason or self._reason in _CLOSED:
            return False
        if worker is not None and worker.access is not None:
            try:
                worker.access.check()
            except ValueError:
                return False
        generation = self._generation
        if self._reason == _TAKEOVER and (worker is None or not await worker.resume_after_input()):
            return False
        if self._generation != generation:
            return False
        self._refresh = self._observed or self._reason == _TAKEOVER
        self._reason = None
        self._reset_hidden()
        self._emit("browser_resumed", {"snapshotRequired": self._refresh})
        return True

    async def before_desktop(self, worker):
        """A user may have touched the page while the model was choosing another route."""
        if not self._observed or worker is None or worker.access is None:
            return None
        pending = await worker.input_pending()
        if pending is None:
            return not_dispatched("Could not verify task-page activity. No desktop input sent. Check the page again.")
        if pending:
            if self._idle_worker is None:
                self.pause(_TAKEOVER)
            return _blocked(_TAKEOVER)
        return None

    async def _wait_for_page(self, generation):
        worker = self._idle_worker
        last_epoch = None
        while self._generation == generation and self._reason == _TAKEOVER:
            stopped = interruption.get()
            if stopped is not None and stopped.is_set():
                raise asyncio.CancelledError
            sample = await worker.input_sample()
            if sample is None or self._generation != generation:
                return False
            epoch, idle = sample
            if epoch != last_epoch:
                self._emit("page_input", {"epoch": epoch, "quiet_ms": int(idle * 1000)})
                last_epoch = epoch
            if idle >= 5:
                resumed = await worker.resume_quiet(epoch)
                if resumed is None:
                    return False
                if resumed:
                    return self._generation == generation
            await asyncio.sleep(min(0.5, max(0.05, 5 - idle)))
        return False

    async def _recover_input(self, output):
        self.pause(_TAKEOVER)
        if self._waiting or self._active:
            return False
        if not self._idle_worker or self._reason != _TAKEOVER:
            return False
        self._waiting = True
        generation = self._generation
        try:
            if not await asyncio.wait_for(self._wait_for_page(generation), timeout=60):
                return False
            if self._generation != generation or self._reason != _TAKEOVER:
                return False
        except (TimeoutError, ValueError, OSError, RuntimeError):
            return False
        finally:
            self._waiting = False
        self._refresh = True
        self._reset_hidden()
        self._reason = None
        self._decision = self._generation
        self._emit("browser_resumed", {"snapshotRequired": True, "automatic": True})
        guidance = (
            "The task page is idle again. First request browser_action with only kind=snapshot. "
            "Check the current result and continue the original task. Never replay the old input."
        )
        output.data["receipt"] = {**output.data["receipt"], "terminal": False,
                                  "reason": "page_idle_recheck", "guidance": guidance}
        output.data["content"] = guidance
        output.error = guidance
        return True

    async def run(self, dispatch_for, execute, name, inputs, before_dispatch):
        if self._reason:
            return _blocked(self._reason)
        if self._first_site and name != BROWSER_TOOL:
            return not_dispatched(
                f"Bind the approved page first with browser_action kind=navigate url={self._first_site}. "
                "Keep website controls on that page. No desktop operation was sent."
            )
        fresh = name == BROWSER_TOOL and inputs == {"kind": "snapshot"}
        if self._refresh and not fresh:
            return _blocked("fresh_snapshot_required")
        # Do not spend the entire model budget retrying an unchanged, non-dispatched target.
        click = self._scoped and name == BROWSER_TOOL and inputs.get("kind") == "click"
        if click and self._hidden_target and inputs.get("target") == self._hidden_target:
            self._hidden_retries += 1
            if self._hidden_retries >= 2:
                self.pause("repeated_hidden_target")
                return _blocked("repeated_hidden_target")
            return not_dispatched("Invisible target. Read a fresh snapshot. Use a verified visible link or stop.")
        generation = self._generation

        def current():
            # This second check runs under the MCP lock, after any wait or startup.
            if generation != self._generation:
                return False
            if before_dispatch is not None and not before_dispatch():
                return False
            if generation != self._generation:
                return False
            self._active += 1
            return True

        dispatch = dispatch_for(current)
        try:
            output = await dispatch.run(execute, name, inputs)
        finally:
            if dispatch.sent:
                self._active -= 1
        if not dispatch.sent and generation != self._generation:
            return _blocked(self._reason or "user_intervened")
        if isinstance(output.data, dict):
            receipt = output.data.get("receipt") or {}
            if receipt.get("reason") == _TAKEOVER:
                if await self._recover_input(output):
                    return output
                # Preserve uncertainty and dispatch evidence for a call already in flight.
                output.data["receipt"] = {**receipt, "terminal": True}
                output.data["content"] += "\n" + _PAUSED
            elif name != BROWSER_TOOL:
                return output
            elif receipt.get("reason") in _CLOSED and self._scoped:
                self.pause(receipt["reason"])
                output.data["receipt"] = {**receipt, "terminal": True}
            elif click and receipt.get("reason") == "target_not_visible":
                attempts = receipt.get("attempts")
                unsent = attempts and all(a.get("dispatch") == "notDispatched" for a in attempts)
                if unsent and self._record_hidden(inputs.get("target")):
                    self.pause("repeated_hidden_target")
                    output.data["receipt"] = {**receipt, "reason": "repeated_hidden_target", "terminal": True}
                    output.data["content"] = _message("repeated_hidden_target")
            elif receipt.get("status") == "ok":
                self._after_success(inputs, receipt)
                if isinstance(inputs, dict) and inputs.get("kind") in ("navigate", "snapshot"):
                    self._first_site = None
                self._observed = True
                if fresh and generation == self._generation:
                    self._refresh = False
        return output

    def _check(self, ctx):
        if self._reason or self._generation != self._decision:
            reason = self._reason or "user_intervened"
            ctx.request_force_finish({
                "result_type": "interrupted", "reason": reason,
                "output": _message(reason) if reason in _CLOSED else f"{reason}: {_PAUSED}",
            })

    async def before_model_call(self, ctx):
        self._decision = self._generation
        self._check(ctx)

    async def after_model_call(self, ctx):
        self._check(ctx)

    async def after_tool_call(self, ctx):
        self._check(ctx)
