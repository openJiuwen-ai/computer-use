# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from mcp.types import CallToolResult, TextContent
from openjiuwen.core.foundation.llm import ToolMessage
from openjiuwen.core.foundation.tool.schema import ToolOutput

from computer_use_agent import AgentConfig, ComputerUseToolkit, create_agent
from computer_use_agent.cli.journal import Journal
from computer_use_agent.history import MAX_TOOL_CHARS, compact_observations, remember_observations

from .conftest import answer, tool_call


def _tree(window, mode, body):
    return f'Window {window}, App: "Notes" (window scope).\nTree: {mode}\n{body}'


@pytest.mark.parametrize("errors", [(True, True), (True, False), (False, True)])
def test_agent_compacts_error_observations_without_losing_failure_evidence(model_server, tmp_path, errors):
    original = _tree(0, "full", "1 text field: Original title")
    delta = _tree(0, "diff", "~1 text field: Changed title")
    separate = _tree(0, "full", "1 text field: Separate baseline")
    other = _tree(1, "full", "2 text field: Other window")
    results = []
    for index, is_error in enumerate(errors, start=1):
        effect = "possible" if index == 1 else "partial"
        texts = [f"Action [dispatched]: #{index} click", original]
        if index == 1:
            texts.extend((delta, separate, other, "Printed evidence"))
        if is_error:
            texts.append(f"Error #{index}: observation failed after dispatch\nEffect: {effect}")
        results.append(
            CallToolResult(
                isError=is_error,
                content=[TextContent(type="text", text=text) for text in texts],
                _meta={
                    "computer-use": {
                        "progress": {
                            "executionId": index,
                            "completion": "finished",
                            "isError": is_error,
                            "failure": {"effect": effect} if is_error else {},
                        },
                    },
                },
            )
        )
    raw_results = [result.model_dump(mode="json", by_alias=True, exclude_none=True) for result in results]
    server = model_server([tool_call("first"), tool_call("second"), answer("Observed")])
    journal = Journal(tmp_path / "journal")

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
            on_event=journal.record,
        ) as agent:
            agent.toolkit.connection.call = AsyncMock(side_effect=results)
            await agent.invoke({"query": "Inspect the window after each operation."})

    try:
        asyncio.run(run())
    finally:
        journal.close()
    replies = [message["content"] for message in server.requests[-1]["messages"] if message["role"] == "tool"]
    assert len(replies) == 2
    assert "Original title" not in replies[0] and original in replies[1]
    assert "An identical full tree is retained in a later tool reply." in replies[0]
    for evidence in (delta, separate, other, "Printed evidence"):
        assert evidence in replies[0]
    for index, (reply, is_error) in enumerate(zip(replies, errors), start=1):
        assert f"Action [dispatched]: #{index} click" in reply
        assert reply.startswith("OUTCOME: unconfirmed")
        if is_error:
            effect = "possible" if index == 1 else "partial"
            assert f"Error #{index}: observation failed after dispatch\nEffect: {effect}" in reply
            assert "Observe the affected state before retrying" in reply
    events = [json.loads(line) for line in (journal.directory / "events.jsonl").read_text().splitlines()]
    assert [event["data"]["result"] for event in events if event["kind"] == "tool_result"] == raw_results
    assert [result.model_dump(mode="json", by_alias=True, exclude_none=True) for result in results] == raw_results


@pytest.mark.parametrize("shape", ["joined_error", "changed_message", "unsupported_block"])
def test_error_history_keeps_unseparated_or_unmatched_evidence(shape):
    tree = _tree(0, "full", "1 text field: Original title")
    texts = [tree, "Error: input unavailable"]
    if shape == "joined_error":
        texts = ["\n\n".join(texts)]
    blocks = [{"type": "text", "text": text} for text in texts]
    content = "\n\n".join(texts)
    if shape == "changed_message":
        content = "Framework error wrapper: " + content
    if shape == "unsupported_block":
        blocks.append({"type": "resource_link", "uri": "test://evidence"})
    first = ToolMessage(content=content, tool_call_id="first")
    second = ToolMessage(content=tree, tool_call_id="second")
    remember_observations(first, {"isError": True, "content": blocks})
    remember_observations(second, {"isError": False, "content": [{"type": "text", "text": tree}]})
    messages = [first, second]
    assert not compact_observations(messages)
    assert messages[0].content == content


