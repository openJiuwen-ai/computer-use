# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from computer_use.identity import FrozenRecord
from computer_use.session.window_catalogue import retain_window_identity


@pytest.fixture
def runner(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "manual/live"))
    import short_commands_ab

    return short_commands_ab


def test_rotates_once_and_only_compares_common_successes(runner):
    assert runner.SCHEDULE == (
        ("cars", "A"),
        ("cars", "B"),
        ("cars", "C"),
        ("studio", "B"),
        ("studio", "C"),
        ("studio", "A"),
    )
    rows = [
        {"case": case, "arm": arm, "seconds": 9 - index, "model": "M", "query_hash": case, "ok": index != 3}
        for index, (case, arm) in enumerate(runner.SCHEDULE)
    ]
    result = runner.compare(rows)
    assert result["arms"]["B"] == {"attempts": 2, "passed": 1, "failed": ["studio"]}
    assert list(result["common"]) == ["cars"]
    assert result["common"]["cars"]["A"]["seconds"] == 9
    assert result["common"]["cars"]["C"]["seconds"] == 7
    assert result["common"]["cars"]["B"]["input_tokens"] is None
    for key in ("query_hash", "model"):
        changed = [*rows[:1], dict(rows[1], **{key: "other"}), *rows[2:]]
        assert runner.compare(changed)["mismatched"] == ["cars"]
        assert not runner.compare(changed)["common"]
    assert not runner.compare(rows[1:])["common"]
    with pytest.raises(ValueError):
        runner.compare([*rows, rows[0]])


def _desktop():
    window = FrozenRecord({"app_id": 7, "window_ref": 3, "title": "Use Case"})
    retain_window_identity(window, {"pid": 51, "windowId": 84})
    desktop = Mock()
    desktop.list_windows.return_value = SimpleNamespace(windows=(window,), stop_reasons=())
    return desktop


def test_scope_pins_native_identity_filters_catalogue_and_rejects_other_windows(runner):
    desktop = _desktop()
    with pytest.raises(PermissionError):
        runner.LabComputer(desktop, (52, 84))
    with pytest.raises(PermissionError):
        runner.LabComputer(desktop, None)
    scope = runner.LabComputer(desktop, (51, 84))
    assert [app.id for app in scope.list_apps()] == [7]
    app = scope.app("Use Case")
    app.read()
    desktop.app.assert_called_once_with(7)
    desktop.app.return_value.read.assert_called_once_with(window=3)
    scope.app(7).element("日本", fresh=True)
    desktop.app.return_value.element.assert_called_once_with("日本", fresh=True, window=3)
    with pytest.raises(PermissionError):
        app.click(at=(1, 2), window=2)
    with pytest.raises(PermissionError):
        scope.app("Other")
    with pytest.raises(PermissionError):
        scope.list_windows(app_name="Other")
    assert not hasattr(scope, "click")
    assert not hasattr(app, "reopen")
    desktop.app.return_value.click.assert_not_called()


def test_mcp_preflight_denies_external_python_and_pins_each_call(runner, tmp_path):
    call = AsyncMock()
    connection = SimpleNamespace(call=call)
    with runner.scoped_scripts(connection, (51, 84), tmp_path / "native.jsonl"):
        for code in ("import os", "from computer_use import Computer", "computer._controller", "open('file')"):
            result = asyncio.run(connection.call("computer_use", {"code": code}))
            assert result.isError
        call.assert_not_awaited()
        for code in ('app = computer.app("Use Case")', "app.read()"):
            asyncio.run(connection.call("computer_use", {"code": code}))
            sent = call.await_args.args[1]["code"]
            assert sent.endswith(code)
            assert "(51, 84)" in sent
    assert connection.call is call


