# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The structured tool is a single SDK request on the ordinary guarded connection."""

import ast
import asyncio
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from computer_use_agent.config import AgentConfig, McpConfig
from computer_use_agent.toolkit import ComputerUseToolkit


def _tool(toolkit):
    return next(t for t in toolkit.tools if t.card.name == "click_when_ready")


def test_same_desktop_session_handles_exactly_one_click_request(monkeypatch):
    config = AgentConfig(allow_global_input=False)
    local = replace(config.mcp_config(), cwd="temp", env={"MODE": "test"})
    toolkit = ComputerUseToolkit(replace(config, mcp=local))
    call = AsyncMock(return_value=object())
    monkeypatch.setattr(toolkit, "call", call)
    tool = _tool(toolkit)
    title = """'");raise RuntimeError() #"""
    fields = {"app_id": 0, "window": 4, "labels": [title, "Job"], "button": "Open\nitem"}
    assert asyncio.run(tool.invoke(fields)) is call.return_value
    call.assert_awaited_once()
    name, request = call.call_args.args
    assert name == "computer_use"
    statement, = ast.parse(request["code"]).body
    assert ast.unparse(statement.value.func) == "computer.app(0).click_when_ready"
    values = {item.arg: ast.literal_eval(item.value) for item in statement.value.keywords}
    assert values == {"labels": fields["labels"], "button": fields["button"], "window": 4, "timeout": 30}


def test_stream_routes_through_ordinary_computer_use(monkeypatch):
    toolkit = ComputerUseToolkit()
    call = AsyncMock(return_value=object())
    monkeypatch.setattr(toolkit, "call", call)

    async def collect():
        fields = {"app_id": 0, "window": 1, "labels": ["Job"], "button": "Open"}
        return [item async for item in _tool(toolkit).stream(fields)]

    assert asyncio.run(collect()) == [call.return_value]
    call.assert_awaited_once()
    assert call.call_args.args[0] == "computer_use"


@pytest.mark.parametrize("update", [
    {"app_id": False}, {"window": -1}, {"labels": "A"}, {"labels": []}, {"labels": [" "]},
    {"button": None}, {"timeout": float("nan")}, {"timeout": 120}, {"code": "unrequested"},
])
def test_malformed_tool_arguments_do_not_hit_desktop(monkeypatch, update):
    toolkit = ComputerUseToolkit()
    call = AsyncMock()
    monkeypatch.setattr(toolkit, "call", call)
    args = {"app_id": 1, "window": 2, "labels": ["A"], "button": "View", **update}
    result = asyncio.run(_tool(toolkit).invoke(args))
    assert not result.success
    call.assert_not_called()


def test_no_new_tool_for_custom_mcp_or_restricted_window():
    custom = ComputerUseToolkit(AgentConfig(mcp=McpConfig(command="other")))
    assert "click_when_ready" not in {tool.card.name for tool in custom.tools}
    scoped = ComputerUseToolkit(AgentConfig(allow_global_input=False), window_scope=object())
    assert [tool.card.name for tool in scoped.tools] == ["computer_use"]


def test_offer_pending_row_guidance_without_selecting_a_button():
    from computer_use_agent.conditional_click import guidance

    tree = "AX: collected\n1 row\n 2 text X | 3 button (disabled) Open"
    assert "click_when_ready" in guidance(tree)
    assert "Open" not in guidance(tree)
    assert "element" in guidance(tree)
    assert not guidance("AX: collected\n1 button (disabled) Open")
    assert not guidance("AX: collected\n1 row\n 2 text X | 3 button Open")
    assert not guidance("2 text X | 3 button (disabled) Open")


def test_toolkit_adds_guidance_to_returned_content_and_keeps_raw_receipt(monkeypatch):
    from mcp.types import CallToolResult, TextContent

    emitted = []
    toolkit = ComputerUseToolkit(on_event=lambda kind, data: emitted.append(kind))
    tree = "AX: collected\n2 text A | 3 button (disabled) View"
    answer = CallToolResult(content=[TextContent(type="text", text=tree)])
    transport = AsyncMock(return_value=answer)
    monkeypatch.setattr(toolkit.connection, "call", transport)
    result = asyncio.run(toolkit.call("computer_use", {"code": "app.read()"}))
    assert "click_when_ready" in result.data["content"]
    assert result.data["mcp_result"]["content"][0]["text"] == tree
    assert emitted.count("conditional_click_hint") == 1
    transport.assert_awaited_once()


def test_only_plain_string_literals_reach_the_transport():
    from computer_use_agent.conditional_click import request

    class Label(str):
        def __repr__(self):
            raise AssertionError("A custom representation must not reach the script")

    fields = {"app_id": 1, "window": 2, "labels": [Label("Job")], "button": Label("Open")}
    call = ast.parse(request(fields)["code"]).body[0].value
    arguments = {item.arg: ast.literal_eval(item.value) for item in call.keywords}
    assert arguments["labels"] == ["Job"] and arguments["button"] == "Open"


def test_hint_recognizes_repeated_row_controls_without_copying_screen_text():
    from computer_use_agent.conditional_click import guidance

    header = "AX: collected\n"
    rows = (
        "1 container\n 2 text A\n  3 button (collapsed) Open, Value: nothing\n"
        "4 container\n 5 text B\n  6 button (disabled, collapsed) Open, Actions: something"
    )
    hint = guidance(header + rows)
    assert "click_when_ready tool with app_id" in hint and "Open" not in hint
    assert "app.click_when_ready(window=window_ref, labels=[field_text], button=caption)" in hint
    assert "app.click_when_ready(app_id" not in hint
    assert not guidance(rows)
    assert not guidance(header + rows.replace("6 button", "3 button"))
    assert not guidance(header + rows.replace("Open, Actions", "Save, Actions"))
    assert not guidance(header + "1 button Open\n2 button Open")
    assert guidance(header + "2 text A | 3 button (disabled, collapsed) Open")
