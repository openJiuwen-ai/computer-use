# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A desktop stop belongs to the active user turn, including a lost reply."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use_mcp.session import ExecutionSession
from mcp.types import CallToolResult
from openjiuwen.core.single_agent import create_agent_session

from computer_use_agent import AgentConfig, create_agent
from computer_use_agent.connection import _InterruptedScript
from computer_use_agent.routing import PathKind, SdkSpec, TaskPath

from .conftest import answer, tool_call

_ACTION = (
    "from computer_use.session.events import action_completed\n"
    "action_completed(dict(status='dispatched', target='Save', intent='click', detail='Sent once.'))\n"
    "import time\nwhile True:\n    time.sleep(0.01)"
)


def _call(code, identifier, *, routed=False):
    message = tool_call(code)
    call = message["tool_calls"][0]
    call["id"] = identifier
    if routed:
        call["function"] = {"name": "route_task", "arguments": json.dumps({"task": "run", "choose": "sdk.run"})}
    return message


@pytest.mark.parametrize("mode", ["label", "stopped", "lost"])
def test_agent_does_not_send_desktop_work_after_a_stop_in_the_same_turn(model_server, tmp_path, monkeypatch, mode):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    first = "print('Execution stopped by the user (Esc).')" if mode == "label" else _ACTION
    second, fresh = "print('Second')", "print('Fresh request')"
    server = model_server([
        _call(first, "first", routed=mode == "lost"),
        _call(second, "second", routed=mode != "lost"), answer("End of turn"),
        _call(fresh, "fresh"), answer("Ready"),
    ])
    sent = []
    config = AgentConfig(workspace=str(tmp_path), allow_global_input=False, check_desktop=False)

    async def run():
        host = ExecutionSession(allow_global_input=False)
        async with create_agent(server.model(), config=config) as agent:
            agent.toolkit.routing.registry.register(TaskPath(
                id="sdk.run", kind=PathKind.GUI, app="test", intent="run",
                sdk=SdkSpec(code_template=first if mode == "lost" else second),
            ))
            connection = agent.toolkit.connection

            async def send(name, *, arguments, meta=None):
                if name == "computer_use_reset":
                    if meta is None:  # Toolkit cleanup.
                        return CallToolResult(content=[])
                    assert meta == {"computer-use-recover-request": 41}
                    return CallToolResult.model_validate(await host.reset(recover_request=41))
                sent.append(arguments["code"])
                call = host.execute(sent[-1], request_id=40 + len(sent))
                if sent[-1] == _ACTION:
                    async with asyncio.timeout(5):
                        while not host.read_progress()["progress"]["dispatchCount"]:
                            await asyncio.sleep(0.01)
                    host._stop_by_user(1)
                reply = await asyncio.wait_for(call, 8)
                if mode == "lost" and len(sent) == 1:
                    connection._requests.request_id = 41
                    raise TimeoutError("Reply lost after Esc")
                return CallToolResult.model_validate(reply)

            connection.session = SimpleNamespace(call_tool=send, send_notification=AsyncMock())
            connection.start = AsyncMock()
            connection._requests = SimpleNamespace(task=None, request_id=None)
            try:
                session = create_agent_session(card=agent.card)
                await agent.invoke({"query": "Save once."}, session=session)
                session = create_agent_session(session_id=session.get_session_id(), card=agent.card)
                await agent.invoke({"query": "I authorize a new request."}, session=session)
            finally:
                await host.close()

    asyncio.run(run())
    messages = [item["content"] for item in server.requests[-1]["messages"] if item["role"] == "tool"]
    assert sent == ([first, second, fresh] if mode == "label" else [first, fresh])
    assert messages[-1] == "Fresh request"
    if mode == "lost":
        assert messages[1].count("Execution #1") == 1 and "1 dispatched" in messages[1]
        assert "not sent" in messages[1] and "Do not continue" in messages[1]
    elif mode == "stopped":
        assert "#1" in messages[0] and "stopped by the user" in messages[0]
        route = json.loads(messages[1])
        assert route["outcome"]["dispatched"] is False and route["next"]["action"] == "ask_user"


