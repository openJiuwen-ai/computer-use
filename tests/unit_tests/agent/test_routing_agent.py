# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Routing integration: route_task tool, GUI fallback metrics, and the agent loop."""

import asyncio
import json
import sys

import pytest

pytest.importorskip("openjiuwen")

from openjiuwen.core.single_agent import create_agent_session

from computer_use_agent import AgentConfig, ComputerUseToolkit, RoutingConfig, create_agent
from computer_use_agent.routing import GUI_FALLBACK_ID, OutcomeRecord, PathKind, TaskPath
from computer_use_agent.routing.paths import RiskClass, SdkSpec, VerifySpec

from .conftest import answer
from .test_routing import echo_path, make_cli


def _tool(name, toolkit):
    return next(tool for tool in toolkit.tools if tool.card.name == name)


def _latest_tool_message(server):
    for request in reversed(server.requests):
        for message in request["messages"]:
            if message["role"] == "tool":
                return message
    pytest.fail("No tool result in model requests")


def test_route_task_tool_executes_registered_cli_path(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    toolkit.routing.registry.register(echo_path())
    try:
        output = asyncio.run(_tool("route_task", toolkit).invoke({"task": "say hello"}))
        assert output.success
        assert "hello-route" in output.data["content"]
        assert output.data["route"]["selection"] == {"id": "test.echo", "kind": "cli"}
        snapshot = toolkit.routing.store.snapshot("test.echo", PathKind.CLI)
        assert snapshot.attempts == 1
        assert snapshot.successes == 1
    finally:
        asyncio.run(toolkit.close())


def test_computer_use_calls_feed_gui_fallback_metrics(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    try:
        asyncio.run(_tool("computer_use", toolkit).invoke({"title": "sample", "code": "print('sample-ok')"}))
        snapshot = toolkit.routing.store.snapshot(GUI_FALLBACK_ID, PathKind.GUI)
        assert snapshot.attempts == 1
        assert snapshot.successes == 1
        # Quiet samples still record the neutral per-op prior, keeping the cost EMA unbiased.
        prior = toolkit.routing.store.priors.cost_prior[PathKind.GUI]
        assert snapshot.ema_cost == pytest.approx(prior)
    finally:
        asyncio.run(toolkit.close())


def test_routed_sdk_execution_is_not_counted_as_free_gui_sample(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    toolkit.routing.registry.register(
        TaskPath(
            id="sdk.hello",
            kind=PathKind.API,
            app="test",
            intent="say hello via sdk",
            risk=RiskClass.READ,
            sdk=SdkSpec(code_template="print('routed-sdk-ok')"),
            verify=VerifySpec(kind="output_contains", expect="routed-sdk-ok"),
        )
    )
    try:
        output = asyncio.run(_tool("route_task", toolkit).invoke({"task": "say hello via sdk"}))
        assert output.success
        assert "routed-sdk-ok" in output.data["content"]
        gui = toolkit.routing.store.snapshot(GUI_FALLBACK_ID, PathKind.GUI)
        assert gui.attempts == 0
        route = toolkit.routing.store.snapshot("sdk.hello", PathKind.API)
        assert route.attempts == 1
        assert route.successes == 1
    finally:
        asyncio.run(toolkit.close())


def test_routing_disabled_omits_route_tool_and_prompt():
    toolkit = ComputerUseToolkit(AgentConfig(routing=RoutingConfig(enabled=False)))
    assert all(tool.card.name != "route_task" for tool in toolkit.tools)
    assert toolkit.routing is None
    assert "route_task" not in toolkit.system_prompt
    enabled = ComputerUseToolkit(AgentConfig())
    try:
        assert any(tool.card.name == "route_task" for tool in enabled.tools)
        assert "route_task" in enabled.system_prompt
    finally:
        asyncio.run(enabled.close())


def test_metrics_persist_under_workspace_by_default(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    try:
        toolkit.routing.store.record(OutcomeRecord(path_id="p", task="t", success=True), PathKind.API)
        metrics_file = tmp_path / "routing" / "metrics.jsonl"
        assert metrics_file.exists()
        assert '"path_id": "p"' in metrics_file.read_text(encoding="utf-8")
    finally:
        asyncio.run(toolkit.close())


def test_metrics_file_override_wins_over_workspace(tmp_path):
    override = tmp_path / "custom" / "metrics.jsonl"
    toolkit = ComputerUseToolkit(
        AgentConfig(workspace=str(tmp_path), routing=RoutingConfig(metrics_file=str(override)))
    )
    try:
        toolkit.routing.store.record(OutcomeRecord(path_id="p", task="t", success=True), PathKind.API)
        assert override.exists()
        assert not (tmp_path / "routing" / "metrics.jsonl").exists()
    finally:
        asyncio.run(toolkit.close())


@pytest.mark.parametrize("exit_code,expected_success", [(0, True), (2, False), (0, None)])
def test_agent_routes_task_end_to_end_without_mcp(model_server, tmp_path, exit_code, expected_success):
    route_call = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "call_route",
                "type": "function",
                "function": {
                    "name": "route_task",
                    "arguments": json.dumps({"task": "say hello"}),
                },
            }
        ],
    }
    server = model_server([route_call, answer("已收到 CLI 执行结果。")])
    events = []
    attempts = []

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
            on_event=lambda kind, data: events.append((kind, data)),
        ) as agent:
            agent.toolkit.routing.registry.register(
                make_cli(
                    "test.echo",
                    (sys.executable, "-c", f"print('hello-route'); raise SystemExit({exit_code})"),
                    intent="say hello",
                    verify_spec=VerifySpec(kind="exit_code", expect=0) if expected_success is not None else None,
                )
            )
            session = create_agent_session(card=agent.card)
            await agent.invoke({"query": "Say hello please"}, session=session)
            attempts.append(agent.toolkit.routing.store.snapshot("test.echo", PathKind.CLI).attempts)

    asyncio.run(run())
    assert not server.replies
    contents = [json.dumps(data, ensure_ascii=False) for kind, data in events if kind == "tool_result"]
    assert any("hello-route" in content for content in contents)
    assert attempts == [1]
    journal = next(data["result"] for kind, data in events if kind == "tool_result" and data["name"] == "route_task")
    message = _latest_tool_message(server)
    assert json.loads(message["content"]) == journal["route"]
    assert "diagnostics" not in message["content"] and "breakdown" not in message["content"]
    assert journal["success"] is True and journal["route"]["outcome"]["success"] is expected_success
    expected_action = "done" if expected_success is True else "replan" if expected_success is False else "observe"
    assert json.loads(message["content"])["next"]["action"] == expected_action


