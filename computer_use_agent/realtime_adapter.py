# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Request-scoped bridge between a host-owned realtime session and the reference agent."""

import asyncio
from contextlib import contextmanager
from threading import Lock
from uuid import uuid4

from openjiuwen.core.foundation.llm import UserMessage
from openjiuwen.core.foundation.tool.schema import ToolOutput
from openjiuwen.core.single_agent.rail.base import AgentRail

from .realtime_context import Receipt, ReferenceMarker, Session, now_ms


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _effect(result: ToolOutput) -> str:
    """Keep an input unverified even if the script returned successfully."""
    data = _mapping(result.data)
    if "route" in data:
        outcome = _mapping(_mapping(data["route"]).get("outcome"))
        return "none" if outcome.get("dispatched") is False else "possible"
    meta = _mapping(_mapping(data.get("mcp_result")).get("_meta"))
    metadata = _mapping(meta.get("computer-use"))
    progress = _mapping(data.get("execution_progress") or metadata.get("progress"))
    failure = _mapping(metadata.get("failure") or progress.get("failure"))
    if metadata.get("receipts") or progress.get("receipts") or failure.get("receipt"):
        return "possible"
    if failure.get("effect") in ("possible", "partial"):
        return "possible"
    if failure.get("effect") == "none" or progress.get("completion") == "not_started":
        return "none"
    if not failure and progress.get("completion") == "finished" and progress.get("receipts") == []:
        return "none"
    return "unknown"


class RealtimeAdapter(AgentRail):
    """One model attempt owns its observation until the following tool calls complete."""

    def __init__(self, session: Session, emit):
        super().__init__()
        self.session = session
        self.emit = emit
        self._lock = Lock()
        self._engine = None
        self._marker = None
        self._context = self._message = self._basis = None
        self._request_id = ""
        self._tool_id = ""

    @contextmanager
    def turn(self, engine):
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("A realtime agent cannot run overlapping turns. Use another agent for this session.")
        try:
            if self._engine is not engine:
                # Mutators compose with existing provider checks. Never replace another final request hook.
                engine.register_window_mutator(self._project)
                self._engine = engine
            self._marker = ReferenceMarker()
            yield
        finally:
            self._marker = None
            self._context = self._message = self._basis = None
            self._request_id = self._tool_id = ""
            self._lock.release()

    async def before_model_call(self, ctx):
        self._basis = None
        view = self.session.snapshot()
        if not self.session.is_current(view.basis):
            self._interrupt(ctx)
            return
        parts = await asyncio.to_thread(view.content, marker=self._marker)
        if not self.session.is_current(view.basis):
            self._interrupt(ctx)
            return
        self._message = UserMessage(content=parts)
        self._context = ctx.context
        self._basis = view.basis
        self._request_id = uuid4().hex
        self.emit(
            "realtime_request",
            {
                "request_id": self._request_id,
                "cut": view.cut,
                "frame_ids": [image.frame.frame_id for image in view.images],
            },
        )

    async def _project(self, context, window):
        # The framework may also rebuild a window for usage reporting. Reuse the same request cut.
        if self._message is not None and self._context is context:
            window.context_messages = [*window.context_messages, self._message.model_copy(deep=True)]
        return window

    @staticmethod
    def _interrupt(ctx):
        ctx.request_force_finish({"result_type": "interrupted", "output": "Realtime request superseded or paused."})

    def _record(self, call_id, stage, effect):
        return self.session.publish(
            Receipt(self.session.scope, now_ms(), call_id, stage, effect, request_id=self._request_id)
        )

    async def after_model_call(self, ctx):
        self._context = self._message = None
        if self._basis is not None and not self.session.is_current(self._basis):
            for call in getattr(ctx.inputs.response, "tool_calls", None) or ():
                self._record(f"{self._request_id}:{call.id}", "blocked", "none")
            self._interrupt(ctx)

    async def before_tool_call(self, ctx):
        # The reference agent serializes tool calls. Consume the id once so nested routes get their own id.
        self._tool_id = ctx.inputs.tool_call.id

    async def after_tool_call(self, ctx):
        self._tool_id = ""
        if self._basis is not None and not self.session.is_current(self._basis):
            self._interrupt(ctx)

    async def call(self, execute, name, inputs):
        call_id = f"{self._request_id}:{self._tool_id or uuid4().hex}"
        self._tool_id = ""
        basis = self._basis
        requested = self._record(call_id, "requested", "unknown")
        if not requested.accepted or basis is None or not self.session.is_current(basis):
            self._record(call_id, "blocked", "none")
            reason = requested.reason or "superseded"
            error = f"Tool was not dispatched ({reason})."
            return ToolOutput(success=False, data={"content": error, "script_dispatched": False}, error=error)

        dispatched = False

        def before_dispatch():
            nonlocal dispatched
            dispatched = self.session.is_current(basis)
            return dispatched

        try:
            result = await execute(name, inputs, before_dispatch=before_dispatch)
        except asyncio.CancelledError:
            self._record(call_id, "cancelled", "possible" if dispatched else "none")
            raise
        except Exception:
            self._record(call_id, "failed", "possible" if dispatched else "none")
            raise
        if not dispatched:
            self._record(call_id, "blocked", "none")
        else:
            self._record(call_id, "returned" if result.success else "failed", _effect(result))
        return result