def test_stop_keeps_explicit_reset_independent_cli_and_activity_cleanup(tmp_path):
    from mcp.types import TextContent

    from computer_use_agent import ComputerUseToolkit

    from .test_routing import echo_path

    calls = []

    async def send(name, *, arguments, meta=None):
        if name == "computer_use_reset":
            calls.append("reset")
        elif meta["computer-use-activity-scope"].get("end"):
            calls.append("cleanup")
        else:
            calls.append(arguments["code"])
            if arguments["code"] == "first":
                return CallToolResult(
                    isError=True, content=[TextContent(type="text", text="Stop")],
                    _meta={"computer-use": {"progress": {"executionId": 1, "stopReason": "user_stopped"}}},
                )
        return CallToolResult(content=[TextContent(type="text", text="Ready")])

    async def run():
        toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
        toolkit.routing.registry.register(echo_path())
        connection = toolkit.connection
        connection.start = AsyncMock()
        connection.session = SimpleNamespace(call_tool=send)
        capability = {"computer-use-activity-scope": {"version": 1}}
        connection.info = SimpleNamespace(capabilities=SimpleNamespace(experimental=capability))
        async with connection.activity_turn() as turn:
            await turn.run(toolkit.call("computer_use", {"code": "first"}))
            assert (await turn.run(toolkit.reset())).success
            result = await turn.run(toolkit.call("route_task", {"task": "say hello", "choose": "test.echo"}))
            assert result.data["route"]["outcome"]["success"] is True
            held = await turn.run(toolkit.call("computer_use", {"code": "second"}))
            assert not held.success and "not sent" in held.data["content"]
        async with connection.activity_turn() as fresh:
            assert (await fresh.run(toolkit.call("computer_use", {"code": "fresh"}))).success

    asyncio.run(run())
    assert calls == ["first", "reset", "cleanup", "fresh", "cleanup"]


@pytest.mark.parametrize("source", ["same", "other_request", "other_turn", "other_connection"])
def test_pending_esc_requires_matching_request_transport_and_turn(source):
    from mcp.types import TextContent

    from computer_use_agent.connection import McpConnection

    sent = []

    async def run():
        connection = McpConnection(AgentConfig().mcp_config())
        connection.start = AsyncMock()
        connection._requests = SimpleNamespace(task=None, request_id=None)

        async def send(name, *, arguments, **kwargs):
            if name == "computer_use_reset":
                progress = {"executionId": 3, "completion": "unknown", "stopReason": "user_stopped"}
                meta = {"progress": progress, "progressRequestId": 42 if source == "other_request" else 41}
                return CallToolResult(content=[], _meta={"computer-use": meta})
            sent.append(arguments["code"])
            if len(sent) == 1:
                connection._requests.request_id = 41
                raise TimeoutError("Response lost")
            return CallToolResult(content=[TextContent(type="text", text="Ready")])

        connection.session = SimpleNamespace(call_tool=send, send_notification=AsyncMock())
        async with connection.activity_turn() as turn:
            with pytest.raises(TimeoutError):
                await turn.run(connection.call("computer_use", {"code": "first"}))
            if source == "other_connection":
                connection.session = SimpleNamespace(call_tool=send)
            if source != "other_turn":
                return await turn.run(connection.call("computer_use", {"code": "second"}))
        async with connection.activity_turn() as turn:
            return await turn.run(connection.call("computer_use", {"code": "second"}))

    reply = asyncio.run(run())
    assert sent == (["first"] if source == "same" else ["first", "second"])
    assert reply.isError is (source == "same")