def test_agent_refusal_is_reported_to_model(model_server, tmp_path):
    route_call = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "call_route",
                "type": "function",
                "function": {
                    "name": "route_task",
                    "arguments": json.dumps({"task": "delete everything"}),
                },
            }
        ],
    }
    server = model_server([route_call, answer("我没有可靠的路径，已向你说明原因。")])
    events = []

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(
                workspace=str(tmp_path),
                check_desktop=False,
                routing=RoutingConfig(min_confidence=0.99, refuse_floor=0.4, refuse_after_attempts=1),
            ),
            on_event=lambda kind, data: events.append((kind, data)),
        ) as agent:
            agent.toolkit.routing.registry.register(
                make_cli(
                    "rm.all",
                    (sys.executable, "-c", "print('gone')"),
                    intent="delete everything",
                    risk=RiskClass.DESTRUCTIVE,
                    verify_spec=VerifySpec(kind="output_contains", expect="gone"),
                )
            )
            for _ in range(2):
                agent.toolkit.routing.store.record(
                    OutcomeRecord(path_id=GUI_FALLBACK_ID, task="t", success=False), PathKind.GUI
                )
            session = create_agent_session(card=agent.card)
            await agent.invoke({"query": "Please delete everything"}, session=session)

    asyncio.run(run())
    assert not server.replies
    contents = [json.dumps(data, ensure_ascii=False) for kind, data in events if kind == "tool_result"]
    results = [data["result"] for kind, data in events if kind == "tool_result"]
    assert any(result["route"]["decision"] == "refuse" for result in results)
    assert all("gone" not in content for content in contents)  # destructive path never ran
    message = _latest_tool_message(server)
    assert json.loads(message["content"]) == results[0]["route"]
    assert results[0]["success"] is True and results[0]["route"]["outcome"]["success"] is None


