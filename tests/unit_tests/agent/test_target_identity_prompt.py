# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Disambiguation guidance reaches the model together with the user's target and observations."""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from mcp.types import CallToolResult, TextContent

from computer_use_agent import AgentConfig, RoutingConfig, create_agent

from .conftest import answer, tool_call


@pytest.mark.parametrize("routing", [False, True])
def test_model_receives_identity_guidance_after_observing_duplicate_names(model_server, tmp_path, routing):
    query = "Play launch.ogg from /music/review. Leave the copy in /music/archive untouched."
    observation = 'Window 0, App: "Player"\nTree: full\n1 row: launch.ogg\n2 row: launch.ogg'
    server = model_server([tool_call("app.read()"), answer("I will inspect the track properties.")])

    async def run():
        config = AgentConfig(workspace=str(tmp_path), routing=RoutingConfig(enabled=routing))
        async with create_agent(server.model(), config=config) as agent:
            agent.toolkit.connection.call = AsyncMock(
                return_value=CallToolResult(content=[TextContent(type="text", text=observation)])
            )
            await agent.invoke({"query": query})

    asyncio.run(run())
    request = server.requests[1]
    context = json.dumps(request["messages"])
    policy = "\n".join(
        message["content"] for message in request["messages"] if message["role"] == "system"
    )
    assert query in context and "1 row: launch.ogg" in context and "2 row: launch.ogg" in context
    assert "duplicate names" in policy
    assert "before opening, playing or submitting" in policy
    assert "Do not try candidates by executing the requested action" in policy
    assert "Reuse sufficient identity evidence" in policy