def test_known_stop_precedes_desktop_pause_and_survives_metrics_reload(tmp_path):
    from mcp.types import TextContent

    from computer_use_agent import ComputerUseToolkit
    from computer_use_agent.routing import GUI_FALLBACK_ID

    config = AgentConfig(workspace=str(tmp_path), check_desktop=False)

    async def run():
        toolkit = ComputerUseToolkit(config)
        toolkit.routing.registry.register(TaskPath(
            id="sdk.run", kind=PathKind.API, app="test", intent="run", sdk=SdkSpec(code_template="second"),
        ))
        connection = toolkit.connection
        connection.start = AsyncMock()
        progress = {"executionId": 1, "completion": "finished", "stopReason": "user_stopped", "dispatchCount": 1}
        stopped = CallToolResult(
            isError=True, content=[TextContent(type="text", text="Stopped.")],
            _meta={"computer-use": {"progress": progress}},
        )
        send = AsyncMock(return_value=stopped)
        connection.session = SimpleNamespace(call_tool=send)
        async with connection.activity_turn() as turn:
            await turn.run(toolkit.call("computer_use", {"code": "first"}))
            for _ in range(10):
                await turn.run(toolkit.call("computer_use", {"code": "blocked"}))
            send.assert_awaited_once()
            wait = AsyncMock(return_value="Desktop busy. This call was not sent.")
            toolkit._pause = SimpleNamespace(wait=wait)
            result = await turn.run(toolkit.call("route_task", {"task": "run", "choose": "sdk.run"}))
            wait.assert_not_awaited()
            assert result.data["route"]["next"]["action"] == "ask_user"
        router = ComputerUseToolkit(config).routing
        snapshot = router.store.snapshot(GUI_FALLBACK_ID, PathKind.GUI)
        assert snapshot.attempts == snapshot.unknown_effects == 1
        assert snapshot.successes == 0
        assert (await router.plan("New unrelated request")).decision == "execute"

    asyncio.run(run())


@pytest.mark.parametrize(
    "progress, expected",
    [
        ({"completion": "not_started"}, (0, 0, 0)),
        ({"completion": "unknown"}, (1, 0, 1)),
        ({"completion": "finished", "stopReason": "user_stopped"}, (1, 0, 1)),
        ({"completion": "finished", "failure": {"effect": "none"}}, (1, 0, 0)),
        ({"completion": "finished", "failure": {"effect": "possible"}}, (1, 0, 1)),
        ({"completion": "finished", "failure": {"effect": "none"}, "dispatchCount": 1}, (1, 0, 1)),
        ({"completion": "finished", "failure": {"effect": "possible", "inputRefusal": "notDispatched"}}, (1, 0, 0)),
    ],
)
def test_free_gui_sampling_keeps_definitive_failures_and_uncertainty_separate(tmp_path, progress, expected):
    from mcp.types import TextContent

    from computer_use_agent import ComputerUseToolkit
    from computer_use_agent.routing import GUI_FALLBACK_ID

    toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
    progress = {"executionId": 2, "receiptCount": 0, **progress}
    result = CallToolResult(
        isError=True, content=[TextContent(type="text", text="Error")], _meta={"computer-use": {"progress": progress}},
    )
    toolkit.connection.call = AsyncMock(return_value=result)
    assert not asyncio.run(toolkit.call("computer_use", {"code": "run"})).success
    snapshot = toolkit.routing.store.snapshot(GUI_FALLBACK_ID, PathKind.GUI)
    assert (snapshot.attempts, snapshot.successes, snapshot.unknown_effects) == expected


