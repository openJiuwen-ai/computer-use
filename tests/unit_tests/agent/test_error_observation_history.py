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
    assert "An identical full tree appeared in a later tool reply." in replies[0]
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


@pytest.mark.parametrize("included", [True, False])
def test_budget_exhausted_terminal_diagnostic_reaches_model_once(model_server, tmp_path, included):
    error = "ComputerUseError: write refused after final frame\nEffect: none"
    body = "Printed evidence" + ("\n\n" + error if included else "")
    raw = CallToolResult(
        isError=True, content=[TextContent(type="text", text=body)],
        _meta={"computer-use": {"terminalDiagnostic": error, "observationBlocks": []}},
    )
    server = model_server([tool_call("step"), answer("Received")])

    async def run():
        async with create_agent(
            server.model(), config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
        ) as agent:
            agent.toolkit.connection.call = AsyncMock(return_value=raw)
            await agent.invoke({"query": "Report the step outcome."})

    asyncio.run(run())
    messages = [item["content"] for item in server.requests[-1]["messages"] if item["role"] == "tool"]
    assert len(messages) == 1
    assert messages[0].count(error) == 1 and "Printed evidence" in messages[0]
    assert raw.content[0].text == body


@pytest.mark.parametrize("completion, terminal", [("unknown", False), ("finished", False), ("unknown", True)])
def test_user_stop_with_receipts_reaches_model_without_retry_or_read_advice(model_server, tmp_path, completion, terminal):
    stop = "Execution stopped by the user (Esc)."
    receipt = "Action [dispatched]: #1 click"
    progress = {
        "executionId": 1,
        "completion": completion,
        "stopReason": "user_stopped",
        "isError": True,
        "receipts": [{"number": 1, "status": "dispatched"}],
    }
    metadata = {"progress": progress}
    if terminal:
        metadata["terminalDiagnostic"] = stop
    texts = [receipt] if terminal else [stop, receipt]
    raw = CallToolResult(
        isError=True,
        content=[TextContent(type="text", text=value) for value in texts],
        _meta={"computer-use": metadata},
    )
    server = model_server([tool_call("first"), answer("Stopped")])

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
        ) as agent:
            agent.toolkit.connection.call = AsyncMock(return_value=raw)
            await agent.invoke({"query": "Click the requested control."})
            agent.toolkit.connection.call.assert_awaited_once()

    asyncio.run(run())
    replies = [message["content"] for message in server.requests[-1]["messages"] if message["role"] == "tool"]
    assert replies == [f"{receipt}\n\n{stop}" if terminal else f"{stop}\n\n{receipt}"]


def test_dropped_baseline_gives_the_model_a_full_reread_after_continuing_diffs(model_server, tmp_path):
    from hashlib import sha256

    full = _tree(0, "full", "x" * (MAX_TOOL_CHARS - 800) + "\n2 button: Original")
    diff = _tree(0, "diff", "~1 text field: Changed title\n" * 36)
    unchanged = _tree(0, "unchanged", "")
    texts = (full, full, diff, unchanged)
    results = [
        CallToolResult(
            content=[TextContent(type="text", text=text)],
            _meta={"computer-use": {"observationBlocks": [{"index": 0, "sha256": sha256(text.encode()).hexdigest()}]}},
        )
        for text in texts
    ]
    server = model_server([*(tool_call(f"step{i}") for i in range(len(texts))), answer("Observed")])

    async def run():
        async with create_agent(
            server.model(), config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
        ) as agent:
            agent.toolkit.connection.call = AsyncMock(side_effect=results)
            await agent.invoke({"query": "Inspect the current Notes window."})

    asyncio.run(run())
    replies = [message["content"] for message in server.requests[-1]["messages"] if message["role"] == "tool"]
    assert "identical full tree" in replies[0]
    assert "dropped from the model's history" in replies[1] and "2 button: Original" not in replies[1]
    assert replies[2:] == [diff, unchanged]
    assert "is retained" not in replies[0]
    assert "full=True" in replies[1] and "same" in replies[1]
    assert [result.content[0].text for result in results] == list(texts)


def test_trimmed_ui_cannot_replace_receipts_from_two_interrupted_calls(model_server, tmp_path):
    from hashlib import sha256

    large = _tree(0, "diff", "~1 static text: No requested click sent\n" * 5000)
    failure = "ComputerUseError: surface retired\nEffect: none"
    records = [
        {"executionId": number, "completion": "finished", "receiptCount": count, "dispatchCount": count}
        for number, count in ((1, 1), (2, 0))
    ]
    result = CallToolResult(
        isError=True,
        content=[TextContent(type="text", text=body) for body in (large, failure)],
        _meta={"computer-use": {
            "progress": {"executionId": 3, "completion": "finished", "receiptCount": 0, "failure": {"effect": "none"}},
            "observationBlocks": [{"index": 0, "sha256": sha256(large.encode()).hexdigest()}],
            "earlierInterruptedProgress": records[:1], "interruptedProgress": records[-1],
        }},
    )
    current = CallToolResult(content=[TextContent(type="text", text="Current local view")])
    server = model_server([tool_call("first"), tool_call("second"), answer("Observed")])

    async def run():
        async with create_agent(server.model(), config=AgentConfig(workspace=str(tmp_path), check_desktop=False)) as agent:
            agent.toolkit.connection.call = AsyncMock(side_effect=[result, current])
            await agent.invoke({"query": "Confirm the latest result."})

    asyncio.run(run())
    earlier, latest = [message["content"] for message in server.requests[-1]["messages"] if message["role"] == "tool"]
    assert "dropped from the model's history" in earlier and "NOT SENT" not in earlier
    assert failure in earlier and "Execution #1" in earlier and "Execution #2" in earlier
    assert "1 dispatched" in earlier and "Do not replay" in earlier
    assert latest == "Current local view"