def test_agent_routing_exception_preserves_unknown_effect_in_model_and_journal(model_server, tmp_path, monkeypatch):
    route_call = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "call_route",
                "type": "function",
                "function": {"name": "route_task", "arguments": json.dumps({"task": "say hello"})},
            }
        ],
    }
    server = model_server([route_call, answer("路由异常，需要先观察已有状态。")])
    events = []

    async def fail(*args, **kwargs):
        raise RuntimeError("test routing exception")

    async def run():
        async with create_agent(
            server.model(),
            config=AgentConfig(workspace=str(tmp_path), check_desktop=False),
            on_event=lambda kind, data: events.append((kind, data)),
        ) as agent:
            monkeypatch.setattr(agent.toolkit.routing, "route", fail)
            await agent.invoke({"query": "Say hello please"}, session=create_agent_session(card=agent.card))

    asyncio.run(run())
    journal = next(data["result"] for kind, data in events if kind == "tool_result" and data["name"] == "route_task")
    message = _latest_tool_message(server)
    assert json.loads(message["content"]) == journal["route"]
    assert journal["success"] is False and journal["error"] == "test routing exception"
    assert journal["route"]["routing_status"] == "error"
    assert journal["route"]["outcome"] == {"success": None, "dispatched": None, "executions": []}


def test_gui_disturbance_cost_charges_only_desktop_interference():
    from computer_use_agent.toolkit import _gui_disturbance_cost

    disturbed = (
        {
            "status": "verified",
            "target": "field",
            "detail": "typed",
            "impact": {"attempts": [{"preparation_potential": {"mouse": "yes", "keyboard": "no"}}]},
        },
        {
            "status": "verified",
            "target": "field",
            "detail": "typed",
            "impact": {"attempts": [{"preparation_potential": None, "actual": {"foreground_changed": "yes"}}]},
        },
    )
    assert _gui_disturbance_cost(disturbed) == pytest.approx(0.002)

    clean = (
        {
            "status": "verified",
            "target": "field",
            "detail": "typed",
            "impact": {
                "attempts": [
                    {
                        "preparation_potential": {
                            "mouse": "no",
                            "keyboard": "no",
                            "activation": "no",
                            "clipboard": "no",
                        },
                        "actual": {"foreground_changed": "no"},
                    }
                ]
            },
        },
    )
    assert _gui_disturbance_cost(clean) is None
    assert _gui_disturbance_cost(()) is None
    assert _gui_disturbance_cost(("not-a-dict",)) is None


def test_meta_receipts_extracts_structured_receipts():
    from computer_use_agent.toolkit import _meta_receipts

    raw = {"_meta": {"computer-use": {"receipts": [{"status": "verified"}, "junk"]}}}
    assert _meta_receipts(raw) == ({"status": "verified"},)
    assert _meta_receipts({}) == ()
    assert _meta_receipts({"_meta": {"computer-use": {"failure": {"code": "x"}}}}) == ()


def test_computer_use_result_meta_carries_receipts_key(tmp_path):
    # End-to-end through the real MCP stack: the worker's receipts must survive the
    # host-side _meta rebuild (session.py), otherwise routing evidence is always empty.
    events = []
    toolkit = ComputerUseToolkit(
        AgentConfig(workspace=str(tmp_path)), on_event=lambda kind, data: events.append((kind, data))
    )
    try:
        asyncio.run(_tool("computer_use", toolkit).invoke({"title": "meta", "code": "print('meta-ok')"}))
        result = next(data["result"] for kind, data in events if kind == "tool_result")
        meta = result.get("_meta", {}).get("computer-use", {})
        assert isinstance(meta.get("receipts"), list)
    finally:
        asyncio.run(toolkit.close())


