# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check actual Harness context processing without opening a model connection."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

pytest.importorskip("openjiuwen")

from openjiuwen.core.foundation.llm import AssistantMessage, Model, ModelClientConfig, ModelRequestConfig, UserMessage
from openjiuwen.core.foundation.llm.schema.message_chunk import AssistantMessageChunk
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall
from openjiuwen.harness.rails.context_engineer.context_processor_rail import ContextProcessorRail

from computer_use_agent import AgentConfig, create_agent
from computer_use_agent.cli import realtime
from computer_use_agent.realtime import harness
from computer_use_agent.realtime_context import Scope, open_session


def test_auto_summary_does_not_consume_a_realtime_decision(monkeypatch, tmp_path):
    # Trigger the real processor threshold with a small local context window.
    def small_config(**kwargs):
        return AgentConfig(context_window=256, workspace=str(tmp_path), **kwargs)

    monkeypatch.setattr(harness, "AgentConfig", small_config)
    args = realtime.parse_args(["--task", "test", "--mode", "execute", "--interaction-mode", "incremental"])
    turn = harness.RealtimeTurn(args, realtime.RealtimeMetrics(), None, None, None, None, None)
    turn.next_message = AsyncMock(return_value=AssistantMessageChunk(content="reserved desktop decision"))

    async def run():
        async with turn.agent as agent:
            await agent.ensure_initialized()
            react = agent.react_agent
            context = await react.context_engine.create_context(
                processors=react.config.context_processors,
                history_messages=[
                    UserMessage(content="first"),
                    AssistantMessage(content="old action and observation " * 500),
                    UserMessage(content="follow-up"),
                    AssistantMessage(content="current observation " * 500),
                ],
            )
            tools = await agent.ability_manager.list_tool_info()
            assert tools
            token = harness._active.set(turn)
            try:
                await context.get_context_window(tools=tools)
            finally:
                harness._active.reset(token)
            turn.next_message.assert_not_awaited()
            # The rail still repairs interrupted tool pairs locally.
            (rail,) = agent.find_rails_by_type((ContextProcessorRail,))
            call = ToolCall(id="unfinished", type="function", name="computer_use", arguments="{}")
            await context.add_messages(AssistantMessage(content="", tool_calls=[call]))
            await rail.before_invoke(SimpleNamespace(context=context))
            assert context.get_messages()[-1].tool_call_id == call.id

    asyncio.run(run())


@pytest.mark.parametrize("legacy", [False, True])
def test_regular_and_host_projected_history_still_use_summarizers(legacy, tmp_path):
    model = Model(
        model_client_config=ModelClientConfig(client_provider="OpenAI", api_key="unused", api_base="http://127.0.0.1"),
        model_config=ModelRequestConfig(model="test-model"),
    )
    session = open_session("board", scope=Scope("local", "board", 1)) if legacy else None

    async def run():
        async with create_agent(model, config=AgentConfig(workspace=str(tmp_path)), realtime=session) as agent:
            await agent.ensure_initialized()
            processors = dict(agent.react_agent.config.context_processors)
            for name in ("DialogueCompressor", "CurrentRoundCompressor", "RoundLevelCompressor"):
                assert processors[name].model_client.client_provider == "OpenAI"

    asyncio.run(run())
