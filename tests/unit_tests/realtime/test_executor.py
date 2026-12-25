# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The realtime executor uses existing desktop tools without a live MCP or model."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock

import pytest
from desktop_fixture import desktop_call

from computer_use_agent.realtime.executor import DesktopExecutor, UserStopped
from computer_use_agent.realtime.session import FunctionCall


@pytest.fixture
def toolkit():
    def tool(name, fields):
        schema = {"type": "object", "properties": fields, "additionalProperties": False}
        card = SimpleNamespace(name=name, description=f"Use {name}", input_params=schema)
        return SimpleNamespace(card=card)

    tools = [
        tool("computer_use", {"code": {"type": "string"}, "title": {"type": "string"}}),
        tool("computer_use_reset", {}),
        tool("route_task", {}),
    ]
    output = SimpleNamespace(success=True, data={"content": "Done."}, error=None)
    return SimpleNamespace(tools=tools, call=desktop_call(return_value=output))


def _call(identifier="call-1", name="computer_use", **arguments):
    return FunctionCall(call_id=identifier, name=name, arguments=arguments)


def test_desktop_cards_and_partial_failure_without_media(toolkit):
    executor = DesktopExecutor(toolkit)
    assert tuple(spec.name for spec in executor.tools) == ("computer_use", "computer_use_reset")
    for spec, tool in zip(executor.tools, toolkit.tools):
        assert spec.parameters == tool.card.input_params
        assert spec.description == tool.card.description

    progress = {"executionId": 4, "completion": "unknown", "receipts": [{"status": "dispatched"}]}
    toolkit.call.return_value = SimpleNamespace(
        success=False,
        data={
            "content": "OUTCOME: unconfirmed\n已派发",
            "execution_progress": progress,
            "mcp_result": {"content": [{"type": "image", "data": "private image"}]},
            "multimodal": [{"data": "private image"}],
        },
        error="Disconnected",
    )
    call = _call(code="print(1)", title="  观察  ")
    result = json.loads(asyncio.run(executor.execute(call)).content)
    assert result == {
        "success": False,
        "content": "OUTCOME: unconfirmed\n已派发",
        "execution_progress": progress,
        "error": "Disconnected",
    }
    toolkit.call.assert_awaited_once_with("computer_use", {"code": "print(1)", "title": "观察"}, before_dispatch=ANY)
    assert call.arguments["title"] == "  观察  "


@pytest.mark.parametrize(
    "name,arguments",
    [
        ("route_task", {}),
        ("computer_use_reset", {"code": "print(1)"}),
        ("computer_use", {"extra": "foo", "code": "print(1)"}),
        ("computer_use", {}),
        ("computer_use", {"code": "\ufeff "}),
        ("computer_use", {"code": True}),
        ("computer_use", {"code": "x" * 65537}),
        ("computer_use", {"code": "pass", "title": None}),
        ("computer_use", {"code": "pass", "title": "  "}),
        ("computer_use", {"code": "pass", "title": "😀" * 101}),
    ],
)
def test_reject_invalid_input_before_desktop_access(toolkit, name, arguments):
    check = AsyncMock(return_value=None)
    executor = DesktopExecutor(toolkit, check_target=check)
    with pytest.raises(ValueError):
        asyncio.run(executor.execute(_call(name=name, **arguments)))
    check.assert_not_awaited()
    toolkit.call.assert_not_awaited()


def test_checks_target_under_dispatch_lock_and_blocks_duplicate_id(toolkit):
    events = []

    async def check():
        events.append("check")

    async def run_tool(name, arguments, *, before_dispatch):
        assert before_dispatch()
        events.append(name)
        await asyncio.sleep(0)
        events.append("done")
        return SimpleNamespace(success=True, data={"content": name}, error=None)

    async def run():
        toolkit.call.side_effect = run_tool
        executor = DesktopExecutor(toolkit, check_target=check)
        first = _call(code="print(1)")
        reset = _call("call-2", "computer_use_reset")
        outputs = await asyncio.gather(executor.execute(first), executor.execute(reset))
        assert json.loads(outputs[1].content) == {"success": True, "content": "computer_use_reset"}
        with pytest.raises(ValueError, match="duplicate"):
            await executor.execute(_call("call-2", code="print(2)"))

    asyncio.run(run())
    assert events == ["check", "computer_use", "done", "check", "computer_use_reset", "done"]


@pytest.mark.parametrize("error", [OSError("transport closed"), asyncio.CancelledError()])
def test_no_replay_after_unconfirmed_dispatch(toolkit, error):
    async def run():
        executor = DesktopExecutor(toolkit)
        call = _call(code="print(1)")
        toolkit.call = desktop_call(error)
        with pytest.raises(type(error)):
            await executor.execute(call)
        assert executor.dispatched
        with pytest.raises(ValueError, match="duplicate"):
            await executor.execute(call)

    asyncio.run(run())
    assert toolkit.call.await_count == 1


def test_lost_target_stops_before_dispatch(toolkit):
    check = AsyncMock(side_effect=[RuntimeError("target closed"), False])
    executor = DesktopExecutor(toolkit, check_target=check)
    with pytest.raises(RuntimeError, match="target closed"):
        asyncio.run(executor.execute(_call(code="print(1)")))
    with pytest.raises(RuntimeError):
        asyncio.run(executor.execute(_call("call-2", "computer_use_reset")))
    toolkit.call.assert_not_awaited()


