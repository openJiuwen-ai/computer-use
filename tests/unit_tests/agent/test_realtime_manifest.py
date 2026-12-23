# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A page-only host should not send uncallable desktop tools to the model."""

import asyncio
from types import SimpleNamespace

from openjiuwen.core.foundation.tool.schema import ToolOutput

from computer_use_agent import AgentConfig, create_agent
from computer_use_agent.realtime_context import Scope, open_session
from computer_use_agent.toolkit import DesktopTool

from .conftest import answer, tool_call


def test_page_only_tool_manifest_and_delivery(model_server, tmp_path):
    calls = []

    async def custom(name, inputs):
        calls.append((name, inputs))
        return ToolOutput(success=True, data={"content": "Found it"})

    tool = DesktopTool(
        SimpleNamespace(id="browser", call=custom),
        name="observe_current_page",
        description="Read the shared page",
        properties={},
        required=[],
    )
    reply = tool_call("")
    reply["tool_calls"][0]["function"] = {"name": "observe_current_page", "arguments": "{}"}
    server = model_server([reply, answer("Ready")])
    session = open_session("web", scope=Scope("device", "tab", 1))

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path)),
            realtime=session,
            tools=[tool],
            include_desktop_tools=False,
        ) as agent:
            await agent.invoke({"query": "Is this page ready?"})

    asyncio.run(run())
    session.close()
    assert calls == [("observe_current_page", {})]
    actions = [
        [tool["function"]["name"] for tool in request["tools"]] for request in server.requests if request.get("tools")
    ]
    assert actions == [["observe_current_page"], ["observe_current_page"]]
