# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Realtime recovery needs actual MCP failure evidence and a fresh decision, not another desktop dispatch."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from desktop_fixture import desktop_call

from computer_use_agent.diagnosis import diagnose
from computer_use_agent.outcome import execution_facts
from computer_use_agent.realtime.executor import DesktopExecutor
from computer_use_agent.realtime.session import FunctionCall
from computer_use_agent.realtime.task import DesktopTask


def _call(key, code="app.reopen()"):
    return FunctionCall(key, "computer_use", {"code": code, "title": f"尝试 {key}"})


def _failed(
    reason="input_unavailable", diagnostic="ComputerUseError: The selected application is not running.", **extra
):
    progress = {"completion": "finished", "isError": True, "receiptCount": 0, "receipts": []}
    meta = {}
    if reason:
        progress["failure"] = {"code": reason, "target": "request", "effect": "none"}
    else:
        meta["terminalSuffixChars"] = len(diagnostic)
    progress.update(extra)
    source = "ModuleNotFoundError: No module named 'computer_sdk'\n" + diagnostic
    raw = {"content": [{"type": "text", "text": source}], "_meta": {"computer-use": meta}, "isError": True}
    data = {"content": source, "execution_progress": progress, "mcp_result": raw}
    return SimpleNamespace(success=False, data=data, error=diagnostic)


def _executor(*results, manual=False):
    tool = SimpleNamespace(card=SimpleNamespace(name="computer_use", description="", input_params={}))
    toolkit = SimpleNamespace(tools=[tool], call=desktop_call(*results))
    return DesktopExecutor(toolkit, task="查看详情" if manual else None)


@pytest.mark.parametrize(
    "code",
    [
        "import subprocess as runner\nrunner.run(['external'])",
        "subprocess.run(['external'])",
        "os.system('external')",
        "requests.get(url)",
        "import re, os as other",
        "from subprocess import run as invoke",
        "from os import system as run",
        "def work():\n    import pathlib as path",
        "from urllib.request import urlopen",
        "import socket",
        "import requests",
        "import ctypes",
        "from computer_use import Computer as Another",
        "from computer_use.client import computer",
        "import computer_use as sdk\nsdk.Computer(allow_global_input=True)",
        "type(computer)(allow_global_input=True)",
        "import computer_sdk",
        "import external_gui",
        "from computer_use import computer",
        "app.read()\nwith open('example', 'w') as stream: stream.write('text')",
        "fn = open",
        "exec('pass')",
        "fn = eval",
        "loader = __import__",
        "computer._controller",
        "getattr(computer, '_controller')",
        "computer.app.__globals__",
        "globals()",
    ],
)
def test_non_sdk_script_rejected_before_dispatch_and_target_check(code):
    executor = _executor(SimpleNamespace(success=True, data={"content": "not expected"}, error=None))
    executor._check_target = AsyncMock()
    dispatch = Mock(return_value=True)
    call = _call("untrusted", code)
    reply = asyncio.run(executor.execute(call, before_dispatch=dispatch))
    output = json.loads(reply.content)
    assert output["success"] is output["dispatched"] is False
    assert reply.local["script_dispatched"] is False
    assert "SDK" in output["error"] and "execution_progress" not in output
    assert executor.recovery.refusal_kind(call) == "script_policy"
    dispatch.assert_not_called()
    executor._check_target.assert_not_awaited()
    executor._toolkit.call.assert_not_awaited()
    assert not executor.dispatched and not executor.readback and not executor.can_check_frame


@pytest.mark.parametrize(
    "code",
    [
        "import re as regex, time\nfrom collections import Counter\nfrom datetime import date",
        "from computer_use import VisualRef, ClickOption\napp.element(VisualRef(2), window=w).click()",
        "import computer_use as sdk\nprint(sdk.ClickOption(count=2))",
        "import json\nfrom math import ceil\nprint(json.dumps([ceil(1.2)]))",
        "import re\nprint(re.compile('open').search(obs.text))",
        "for line in obs.text.splitlines():\n    if 'import os' in line: print(line)",
        "matches=[a for a in computer.list_apps() if getattr(a, 'display_name', '') == target]",
        "app.element('Open', window=w).type_text('osascript and subprocess')  # not a command",
        "print(computer.list_windows(app_name='Editor').windows)",
    ],
)
def test_sdk_and_local_data_processing_remain_available(code):
    executor = _executor(SimpleNamespace(success=True, data={"content": "ok"}, error=None))
    payload = json.loads(asyncio.run(executor.execute(_call("valid", code))).content)
    assert payload["success"] and executor.dispatched
    executor._toolkit.call.assert_awaited_once()


