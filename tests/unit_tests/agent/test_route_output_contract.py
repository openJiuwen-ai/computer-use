"""Route output describes the executed work without equating a plan with task success."""

import asyncio
import io
import json
import sys

import pytest

pytest.importorskip("openjiuwen")

from rich.console import Console

from computer_use_agent import AgentConfig, ComputerUseToolkit, RoutingConfig
from computer_use_agent.cli.terminal import Terminal
from computer_use_agent.connection import _InterruptedScript
from computer_use_agent.routing import GUI_FALLBACK_ID, PathKind, RiskClass
from computer_use_agent.routing.paths import VerifySpec

from .test_routing import echo_path, make_cli

ROUTE_FIELDS = {
    "task",
    "routing_status",
    "decision",
    "selection",
    "candidates",
    "subtasks",
    "next",
    "outcome",
    "reason",
    "error",
}


def invoke(toolkit, inputs):
    events = []
    observer = toolkit.on_event

    def capture(kind, data):
        events.append((kind, data))
        if observer is not None:
            observer(kind, data)

    toolkit.on_event = capture
    output = asyncio.run(toolkit.call("route_task", inputs))
    toolkit.on_event = observer
    route = json.loads(output.data["content"])
    assert set(route) == ROUTE_FIELDS
    assert route == output.data["route"]
    assert set(route["next"]) == {"action", "tool", "subtask_index"}
    assert set(route["outcome"]) == {"success", "dispatched", "executions"}
    journal = next(data["result"] for kind, data in events if kind == "tool_result" and data["name"] == "route_task")
    assert journal == {
        "success": output.success,
        "route": route,
        "diagnostics": output.data["diagnostics"],
        "error": output.error,
    }
    return output, route


def test_gui_fallback_is_json_with_unknown_task_outcome_and_no_dispatch(tmp_path, monkeypatch):
    events = []
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)), on_event=lambda *event: events.append(event))

    async def forbidden(*args, **kwargs):
        pytest.fail("A fallback plan must not dispatch MCP/GUI work")

    monkeypatch.setattr(toolkit.connection, "call", forbidden)
    task = "Edit the first line of the document and save it."
    output, route = invoke(toolkit, {"task": task, "app": "text-editor"})
    assert output.success is True
    assert route["routing_status"] == "completed" and route["decision"] == "execute"
    assert route["task"] == task
    assert route["selection"] == {"id": GUI_FALLBACK_ID, "kind": "gui"}
    assert route["outcome"] == {"success": None, "dispatched": False, "executions": []}
    assert route["next"] == {"action": "continue", "tool": "computer_use", "subtask_index": None}
    assert route["candidates"] == [
        {"id": GUI_FALLBACK_ID, "kind": "gui", "eligible": True, "reasons": []},
    ]
    assert route["error"] is None
    assert "score" not in output.data["content"] and "0.6396" not in output.data["content"]
    diagnostic = output.data["diagnostics"]["candidates"][0]
    assert diagnostic["score"] == pytest.approx(0.6396)
    assert diagnostic["breakdown"]["expected_latency_s"] == 32
    tool = next(tool for tool in toolkit.tools if tool.card.name == "route_task")
    assert json.loads(tool.render_for_llm(output)) == route
    result = next(data["result"] for kind, data in events if kind == "tool_result")
    assert result["route"] == route and result["diagnostics"] == output.data["diagnostics"]
    assert toolkit.routing.store.snapshot(GUI_FALLBACK_ID, PathKind.GUI).attempts == 0


@pytest.mark.parametrize("exit_code,expected", [(0, True), (2, False)])
def test_completed_routing_separates_tool_success_from_verified_task_result(tmp_path, exit_code, expected):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    path = make_cli(
        "cli.example",
        (sys.executable, "-c", f"print('receipt'); raise SystemExit({exit_code})"),
        verify_spec=VerifySpec(kind="exit_code", expect=0),
    )
    toolkit.routing.registry.register(path)
    output, route = invoke(toolkit, {"task": "say hello", "choose": path.id})
    assert output.success is True and route["routing_status"] == "completed"
    assert route["selection"] == {"id": path.id, "kind": "cli"}
    assert route["outcome"]["success"] is expected
    assert route["outcome"]["dispatched"] is True
    execution = route["outcome"]["executions"][0]
    assert execution["dispatched"] is True and "receipt" in execution["output"]
    assert route["next"]["action"] == ("done" if expected else "replan")


