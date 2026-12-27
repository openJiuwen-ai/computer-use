# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run the short-command protocol in the openJiuwen DeepAgent tool loop."""

import asyncio
import json
from contextlib import AsyncExitStack, aclosing
from contextvars import ContextVar
from pathlib import Path
from uuid import uuid4

from openjiuwen.core.common.clients import get_client_registry
from openjiuwen.core.foundation.llm import Model, ModelClientConfig, ModelRequestConfig
from openjiuwen.core.foundation.llm.schema.message_chunk import AssistantMessageChunk
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall
from openjiuwen.core.foundation.tool import Tool, ToolCard
from openjiuwen.core.foundation.tool.schema import ToolOutput
from openjiuwen.core.session.agent import create_agent_session
from openjiuwen.core.session.checkpointer import NoopCheckpointer
from openjiuwen.core.single_agent.rail.base import AgentRail
from openjiuwen.harness.factory import create_deep_agent

from .ordinary import CommandHost, CommandTurn, _step_result

_PROVIDER = "ComputerUseShortCommands"
_TOOL = "desktop_batch"
_active = ContextVar("computer_use_command_turn")


@get_client_registry().register_client(_PROVIDER, "llm")
class CommandClient:
    """Project a live command stream into one framework call per actionable batch."""

    def __init__(self, *, model_config, model_client_config):
        self.client_id = model_client_config.client_id

    async def stream(self, messages, *, tools=None, **kwargs):
        rail = _active.get()
        if self.client_id != rail.identity or not tools:
            raise RuntimeError("Command stream outside its desktop task")
        # The real provider receives only the compact protocol messages. Harness
        # tool IDs and intermediate control frames must stay off the wire.
        yield await rail.next_message()

    async def invoke(self, messages, **kwargs):
        async for message in self.stream(messages, **kwargs):
            return message


class BatchTool(Tool):
    """Authorize one pending stream. Inputs are a reference, never executable command text."""

    def __init__(self, identity, timeout):
        super().__init__(
            ToolCard(
                id=f"{identity}.{_TOOL}",
                name=_TOOL,
                description="Consume the pending desktop commands in order, stopping at the first failure.",
                idempotent=False,
                call_timeout=timeout,
                input_params={
                    "type": "object",
                    "properties": {"batch": {"type": "string"}, "first": {"type": "string"}},
                    "required": ["batch", "first"],
                    "additionalProperties": False,
                },
            )
        )
        self.identity = identity

    async def invoke(self, inputs, **kwargs):
        rail = _active.get()
        if self.identity != rail.identity:
            raise RuntimeError("Mismatched command task")
        return await rail.dispatch(inputs)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


