# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Connect a live websocket session to the standard ComputerUseAgent tool loop."""

import asyncio
import json
from contextlib import aclosing, nullcontext
from contextvars import ContextVar
from uuid import uuid4

from openjiuwen.core.common.clients import get_client_registry
from openjiuwen.core.foundation.llm import Model
from openjiuwen.core.foundation.llm.schema.config import ModelClientConfig, ModelRequestConfig
from openjiuwen.core.foundation.llm.schema.message_chunk import AssistantMessageChunk
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall
from openjiuwen.core.foundation.tool import Tool
from openjiuwen.core.foundation.tool.schema import ToolOutput

from ..agent import create_agent
from ..config import AgentConfig, RoutingConfig
from ..connection import interruption
from .executor import DesktopExecutor, ToolReply
from .runtime import SKIPPED, RealtimeRuntime
from .session import read_response
from .task import DesktopTask

_SKIPPED = json.dumps({"success": False, "dispatched": False, "error": "Plan superseded by spoken input."})


class _Superseded(Exception):
    """New instructions arrived while checking the target, before tool dispatch."""


_PROVIDER = "ComputerUseRealtime"
_active = ContextVar("computer_use_realtime_turn")


@get_client_registry().register_client(_PROVIDER, "llm")
class RealtimeClient:
    """The provider already owns the audio and image history. Never resend the transcript."""

    def __init__(self, *, model_config, model_client_config):
        self.client_id = model_client_config.client_id

    async def stream(self, messages, *, tools=None, **kwargs):
        turn = _active.get()
        if self.client_id != turn.client_id or not tools:
            raise RuntimeError("Realtime requests must belong to the current desktop turn")
        yield await turn.next_message()

    async def invoke(self, messages, **kwargs):
        async for message in self.stream(messages, **kwargs):
            return message


class RealtimeTool(Tool):
    """Keep Harness scheduling and tool names. Only dispatch the matching completed call."""

    def __init__(self, tool, turn):
        super().__init__(tool.card)
        self.turn = turn

    async def invoke(self, inputs, **kwargs):
        return await self.turn.dispatch(self.card.name, inputs)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