def test_refusal_retains_candidates_and_does_not_claim_task_execution(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    path = echo_path("cli.destructive", risk=RiskClass.DESTRUCTIVE)
    toolkit.routing.registry.register(path)
    output, route = invoke(toolkit, {"task": "say hello", "choose": path.id})
    assert output.success is True and route["decision"] == "refuse"
    assert route["selection"] is None
    assert route["outcome"] == {"success": None, "dispatched": False, "executions": []}
    assert route["next"]["action"] == "ask_user"
    assert "confirmation" in route["reason"]
    assert toolkit.routing.store.snapshot(path.id, path.kind).attempts == 0


@pytest.mark.parametrize("mode", ["disabled", "exception"])
def test_unavailable_routing_uses_the_same_shape_and_preserves_unknown_effect(tmp_path, monkeypatch, mode):
    toolkit = ComputerUseToolkit(
        AgentConfig(workspace=str(tmp_path), routing=RoutingConfig(enabled=mode != "disabled")),
    )
    if mode == "exception":

        async def fail(*args, **kwargs):
            raise RuntimeError("test transport unavailable")

        monkeypatch.setattr(toolkit.routing, "route", fail)
    output, route = invoke(toolkit, {"task": "say hello"})
    assert output.success is False
    assert route["routing_status"] == ("disabled" if mode == "disabled" else "error")
    assert route["decision"] is None and route["selection"] is None
    assert route["outcome"]["success"] is None
    assert route["outcome"]["dispatched"] is (False if mode == "disabled" else None)
    assert route["outcome"]["executions"] == []
    assert route["next"]["action"] == ("configure_routing" if mode == "disabled" else "observe")
    assert route["error"] and output.error == route["error"]


def test_decomposition_keeps_subtask_selections_and_completed_execution_results(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    toolkit.routing.registry.register(echo_path())
    _, route = invoke(toolkit, {"task": "two greetings", "subtasks": ["say hello", "say hello again"]})
    assert route["decision"] == "decompose" and route["selection"] is None
    assert [item["task"] for item in route["subtasks"]] == ["say hello", "say hello again"]
    assert all(item["selection"] == {"id": "test.echo", "kind": "cli"} for item in route["subtasks"])
    assert len(route["outcome"]["executions"]) == 2
    assert route["outcome"]["success"] is True and route["next"]["action"] == "done"


def test_decomposition_stopping_at_gui_fallback_exposes_the_pending_goal(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    _, route = invoke(toolkit, {"task": "two UI edits", "subtasks": ["open the editor", "edit the title"]})
    assert route["decision"] == "decompose"
    assert route["outcome"] == {"success": None, "dispatched": False, "executions": []}
    assert route["next"] == {"action": "continue", "tool": "computer_use", "subtask_index": 0}


def test_unverified_dispatch_requires_observation_before_retry(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    path = make_cli("cli.unverified", (sys.executable, "-c", "print('unverified receipt')"))
    toolkit.routing.registry.register(path)
    output, route = invoke(toolkit, {"task": "say hello", "choose": path.id})
    assert output.success is True
    assert route["outcome"]["success"] is None and route["outcome"]["dispatched"] is True
    assert route["next"] == {"action": "observe", "tool": "computer_use", "subtask_index": None}


def test_missing_dispatch_arguments_report_no_effect_and_allow_replanning(tmp_path):
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    path = make_cli("cli.needs_arg", ("echo", "{text}"))
    toolkit.routing.registry.register(path)
    output, route = invoke(toolkit, {"task": "say hello", "choose": path.id})
    assert output.success is True
    assert route["outcome"]["success"] is None and route["outcome"]["dispatched"] is False
    assert route["outcome"]["executions"][0]["error"]
    assert route["next"]["action"] == "replan"


@pytest.mark.parametrize("failed", [False, True])
def test_cli_keeps_route_details_and_reports_tool_errors(tmp_path, monkeypatch, failed):
    stream = io.StringIO()
    terminal = Terminal(debug=not failed, console=Console(file=stream, color_system=None, width=120))
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)), on_event=terminal.event)
    if failed:

        async def fail(*args, **kwargs):
            raise RuntimeError("route test exception")

        monkeypatch.setattr(toolkit.routing, "route", fail)
    invoke(toolkit, {"task": "say hello"})
    text = stream.getvalue()
    assert '"routing_status"' in text
    if failed:
        assert "执行返回错误" in text and "route test exception" in text
    else:
        assert "gui://fallback" in text


def _sdk_task(toolkit):
    from computer_use_agent.routing import SdkSpec, TaskPath

    path = TaskPath(
        id="sdk.save", kind=PathKind.API, app="editor", intent="Save draft",
        sdk=SdkSpec(code_template="save()"), verify=VerifySpec(kind="output_contains", expect="Saved"),
    )
    toolkit.routing.registry.register(path)
    return {"task": path.intent, "choose": path.id}


@pytest.mark.parametrize("earlier", [False, True])
def test_lost_sdk_reply_preserves_unknown_dispatch_in_model_journal_and_terminal(tmp_path, earlier):
    from unittest.mock import AsyncMock

    from mcp.types import CallToolResult, TextContent

    stream = io.StringIO()
    terminal = Terminal(debug=True, console=Console(file=stream, color_system=None, width=120))
    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)), on_event=terminal.event)
    inputs = _sdk_task(toolkit)
    responses = [TimeoutError("Reply lost")]
    if earlier:
        responses.insert(0, CallToolResult(content=[TextContent(type="text", text="Saved")]))
        inputs = {"task": "two drafts", "subtasks": ["Save draft"] * 3}
    toolkit.connection.call = AsyncMock(side_effect=responses)
    output, route = invoke(toolkit, inputs)
    assert toolkit.connection.call.await_count == len(responses)
    assert route["outcome"]["success"] is None and route["next"]["action"] == "observe"
    assert route["outcome"]["dispatched"] is (True if earlier else None)
    assert route["outcome"]["executions"][-1]["dispatched"] is None
    tool = next(tool for tool in toolkit.tools if tool.card.name == "route_task")
    assert json.loads(tool.render_for_llm(output)) == route
    assert '"dispatched": null' in stream.getvalue()