@pytest.mark.parametrize("carrier", ["empty", "reset", "reset_without_stop", "timeout", "read"])
def test_lost_replies_survive_an_empty_call_reset_error_or_read_and_later_budget(model_server, tmp_path, carrier):
    from computer_use_mcp.progress import ProgressHistory, interruption_notice

    history = ProgressHistory()
    stopped = carrier != "reset_without_stop"
    reset = carrier.startswith("reset")
    records = []
    for number in range(1, 17):
        history.start(number, 1)
        history.current.record_receipt({"number": 1, "target": f"Button {number}", "status": "dispatched"})
        records.append(history.finish("unknown" if number == 16 else "finished", stopped=number == 16 and stopped))

    metadata = {"earlierInterruptedProgress": records[:-1], "interruptedProgress": records[-1]}
    first = tool_call("read current state")
    if reset:
        first["tool_calls"][0]["function"] = {"name": "computer_use_reset", "arguments": "{}"}
        body = "Execution session reset." + interruption_notice({"progress": records[-1]})
    else:
        history.start(17, 2)
        metadata["progress"] = history.finish("unknown" if carrier == "timeout" else "finished")
        body = {"empty": "", "timeout": "Timed out.", "read": _tree(1, "unchanged", "")}[carrier]
    result = CallToolResult(
        content=[TextContent(type="text", text=body)] if body else [],
        isError=carrier == "timeout",
        _meta={"computer-use": metadata},
    )
    large = _tree(1, "full", "x" * MAX_TOOL_CHARS)
    next_result = CallToolResult(content=[TextContent(type="text", text=large)])
    server = model_server([first, tool_call("later"), answer("Observed")])

    raw = result.model_dump(mode="json", by_alias=True, exclude_none=True)
    events = []

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
            on_event=lambda kind, data: events.append((kind, data)),
        ) as agent:
            agent.toolkit.connection.call = AsyncMock(side_effect=[result, next_result])
            await agent.invoke({"query": "Report the known state."})

    asyncio.run(run())
    assert next(data["result"] for kind, data in events if kind == "tool_result") == raw
    assert result.model_dump(mode="json", by_alias=True, exclude_none=True) == raw
    for request in server.requests[-2:]:
        received = next(item["content"] for item in request["messages"] if item["role"] == "tool")
        assert received.count("Execution #16 ") == 1 and "Execution #1 " in received
        assert received.count("1 dispatched") == 16
        assert "OUTCOME:" not in received
        if stopped:
            assert received.endswith("stopped by the user. Do not continue.")
            assert "retry" not in received and "replay" not in received and "Read the window" not in received
        else:
            assert "Do not replay" in received and "stopped by the user" not in received
        if reset:
            assert received.startswith("Execution session reset.")
        elif carrier == "read":
            assert received.startswith(body)


def test_older_stopped_tree_can_shrink_without_inventing_reread_advice(model_server, tmp_path):
    from hashlib import sha256

    large = _tree(1, "full", "x" * MAX_TOOL_CHARS)
    receipt = "Action [dispatched]: #1 click"
    stop = "Execution stopped by the user (Esc)."
    result = CallToolResult(
        isError=True,
        content=[TextContent(type="text", text=body) for body in (receipt, large, stop)],
        _meta={"computer-use": {
            "observationBlocks": [{"index": 1, "sha256": sha256(large.encode()).hexdigest()}],
            "progress": {"executionId": 7, "completion": "unknown", "stopReason": "user_stopped", "dispatchCount": 1},
        }},
    )
    later = CallToolResult(content=[TextContent(type="text", text="New user request")])
    server = model_server([tool_call("step"), tool_call("later"), answer("Stopped")])

    async def run():
        async with create_agent(server.model(), config=AgentConfig(workspace=str(tmp_path), check_desktop=False)) as agent:
            agent.toolkit.connection.call = AsyncMock(side_effect=[result, later])
            await agent.invoke({"query": "Report the state."})

    asyncio.run(run())
    earlier = next(message["content"] for message in server.requests[-1]["messages"] if message["role"] == "tool")
    assert receipt in earlier and earlier.endswith(stop)
    assert "dropped from the model's history" in earlier
    assert "repeat app.read" not in earlier and "Read the window" not in earlier


def test_dropped_stopped_image_keeps_its_label_without_recommending_new_capture():
    from types import SimpleNamespace

    from openjiuwen.core.foundation.llm.schema.message import UserMessage
    from openjiuwen.core.single_agent.rail.base import ToolCallInputs

    from computer_use_agent.history import trim_screenshots
    from computer_use_agent.rails import ComputerUseRail

    stopped = {"executionId": 3, "stopReason": "user_stopped"}
    raw = {"content": [{"type": "image"}], "_meta": {"computer-use": {"progress": stopped}}}
    inputs = ToolCallInputs(
        tool_name="computer_use",
        tool_result=ToolOutput(success=False, data={"execution_progress": stopped, "mcp_result": raw}),
        tool_msg=ToolMessage(content="Stopped", tool_call_id="stop"),
    )
    asyncio.run(ComputerUseRail(None).after_tool_call(SimpleNamespace(inputs=inputs)))
    image = [
        {"type": "text", "text": "Image 3.1"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,AQ=="}},
    ]
    messages = [inputs.tool_msg, UserMessage(content=image)]
    assert trim_screenshots(messages, keep=0)
    label, omitted = messages[1].content
    assert label["text"] == "Image 3.1" and "Screenshot dropped" in omitted["text"]
    assert "Capture the surface again" not in omitted["text"]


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
