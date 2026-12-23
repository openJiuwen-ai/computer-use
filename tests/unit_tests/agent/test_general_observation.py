# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import hashlib
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from mcp.types import CallToolResult, ImageContent, TextContent
from openjiuwen.core.foundation.llm import ToolMessage
from openjiuwen.core.single_agent.rail.base import AgentCallbackContext, ModelCallInputs, ToolCallInputs

from computer_use_agent.config import AgentConfig
from computer_use_agent.history import compact_observations, tree_evidence
from computer_use_agent.rails import ComputerUseRail
from computer_use_agent.toolkit import ComputerUseToolkit


def test_delivered_compact_tree_matches_history_and_keeps_original_evidence(tmp_path):
    tree = 'Window 0, App: "Editor"\nTree: full\n' + "\n".join(f'{i} button Next, Actions: "AXPress"' for i in range(6))
    receipt = "Action #1 [dispatched]"
    raw = CallToolResult(content=[TextContent(type="text", text=t) for t in (receipt, tree)])
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    toolkit.connection.call = AsyncMock(return_value=raw)
    rail = ComputerUseRail(toolkit)
    result = asyncio.run(toolkit.call("computer_use", {"code": "a.read()"}))
    text = result.data["content"]
    assert result.data["mcp_result"]["content"][1]["text"] == tree
    assert "@A=" in text and text.count("Next") == 6
    messages = [ToolMessage(content=text, tool_call_id=str(i)) for i in range(2)]
    for message in messages:
        inputs = ToolCallInputs(tool_name="computer_use", tool_result=result, tool_msg=message)
        asyncio.run(rail.after_tool_call(AgentCallbackContext(agent=None, inputs=inputs)))
    assert compact_observations(messages)
    assert "Next" not in messages[0].content and receipt in messages[0].content
    assert messages[1].content == text


def test_routed_code_keeps_literal_output_and_rebases_only_after_history_loss(tmp_path):
    tree = 'Window 0, App: "Editor"\nTree: full\n' + "\n".join(
        f'{i} button Item {i}, Actions: "AXShowMenu"' for i in range(6)
    )
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    toolkit.connection.call = AsyncMock(return_value=CallToolResult(content=[TextContent(type="text", text=tree)]))
    toolkit.connection.require_full_tree = Mock()
    result = asyncio.run(toolkit._run_routed_code("a.read()"))
    assert result.output == tree
    toolkit.connection.require_full_tree.assert_not_called()

    # The SDK action and its verifier share the delivered tree. Request a
    # fresh view only if the model later loses the routed result.
    rail = ComputerUseRail(toolkit)
    route = {"selection": {"kind": "gui"}, "outcome": {"executions": [{"output": result.output}]}}
    content = json.dumps(route)
    message = ToolMessage(content=content, tool_call_id="1")
    inputs = ToolCallInputs(
        tool_name="route_task", tool_result=SimpleNamespace(data={"route": route, "content": content}), tool_msg=message
    )
    asyncio.run(rail.after_tool_call(AgentCallbackContext(agent=None, inputs=inputs)))
    asyncio.run(rail.after_model_call(SimpleNamespace(inputs=ModelCallInputs(messages=[message]))))
    toolkit.connection.require_full_tree.assert_not_called()
    asyncio.run(rail.after_model_call(SimpleNamespace(inputs=ModelCallInputs(messages=[]))))
    toolkit.connection.require_full_tree.assert_called_once()


def test_tree_with_screenshot_preserves_image_scope_and_suffix(tmp_path):
    tree = 'Window 0, App: "Editor"\nTree: full\n' + "\n".join(
        f'{i} button Item {i}, Actions: "AXShowMenu"' for i in range(6)
    )
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    image = ImageContent(
        type="image", mimeType="image/png", data="YWJj", _meta={"computer-use": {"observationScope": "frame-id"}}
    )
    result = CallToolResult(content=[TextContent(type="text", text=tree), image])
    toolkit.connection.call = AsyncMock(return_value=result)
    data = asyncio.run(toolkit.call("computer_use", {"code": "a.read(view='both')"})).data
    assert "@A=" in data["content"] and "multimodal input" in data["content"]
    assert data["multimodal"][0]["observation_scope"] == "frame-id"
    assert data["mcp_result"]["content"][0]["text"] == tree


def test_only_marked_trees_are_compacted_and_recorded_with_their_original_identity(tmp_path):
    tree = 'Window 0, App: "Editor"\nTree: full\n' + "\n".join(f'{i} button Next, Actions: "AXPress"' for i in range(6))
    mark = {"index": 1, "sha256": hashlib.sha256(tree.encode()).hexdigest()}
    meta = {
        "observationBlocks": [mark],
        "observationContext": [{**mark, "id": "source-7", "mode": "full", "requires": []}],
    }
    # An ordinary print can look exactly like the following native observation.
    raw = CallToolResult(content=[TextContent(type="text", text=tree) for _ in range(2)], _meta={"computer-use": meta})
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    toolkit.connection.call = AsyncMock(return_value=raw)
    result = asyncio.run(toolkit.call("computer_use", {"code": "print(copied); a.read()"}))
    printed, observed = result.data["content"].split("\n\n")
    assert printed == tree and "@A=" in observed
    message = ToolMessage(content=result.data["content"], tool_call_id="1")
    inputs = ToolCallInputs(tool_name="computer_use", tool_result=result, tool_msg=message)
    rail = ComputerUseRail(toolkit)
    asyncio.run(rail.after_tool_call(AgentCallbackContext(agent=None, inputs=inputs)))
    assert list(tree_evidence([message])) == ["source-7"]
