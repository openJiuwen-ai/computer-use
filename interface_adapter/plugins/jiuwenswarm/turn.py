# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Contribute a desktop subagent for one parent turn, including approval resumes."""

import asyncio
import logging
from contextlib import AsyncExitStack
from functools import partial

from openjiuwen.core.single_agent.agent_runtime import get_agent_runtime
from openjiuwen.core.single_agent.rail.base import AgentRail
from openjiuwen.harness.rails.subagent import SubagentRail

from jiuwenswarm.agents.harness.common.rails.cua_delegation_approval_rail import CuaDelegationApprovalRail

from .agent import build_child
from .backend import backend_reason
from .preferences import preferences
from .preview import ConversationPreview
from .runtime import ReplRuntime

_LOG = logging.getLogger(__name__)
_NAME = "cua_agent"


def _card_name(item):
    return getattr(getattr(item, "agent_card", None) or getattr(item, "card", None), "name", None)


def _reinsert(agent, previous, index):
    children = agent.deep_config.subagents
    if children is not None and not any(_card_name(child) == _NAME for child in children):
        children.insert(index, previous)


def _refresh(agent):
    for rail in agent.find_rails_by_type((SubagentRail,)):
        rail.refresh_available_agents(agent)


class ComputerUseTurnGuard(AgentRail):
    """Approval can resume a turn in a new task without another turn.start."""

    def __init__(self, callback):
        self.callback = callback
        self.task = None

    def watch(self):
        task = asyncio.current_task()
        if task is not self.task:
            self.detach()
            self.task = task
            task.add_done_callback(self.callback)

    def detach(self):
        if self.task is not None:
            self.task.remove_done_callback(self.callback)
            self.task = None

    async def before_invoke(self, ctx):
        self.watch()


class TurnBindings:
    """One reversible registration per parent turn, including interrupted turns."""

    def __init__(self):
        self.sessions = {}
        self.active = {}
        self.cleanups = set()
        self.loop = None

    def unregister(self):
        # The host drops its event callbacks on uninstall without session.end.
        # Resource cleanup belongs to the loop in which the tools were installed.
        if self.loop and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self._unload)

    def _unload(self):
        for runtime in self.sessions.values():
            runtime.start_close()
        self.sessions.clear()
        for key in list(self.active):
            self._schedule_release(key)

    def _schedule_release(self, key):
        cleanup = asyncio.create_task(self._release(key))
        self.cleanups.add(cleanup)
        cleanup.add_done_callback(self.cleanups.discard)

    async def start(self, event, ops, next_handler):
        sid = ops.session_context.session_id
        agent = get_agent_runtime().get(sid)
        if agent is None or agent.card.id != "jiuwenswarm" or not agent.deep_config:
            return await next_handler(event)
        self.loop = asyncio.get_running_loop()
        key = (sid, event.event_input.turn_id)
        # A previous interrupted turn may have been abandoned rather than resumed.
        for old_key in list(self.active):
            if old_key[0] == sid and old_key != key:
                await self._release(old_key)
        if key not in self.active:
            stack = AsyncExitStack()
            try:
                guard = ComputerUseTurnGuard(partial(self._abort, key, stack))
                if await self._attach(agent, sid, stack, guard):
                    self.active[key] = stack
                    guard.watch()
                    stack.callback(guard.detach)
            except (Exception, asyncio.CancelledError) as exc:
                await stack.aclose()
                if isinstance(exc, asyncio.CancelledError):
                    raise
                _LOG.warning("Could not register the desktop subagent", exc_info=True)
        try:
            return await next_handler(event)
        except BaseException:
            await self._release(key)
            raise

    async def complete(self, event, ops, next_handler):
        try:
            return await next_handler(event)
        finally:
            await self._release((ops.session_context.session_id, event.event_input.turn_id))

    def _abort(self, key, stack, task):
        # The interaction loop catches CancelledError and returns normally on Stop.
        # The cancellation request remains visible even though cancelled() is false.
        if self.active.get(key) is not stack:
            return
        if task.cancelling() or task.cancelled() or task.exception() is not None:
            self._schedule_release(key)

    async def _release(self, key):
        stack = self.active.pop(key, None)
        if stack is not None:
            await stack.aclose()

    async def _drop(self, sid):
        runtime = self.sessions.pop(sid, None)
        if runtime is not None:
            await runtime.close()

    async def disable(self):
        await asyncio.gather(*(self._drop(sid) for sid in list(self.sessions)), return_exceptions=True)

    async def end(self, event, ops, next_handler):
        sid = event.event_input.sessionId
        try:
            for key in list(self.active):
                if key[0] == sid:
                    await self._release(key)
            await self._drop(sid)
        finally:
            receipt = await next_handler(event)
        return receipt

    async def _attach(self, agent, sid, stack, guard):
        config = agent.deep_config
        options = preferences()
        enabled = options.get("enabled") is True
        children = config.subagents or []
        existing = next((child for child in children if _card_name(child) == _NAME), None)
        if existing is not None and not (getattr(existing, "factory_kwargs", None) or {}).get(
            "jiuwenswarm_hosted_repl"
        ):
            return False  # Never displace a user-provided tool or child.
        if enabled and sid not in self.sessions and await asyncio.to_thread(backend_reason):
            enabled = False
        if not enabled and existing is None:
            return False
        language = agent.system_prompt_builder.language or "cn"
        rails = [guard]
        if enabled and not agent.find_rails_by_type((CuaDelegationApprovalRail,)):
            rails.append(CuaDelegationApprovalRail(language))
        record = await agent.load_plugin_ability(rails=rails)
        stack.push_async_callback(agent.unload_extension, record)
        stack.callback(_refresh, agent)
        if existing is not None:
            index = children.index(existing)
            children.pop(index)
            stack.callback(_reinsert, agent, existing, index)
        if enabled:
            runtime = self.sessions.get(sid)
            compile_enabled = options["compile_enabled"] is True
            # The SDK binds its method library at worker startup. Switch only
            # between turns so a settings change cannot interrupt a delegation.
            if runtime is not None and runtime.compile_enabled != compile_enabled:
                await self._drop(sid)
                runtime = None
            if runtime is None or runtime.closing:
                runtime = self.sessions[sid] = ReplRuntime(compile_enabled=compile_enabled)
                runtime.preview = ConversationPreview(sid)
            stack.push_async_callback(runtime.finish_turn)
            child = build_child(runtime, language, options, existing)
            record = await agent.load_subagent_config(child)
            stack.push_async_callback(agent.unload_extension, record)
        _refresh(agent)
        return True
