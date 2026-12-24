# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local failure messages use only counts, fixed classifications and SDK progress."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from desktop_fixture import desktop_call

from computer_use_agent.realtime.executor import DesktopExecutor
from computer_use_agent.realtime.metrics import RealtimeMetrics
from computer_use_agent.realtime.session import FunctionCall
from computer_use_agent.realtime.task import DesktopTask


def _tool(*results, **kwargs):
    tool = SimpleNamespace(card=SimpleNamespace(name="computer_use", description="", input_params={}))
    toolkit = SimpleNamespace(tools=[tool], call=desktop_call(*results))
    metrics = RealtimeMetrics()
    return DesktopExecutor(toolkit, metrics=metrics, goal_hint="PRIVATE GOAL", **kwargs), metrics


def _call(key, code="app.read(window=w)"):
    return FunctionCall(key, "computer_use", {"title": "PRIVATE TITLE", "code": code})


def _result(error="", *, read=False, **progress):
    raw = {"content": [{"text": "PRIVATE"}], "_meta": {"computer-use": {}}}
    if error:
        raw["_meta"]["computer-use"]["terminalDiagnostic"] = error
    if read:
        raw["_meta"]["computer-use"]["readback"] = [[0, 0, 7]]
    facts = {"completion": "finished", "isError": bool(error), "receiptCount": 0, **progress}
    data = {"content": "PRIVATE", "execution_progress": facts, "mcp_result": raw}
    return SimpleNamespace(success=not error, data=data, error=error)


def test_two_lookup_errors_and_their_retries_explain_all_four_calls_without_echoing_input():
    apps = _result("AttributeError: 'list' object has no attribute 'apps'")
    windows = _result("AttributeError: windows")
    executor, metrics = _tool(apps, apps, windows, windows)
    for i in range(4):
        code = "computer.list_apps()" + (".apps[0]" if i < 2 else "[0].windows()")
        output = asyncio.run(executor.execute(_call(str(i), code)))
        assert "failure_detail" not in json.loads(output.content)
    report = metrics.failure_detail
    assert "第 1–2 次" in report and "应用列表" in report
    assert "第 3–4 次" in report and "窗口" in report
    assert "第 1–4 次均未收到桌面写入回执" in report and metrics.failure_kind == "windows"
    assert "PRIVATE" not in report and "computer.list_apps" not in report


def test_confirmed_read_can_be_shown_before_opaque_failure_but_stdout_cannot():
    executor, metrics = _tool(_result(read=True), _result(), _result("TypeError: PRIVATE"))
    for i in range(3):
        asyncio.run(executor.execute(_call(str(i), "print('PRIVATE')")))
    report = metrics.failure_detail
    assert "第 1 次" in report and "读取" in report and "第 2 次" not in report
    assert "第 3 次" in report and "PRIVATE" not in report
    assert metrics.failure_kind == "tool_error"


@pytest.mark.parametrize("effect", ["possible", "partial"])
def test_failed_script_can_have_both_verified_and_uncertain_effects(effect):
    receipt = {"status": "verified", "intent": "click", "detail": "PRIVATE", "target": "PRIVATE"}
    failure = {"effect": effect, "code": "PRIVATE", "target": "PRIVATE"}
    executor, metrics = _tool(_result("PRIVATE", receipts=[receipt], failure=failure))
    asyncio.run(executor.execute(_call("a", "PRIVATE")))
    assert "点击" in metrics.failure_detail and "已核实" in metrics.failure_detail
    assert ("部分" if effect == "partial" else "不确定") in metrics.failure_detail
    assert "PRIVATE" not in metrics.failure_detail
    assert "未收到桌面写入回执" not in metrics.failure_detail


def test_lost_result_preserves_dispatch_and_a_rejected_target_is_not_counted():
    executor, metrics = _tool(OSError("PRIVATE"), check_target=AsyncMock(side_effect=[False, True]))
    with pytest.raises(RuntimeError):
        asyncio.run(executor.execute(_call("a")))
    assert metrics.failure_kind == "not_sent" and "未派发" in metrics.failure_detail
    with pytest.raises(OSError):
        asyncio.run(executor.execute(_call("b")))
    assert metrics.failure_kind == "no_receipt" and "第 1 次" in metrics.failure_detail
    assert "已派发" in metrics.failure_detail and "PRIVATE" not in metrics.failure_detail


def test_readback_after_failure_and_follow_up_clear_old_details():
    executor, metrics = _tool(_result("PRIVATE"), _result(read=True), _result("PRIVATE"))
    asyncio.run(executor.execute(_call("a")))
    assert metrics.failure_detail
    asyncio.run(executor.execute(_call("b")))
    assert not metrics.failure_detail and not metrics.failure_kind
    asyncio.run(executor.execute(_call("c")))
    executor.start_follow_up()
    assert not metrics.failure_detail and not metrics.failure_kind