@pytest.mark.parametrize("payload", [{"result": "Text", "detail": "Keep this field"}, {"result": {"nested": "Text"}}])
def test_error_conversion_keeps_structured_results(monkeypatch, tmp_path, payload):
    raw = CallToolResult(isError=True, content=[TextContent(type="text", text="Original MCP error")])
    converted = ToolOutput(success=False, data=payload, error="Framework error")
    monkeypatch.setattr("computer_use_agent.toolkit.extract_mcp_tool_result_content", lambda *args, **kwargs: converted)

    async def run():
        async with ComputerUseToolkit(AgentConfig(workspace=str(tmp_path))) as toolkit:
            toolkit.connection.call = AsyncMock(return_value=raw)
            return await toolkit.call("computer_use", {"code": "inspect"})

    output = asyncio.run(run())
    assert not output.success and output.error == "Framework error"
    assert json.loads(output.data["content"]) == payload
    assert output.data["mcp_result"] == raw.model_dump(mode="json", by_alias=True, exclude_none=True)
    assert converted.data == payload


def test_default_text_budget_keeps_diff_only_failure_evidence_in_model_request(model_server, tmp_path):
    delta = _tree(0, "diff", "~1 text field: Previous change\n" * 6000)
    assert len(delta) > MAX_TOOL_CHARS
    receipt = "Action [dispatched]: #1 click"
    error = "ComputerUseError: observation failed after dispatch\nEffect: possible"
    latest = _tree(0, "diff", "~1 text field: Latest change")
    results = [
        CallToolResult(
            isError=True,
            content=[TextContent(type="text", text=text) for text in (delta, receipt, error)],
            _meta={
                "computer-use": {
                    "progress": {
                        "executionId": 1,
                        "completion": "finished",
                        "isError": True,
                        "failure": {"effect": "possible"},
                    },
                },
            },
        ),
        CallToolResult(content=[TextContent(type="text", text=latest)]),
    ]
    raw_results = [result.model_dump(mode="json", by_alias=True, exclude_none=True) for result in results]
    server = model_server([tool_call("first"), tool_call("second"), answer("Observed")])
    journal = Journal(tmp_path / "journal")

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
            on_event=journal.record,
        ) as agent:
            agent.toolkit.connection.call = AsyncMock(side_effect=results)
            await agent.invoke({"query": "Inspect the affected window before deciding whether to retry."})

    try:
        asyncio.run(run())
    finally:
        journal.close()
    replies = [message["content"] for message in server.requests[-1]["messages"] if message["role"] == "tool"]
    assert len(replies) == 2
    assert len(replies[0]) < len(delta)
    assert "Tree: diff" in replies[0]
    assert "An earlier observation of this window is omitted" in replies[0]
    for evidence in (receipt, error, "OUTCOME: unconfirmed", "Observe the affected state before retrying"):
        assert evidence in replies[0]
    assert replies[1] == latest
    events = [json.loads(line) for line in (journal.directory / "events.jsonl").read_text().splitlines()]
    assert [event["data"]["result"] for event in events if event["kind"] == "tool_result"] == raw_results
    assert [result.model_dump(mode="json", by_alias=True, exclude_none=True) for result in results] == raw_results


@pytest.mark.parametrize("is_error", [False, True])
def test_element_fallback_is_bounded_in_actual_model_request(model_server, tmp_path, is_error):
    header = (
        "Element 915:\nTree: full\n"
        'Presentation fallback for 915: uncompressed collected facts (ValueError: "invalid local layout").\n'
    )
    original = header + "915 table cell: previous collected fact\n" * 2300
    latest = header + "915 table cell: latest collected fact\n" * 2600
    receipt = "Action [dispatched]: #1 press_key Down"
    printed = "Printed selection evidence: selected row"
    error = "ComputerUseError: observation failed after dispatch\nEffect: possible"
    results = [
        CallToolResult(
            isError=is_error,
            content=[TextContent(type="text", text=text) for text in (receipt, original, printed, error)],
        ),
        CallToolResult(content=[TextContent(type="text", text=latest)]),
    ]
    raw_results = [result.model_dump(mode="json", by_alias=True, exclude_none=True) for result in results]
    server = model_server([tool_call("first"), tool_call("second"), answer("Observed")])
    journal = Journal(tmp_path / "journal")

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
            on_event=journal.record,
        ) as agent:
            agent.toolkit.connection.call = AsyncMock(side_effect=results)
            await agent.invoke({"query": "Inspect the selected row after each operation."})

    try:
        asyncio.run(run())
    finally:
        journal.close()
    replies = [message["content"] for message in server.requests[-1]["messages"] if message["role"] == "tool"]
    assert len(replies) == 2
    assert sum(map(len, replies)) < MAX_TOOL_CHARS
    assert "dropped from the model's history" in replies[0]
    for evidence in (header, receipt, printed, error):
        assert evidence in replies[0]
    assert replies[1] == latest
    events = [json.loads(line) for line in (journal.directory / "events.jsonl").read_text().splitlines()]
    assert [event["data"]["result"] for event in events if event["kind"] == "tool_result"] == raw_results
    assert [result.model_dump(mode="json", by_alias=True, exclude_none=True) for result in results] == raw_results