def test_native_receipt_during_generation_requires_dispatched_execute(runner, tmp_path):
    from computer_use.native import connection

    path = tmp_path / "native.jsonl"
    trace = runner.Trace()
    trace.event("short_command", {"phase": "delta", "at_ns": trace.start_ns, "text": "secret"})
    trace.event("short_command", {"phase": "sdk_start", "at_ns": trace.start_ns + 1, "op": "click"})
    with runner.native_receipts(path):
        event = {"kind": "command_end", "method": "execute", "result": {"dispatch": "dispatched", "secret": "private"}}
        connection.diagnostic(dict(event, method="read"))
        connection.diagnostic(dict(event, result={"dispatch": "not_dispatched"}))
        connection.diagnostic(event)
    trace.event("short_command", {"phase": "delta", "at_ns": trace.start_ns + 10**10})
    trace.event("short_command", {"phase": "generation_end", "at_ns": trace.start_ns + 11 * 10**9})
    row = trace.metrics(path)
    assert row["native_dispatches"] == 1
    assert 0 < row["first_native_receipt_seconds"] < 10
    assert row["dispatches_before_last_delta"] == 1
    assert "secret" not in json.dumps(row)
    assert "private" not in path.read_text()


def test_preserves_fixture_errors_and_partial_results(runner, tmp_path, monkeypatch):
    fail = MagicMock()
    fail.return_value.__enter__.side_effect = RuntimeError("private details")
    monkeypatch.setattr(runner, "fixture", fail)
    row = runner.run_one("cars", "C", tmp_path, {"model": "M"}, 15)
    assert not row["ok"]
    assert row["error"] == "RuntimeError"
    assert row["stage"] == "fixture"
    assert row == json.loads((tmp_path / "cars-C/result.json").read_text())
    assert "private" not in json.dumps(row)
    with pytest.raises(FileExistsError):
        runner.run_one("cars", "C", tmp_path, {"model": "M"}, 15)


def test_command_evidence_omits_private_arguments_answers_and_cross_turn_overlap(runner, tmp_path):
    trace = runner.Trace()
    trace.event("tool_call", {"name": "computer_use", "arguments": {"code": "app.element(8).click() # private"}})
    for index, (phase, data) in enumerate(
        [
            ("generation_start", {}),
            ("delta", {"text": "read"}),
            ("generation_end", {}),
            ("generation_start", {}),
            ("delta", {"text": 'click["露天影展"]|'}),
            ("delta", {"text": 'click["private"]'}),
            ("generation_end", {}),
            ("generation_start", {}),
            ("delta", {"text": '"private"'}),
            ("generation_end", {}),
        ]
    ):
        trace.event("short_command", {"phase": phase, "at_ns": trace.start_ns + index * 10, **data})
    path = tmp_path / "native.jsonl"
    path.write_text(f"{trace.start_ns + 25}\n{trace.start_ns + 67}\n")
    row = trace.metrics(path)
    assert row["dispatches_before_last_delta"] == 0
    assert row["commands"] == ["read", 'click["露天影展"]|click["…"]', "answer"]
    assert "private" not in json.dumps(row)
    assert "click" in row["tools"][0]["methods"]


@pytest.mark.parametrize("arm", ["B", "C"])
def test_short_command_preflight_uses_feedback_before_finishing(runner, monkeypatch, tmp_path, arm):
    from computer_use_agent.ordinary import OrdinaryAgent

    device = Mock()
    device.execute.return_value = {"status": "dispatched"}
    trace = runner.Trace()

    @asynccontextmanager
    async def isolated(arm, model, config, identity, trace, path, timeout):
        async with OrdinaryAgent(
            model, config=config, buffered=arm == "B", executor=device, on_event=trace.event
        ) as agent:
            yield agent

    monkeypatch.setattr(runner, "agent_for", isolated)
    path = tmp_path / "native.jsonl"
    asyncio.run(runner._probe(arm, (51, 84), trace, path))
    assert trace.metrics(path)["commands"] == ["read", 'click["预览作品"]', "done"]
    assert device.observe.call_count == 2
    device.execute.assert_called_once()
    assert device.execute.call_args.args[0].op == "click"