def test_call_limit_distinguishes_pending_request_from_prior_dispatched_click():
    receipt = {"status": "dispatched", "intent": "click", "target": "PRIVATE"}
    executor, metrics = _tool(_result(receipts=[receipt]))
    task = DesktopTask(executor, Mock())
    asyncio.run(executor.execute(_call("a", "click()")))
    assert asyncio.run(task.review(None, (_call("b"),), remaining=0, final_frame=False))
    assert task.outcome == "unverified" and metrics.failure_kind == "call_limit"
    assert "点击已派发" in metrics.failure_detail and "未派发" in metrics.failure_detail
    assert "剩余 0 次" in metrics.failure_detail and "PRIVATE" not in metrics.failure_detail


@pytest.mark.parametrize("evidence", [True, False])
def test_rejected_final_reports_explain_correction_limit_without_citing_model_claims(evidence):
    executor, metrics = _tool()
    task = DesktopTask(executor, Mock())
    session = SimpleNamespace(submit_results=AsyncMock(), reprompt=AsyncMock())
    for i in range(3):
        final = FunctionCall(str(i), "finish_task", {"status": "completed", "message": "PRIVATE"})
        assert asyncio.run(task.review(session, (final,) if evidence else (), remaining=2, final_frame=False))
    assert task.outcome == "unverified" and not task.message
    assert metrics.failure_kind == ("no_evidence" if evidence else "no_decision")
    assert "2 次纠偏" in metrics.failure_detail and "PRIVATE" not in metrics.failure_detail


def test_stopped_script_keeps_returned_receipt_instead_of_claiming_a_missing_reply():
    from computer_use_agent.realtime.executor import UserStopped

    receipt = {"status": "dispatched", "intent": "key", "target": "PRIVATE"}
    executor, metrics = _tool(_result("PRIVATE", receipts=[receipt], stopReason="user_stopped"))
    with pytest.raises(UserStopped):
        asyncio.run(executor.execute(_call("a")))
    assert "按键已派发" in metrics.failure_detail and "尚未收到回执" not in metrics.failure_detail
    assert "PRIVATE" not in metrics.failure_detail


@pytest.mark.parametrize("kind, expected", [("permission_required", "权限"), ("blocked_by_modal", "对话框")])
def test_native_failure_categories_are_allowed_but_unknown_diagnostics_are_not(kind, expected):
    executor, metrics = _tool(_result("PRIVATE", failure={"code": kind, "effect": "none", "target": "PRIVATE"}))
    asyncio.run(executor.execute(_call("a")))
    assert metrics.failure_kind == kind and expected in metrics.failure_detail
    assert "PRIVATE" not in metrics.failure_detail


def test_completing_on_later_utterance_does_not_keep_previously_deferred_quota_warning():
    executor, metrics = _tool()
    task = DesktopTask(executor, Mock())
    asyncio.run(task.review(None, (_call("a"),), remaining=0, final_frame=False))
    task.outcome = None
    executor.start_follow_up()
    final = FunctionCall("b", "finish_task", {"status": "answered", "message": "PRIVATE"})
    assert asyncio.run(task.review(None, (final,), remaining=0, final_frame=False))
    assert task.outcome == "answered" and not metrics.failure_kind and not metrics.failure_detail


def test_blocked_task_identifies_the_last_sdk_window_read_without_its_title():
    result = _result(read=True)
    raw = result.data["mcp_result"]
    text = 'Window 8: "PRIVATE", App: "PRIVATE"'
    result.data["content"] = text
    raw["content"][0]["text"] = text
    raw["_meta"]["computer-use"]["readback"] = [[0, 0, len(text)]]
    executor, metrics = _tool(result)
    asyncio.run(executor.execute(_call("a")))
    task = DesktopTask(executor, Mock())
    final = FunctionCall("b", "finish_task", {"status": "blocked", "message": "PRIVATE"})
    assert asyncio.run(task.review(None, (final,), remaining=1, final_frame=False))
    assert "窗口状态" in metrics.failure_detail and "PRIVATE" not in metrics.failure_detail