class CommandRail(AgentRail):
    """Own the handoff between a provider response and the corresponding tool."""

    def __init__(self, turn):
        self.identity = uuid4().hex
        self.turn = turn
        self.pending = None
        self.running = None
        self.result = None
        self.failure = None
        self.allowed = None

    async def _run(self, decision, messages):
        try:
            self.result = await self.turn.run(decision, messages)
            return decision
        except (Exception, asyncio.CancelledError) as error:
            # The framework may turn tool errors into messages. A broken stream
            # can already have sent input, so it must never be retried as a tool.
            self.failure = error
            raise

    async def next_message(self):
        if self.failure is not None:
            raise self.failure
        if self.running is not None or self.result is not None:
            raise RuntimeError("Unexpected duplicate command request")
        decision, messages = self.turn.request()
        first = asyncio.get_running_loop().create_future()
        self.allowed = asyncio.Event()

        async def start(op):
            first.set_result(op)
            await self.allowed.wait()

        decision.start_batch = start
        self.running = asyncio.create_task(self._run(decision, messages))
        await asyncio.wait((first, self.running), return_when=asyncio.FIRST_COMPLETED)
        if self.running.done():
            # Text, protocol correction, review or a speech update with no SDK input.
            await self.running
            self.running = None
            return AssistantMessageChunk(content=self.result or "continue", finish_reason="stop")
        key = uuid4().hex
        self.pending = {"batch": key, "first": first.result()}
        call = ToolCall(id=key, index=0, type="function", name=_TOOL, arguments=json.dumps(self.pending))
        return AssistantMessageChunk(content="", tool_calls=[call], finish_reason="tool_calls")

    async def dispatch(self, inputs):
        if self.pending is None or self.pending != inputs:
            raise RuntimeError("Stale or mismatched command batch")
        self.pending = None
        self.allowed.set()
        decision = await self.running
        self.running = None
        # Keep host-side tool observers accurate without duplicating the images
        # or entered text in the framework transcript.
        keys = ("index", "op", "ok", "status", "effect", "automatic")
        receipts = [{k: row[k] for k in keys if k in row} for row in decision.receipts]
        return ToolOutput(
            success=not decision.error and not decision.changed,
            data={"round": self.turn.iteration, "receipts": receipts},
            error=decision.error or ("Task changed" if decision.changed else None),
        )

    async def after_model_call(self, ctx):
        if self.failure is not None or ctx.inputs.response is None:
            return
        if self.running is None and self.result is None:
            # A text-only correction or completion review also consumes one iteration.
            ctx.request_model_continue()

    async def after_tool_call(self, ctx):
        # A before-tool veto carries its own result through the framework. Do
        # not replace that reason with a second force-finish request.
        no_response = ctx.inputs.tool_result is None and ctx.inputs.tool_msg is None
        if self.pending and no_response and ctx.exception is None:
            return
        if self.failure is not None or self.running is not None:
            ctx.request_force_finish({"result_type": "error", "output": "Command batch interrupted"})
        elif self.result is not None:
            ctx.request_force_finish({"result_type": "answer", "output": self.result})

    async def close(self):
        if self.running is not None:
            if not self.running.done():
                self.running.cancel()
            await asyncio.gather(self.running, return_exceptions=True)


class DeepCommandAgent(CommandHost):
    """Keep the CLI/panel session contract while DeepAgent owns ReAct iteration and dispatch."""

    def __init__(self, model, *, rails=(), **kwargs):
        super().__init__(model, **kwargs)
        self.rails = rails or ()

    def _harness(self, rail):
        model = Model(
            model_client_config=ModelClientConfig(
                client_provider=_PROVIDER,
                client_id=rail.identity,
                stream_first_chunk_timeout=None,
                stream_idle_timeout=None,
            ),
            model_config=ModelRequestConfig(model="desktop-commands"),
        )
        return create_deep_agent(
            model,
            tools=[BatchTool(rail.identity, self.timeout)],
            tool_owner_id=rail.identity,
            rails=[*self.rails, rail],
            workspace=self.config.workspace or str(Path.home() / ".computer-use" / "agent" / "workspace"),
            auto_create_workspace=False,
            prompt_mode="none",
            system_prompt_sections=(),
            max_iterations=self.config.max_iterations,
            on_max_iterations="error",
            parallel_tool_calls=False,
            enable_sys_operation=False,
            enable_tool_resilience_rail=False,
            enable_model_anomaly_detection_rail=False,
        )

    async def _decide(self, query, updates):
        turn = CommandTurn(self, query, updates)
        await turn.prepare()
        rail = CommandRail(turn)
        token = _active.set(rail)
        try:
            async with AsyncExitStack() as stack:
                harness = await stack.enter_async_context(aclosing(self._harness(rail)))
                inputs = {"query": query, "conversation_id": rail.identity}
                # CommandHost already owns the compact conversation and live bindings.
                # The internal tool transcript must not enter the host checkpoint store.
                session = create_agent_session(
                    session_id=rail.identity, card=harness.card, checkpointer=NoopCheckpointer()
                )
                await session.pre_run(inputs=inputs)
                stack.push_async_callback(session.post_run)
                stack.push_async_callback(rail.close)
                stream = await stack.enter_async_context(aclosing(harness.stream(inputs, session=session)))
                async for chunk in stream:
                    if rail.failure is not None:
                        raise rail.failure
                    if chunk.type == "answer" and chunk.payload.get("result_type") == "error":
                        reason = chunk.payload.get("output") or chunk.payload.get("content") or "DeepAgent 已停止"
                        raise RuntimeError(f"{reason} {_step_result(self.progress)}".strip())
            if rail.failure is not None:
                raise rail.failure
            if rail.result is None:
                raise RuntimeError("Missing DeepAgent command result")
            return rail.result
        finally:
            _active.reset(token)