def test_a_bound_script_uses_single_scope_across_calls_and_keeps_bindings(runner, monkeypatch, tmp_path):
    import short_commands_lab

    desktop = _desktop()
    namespace = {"computer": desktop}
    observer = Mock()
    monkeypatch.setattr(short_commands_lab, "native_receipts", observer)

    async def execute(name, arguments):
        exec(arguments["code"], namespace)  # noqa: S102 - our own trusted fixture scripts

    connection = SimpleNamespace(call=execute)
    with runner.scoped_scripts(connection, (51, 84), tmp_path / "native.jsonl"):
        for code in ('app = computer.app("Use Case")', "app.read()"):
            asyncio.run(connection.call("computer_use", {"code": code}))
    observer.return_value.start.assert_called_once()
    desktop.list_windows.assert_called_once_with(app_name="Use Case")
    desktop.app.return_value.read.assert_called_once_with(window=3)
    assert namespace["computer"].app(7) is namespace["app"]
    assert not any(name in namespace for name in ("_sys", "_bind_worker"))


def test_baseline_stream_counts_only_output_and_tool_fragments(runner, tmp_path):
    trace = runner.Trace()
    chunks = [
        SimpleNamespace(reasoning_content="private"),
        SimpleNamespace(content=""),
        SimpleNamespace(tool_calls=[SimpleNamespace(name="computer_use", arguments="")]),
        SimpleNamespace(tool_calls=[SimpleNamespace(name="", arguments="private")]),
        SimpleNamespace(content="private"),
        SimpleNamespace(usage_metadata={"total_tokens": 12}),
    ]

    async def stream(value):
        assert value == 42
        for chunk in chunks:
            yield chunk

    async def run():
        model = SimpleNamespace(stream=stream)
        with runner.timed_stream(model, trace):
            assert [c async for c in model.stream(42)] == chunks
        assert model.stream is stream

    asyncio.run(run())
    row = trace.metrics(tmp_path / "missing")
    assert [e["phase"] for e in row["events"]] == ["generation_start", "delta", "delta", "delta", "generation_end"]
    assert row["commands"] == []
    assert "private" not in json.dumps(row)
    assert row["generations"][0]["first_delta"] <= row["generations"][0]["last_delta"] <= row["generations"][0]["end"]


def test_verifier_refreshes_session_references_only_for_same_native_window(runner):
    verifier = _desktop()
    verifier.app.return_value.read.return_value.text = "preview"
    initial = FrozenRecord({"app_id": 1, "window_ref": 2, "title": "Use Case"})
    retain_window_identity(initial, {"pid": 51, "windowId": 84})
    assert runner._read_tree(verifier, initial) == "preview"
    verifier.app.assert_called_once_with(7)
    verifier.app.return_value.read.assert_called_once_with(window=3, view="tree", full=True)
    retain_window_identity(initial, {"pid": 55, "windowId": 84})
    with pytest.raises(PermissionError):
        runner._read_tree(verifier, initial)
    verifier.app.assert_called_once()


def test_failed_agent_is_verified_and_external_desktop_settings_cannot_escape_scope(runner, tmp_path, monkeypatch):
    from computer_use_agent.cli import live

    @contextmanager
    def isolated(_case):
        yield (51, 84), lambda answer: {"state": True, "answer": bool(answer)}

    def build(settings, *, workspace):
        assert not settings["allow_global_input"] and settings["mcp"] is None
        assert settings["input_mode"] == "default" and settings["routing"] == {"enabled": False}
        assert not settings["continuous_observation"] and not settings["browser"]
        raise TimeoutError("private error body")

    monkeypatch.setattr(runner, "fixture", isolated)
    monkeypatch.setattr(live, "build", build)
    row = runner.run_one(
        "cars",
        "A",
        tmp_path,
        {
            "model": "M",
            "allow_global_input": True,
            "mcp": {"command": "external"},
            "input_mode": "foreground",
            "continuous_observation": True,
            "browser": True,
            "routing": {"enabled": True},
        },
        1,
    )
    assert row["error"] == "TimeoutError" and not row["ok"]
    assert row["checks"] == {"state": True, "answer": False}
    assert "private" not in (tmp_path / "results.jsonl").read_text()


