# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Protocol and lifetime checks for an ephemeral native Open-panel selection."""

import asyncio
import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use.errors import ComputerUseError
from computer_use.native.connection import Connection
from computer_use.native.open_panel import cancel_open_panel, observe_open_panel, prepare_open_panel
from computer_use.protocol.execution import decode_execution_result, lost_reply_effects


def _controller():
    current = SimpleNamespace(
        capabilities={"nativeOpenPanelV1"},
        session="desktop",
        session_identity=(11, "desktop"),
        request=AsyncMock(),
    )

    def retain(expected):
        if current.session_identity != expected:
            raise RuntimeError("session changed")
        return nullcontext()

    current.retain_session = retain
    window = SimpleNamespace(instance="instance", surface="surface", window="window")
    return SimpleNamespace(
        transport=current,
        port=SimpleNamespace(calls=SimpleNamespace(claim=lambda ms: nullcontext(lambda: ms - 1))),
        interfaces=SimpleNamespace(
            references=SimpleNamespace(resolve=Mock(return_value=SimpleNamespace(selector="owner"))),
            windows=SimpleNamespace(resolve=Mock(return_value=SimpleNamespace(identity=window))),
        ),
    )


def test_panel_bound_to_window_and_generation():
    async def scenario():
        controller = _controller()
        transport = controller.transport
        transport.request.side_effect = [{"ticket": "opaque"}, {"status": "pending"}, {"status": "open"}]
        ticket = await prepare_open_panel(controller, 233, 7, 19, 1000)
        controller.interfaces.windows.resolve.assert_called_once_with(19, "desktop", application="owner")
        transport.request.assert_awaited_once_with(
            "prepareOpenPanel", {"pid": 233, "instance": "instance", "surface": "surface", "rootWindow": "window"},
            {"timeoutMs": 999},
        )
        assert "opaque" not in repr(ticket)
        assert await observe_open_panel(controller, ticket, 800) == "pending"
        assert await observe_open_panel(controller, ticket, 600) == "open"
        transport.request.assert_awaited_with("observeOpenPanel", {"ticket": "opaque"}, {"timeoutMs": 599})
        transport.session_identity = (12, "desktop")
        with pytest.raises(RuntimeError, match="session changed"):
            await cancel_open_panel(controller, ticket, 500)
        assert transport.request.await_count == 3

    asyncio.run(scenario())


def test_panel_refuses_unavailable_driver():
    controller = _controller()
    controller.transport.capabilities.clear()
    with pytest.raises(ComputerUseError, match="verify an attached Open panel"):
        asyncio.run(prepare_open_panel(controller, 233, 7, 19, 1000))
    controller.transport.request.assert_not_called()


@pytest.mark.parametrize(
    "method,value",
    [
        ("prepareOpenPanel", {"ticket": ""}),
        ("observeOpenPanel", {"status": "open", "filename": "unwanted"}),
        ("observeOpenPanel", {"status": "closed"}),
        ("cancelOpenPanel", {"dispatch": "unknown", "reason": "panel_closed", "closed": True}),
        ("cancelOpenPanel", {"dispatch": "dispatched", "reason": "panel_closed", "closed": False}),
    ],
)
def test_panel_rejects_unknown_or_contradictory_results(method, value):
    with pytest.raises(ValueError):
        decode_execution_result(method, value)


def test_panel_lost_reply_does_not_allow_retry():
    receipt = {"dispatch": "dispatched", "reason": "close_unverified", "closed": False}
    assert decode_execution_result("cancelOpenPanel", receipt) == receipt
    assert lost_reply_effects("cancelOpenPanel", {}).possible_effect
    assert not lost_reply_effects("observeOpenPanel", {}).possible_effect


def test_panel_wire_rejects_arbitrary_commands_and_redacts_ticket(monkeypatch):
    connection = Connection(lambda: None)
    events = []
    sent = []
    monkeypatch.setattr("computer_use.native.connection.diagnostic", events.append)
    monkeypatch.setattr(connection, "_connect", AsyncMock())
    monkeypatch.setattr(connection, "_hello", {
        "session": "one", "capabilities": ["nativeOpenPanelV1"], "platform": "macos", "maxTimeoutMs": 2000,
    })
    replies = {
        "prepareOpenPanel": {"ticket": "secret-token"},
        "observeOpenPanel": {"status": "open"},
        "cancelOpenPanel": {"dispatch": "dispatched", "reason": "panel_closed", "closed": True},
    }

    def respond(request):
        sent.append(request)
        response = {key: request[key] for key in ("id", "version", "session")}
        response["result"] = replies[request["method"]]
        connection._receive(json.dumps(response).encode() + b"\n")

    monkeypatch.setattr(connection, "_write", respond)

    async def run():
        fields = {"pid": 123, "instance": "app", "rootWindow": "win", "surface": "sheet"}
        with pytest.raises(ComputerUseError):
            await connection.request("prepareOpenPanel", {**fields, "pid": True})
        with pytest.raises(ComputerUseError):
            await connection.request("cancelOpenPanel", {"ticket": "secret-token", "path": "file"})
        assert not sent
        ticket = await connection.request("prepareOpenPanel", fields)
        assert ticket == replies["prepareOpenPanel"]
        for method in ("observeOpenPanel", "cancelOpenPanel"):
            assert await connection.request(method, ticket) == replies[method]
            assert sent[-1]["params"] == ticket

    asyncio.run(run())
    assert events and "secret-token" not in repr(events)