@pytest.mark.parametrize("stage", ["pause", "ended_scope", "reset"])
def test_local_sdk_preflight_reports_no_dispatch_only_for_the_current_script(tmp_path, stage):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from mcp.types import CallToolResult, TextContent

    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    inputs = _sdk_task(toolkit)
    connection = toolkit.connection
    connection.start = AsyncMock()
    prior = {"executionId": 4, "completion": "finished", "receiptCount": 1, "dispatchCount": 1}
    reset = CallToolResult(
        isError=True, content=[TextContent(type="text", text="Native cleanup pending.")],
        _meta={"computer-use": {"progressRequestId": 8, "progress": prior}},
    )
    send = AsyncMock(return_value=reset)
    connection.session = SimpleNamespace(call_tool=send)
    if stage == "pause":
        toolkit._pause = SimpleNamespace(wait=AsyncMock(return_value="This call was not sent."))
    elif stage == "reset":
        connection._needs_reset = True
        connection._interrupted = _InterruptedScript(connection.session, 8)
    else:
        async def ended():
            async with connection.activity_turn() as turn:
                pass
            return await turn.run(toolkit.call("route_task", inputs))

        route = asyncio.run(ended()).data["route"]
    if stage != "ended_scope":
        _, route = invoke(toolkit, inputs)
    if stage == "reset":
        assert [call.args[0] for call in send.await_args_list] == ["computer_use_reset"]
        assert "Execution #4" in route["outcome"]["executions"][0]["output"]
    else:
        send.assert_not_awaited()
    assert route["outcome"]["dispatched"] is False and route["outcome"]["success"] is None
    execution = route["outcome"]["executions"][0]
    assert execution["dispatched"] is False and execution["verdict"] == "unknown"