def test_subset_preserves_rotation_and_rejects_repetition(runner):
    assert runner.selection(None) == runner.SCHEDULE
    assert runner.selection(["studio-A", "cars-B", "studio-C"]) == (
        ("cars", "B"),
        ("studio", "C"),
        ("studio", "A"),
    )
    with pytest.raises(ValueError):
        runner.selection(["studio-A", "studio-A"])
    with pytest.raises(ValueError):
        runner.selection(["other-A"])


def test_worker_configuration_failures_are_isolated_and_sanitized(runner, tmp_path):
    import os

    # Invalid JSON must fail before fixture setup or any model construction.
    config = tmp_path / "bad.json"
    config.write_text('{"api_key":"sensitive",')
    one = runner.isolated("cars", "B", tmp_path, config, 1)
    two = runner.isolated("cars", "C", tmp_path, config, 1)
    assert len({os.getpid(), one["pid"], two["pid"]}) == 3
    for row in (one, two):
        assert row["stage"] == "configuration"
        assert row["error"] == "JSONDecodeError" and not row["ok"]
        assert any(frame["function"] == "read" for frame in row["stack"])
        assert all(set(f) == {"file", "function", "line"} and "/" not in f["file"] for f in row["stack"])
        assert "sensitive" not in json.dumps(row)
        assert "bad.json" not in json.dumps(row)


def test_tool_error_events_retain_kind_without_private_payloads(runner, tmp_path):
    trace = runner.Trace()
    for kind in ("tool_error", "tool_cancelled", "tool_result"):
        trace.event("tool_call", {"name": "click"})
        trace.event(kind, {"error": "private body", "result": {"isError": True}})
    row = trace.metrics(tmp_path / "missing")
    assert [t["error_event"] for t in row["tools"]] == ["tool_error", "tool_cancelled", "tool_result"]
    assert row["tool_errors"] == 3 and "private body" not in json.dumps(row)


def test_verification_uses_the_pinned_native_window_even_in_an_incomplete_catalogue(runner):
    verifier = _desktop()
    catalogue = verifier.list_windows.return_value
    initial = catalogue.windows[0]
    verifier.app.return_value.read.return_value.text = "preview"
    partial = SimpleNamespace(windows=(), stop_reasons=("timeout",))
    catalogue.stop_reasons = ("timeout",)
    verifier.list_windows.side_effect = [partial, catalogue]
    assert runner._read_tree(verifier, initial) == "preview"
    verifier.app.return_value.read.assert_called_once_with(window=3, view="tree", full=True)


def test_initial_fixture_rechecks_a_transient_catalogue_failure_before_any_action(runner):
    from computer_use.diagnostics import local_failure

    verifier = _desktop()
    full = verifier.list_windows.return_value
    verifier.list_windows.side_effect = [local_failure("directory unavailable", "timeout"), full]
    assert runner._window(verifier) is full.windows[0]
    verifier.app.assert_not_called()


def test_deep_schedule_is_balanced_and_keeps_failures_separate(runner):
    pairs = runner.selection(None, schedule=runner.DEEP_SCHEDULE)
    assert pairs == (("cars", "C"), ("cars", "D"), ("studio", "D"), ("studio", "C"))
    rows = [
        {"case": case, "arm": arm, "model": "M", "query_hash": case, "ok": index != 2}
        for index, (case, arm) in enumerate(pairs)
    ]
    report = runner.compare(rows, schedule=pairs)
    assert list(report["common"]) == ["cars"]
    assert report["arms"]["D"]["failed"] == ["studio"]
    assert report["arms"]["C"]["passed"] == 2


def test_empty_visible_catalogue_verifies_by_original_window_reference_only(runner, monkeypatch):
    verifier = _desktop()
    initial = verifier.list_windows.return_value.windows[0]
    verifier.list_windows.return_value = SimpleNamespace(windows=(), stop_reasons=())
    verifier.app.return_value.read.return_value.text = "pinned current tree"
    clock = iter((0.0, 5.0))
    monkeypatch.setattr(runner, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    assert runner._read_tree(verifier, initial) == "pinned current tree"
    verifier.app.assert_called_once_with(initial.app_id)
    verifier.app.return_value.read.assert_called_once_with(window=initial.window_ref, view="tree", full=True)
