# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Request-scoped bridge between a host-owned realtime session and the reference agent."""

import asyncio
from contextlib import contextmanager
from threading import Lock
from uuid import uuid4

from openjiuwen.core.foundation.llm import UserMessage
from openjiuwen.core.foundation.tool.schema import ToolOutput
from openjiuwen.core.single_agent.rail.base import AgentRail

from .dispatch import ToolDispatch
from .outcome import execution_facts
from .realtime_context import Receipt, ReferenceMarker, Session, now_ms


def _mapping(value):
    return value if isinstance(value, dict) else {}


def _effect(result: ToolOutput) -> str:
    """Keep an input unverified even if the script returned successfully."""
    data = _mapping(result.data)
    if "route" in data:
        outcome = _mapping(_mapping(data["route"]).get("outcome"))
        return "none" if outcome.get("dispatched") is False else "possible"
    return execution_facts(data).effect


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

    def dispatch(self, before_dispatch):
        call_id = f"{self._request_id}:{self._tool_id or uuid4().hex}"
        self._tool_id = ""
        basis = self._basis
        requested = self._record(call_id, "requested", "unknown")

        def check():
            if requested.accepted and basis is not None and self.session.is_current(basis):
                return ""
            return f"Tool was not dispatched ({requested.reason or 'superseded'})."

        def finish(stage, sent, result):
            if stage == "blocked" or not sent:
                effect = "none"
            else:
                effect = _effect(result) if result is not None else "possible"
            self._record(call_id, stage, effect)

        return ToolDispatch(before_dispatch, host_check=check, on_finish=finish)