def test_toolkit_image_note_does_not_claim_a_frame_was_forwarded(toolkit):
    toolkit.call.return_value = SimpleNamespace(
        success=True,
        data={
            "content": "Receipt\n\n1 image(s) attached as multimodal input.",
            "multimodal": [{"type": "image", "data_url": "private"}],
        },
        error=None,
    )
    executor = DesktopExecutor(toolkit)
    output = json.loads(asyncio.run(executor.execute(_call(code="print(1)"))).content)
    assert output["content"] == "Receipt\n\n1 image(s) omitted from this tool result."


def test_tool_reports_current_progress(toolkit):
    async def run():
        executor = DesktopExecutor(toolkit)
        left = json.loads((await executor.execute(_call(code="pass"))).content)
        toolkit.call.return_value = SimpleNamespace(
            success=False,
            data={"content": "Unconfirmed", "execution_progress": {"completion": "unknown"}},
            error="Lost",
        )
        right = json.loads((await executor.execute(_call("b", code="pass"))).content)
        assert left == {"success": True, "content": "Done."}
        assert right == {
            "success": False,
            "content": "Unconfirmed",
            "error": "Lost",
            "execution_progress": {"completion": "unknown"},
        }

    asyncio.run(run())


@pytest.mark.parametrize(
    "report",
    [
        {
            "script_dispatched": False,
            "mcp_result": {"_meta": {"computer-use": {"scriptDispatched": False, "stopReason": "user_stopped"}}},
        },
        {"interrupted_progress": {"stopReason": "user_stopped"}},
    ],
)
def test_stop_receipt_ends_realtime_even_without_current_progress(toolkit, report):
    toolkit.call.return_value.data.update(report)
    executor = DesktopExecutor(toolkit)
    with pytest.raises(UserStopped):
        asyncio.run(executor.execute(_call(code="print(1)")))
    assert executor.dispatched is report.get("script_dispatched", True)


def test_compaction_preserves_only_the_delivered_sdk_readback(toolkit):
    from computer_use_agent.compact import compact_blocks

    tree = "Window 4, Sample\nTree: full\n" + "\n".join(f'{n} button Save, Actions: "AXPress"' for n in range(5))
    blocks = [{"type": "text", "text": tree}]
    display = compact_blocks(blocks)
    compact = display[0]["text"]
    assert compact != tree
    meta = {"readback": [[0, 0, len(tree)]]}
    data = toolkit.call.return_value.data
    data.update(
        content=compact, display_blocks=display, mcp_result={"content": blocks, "_meta": {"computer-use": meta}}
    )
    executor = DesktopExecutor(toolkit)
    asyncio.run(executor.execute(_call(code="computer.observe()")))
    assert executor.readback == (compact,)
    assert blocks[0]["text"] == tree

    meta["readback"] = [[0, 0, len(tree) - 1]]
    asyncio.run(executor.execute(_call("partial", code="computer.observe()")))
    assert not executor.readback
    meta["readback"] = [[0, 0, len(tree)]]
    data["content"] = "Observation omitted."
    asyncio.run(executor.execute(_call("omitted", code="computer.observe()")))
    assert not executor.readback
    data["content"] = display[0]["text"] = "Unrelated output"
    asyncio.run(executor.execute(_call("unrelated", code="computer.observe()")))
    assert not executor.readback


@pytest.mark.parametrize("covered,tokens", [(False, None), (True, 32000), (True, 68000)])
def test_realtime_delivers_exact_tool_text_regardless_of_frame_or_usage(toolkit, covered, tokens):
    from computer_use_agent.realtime.metrics import RealtimeMetrics
    from computer_use_agent.realtime.session import Response

    tree = "Window 0, Sample\nTree: full\n" + "button 选项, Actions: AXPress\n" * 500
    tree += "link URL: https://example.test/" + "x" * 800 + "\n最后一项"
    meta = {"readback": [[0, 0, len(tree)]]}
    content = tree + "\nprinted success"
    toolkit.call.return_value.data.update(
        content=content,
        mcp_result={"content": [{"type": "text", "text": tree}], "_meta": {"computer-use": meta}},
    )
    metrics = RealtimeMetrics()
    metrics.record(Response(input_tokens=tokens))
    executor = DesktopExecutor(toolkit, metrics=metrics, follow_window=lambda *args, **kwargs: covered)
    output = asyncio.run(executor.execute(_call(code="app.read()"))).content
    assert json.loads(output)["content"] == content
    assert executor.readback == (tree,)
    summary = metrics.summary(completed=False)
    assert summary["tool_sent_chars"] == len(content)
    assert summary["tool_sent_bytes"] == len(output.encode())


def test_large_failed_result_retains_partial_effect_and_does_not_duplicate_tree(toolkit):
    text = "OUTCOME: partial\n" + "noise\n" * 2500 + "Error: input failed"
    progress = {"completion": "unknown", "receipts": [{"status": "dispatched"}]}
    toolkit.call.return_value = SimpleNamespace(
        success=False, data={"content": text, "execution_progress": progress}, error=text
    )
    executor = DesktopExecutor(toolkit)
    output = json.loads(asyncio.run(executor.execute(_call(code="act()"))).content)
    assert output["content"] == text and output["error"] == "See content"
    assert output["execution_progress"] == progress
    assert executor.uncertain and not executor.readback


def test_desktop_guidance_uses_actual_bindings_and_clickable_ids():
    from computer_use_agent.cli.realtime import desktop_instructions

    text = desktop_instructions(SimpleNamespace(app="Editor", window="Draft", allow_global_input=False))
    assert "app.read()" in text and "running" in text and "computer.list_apps()" in text
    assert "Value" in text and "URL" in text and 'visual="always"' in text
    assert "No global input" in text and "never guess" in text.lower()
