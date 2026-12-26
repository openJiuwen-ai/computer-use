# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Desktop dispatch from the ordinary, host-projected and incremental tool paths."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from mcp.types import CallToolResult, TextContent

from computer_use_agent import ComputerUseToolkit
from computer_use_agent.cli.panel_input import SpeechInput
from computer_use_agent.connection import turn_updates
from computer_use_agent.realtime_adapter import RealtimeAdapter
from computer_use_agent.realtime_context import Goal, Scope, open_session


def _toolkit(events=None):
    toolkit = ComputerUseToolkit(
        on_event=lambda kind, data: events.append((kind, data)) if events is not None else None
    )
    connection = toolkit.connection
    connection.start = AsyncMock()
    connection.session = SimpleNamespace(
        call_tool=AsyncMock(return_value=CallToolResult(content=[TextContent(type="text", text="ok")]))
    )
    return toolkit


async def _bind(toolkit):
    session = open_session("editor", scope=Scope("session", "editor", 1))
    toolkit.realtime = RealtimeAdapter(session, toolkit.emit)
    await toolkit.realtime.before_model_call(SimpleNamespace(context=None))
    return session


@pytest.mark.parametrize("name", ["computer_use", "route_task"])
@pytest.mark.parametrize("accepted", [True, False])
def test_final_hook_and_host_receipt_agree(name, accepted):
    async def run():
        toolkit = _toolkit()
        session = await _bind(toolkit)
        hook = Mock(return_value=accepted)
        toolkit.route_task = AsyncMock(
            return_value=SimpleNamespace(success=True, data={"route": {}, "diagnostics": {}}, error=None)
        )
        result = await toolkit.call(name, {"code": "lookup()"}, before_dispatch=hook)
        hook.assert_called_once_with()
        assert toolkit.connection.session.call_tool.await_count + toolkit.route_task.await_count == int(accepted)
        last = session.snapshot().last_receipt
        if accepted:
            assert last.stage == "returned" and result.success
        else:
            assert result.data["script_dispatched"] is False
            assert (last.stage, last.effect) == ("blocked", "none")

    asyncio.run(run())


@pytest.mark.parametrize("host", [False, True])
def test_change_while_waiting_for_the_connection_precedes_the_final_hook(host):
    async def run():
        toolkit = _toolkit()
        hook = Mock(return_value=True)
        updates = SpeechInput()
        token = turn_updates.set(updates)
        try:
            session = await _bind(toolkit) if host else None

            def change():
                if session:
                    session.publish(Goal(session.scope, 1, 1, "new target"))
                else:
                    updates.changed = True

            toolkit.connection.start.side_effect = change
            result = await toolkit.call("computer_use", {"code": "lookup()"}, before_dispatch=hook)
            assert not result.success and result.data["script_dispatched"] is False
            toolkit.connection.session.call_tool.assert_not_awaited()
            hook.assert_not_called()
            if session:
                assert session.snapshot().last_receipt.stage == "blocked"
        finally:
            turn_updates.reset(token)

    asyncio.run(run())


@pytest.mark.parametrize("in_flight", [False, True])
def test_cancellation_keeps_one_dispatch_fact_for_provider_and_observer(in_flight):
    async def run():
        events = []
        toolkit = _toolkit(events)
        session = await _bind(toolkit)
        call = toolkit.connection.session.call_tool if in_flight else toolkit.connection.start
        call.side_effect = asyncio.CancelledError
        with pytest.raises(asyncio.CancelledError):
            await toolkit.call("computer_use", {"code": "lookup()"})
        effect = "possible" if in_flight else "none"
        assert [e["effect"] for k, e in events if k == "tool_cancelled"] == [effect]
        last = session.snapshot().last_receipt
        assert (last.stage, last.effect) == ("cancelled", effect)

    asyncio.run(run())


def test_local_recovery_refusal_is_not_a_dispatch():
    toolkit = _toolkit()
    toolkit.recovery.before = Mock(return_value="Replan before continuing.")
    result = asyncio.run(toolkit.call("computer_use", {"code": "lookup()"}))
    assert not result.success and result.data["script_dispatched"] is False
    toolkit.connection.session.call_tool.assert_not_awaited()


@pytest.mark.parametrize("accepted", [False, True])
def test_dispatch_gate_never_charges_a_call_twice(accepted):
    from computer_use_agent.dispatch import ToolDispatch

    hook = Mock(return_value=accepted)
    gate = ToolDispatch(hook)
    assert gate() is accepted
    assert not gate()
    assert gate.sent is accepted
    hook.assert_called_once_with()


def test_transport_rejection_keeps_prior_receipts_separate_from_the_current_call():
    async def run():
        toolkit = _toolkit()
        session = await _bind(toolkit)
        metadata = {
            "scriptDispatched": False,
            "interruptedProgress": {"executionId": 1, "receipts": [{"status": "dispatched"}]},
        }
        toolkit.connection.session.call_tool.return_value = CallToolResult(
            isError=True, content=[TextContent(type="text", text="rejected")], _meta={"computer-use": metadata}
        )
        result = await toolkit.call("computer_use", {"code": "lookup()"})
        assert result.data["script_dispatched"] is False
        assert result.data["interrupted_progress"] == metadata["interruptedProgress"]
        last = session.snapshot().last_receipt
        assert (last.stage, last.effect) == ("blocked", "none")

    asyncio.run(run())
