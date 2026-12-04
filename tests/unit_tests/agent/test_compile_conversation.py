# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Conversation-level reuse on a restarted agent, across subtasks and after a lost receipt."""

import asyncio
import json
from unittest.mock import AsyncMock, Mock, call

import pytest
from mcp.types import CallToolResult, TextContent

from computer_use_agent import AgentConfig, create_agent
from computer_use_agent.compile import calc
from computer_use_agent.compile.compiler import Compiler
from computer_use_agent.compile.history import CompileHistory

from .conftest import answer, tool_call


def _tool(name, **arguments):
    reply = tool_call("")
    reply["tool_calls"][0]["function"].update(name=name, arguments=json.dumps(arguments))
    return reply


def test_restarted_agent_finds_source_and_discussed_method(tmp_path):
    compiler = Compiler(tmp_path, None, lambda *_: None)
    source = compiler.begin("saved", "conversation", "Read Calculator display")
    compiler.record(
        source,
        {"code": "app.read()"},
        {"mcp_result": {"content": [{"type": "text", "text": "Display 42"}]}},
    )
    compiler.finish(source, {"result_type": "answer", "output": "42"})
    compiler.history.discuss("conversation", "calculator.read_display", "revision1")
    restarted = Compiler(tmp_path, None, lambda *_: None)
    assert restarted.last_task_id == "saved"
    assert restarted.latest_source(conversation_id="conversation").calls == source.calls
    assert restarted.latest_source(task_id="saved").query == source.query
    assert restarted.history.discussion("conversation") == {
        "program_id": "calculator.read_display",
        "version": "revision1",
    }
    assert restarted.latest_source(conversation_id="another") is None
    assert restarted.history.discussed("another") is None


@pytest.mark.parametrize("scope", [{"scope": "subtask"}, {}], ids=["subtask", "unspecified"])
def test_partial_method_keeps_remaining_steps_and_pins_selection(model_server, tmp_path, scope):
    document = str(tmp_path / "Budget.xlsx")
    parameters = {"document": document, "sheet": "Data", "range": "B3", "decimals": 2}
    formatting = "calc.format_number_range"
    reading = "calc.read_totals"
    server = model_server(
        [
            tool_call("print('inspect the selected sheet')"),
            _tool("run_compiled", program_id=formatting, parameters=parameters, reply_language="en", **scope),
            _tool("run_compiled", program_id=reading, parameters={"sheet": "Data"}, scope="subtask"),
            answer("Data!B3 is formatted and the total is 17."),
        ]
    )
    config = AgentConfig(workspace=str(tmp_path), compile_dir=str(tmp_path / "library"), check_desktop=False)
    offered = [{"program_id": formatting, "version": "format01"}, {"program_id": reading, "version": "read02"}]
    reply = {"status": "succeeded", "effect": "confirmed", "detail": "verified", "fallback_allowed": False}
    formatted = {
        **reply,
        "parameters": parameters,
        "definition": {"acceptance": calc.ACCEPTANCE, "version": "format01"},
    }
    read = {**reply, "value": 17, "effect": "none", "definition": {"version": "read02"}}

    async def scenario():
        async with create_agent(server.model(), config=config) as agent:
            agent.toolkit.connection.call = AsyncMock(
                return_value=CallToolResult(content=[TextContent(type="text", text="selected Data")])
            )
            compiler = agent.toolkit.compiler
            compiler.catalog = Mock(return_value=offered)
            compiler.run = AsyncMock(side_effect=[formatted, read])
            reply = await agent.invoke(
                {
                    "query": "Inspect the selected sheet, format B3 to two decimals, then report the total.",
                    "conversation_id": "a",
                }
            )
            assert reply["output"] == "Data!B3 is formatted and the total is 17."
            assert compiler.run.await_args_list == [
                call(formatting, parameters, version="format01"),
                call(reading, {"sheet": "Data"}, version="read02"),
            ]
            assert compiler.history.discussed("a") == reading
            for request in server.requests:
                if request.get("tools"):
                    assert "run_compiled" in {tool["function"]["name"] for tool in request["tools"]}

    asyncio.run(scenario())


def test_followup_resolves_discussion_and_stops_unknown_duplicate(model_server, tmp_path):
    library = tmp_path / "library"
    draft = "draft-current"
    CompileHistory(library).discuss("chat", draft)
    args = {"program_id": draft, "parameters": {"operand": 12}}
    server = model_server([_tool("run_compiled", **args), _tool("run_compiled", **args), answer("Effect unknown.")])
    config = AgentConfig(workspace=str(tmp_path), compile_dir=str(library), check_desktop=False)

    async def scenario():
        async with create_agent(server.model(), config=config) as agent:
            compiler = agent.toolkit.compiler
            compiler.catalog = Mock(return_value=[{"program_id": draft, "status": "ready_to_validate"}])
            compiler.run = AsyncMock(
                return_value={
                    "status": "unconfirmed",
                    "detail": "Receipt lost",
                    "effect": "unknown",
                    "fallback_allowed": False,
                }
            )
            await agent.invoke({"query": "好的，用12验证", "conversation_id": "chat"})
            compiler.catalog.assert_called_once_with(query="好的，用12验证", include_drafts=True, preferred=draft)
            compiler.run.assert_awaited_once_with(draft, {"operand": 12}, version=None)

    asyncio.run(scenario())


