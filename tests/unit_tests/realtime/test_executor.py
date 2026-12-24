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


def test_typed_task_repeats_goal_and_call_count_without_turning_progress_into_success(toolkit):
    async def run():
        executor = DesktopExecutor(toolkit, task="完成两次观察")
        left = json.loads((await executor.execute(_call(code="pass"))).content)
        toolkit.call.return_value = SimpleNamespace(
            success=False,
            data={"content": "Unconfirmed", "execution_progress": {"completion": "unknown"}},
            error="Lost",
        )
        right = json.loads((await executor.execute(_call("b", code="pass"))).content)
        assert left["task"] == right["task"] == "完成两次观察"
        assert (left["tool_call_number"], right["tool_call_number"]) == (1, 2)
        assert left["result"] == {"success": True, "content": "Done."}
        assert right["result"] == {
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


@pytest.mark.parametrize("visual,limit", [(True, 3600), (False, 8000)])
def test_large_live_observation_keeps_actionable_rows_and_limits_evidence(toolkit, visual, limit):
    from computer_use_agent.realtime.metrics import RealtimeMetrics

    rows = ["Window 0, Sample", "Tree: full", "2 text field 地址, Focused: true"]
    rows.extend(f'{n} button 选项{n}, Actions: "AXPress"' for n in range(1000))
    rows.insert(670, "1061 text Value: 快充充电宝 一万毫安时")
    tree = "\n".join(rows)
    blocks = [{"type": "text", "text": tree}]
    meta = {"readback": [[0, 0, len(tree)]]}
    toolkit.call.return_value.data.update(
        content=tree + "\nprinted success",
        mcp_result={"content": blocks, "_meta": {"computer-use": meta}},
    )
    metrics = RealtimeMetrics()
    executor = DesktopExecutor(toolkit, visual=visual, metrics=metrics)
    output = asyncio.run(executor.execute(_call(code="app.read()", title="找充电宝"))).content
    content = json.loads(output)["content"]
    assert len(content) <= limit
    assert "1061 text Value: 快充充电宝 一万毫安时" in content and "Focused: true" in content
    assert "printed success" in content and "omitted" in content
    assert any("快充充电宝" in field for field in executor.readback)
    assert all(field in content for field in executor.readback)
    assert all("printed success" not in field and "omitted" not in field for field in executor.readback)
    assert "选项503," not in content and all("选项503," not in field for field in executor.readback)
    summary = metrics.summary(completed=False)
    assert summary["tool_source_chars"] == len(toolkit.call.return_value.data["content"])
    assert summary["tool_sent_chars"] == len(content)
    assert summary["tool_sent_bytes"] == len(output.encode())
    assert summary["tool_context_reductions"] == 1


def test_large_failed_result_retains_partial_effect_and_does_not_duplicate_tree(toolkit):
    text = "OUTCOME: partial\n" + "noise\n" * 2500 + "Error: input failed"
    progress = {"completion": "unknown", "receipts": [{"status": "dispatched"}]}
    toolkit.call.return_value = SimpleNamespace(
        success=False, data={"content": text, "execution_progress": progress}, error=text
    )
    executor = DesktopExecutor(toolkit)
    output = asyncio.run(executor.execute(_call(code="act()"))).content
    assert len(output) < 8500 and "OUTCOME: partial" in output and "Error: input failed" in output
    assert json.loads(output)["execution_progress"] == progress
    assert executor.uncertain and not executor.readback


def test_excerpt_keeps_first_substantive_value_after_toolbar_and_error_after_many_fields():
    from computer_use_agent.realtime.context import excerpt

    buttons = [f"{i} button 按钮{i}, Actions: AXPress" for i in range(150)]
    item = "160 text Value: 商品示例 双向快充 一万毫安时 专业版"
    assert item in excerpt("\n".join([*buttons, item, *buttons]), "打开第一个", visual=True)
    fields = [f"{i} text field input{i}" for i in range(900)]
    error = "Error: incomplete input"
    assert error in excerpt("\n".join([*fields, error]), visual=True)


def test_selected_window_in_large_catalogue_is_preserved(toolkit):
    rows = [f"app=5 window={i} '办公窗口{i}' (background app)" for i in range(500)]
    rows[357] = "app=5 window=357 '办公窗口报告' (foreground app)"
    toolkit.call.return_value.data["content"] = "\n".join(rows)
    executor = DesktopExecutor(toolkit, visual=True, window_title="办公窗口报告")
    value = asyncio.run(executor.execute(_call(code="computer.list_windows(app_name='Editor')")))
    assert rows[357] in json.loads(value.content)["content"]


def test_realtime_budget_tracks_covered_window_and_latest_usage(toolkit):
    from computer_use_agent.realtime.metrics import RealtimeMetrics
    from computer_use_agent.realtime.session import Response

    metrics = RealtimeMetrics()
    executor = DesktopExecutor(toolkit, visual=True, window_title="Draft", shared_app="Editor", metrics=metrics)
    fields = "\n".join(f"{i} button 草稿附录第{i}项" for i in range(650))

    def read(name, source, tokens):
        metrics.record(Response(input_tokens=tokens))
        toolkit.call.return_value.data["content"] = source
        return json.loads(asyncio.run(executor.execute(_call(name, code="app.read(window=w)"))).content)["content"]

    read("catalogue", "app=7 window=8 'Draft' (foreground app)", 100)
    shared = 'Window 8, App: "Editor" (window scope); computer.app(7).read(window=8).\nTree: full\n' + fields
    elsewhere = shared.replace("Window 8", "Window 9").replace("window=8", "window=9")
    assert len(read("elsewhere", elsewhere, 1200)) > 3600
    assert len(read("other", shared.replace("Editor", "Mail"), 1800)) > 3600
    assert len(read("covered", shared, 2200)) <= 3600
    assert len(read("busy", shared, 68000)) <= 1800
    assert 3000 < len(read("now", shared, 3200)) <= 3600
    assert len(read("unknown", elsewhere, None)) > 3600


def test_streaming_task_locally_guides_excerpt_without_echoing_the_task(toolkit):
    target = "跨区容量告警"
    tree = "\n".join(f"{i} button 例行维护任务编号{i}" for i in range(1300))
    toolkit.call.return_value.data["content"] = tree + f"\n1350 button {target}\n" + tree
    executor = DesktopExecutor(toolkit, goal_hint="检查跨区容量告警，说明异常原因")
    payload = json.loads(asyncio.run(executor.execute(_call(code="app.read()", title="查看列表"))).content)
    assert "task" not in payload and target in payload["content"]
    executor.new_goal()
    payload = json.loads(asyncio.run(executor.execute(_call("again", code="app.read()", title="查看列表"))).content)
    assert target not in payload["content"]


def test_desktop_guidance_uses_actual_bindings_and_clickable_ids():
    from computer_use_agent.realtime.context import desktop_instructions

    text = desktop_instructions(SimpleNamespace(app="Editor", window="Draft", allow_global_input=False))
    assert "app.read()" in text and "running" in text and "computer.list_apps()" in text
    assert "Value" in text and "URL" in text and 'visual="always"' in text
    assert "No global input" in text and "never guess" in text.lower()
