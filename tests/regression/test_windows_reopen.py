# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Reopening a retained Windows application never requires a UIA directory first."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import App
from computer_use.client.factory import session_controller
from computer_use.native.contracts import ApplicationBinding, Intent
from computer_use.native.lifecycle import OperationLease
from computer_use.native.scopes import RunningApplication
from computer_use.native.transport import decode_native_impact
from computer_use.session.state import AppState


@pytest.mark.parametrize("cold", [False, True])
@pytest.mark.parametrize("dispatched", [True, False])
def test_reopen_windows_app_when_tree_fails(monkeypatch, dispatched, cold):
    controller = session_controller(allow_global_input=False)
    session, key = "session", "application:original"
    monkeypatch.setattr(controller.transport, "_hello", {
        "session": session, "platform": "windows", "capabilities": ["nativeBackgroundApplicationReopen"],
    })
    app = object.__new__(App)
    app._controller = controller
    app._executor = controller._executor = SimpleNamespace(run=lambda call: asyncio.run(call()))
    app._instance = controller.interfaces.windows.application(session, key, "Editor")
    app._anchor = app._window_title = None
    controller.register(app, {"selector": key, "_nativeState": AppState(
        key, running=RunningApplication(key, "Editor", session),
    )})
    if cold:
        # A minimized top-level window appears in the first catalogue. Only
        # the native check can confirm whether a restore is needed.
        hello = controller.transport._hello
        controller.transport._hello = None
        app._instance = SimpleNamespace(session=None)
        controller.state(app).running = None

        async def handshake(timeout_ms):
            controller.transport._hello = hello

        async def initial_lookup(*args, **kwargs):
            if controller.transport._hello is not None and app._instance.session is not None:
                raise TimeoutError()
            controller.transport._hello = hello
            app._instance.session = session
            return {"application": key, "session": session, "surfaces": [{"kind": "window"}]}, None

        monkeypatch.setattr(controller.port, "connect", handshake)
        monkeypatch.setattr("computer_use.interaction.application_reopen.resolve", initial_lookup)

    @asynccontextmanager
    async def opened(target, remaining, *, intent):
        assert target == ApplicationBinding(session, key) and intent == Intent("reopen")
        yield OperationLease("op", target, lambda: 2000)

    monkeypatch.setattr(controller.port.calls, "operation", opened)
    monkeypatch.setattr(controller.reader.directory, "scoped_surfaces", AsyncMock(side_effect=TimeoutError()))
    deliver = AsyncMock(return_value={
        "dispatch": "dispatched" if dispatched else "notDispatched",
        "impact": decode_native_impact({
            "coverage": "complete", "foregroundChanged": "no", "clipboardRestoration": "notUsed",
            "effects": [{
                "stage": "input", "device": "application", "transport": "windowServer",
                "mechanism": "ShowWindowAsync", "state": "invoked",
            }] if dispatched else [],
        }),
    })
    monkeypatch.setattr(controller.port, "reopen_application", deliver)
    result = app.reopen()
    deliver.assert_awaited_once_with("op", ApplicationBinding(session, key), 2000)
    assert result.status == ("dispatched" if dispatched else "verified")
    assert result.observation_error.code == "observation_failed"
    assert result.impact.global_input_allowed is False
    if dispatched:
        (attempt,) = result.impact.attempts
        assert attempt.dispatch == "dispatched"
        assert attempt.actual.effects[0].mechanism == "ShowWindowAsync"
        assert attempt.actual.foreground_changed == "no"
    else:
        assert result.impact.attempts == ()
        assert result.impact.decisions[0].reason == "alreadyOpen"