@pytest.mark.parametrize("path", ["direct", "routed", "cancelled"])
def test_metrics_write_failure_does_not_replace_action_or_cancellation(tmp_path, path, caplog):
    from unittest.mock import AsyncMock

    from mcp.types import CallToolResult, TextContent

    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    # Make the default metrics destination unwritable after initialization.
    metrics = tmp_path / "routing" / "metrics.jsonl"
    metrics.mkdir(parents=True)
    receipt = {"target": "toggle", "status": "dispatched", "intent": "click", "detail": "Sent once."}
    result = CallToolResult(
        content=[TextContent(type="text", text="Action [dispatched]: #1 toggle.")],
        _meta={"computer-use": {"receipts": [receipt]}},
    )

    async def send(name, inputs, *, before_dispatch):
        assert before_dispatch()
        if path == "cancelled":
            raise asyncio.CancelledError
        return result

    call = toolkit.connection.call = AsyncMock(side_effect=send)
    route_id, kind = GUI_FALLBACK_ID, PathKind.GUI
    if path == "cancelled":
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(toolkit.call("computer_use", {"code": "toggle"}))
    elif path == "routed":
        route_id, kind = "sdk.toggle", PathKind.API
        toolkit.routing.registry.register(TaskPath(
            id=route_id, kind=kind, app="test", intent="toggle", sdk=SdkSpec(code_template="toggle"),
        ))
        output = asyncio.run(toolkit.call("route_task", {"task": "toggle", "choose": route_id}))
        assert output.success and output.data["route"]["outcome"]["dispatched"] is True
        assert "Action [dispatched]: #1 toggle." in output.data["content"]
    else:
        output = asyncio.run(toolkit.call("computer_use", {"code": "toggle"}))
        assert output.success and output.data["mcp_result"]["_meta"]["computer-use"]["receipts"] == [receipt]
        assert "Action [dispatched]: #1 toggle." in output.data["content"]
    call.assert_awaited_once()
    assert toolkit.routing.store.snapshot(route_id, kind).attempts == 1
    assert "routing metrics" in caplog.text
    metrics.rmdir()
    toolkit.routing.store.record(OutcomeRecord(path_id="later", task="sample", success=True), kind)
    assert json.loads(metrics.read_text())["path_id"] == "later"


@pytest.mark.parametrize("source", ["directory", "unreadable"])
def test_unreadable_history_is_diagnostic_and_does_not_block_startup(tmp_path, source, monkeypatch, caplog):
    from pathlib import Path

    history = tmp_path / "routing" / "metrics.jsonl"
    history.parent.mkdir()
    with monkeypatch.context() as patch:
        if source == "directory":
            history.mkdir()
        else:
            history.touch()
            original = Path.open

            def temporarily_unreadable(path, *args, **kwargs):
                if path == history:
                    raise PermissionError("temporarily unavailable")
                return original(path, *args, **kwargs)

            patch.setattr(Path, "open", temporarily_unreadable)
        toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
        assert toolkit.routing.store.snapshot("path", PathKind.GUI).attempts == 0
        assert "routing metrics" in caplog.text
    if source == "directory":
        history.rmdir()
    toolkit.routing.store.record(OutcomeRecord(path_id="path", task="later", success=True), PathKind.GUI)
    assert json.loads(history.read_text())["path_id"] == "path"