class RealtimeTurn:
    def __init__(self, args, metrics, vision, check_target, tool_started, checking, text):
        self.speech = getattr(args, "speech", None)
        self.vision = vision
        self.metrics = metrics
        self.text = text
        self.session = None
        self.runtime = None
        self.revision = 0
        self.skipped = None
        self.remaining = args.max_calls
        self.seen = set()
        self.pending = []
        self.results = {}
        self.final_results = {}
        self.failure = None
        self.stopped = asyncio.Event()
        self.client_id = uuid4().hex
        model = Model(
            model_client_config=ModelClientConfig(client_provider=_PROVIDER, client_id=self.client_id),
            model_config=ModelRequestConfig(model=args.model),
        )
        config = AgentConfig(
            allow_global_input=args.allow_global_input,
            routing=RoutingConfig(enabled=False),
        )
        self.agent = create_agent(
            model,
            config=config,
            # DeepAgent accepts None for an unbounded ReAct loop. An explicit
            # budget still needs one final iteration to review the last result.
            max_iterations=None if args.max_calls is None else args.max_calls + 1,
            provider_managed_history=True,
            tool_adapter=lambda tool: RealtimeTool(tool, self),
        )
        if getattr(args, "auto_window", False):
            # Opt in only this local MCP worker, before opening its connection.
            self.agent.toolkit.connection.config.env["COMPUTER_USE_REALTIME_WINDOW_CATALOGUE"] = "1"

        def before_dispatch():
            self._check_active()
            if self._updated:
                raise _Superseded
            if self.remaining is not None:
                self.remaining -= 1
            tool_started()

        self.executor = DesktopExecutor(
            self.agent.toolkit,
            task=args.task if args.interaction_mode == "manual" else None,
            goal_hint=args.task,
            visual=vision is not None,
            shared_app=args.app if vision else None,
            follow_window=getattr(vision, "follow", None),
            window_title=args.window if vision else None,
            metrics=metrics,
            on_dispatch=before_dispatch,
            check_target=check_target,
        )
        self.task = DesktopTask(self.executor, checking)

    async def run(self, session, query):
        self.session = session
        self.runtime = session if isinstance(session, RealtimeRuntime) else None
        signal = interruption.set(self.stopped)
        worker = asyncio.create_task(self._consume(query))
        try:
            # Publish cancellation before the framework or transport can swallow it.
            await asyncio.shield(worker)
        finally:
            self.stopped.set()
            interruption.reset(signal)
            if not worker.done():
                worker.cancel()
                await asyncio.gather(worker, return_exceptions=True)

    async def resume(self):
        """Only a submitted follow-up consumes the previous completion's pending calls."""
        self.stopped = asyncio.Event()
        self._check_active()
        self.task = DesktopTask(self.executor, self.task.on_check)
        self.executor.start_follow_up()
        results, self.final_results = self.final_results, {}
        if self.runtime:
            self.executor.new_goal()
        else:
            await self._submit(results)
        await self.run(self.session, None)

    def _check_active(self):
        if self.stopped.is_set():
            raise asyncio.CancelledError
        if self.failure is not None:
            raise self.failure

    async def _consume(self, query):
        token = _active.set(self)
        try:
            inputs = {"query": query or "Complete the spoken request.", "conversation_id": self.client_id}
            async with aclosing(self.agent.stream(inputs)) as chunks:
                async for _ in chunks:
                    self._check_active()
            self._check_active()
            if self.task.outcome is None:
                raise RuntimeError("Realtime agent stopped before a verified decision")
        finally:
            _active.reset(token)

    @property
    def _updated(self):
        return bool(self.speech and self.speech.updates)

    async def _submit(self, results):
        extra = {}
        if self._updated:
            self.executor.new_goal()
            extra["speech"] = self.speech.take()
        if self.vision:
            await self.vision.submit(self.session, results, **extra)
        else:
            await self.session.submit_results(results, **extra)

    async def next_message(self):
        self._check_active()
        if self.pending or self.task.outcome is not None:
            raise RuntimeError("Unexpected model request")
        try:
            if self.results:
                if not self.runtime:
                    await self._submit(self.results)
                self.results = {}
            return await self._decision()
        except (Exception, asyncio.CancelledError) as error:
            self.failure = error
            raise

    async def _decision(self):
        while True:
            if self.runtime:
                reply = await self.runtime.next_decision()
                if self.runtime.revision != self.revision:
                    changes = [c for version, c in self.runtime.changes if version > self.revision]
                    self.revision = self.runtime.revision
                    self.executor.new_goal(extend=all(c["decision"] == "EXTEND" for c in changes))
            else:
                reply = await read_response(self.session, self.text, self.metrics.record, self.seen)
            self._check_active()
            if self._updated:
                # Drain the old response and match every call ID, including a stale finish_task.
                await self._submit({call.call_id: _SKIPPED for call in reply.calls})
                continue
            handled = await self.task.review(
                self.session,
                reply.calls,
                remaining=self.remaining,
                final_frame=bool(self.vision and self.vision.final_observed),
            )
            if not handled:
                break
            if self.runtime and self.task.outcome == "unverified" and await self.runtime.defer_limit(reply.calls):
                self.task.outcome = None
                continue
            if self.task.outcome is not None:
                accepted = self.task.outcome != "unverified"
                receipt = json.dumps({"success": accepted, "status": self.task.outcome})
                self.final_results = {call.call_id: receipt for call in reply.calls}
                return AssistantMessageChunk(content=self.task.message or "结果未核实。", finish_reason="stop")
        if any(call.name not in {tool.name for tool in self.executor.tools} for call in reply.calls):
            raise ValueError("Unknown realtime desktop tool")
        self.pending = list(reply.calls)
        self.skipped = None
        calls = [
            ToolCall(
                id=c.call_id,
                index=i,
                name=c.name,
                type="function",
                arguments=json.dumps(c.arguments, ensure_ascii=False),
            )
            for i, c in enumerate(reply.calls)
        ]
        return AssistantMessageChunk(content="", tool_calls=calls, finish_reason="tool_calls")

    async def dispatch(self, name, inputs):
        self._check_active()
        try:
            call = self.pending.pop(0)
            if name != call.name or inputs != call.arguments:
                raise RuntimeError("Inconsistent realtime tool call")
            if self._updated:
                self.skipped = _SKIPPED
            elif self.results:
                self.skipped = self.skipped or self.task.pending_batch(call)
            skip = self.skipped
            if self.runtime and not self.runtime.allowed(call.call_id):
                skip = SKIPPED
            if skip is not None:
                self.executor.report.skipped()
                reply = ToolReply.skipped(skip)
            elif self.runtime:
                if self.vision:
                    self.vision.final_observed = False
                reply = await self.executor.execute(
                    call,
                    before_dispatch=lambda: self.runtime.before_dispatch(call.call_id),
                    early=self.runtime.pending[call.call_id].partial,
                    focus=self.runtime.focus,
                )
            else:
                async with self.vision.during_action() if self.vision else nullcontext():
                    try:
                        reply = await self.executor.execute(call)
                    except _Superseded:
                        self.skipped = _SKIPPED
                        reply = ToolReply.skipped(_SKIPPED)
            if self.runtime:
                await self.runtime.result(call, reply)
            self.results[call.call_id] = reply.content
            return ToolOutput(success=reply.success, data={"content": reply.content, **reply.local})
        except (Exception, asyncio.CancelledError) as error:
            self.failure = error
            raise