def test_policy_skip_in_mixed_batch_preserves_valid_step_and_does_not_spend_its_budget():
    executor = _executor(SimpleNamespace(success=True, data={"content": "observed"}, error=None))
    task = DesktopTask(executor, Mock())
    invalid = _call("bad", "import subprocess as runner")
    valid = _call("good", "computer.list_apps()")
    assert not asyncio.run(task.review(None, (invalid, valid), remaining=1, final_frame=False))
    assert json.loads(asyncio.run(executor.execute(invalid)).content)["dispatched"] is False
    assert json.loads(asyncio.run(executor.execute(valid)).content)["success"]
    executor._toolkit.call.assert_awaited_once()


def test_skipping_policy_call_after_valid_script_keeps_the_receipt_and_skips_callback():
    from computer_use_agent.realtime.metrics import RealtimeMetrics

    receipt = {"status": "verified", "intent": "launch"}
    result = SimpleNamespace(
        success=True, data={"content": "ok", "execution_progress": {"receipts": [receipt]}}, error=None
    )
    tool = SimpleNamespace(card=SimpleNamespace(name="computer_use", description="", input_params={}))
    toolkit = SimpleNamespace(tools=[tool], call=desktop_call(return_value=result))
    metrics = RealtimeMetrics()
    started = Mock()
    executor = DesktopExecutor(toolkit, metrics=metrics, on_dispatch=started)
    asyncio.run(executor.execute(_call("first", "app.read()")))
    payload = json.loads(asyncio.run(executor.execute(_call("second", "import os as PRIVATE"))).content)
    assert payload["dispatched"] is False and "execution_progress" not in payload
    assert metrics.failure_kind == "script_policy" and "启动应用" in metrics.failure_detail
    assert "PRIVATE" not in metrics.failure_detail
    started.assert_called_once()
    toolkit.call.assert_awaited_once()


@pytest.mark.parametrize(
    "code, diagnostic, kind",
    [
        (
            "apps = computer.list_apps()\ninfo = next(item for item in apps if target in item.display_name)",
            "StopIteration: no next item.",
            "app_missing",
        ),
        ("target.element(12).click()", "NameError: name 'target' is not defined", "missing_binding"),
        ("item.read(window=w)", "NameError: name 'w' is not defined", "windows"),
        ("next(row for row in cat.windows if row.title == title)", "StopIteration: no next item.", "windows"),
    ],
)
def test_catalogue_miss_or_unbound_result_gets_recovery_before_another_action(code, diagnostic, kind):
    result = _failed(None, diagnostic)
    data = result.data
    payload = json.loads(asyncio.run(_executor(result).execute(_call("a", code))).content)
    assert diagnose(code, execution_facts(data), data["mcp_result"]).kind == kind
    assert ("computer.list_windows" if kind == "windows" else "computer.list_apps()") in payload["recovery"]
    assert "execution_progress" in payload


def test_retrying_same_failed_code_with_whitespace_and_comments_cannot_bypass_recovery():
    executor = _executor(_failed(), _failed(), _failed())
    for i, code in enumerate(("app.reopen()", "app.reopen( )  # again", "app.reopen()\n")):
        payload = json.loads(asyncio.run(executor.execute(_call(str(i), code))).content)
    assert payload["dispatched"] is False
    assert executor._toolkit.call.await_count == 2


@pytest.mark.parametrize(
    "code, reason, diagnostic, expected",
    [
        ("import computer_use", None, "ModuleNotFoundError: No module named 'computer_use'", "existing computer"),
        ("from computer_use import Missing", None, "ImportError: cannot import name 'Missing'", "existing computer"),
        ("app.open()", None, "AttributeError: 'App' object has no attribute 'open'", "app.read()"),
        ("app.list_windows()", None, "AttributeError: 'App' object has no attribute 'list_windows'", "app_name="),
        (
            "computer.window_ref(1)",
            None,
            "AttributeError: 'Computer' object has no attribute 'window_ref'",
            "app_name=",
        ),
        ("computer.show_window(1)", None, "TypeError: Computer.show_window() takes 1 positional argument", "window="),
        ("computer.list_windows()", None, "TypeError: Computer.list_windows() missing keyword", "app_name="),
        ("computer.list_windows(app_name=name)[0]", None, "KeyError: 0", ".windows"),
        (
            "app.reopen()",
            "input_unavailable",
            "ComputerUseError: The selected application is not running.",
            "app.read()",
        ),
        ("computer.app(9).read()", "stale_target", "ComputerUseError: expired session", "computer.list_apps()"),
        ("app.element('标题').click()", "element_not_found", "ComputerUseError: no matching element", "Value"),
    ],
)
def test_manual_receipt_gives_sdk_recovery_without_removing_failure(code, reason, diagnostic, expected):
    result = _failed(reason, diagnostic)
    executor = _executor(result, manual=True)
    payload = json.loads(asyncio.run(executor.execute(_call("1", code))).content)["result"]
    assert payload["execution_progress"] == result.data["execution_progress"]
    assert not payload["success"] and diagnostic in payload["content"]
    assert expected in payload["recovery"]
    assert not executor.can_check_frame and not executor.readback