def test_revise_matches_discussed_method_after_restart(model_server, tmp_path):
    program_id = "calculator.calculate"
    library = tmp_path / "library"
    CompileHistory(library).discuss("chat", program_id, "first")
    server = model_server([_tool("compile_task", program_id=program_id, instruction="Also require a date argument")])
    config = AgentConfig(workspace=str(tmp_path), compile_dir=str(library), check_desktop=False)

    async def scenario():
        async with create_agent(server.model(), config=config) as agent:
            compiler = agent.toolkit.compiler
            compiler.catalog = Mock(return_value=[{"program_id": program_id, "version": "first"}])
            compiler.compile_task = AsyncMock(
                return_value={
                    "id": program_id,
                    "version": "second",
                    "status": "published",
                    "path": str(tmp_path),
                    "method": "calculate",
                }
            )
            result = await agent.invoke(
                {"query": "Make that function support negative numbers.", "conversation_id": "chat"}
            )
            assert "second" in result["output"]
            compiler.compile_task.assert_awaited_once_with(
                agent._compile_model,
                None,
                conversation_id="chat",
                parameters=None,
                program_id=program_id,
                instruction="Make that function support negative numbers.",
            )
            assert compiler.history.discussion("chat")["version"] == "second"

    asyncio.run(scenario())


def test_corrupt_history_preserves_task_and_method_results(model_server, tmp_path):
    history = CompileHistory(tmp_path)
    history.path.write_bytes(b"corrupted database")
    server = model_server(
        [
            tool_call("print('result')"),
            answer("result"),
            _tool("run_compiled", program_id="calculator.read_display", parameters={}, scope="whole_task"),
        ]
    )
    config = AgentConfig(workspace=str(tmp_path), compile_dir=str(tmp_path), check_desktop=False)

    async def scenario():
        async with create_agent(server.model(), config=config) as agent:
            agent.toolkit.connection.call = AsyncMock(
                return_value=CallToolResult(content=[TextContent(type="text", text="result")])
            )
            compiler = agent.toolkit.compiler
            compiler.catalog = Mock(return_value=[{"program_id": "calculator.read_display", "version": "1"}])
            turn = await agent.invoke({"query": "Read the current result", "conversation_id": "unavailable"})
            assert turn["output"] == "result"
            compiler.run = AsyncMock(
                return_value={
                    "status": "succeeded",
                    "detail": "verified",
                    "effect": "none",
                    "value": 17,
                    "fallback_allowed": False,
                }
            )
            turn = await agent.invoke({"query": "Read Calculator display", "conversation_id": "another"})
            assert turn["output"] == "17"
            compiler.run.assert_awaited_once()

    asyncio.run(scenario())


def test_gui_request_offers_matching_method_first_without_changing_normal_prompt(model_server, tmp_path):
    server = model_server([answer("First"), answer("Second")])
    config = AgentConfig(workspace=str(tmp_path), compile_dir=str(tmp_path / "library"), check_desktop=False)
    program_id = "calc.format_number_range"
    metadata = {"program_id": program_id, "version": "1", "when_to_use": "Set decimals in a Calc range."}

    async def scenario():
        async with create_agent(server.model(), config=config) as agent:
            agent.toolkit.compiler.catalog = Mock(side_effect=[[metadata], None])
            await agent.invoke(
                {"query": "请通过 LibreOffice Calc 界面把 B3 显示为两位小数，再报告 A1。", "conversation_id": "calc"}
            )
            await agent.invoke({"query": "Open a terminal window.", "conversation_id": "terminal"})

    asyncio.run(scenario())
    matched, other = [r for r in server.requests if r.get("tools")]
    normal_tools = [tool["function"] for tool in other["tools"]]
    matched_tools = [tool["function"] for tool in matched["tools"]]
    assert [t["name"] for t in normal_tools] == ["computer_use", "computer_use_reset", "route_task"]
    assert [t for t in matched_tools if t["name"] in {n["name"] for n in normal_tools}] == normal_tools
    preferred = matched_tools[0]
    assert preferred["name"] == "run_compiled"
    description = preferred["description"]
    assert all(term in description for term in (program_id, "GUI", "SDK", "scope=subtask"))
    assert matched["messages"][0] == other["messages"][0]


def test_compile_tool_exposes_only_existing_method_ids_to_revise(tmp_path):
    from types import SimpleNamespace

    from openjiuwen.core.foundation.tool.schema import ToolInfo

    from computer_use_agent.rails import ComputerUseRail

    compiler = Compiler(tmp_path, None, lambda *_: None)
    source = compiler.begin(None, "conversation", "Compile the last task")
    source.can_compile = True
    compiler.turn.set(source)
    rail = ComputerUseRail(SimpleNamespace(compiler=compiler))
    tool = ToolInfo(
        name="compile_task", parameters={"type": "object", "properties": {"program_id": {"type": "string"}}}
    )
    for catalog in ([], [{"program_id": "editor.append"}]):
        source.offered = catalog
        ctx = SimpleNamespace(context=None, inputs=SimpleNamespace(tools=[tool]))
        asyncio.run(rail.before_model_call(ctx))
        properties = ctx.inputs.tools[0].parameters["properties"]
        if catalog:
            assert properties["program_id"]["enum"] == ["editor.append"]
        else:
            assert "program_id" not in properties