def test_failed_sdk_lookup_reaches_the_panel_and_only_the_fixed_kind_reaches_the_session_log(monkeypatch, tmp_path):
    from test_incremental import stream_fixture

    from computer_use_agent import ComputerUseToolkit

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)

        async def fail(self, name, inputs, *, before_dispatch):
            assert before_dispatch()
            return _result("AttributeError: windows")

        monkeypatch.setattr(ComputerUseToolkit, "call", fail)
        monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
        async with asyncio.timeout(10):
            await emit("start", kind="text", text="PRIVATE", execute=True)
            await peer.requests.get()
            peer.complete(("computer_use", "a", {"code": "computer.list_apps()[0].windows()"}))
            await peer.requests.get()
            peer.complete(("finish_task", "b", {"status": "blocked", "message": "无法找到窗口。"}))
            await stream.job
        assert "窗口" in events[-1]["detail"] and "PRIVATE" not in events[-1]["detail"]
        assert "detail" not in peer.outputs()["a"]
        files = list((tmp_path / "realtime").glob("session-*.jsonl"))
        assert len(files) == 1
        line = files[0].read_text()
        assert json.loads(line)["failure_kind"] == "windows"
        assert "PRIVATE" not in line and "list_apps" not in line

    asyncio.run(run())


@pytest.mark.parametrize("status", ["partial", "completed"])
def test_unverified_partial_fields_do_not_become_full_success(status):
    executor, metrics = _tool(_result(read=True))
    asyncio.run(executor.execute(_call("a")))
    task = DesktopTask(executor, Mock())
    fields = {"status": status, "message": "已找到记录", "evidence": "PRIVATE", "remaining": "尚未核对时区"}
    assert task._finish(fields, False)
    assert task.outcome == "partial" and "时区" in task.message and "桌面回读" in task.message
    assert "PRIVATE" not in metrics.failure_detail and "已读取" in metrics.failure_detail


def test_partial_report_needs_both_real_evidence_and_the_missing_fields():
    fields = {"status": "partial", "message": "已找到记录", "evidence": "PRIVATE"}
    executor, _ = _tool(_result(), _result(read=True))
    task = DesktopTask(executor, Mock())
    asyncio.run(executor.execute(_call("a", "print('PRIVATE')")))
    assert not task._finish(dict(fields, remaining="时区"), False)
    asyncio.run(executor.execute(_call("b")))
    assert not task._finish(fields, False)


def test_launch_and_write_receipts_survive_a_later_unverified_claim():
    launch = {"status": "verified", "intent": "launch"}
    write = {"status": "dispatched", "intent": "insert"}
    executor, metrics = _tool(_result(receipts=[launch, write]), _result())
    asyncio.run(executor.execute(_call("a")))
    asyncio.run(executor.execute(_call("b", "print('PRIVATE')")))
    executor.report.rejected("no_evidence", 2)
    assert "启动应用已核实" in metrics.failure_detail and "文字输入已派发" in metrics.failure_detail
    assert "PRIVATE" not in metrics.failure_detail


def test_script_bypass_rejection_keeps_prior_receipts_and_no_script_content():
    executor, metrics = _tool(_result(receipts=[{"status": "verified", "intent": "launch"}]))
    asyncio.run(executor.execute(_call("a")))
    task = DesktopTask(executor, Mock())
    task.corrections = 2
    assert asyncio.run(task.review(None, (_call("b", "import subprocess"),), remaining=None, final_frame=False))
    assert metrics.failure_kind == "script_policy" and "启动应用" in metrics.failure_detail
    assert "未派发" in metrics.failure_detail and "subprocess" not in metrics.failure_detail


def test_static_refusal_after_an_allowed_read_consumes_no_remaining_budget():
    executor, _ = _tool()
    task = DesktopTask(executor, Mock())
    batch = (_call("a"), _call("b", "import subprocess"))
    assert not asyncio.run(task.review(None, batch, remaining=1, final_frame=False))
    assert task.outcome is None


def test_undispatched_desktop_lookup_cannot_be_reported_as_a_conversational_answer():
    result = _result("tool refused")
    result.data["script_dispatched"] = False
    executor, _ = _tool(result)
    task = DesktopTask(executor, Mock())
    call = _call("a")
    assert not asyncio.run(task.review(None, (call,), remaining=None, final_frame=False))
    asyncio.run(executor.execute(call, before_dispatch=lambda: True))
    assert not executor.dispatched
    assert not task._finish({"status": "answered", "message": "No matching rows"}, False)
    assert task._finish({"status": "blocked", "message": "Cannot read the window"}, False)


def test_worker_startup_failure_is_a_sent_request_but_an_unstarted_script():
    executor, metrics = _tool(_result("Startup failed.", completion="not_started"))
    reply = asyncio.run(executor.execute(_call("start")))
    assert executor.dispatched and not reply.success
    assert reply.local["script_dispatched"] is False
    assert reply.local["execution_progress"]["completion"] == "not_started"
    payload = json.loads(reply.content)
    assert payload["dispatched"] is False and payload["error"]
    assert metrics.failure_kind == "not_sent" and "未派发" in metrics.failure_detail