@pytest.mark.parametrize("mode", ["fresh", "stopped_again", "two_losses", "explicit_reset", "late_timeout"])
def test_recovering_a_stop_from_an_ended_turn_preserves_fresh_confirmation(tmp_path, mode):
    from computer_use_mcp.progress import ProgressHistory, interruption_notice
    from mcp.types import TextContent

    from computer_use_agent import ComputerUseToolkit
    from computer_use_agent.routing import VerifySpec

    async def run():
        history = ProgressHistory()
        stopped_now = mode == "stopped_again"
        started, release = asyncio.Event(), asyncio.Event()
        toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
        toolkit.routing.registry.register(TaskPath(
            id="sdk.run", kind=PathKind.API, app="test", intent="run", sdk=SdkSpec(code_template="fresh"),
            verify=VerifySpec(kind="gui_observe", field="read", expect="Checked"),
        ))
        connection = toolkit.connection
        connection.start = AsyncMock()
        connection._requests = SimpleNamespace(task=None, request_id=None)
        sent = []

        async def send(name, *, arguments, **kwargs):
            if name == "computer_use_reset":
                meta = {**history.read(), "progressRequestId": 40 + len(sent)}
                body = "Reset." + interruption_notice(meta)
            else:
                sent.append(arguments["code"])
                history.start(len(sent), 1)
                if len(sent) == 1:
                    history.current.record_receipt({"number": 1, "status": "dispatched", "target": "Old Save"})
                    history.finish("unknown", stopped=True)
                    connection._requests.request_id = 41
                    started.set()
                    await release.wait()
                    raise TimeoutError("prior response lost")
                if sent[-1] == "probe":
                    history.finish("finished")
                    connection._requests.request_id = 42
                    raise TimeoutError("probe response lost")
                meta = {"progress": history.finish("finished", stopped=stopped_now)}
                body = "Checked" if sent[-1] == "read" else "Fresh action"
            return CallToolResult(content=[TextContent(type="text", text=body)], _meta={"computer-use": meta})

        connection.session = SimpleNamespace(call_tool=send, send_notification=AsyncMock())
        async with connection.activity_turn() as turn:
            pending = asyncio.create_task(turn.run(toolkit.call("computer_use", {"code": "old"})))
            await asyncio.wait_for(started.wait(), 5)
            if mode != "late_timeout":
                release.set()
                with pytest.raises(TimeoutError):
                    await pending
        if mode == "late_timeout":
            release.set()
            with pytest.raises(TimeoutError):
                await pending
        if mode == "two_losses":
            async with connection.activity_turn() as turn:
                with pytest.raises(TimeoutError):
                    await turn.run(toolkit.call("computer_use", {"code": "probe"}))
        async with connection.activity_turn() as turn:
            if mode == "explicit_reset":
                reset = await turn.run(toolkit.reset())
                for body in (reset.data["content"], reset.data["mcp_result"]["content"][0]["text"]):
                    assert "Old Save" in body and "1 dispatched" in body and "stopped" in body.lower()
                    assert "Do not continue" not in body
            reply = await turn.run(toolkit.call("route_task", {"task": "run", "choose": "sdk.run"}))
        route = reply.data["route"]
        initial = ["old", "probe"] if mode == "two_losses" else ["old"]
        assert sent == initial + (["fresh"] if stopped_now else ["fresh", "read"])
        assert route["next"]["action"] == ("ask_user" if stopped_now else "done")
        body = route["outcome"]["executions"][0]["output"]
        if mode == "explicit_reset":
            assert "Old Save" not in body
            return
        assert "Old Save" in body and "1 dispatched" in body and "stopped" in body.lower()
        assert "Do not continue" not in body or stopped_now
        if mode == "two_losses":
            assert body.count("Execution #1") == body.count("Execution #2") == 1

    asyncio.run(run())


@pytest.mark.parametrize("explicit", [False, True])
def test_reset_for_a_lost_reply_does_not_reissue_a_previously_delivered_stop(tmp_path, monkeypatch, explicit):
    from computer_use_agent import ComputerUseToolkit

    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))

    async def run():
        host = ExecutionSession(allow_global_input=False)
        host._history.start(1, 0)
        host._history.finish("finished", stopped=True)
        host._history.start(2, 0)
        host._history.current.record_receipt({"number": 1, "status": "dispatched", "target": "Save"})
        latest = host._history.finish("finished")
        host._request = (42, latest["sessionId"], 2)
        if not explicit:
            host._retiring = asyncio.get_running_loop().create_future()
            host._retiring.set_exception(TimeoutError())

        async def send(name, *, arguments, meta=None):
            assert name == "computer_use_reset"
            return CallToolResult.model_validate(await host.reset(recover_request=42))

        toolkit = ComputerUseToolkit(AgentConfig(workspace=str(tmp_path)))
        connection = toolkit.connection
        connection.start = AsyncMock()
        connection.session = SimpleNamespace(call_tool=send)
        connection._interrupted = _InterruptedScript(connection.session, 42)
        connection._needs_reset = True
        try:
            result = await toolkit.reset() if explicit else await toolkit.call("computer_use", {"code": "unsent"})
            body = result.data["content"]
            assert result.data["interrupted_progress"] == latest
            assert body.count("Execution #2") == 1 and "1 dispatched" in body
            assert "Execution #1" not in body and "Do not continue" not in body
            assert host.read_progress()["interruptedProgress"]["stopReason"] == "user_stopped"
        finally:
            await host.close()

    asyncio.run(run())