@pytest.mark.parametrize("title", ["确认\u2028订单", "确认\ud800订单"])
def test_operation_titles_round_trip_without_losing_receipts_or_history(tmp_path, title):
    from unittest.mock import AsyncMock

    from mcp.types import CallToolResult, TextContent

    config = AgentConfig(workspace=str(tmp_path))
    toolkit = ComputerUseToolkit(config)
    receipt = {"target": "Run", "status": "dispatched"}
    toolkit.connection.call = AsyncMock(return_value=CallToolResult(
        content=[TextContent(type="text", text="Action [dispatched]: #1 Run.")],
        _meta={"computer-use": {"receipts": [receipt]}},
    ))
    result = asyncio.run(toolkit.call("computer_use", {"code": "run", "title": title}))
    assert result.success and result.data["mcp_result"]["_meta"]["computer-use"]["receipts"] == [receipt]
    assert json.loads((tmp_path / "routing" / "metrics.jsonl").read_text(encoding="utf-8"))["task"] == title
    reloaded = ComputerUseToolkit(config)
    assert reloaded.routing.store.snapshot(GUI_FALLBACK_ID, PathKind.GUI).successes == 1


@pytest.mark.parametrize("broken", [
    b'{"task":"interrupted write\xe3\x82',
    b'null',
    b'{"path_id":"path","task":"old","latency_s":null,"success":true}',
    b'{"path_id":"path","task":"old","cost":"unknown"}',
    b'{"path_id":"path","task":"old","success":"false"}',
])
def test_unreadable_record_does_not_erase_adjacent_metrics(tmp_path, broken):
    config = AgentConfig(workspace=str(tmp_path))
    store = ComputerUseToolkit(config).routing.store
    sample = OutcomeRecord(path_id="path", task="success", success=True)
    store.record(sample, PathKind.GUI)
    with (tmp_path / "routing" / "metrics.jsonl").open("ab") as stream:
        stream.write(broken + b"\n")
    store.record(sample, PathKind.GUI)
    restored = ComputerUseToolkit(config).routing.store
    result = restored.snapshot("path", PathKind.GUI)
    assert result.attempts == result.successes == 2


@pytest.mark.parametrize("direct_result", ["ok", "failure", "lost"])
def test_waiting_sdk_route_does_not_hide_a_concurrent_direct_sample(tmp_path, direct_result):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from mcp.types import CallToolResult, TextContent

    async def run():
        first, queued = asyncio.Event(), asyncio.Event()

        def report(kind, data):
            if kind == "tool_call" and data["arguments"].get("code") == "routed":
                queued.set()

        toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)), on_event=report)
        toolkit.routing.registry.register(TaskPath(
            id="sdk.check", kind=PathKind.API, app="test", intent="check", sdk=SdkSpec(code_template="routed"),
            verify=VerifySpec(kind="gui_observe", field="confirm", expect="ok"),
        ))
        requests = []

        async def invoke(name, *, arguments):
            code = arguments["code"]
            requests.append(code)
            if code == "direct":
                # A different route enters the toolkit before this call releases the connection lock.
                first.set()
                await asyncio.wait_for(queued.wait(), 3)
                if direct_result == "lost":
                    raise ConnectionError("Reply lost")
            return CallToolResult(
                content=[TextContent(type="text", text="ok")],
                isError=code == "direct" and direct_result == "failure",
                _meta={"computer-use": {"progress": {"completion": "finished", "receiptCount": 0}}},
            )

        toolkit.connection.start = AsyncMock()
        toolkit.connection.session = SimpleNamespace(call_tool=invoke)
        direct = asyncio.create_task(toolkit.call("computer_use", {"code": "direct", "title": "Routed path execution"}))
        await asyncio.wait_for(first.wait(), 3)
        route = await toolkit.call("route_task", {"task": "check", "choose": "sdk.check"})
        if direct_result == "lost":
            with pytest.raises(ConnectionError):
                await direct
        else:
            assert (await direct).success is (direct_result == "ok")
        assert requests == ["direct", "routed", "confirm"] and route.data["route"]["outcome"]["success"] is True

    asyncio.run(run())
    samples = [json.loads(row) for row in (tmp_path / "routing" / "metrics.jsonl").read_text().splitlines()]
    assert [sample["path_id"] for sample in samples] == [GUI_FALLBACK_ID, "sdk.check"]
    assert samples[0]["success"] is {"ok": True, "failure": False, "lost": None}[direct_result]