@pytest.mark.parametrize(
    "code, error, kind",
    [
        ("app = computer.list_apps().apps[0]", "'list' object has no attribute 'apps'", "apps"),
        ("apps = computer.list_apps()\nprint(apps[0].name)", "name", "apps"),
        ("info = computer.list_apps()[0]\napp = computer.app(info.app_id)", "app_id", "apps"),
        ("app = computer.list_apps()[0]\nw = app.windows()[0].window_ref", "windows", "windows"),
        ("app = computer.app(app_id)\napp.windows()", "'App' object has no attribute 'windows'", "windows"),
        ("catalogue = computer.list_windows(app_name=display_name)\ncatalogue.windows[0].id", "id", "windows"),
    ],
)
def test_return_type_mistakes_give_correct_bindings_on_first_failure(code, error, kind):
    outcome = _failed(None, "AttributeError: " + error)
    data = outcome.data
    payload = json.loads(asyncio.run(_executor(outcome).execute(_call("initial", code))).content)
    assert payload["success"] is False
    assert diagnose(code, execution_facts(data), data["mcp_result"]).kind == kind
    if kind == "apps":
        assert all(field in payload["recovery"] for field in ("list[AppInfo]", "display_name", "is_running", ".id"))
    assert "computer.list_windows(app_name=" in payload["recovery"]
    assert "window_ref" in payload["recovery"] and "app_id" in payload["recovery"]
    assert "[0]" not in payload["recovery"]


def test_read_view_diagnostic_preserves_correct_parameters_and_no_effect():
    outcome = _failed("invalid_request", "ComputerUseError: read expects view='tree'/'image'/'both' and a bool full")
    payload = json.loads(
        asyncio.run(_executor(outcome).execute(_call("read", "app.read(window=w, view='text')"))).content
    )
    assert "tree" in payload["recovery"] and "obs.text" in payload["recovery"]
    assert payload["execution_progress"]["failure"]["effect"] == "none"


def test_other_invalid_request_does_not_report_correct_tree_mode_as_failure():
    outcome = _failed("invalid_request", "ComputerUseError: invalid window reference")
    payload = json.loads(
        asyncio.run(_executor(outcome).execute(_call("read", "app.read(window='x', view='tree')"))).content
    )
    assert "recovery" not in payload


@pytest.mark.parametrize("code, error", [("items[0].name", "name"), ("object().windows()", "windows")])
def test_non_sdk_attribute_error_has_no_catalogue_advice(code, error):
    outcome = _failed(None, "AttributeError: " + error)
    payload = json.loads(asyncio.run(_executor(outcome).execute(_call("other", code))).content)
    assert "recovery" not in payload


@pytest.mark.parametrize("app, auto", [("Editor", False), (None, True), (None, False)])
def test_discovery_prompt_has_consistent_tool_session_and_window_scope(app, auto):
    from computer_use_agent.realtime.context import desktop_instructions

    args = SimpleNamespace(app=app, window="Draft" if app else None, allow_global_input=False, auto_window=auto)
    prompt = desktop_instructions(args)
    assert all(field in prompt for field in ("list[AppInfo]", "display_name", "is_running", ".id"))
    assert "computer.list_windows(app_name=" in prompt
    assert "row.app_id" in prompt and "row.window_ref" in prompt
    assert 'view="tree"' in prompt and "app.read()" in prompt
    assert "app.windows()" not in prompt and "[0]" not in prompt
    if auto:
        assert "app.read(window=w)" in prompt and "foreground" in prompt.lower()
        assert "without a frame" not in prompt
    elif app:
        assert "Draft" in prompt
    else:
        assert "No live window shared" in prompt


def test_correction_budget_bounds_repeated_failure_without_charging_desktop_again():
    executor = _executor(_failed(), _failed())
    task = DesktopTask(executor, Mock())
    session = SimpleNamespace(submit_results=AsyncMock())
    for index in range(5):
        call = _call(str(index))
        consumed = asyncio.run(task.review(session, (call,), remaining=8, final_frame=False))
        assert consumed == (index >= 2)
        if not consumed:
            asyncio.run(executor.execute(call))
    assert task.corrections == session.submit_results.await_count == 2
    assert task.outcome == "unverified"
    for key, request in zip(("2", "3"), session.submit_results.await_args_list, strict=True):
        denied = json.loads(request.args[0][key])
        assert denied["dispatched"] is False and "app.read()" in denied["error"]


def test_streaming_batch_rejects_only_unchanged_failure_before_dispatch_and_allows_fresh_attempt():
    read = SimpleNamespace(success=True, data={"content": "Current state"}, error=None)
    executor = _executor(_failed(), _failed(), read, read)
    task = DesktopTask(executor, Mock())
    for key in ("1", "2"):
        asyncio.run(executor.execute(_call(key)))
    repeat, observe = _call("3"), _call("4", "app.read()")
    assert not asyncio.run(task.review(None, (repeat, observe), remaining=1, final_frame=False))
    dispatch = Mock(return_value=True)
    skipped = json.loads(asyncio.run(executor.execute(repeat, before_dispatch=dispatch, early=True)).content)
    assert skipped["dispatched"] is False
    dispatch.assert_not_called()
    assert task.pending_batch(observe) is None
    assert json.loads(asyncio.run(executor.execute(observe)).content)["success"]
    assert json.loads(asyncio.run(executor.execute(_call("5"))).content)["success"]


@pytest.mark.parametrize("boundary", ["new_goal", "start_follow_up"])
def test_changed_failure_and_updated_request_allow_recovery(boundary):
    executor = _executor(_failed(), _failed("stale_target"), _failed("stale_target"), _failed())
    for index in range(3):
        assert "execution_progress" in json.loads(asyncio.run(executor.execute(_call(str(index)))).content)
    getattr(executor, boundary)()
    assert "execution_progress" in json.loads(asyncio.run(executor.execute(_call("next"))).content)


@pytest.mark.parametrize(
    "progress",
    [
        {"receipts": [{"status": "dispatched"}]},
        {"completion": "unknown"},
        {"failure": {"effect": "partial"}},
        {"omittedStepPosts": {"partialDispatch": True}},
    ],
)
def test_possible_effect_keeps_replay_protection_instead_of_retry_advice(progress):
    executor = _executor(_failed(**progress))
    payload = json.loads(asyncio.run(executor.execute(_call("1"))).content)
    assert "recovery" not in payload and executor.would_replay(_call("2"))


def test_plain_output_cannot_impersonate_terminal_error():
    executor = _executor(_failed(None, "ValueError: missing field"))
    payload = json.loads(asyncio.run(executor.execute(_call("1"))).content)
    assert "existing computer" not in payload.get("recovery", "")


def test_real_toolkit_preserves_sdk_failure_and_accepts_distinct_application(monkeypatch):
    pytest.importorskip("openjiuwen")
    from mcp.types import CallToolResult, TextContent

    from computer_use_agent import ComputerUseToolkit

    async def run():
        calls = []
        toolkit = ComputerUseToolkit()

        async def send(name, inputs, *, before_dispatch):
            assert before_dispatch()
            target = "application" if "other_id" in inputs["code"] else "request"
            calls.append(target)
            code = "element_not_found" if target == "application" else "input_unavailable"
            failure = {"effect": "none", "target": target, "code": code}
            progress = {"executionId": len(calls), "completion": "finished", "isError": True, "failure": failure}
            text = "Application selector has no unique match" if target == "application" else "App is not running"
            return CallToolResult(
                isError=True,
                content=[TextContent(type="text", text=f"ComputerUseError: {text}\nEffect: none")],
                _meta={"computer-use": {"progress": progress, "failure": failure}},
            )

        monkeypatch.setattr(toolkit.connection, "call", send)
        executor = DesktopExecutor(toolkit)
        for index in range(6):
            code = "a=computer.app(other_id); a.reopen()" if index == 2 else "a=computer.app(app_id); a.reopen()"
            result = json.loads((await executor.execute(_call(str(index), code), before_dispatch=lambda: True)).content)
            if index == 5:
                assert result["dispatched"] is False and "app.read()" in result["error"]
            else:
                assert result["execution_progress"]["executionId"] == index + 1
                assert ("computer.list_apps()" if index == 2 else "app.read()") in result["recovery"]
        assert calls == ["request", "request", "application", "request", "request"]

    asyncio.run(run())


def test_streaming_harness_can_correct_after_real_worker_errors(monkeypatch):
    from test_incremental import stream_fixture

    async def run():
        peer, stream, emit, events = stream_fixture(monkeypatch)
        async with asyncio.timeout(20):
            await emit("start", kind="text", text="检查参数", execute=True)
            for key in ("a", "b", "c"):
                await peer.requests.get()
                # Missing keyword raises in Python before asking the desktop for any windows.
                peer.complete(("computer_use", key, {"code": "computer.list_windows()"}))
            await peer.requests.get()
            assert "app_name=" in peer.outputs()["a"]["recovery"]
            assert peer.outputs()["c"]["dispatched"] is False
            peer.complete(("computer_use", "corrected", {"code": "print(21 * 2)"}))
            await peer.requests.get()
            assert "42" in peer.outputs()["corrected"]["content"]
            peer.complete(("finish_task", "end", {"status": "needs_input", "message": "请提供应用名称。"}))
            await stream.job
            assert events[-1]["calls"] == 3 and events[-1]["corrections"] == 1

    asyncio.run(run())
