# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Replay the original running app's catalogue following an accepted reopen."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import App, ComputerUseError
from computer_use.client.factory import session_controller
from computer_use.interaction.read.model import AppObservation
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.native.contracts import ApplicationBinding, Intent
from computer_use.native.lifecycle import OperationLease
from computer_use.native.scopes import RunningApplication
from computer_use.protocol.directory import decode_directory
from computer_use.session.events import listen_to_actions
from computer_use.session.operations import current_operation_budget, operation_budget
from computer_use.session.state import AppState


@pytest.mark.parametrize("case", [
    "incomplete", "window-present", "budget", "ordinary", "already-open",
    "legacy-driver", "leaf-gap", "delayed-leaf-gap", "permanently-empty", "root-gap", "race", "race-closed",
    "post-read-failure", "cancelled", "passive-windowless",
])
def test_public_read_after_application_reopen(monkeypatch, case):
    session, application = "reopen-session", "original-running-instance"
    controller = session_controller(allow_global_input=False)
    capability = "nativeApplicationReopen" if case == "legacy-driver" else "nativeBackgroundApplicationReopen"
    monkeypatch.setattr(controller.transport, "_hello", {
        "session": session, "platform": "macos", "capabilities": [capability],
    })

    async def run(call):
        with operation_budget(3000):
            return await call()

    app = object.__new__(App)
    app._controller = controller
    app._executor = controller._executor = SimpleNamespace(run=lambda call: asyncio.run(run(call)))
    app._instance = controller.interfaces.windows.application(session, application, "Reopen Fixture")
    app._anchor, app._window_title = None, None
    controller.register(app, {"selector": application, "_nativeState": AppState(
        application, running=RunningApplication(application, "Reopen Fixture", session),
    )})

    def catalogue(version, *, surfaces=(), stop_reasons=(), root_discovery_complete=True):
        return decode_directory({
            "kind": "surfaces", "session": session, "platform": "macos", "application": application,
            "surfaces": list(surfaces), "stopReasons": list(stop_reasons),
            "observed": {"id": f"catalogue-{version}", "startedAt": version, "completedAt": version},
            "provider": {"status": "notRequested", "attribute": None, "writeStatus": None},
            "rootDiscoveryComplete": root_discovery_complete,
        })

    title = "New document from original reopen"
    window = {
        "window": "original-window", "surface": "original-surface", "instance": "original-window-life",
        "node": None, "title": title, "kind": "window", "parent": None, "parentState": "none",
        "modal": None, "nativeWindow": True, "accessibility": False,
    }
    reason = "Attached menu content unavailable" if case in {
        "delayed-leaf-gap", "permanently-empty",
    } else "AX surface catalogue failed; native windows remain available: Cannot Complete"
    initial = catalogue(
        1, surfaces=(window,) if case in {"ordinary", "already-open"} else (),
        root_discovery_complete=case != "root-gap",
        stop_reasons=("Attached menu content unavailable",) if case == "leaf-gap" else (),
    )
    first_after_reopen = catalogue(
        2,
        surfaces=(window,) if case in {"window-present", "leaf-gap", "race", "post-read-failure", "cancelled"} else (),
        stop_reasons=(reason,),
        root_discovery_complete=case in {"delayed-leaf-gap", "permanently-empty"},
    )
    later = [first_after_reopen] * 4 if case == "permanently-empty" else [catalogue(3, surfaces=(window,))]
    replies = iter((initial, first_after_reopen, *later))

    async def scoped_surfaces(*_args, **_kwargs):
        reply = next(replies)
        if case == "budget" and reply is first_after_reopen:
            budget = current_operation_budget()
            budget._clock = lambda: budget.started + 2.85
        return reply

    directories = AsyncMock(side_effect=scoped_surfaces)
    monkeypatch.setattr(controller.reader.directory, "scoped_surfaces", directories)

    async def read_window(selection, *, source_directory, **_kwargs):
        if case == "post-read-failure":
            raise TimeoutError("Application tree unavailable after reopen")
        if case == "cancelled":
            raise asyncio.CancelledError()
        assert selection.application == application
        assert selection.root.root_window == window["window"]
        return AppObservation(
            selection=selection, target=selection.root, applications=None, source_directory=source_directory,
            directory=source_directory, tree=None, image=None, document=DisplayDocument(()),
            refs={}, windows={}, gaps=(), scope_confirmed=True,
        )

    monkeypatch.setattr(controller.reader, "read", read_window)

    @asynccontextmanager
    async def open_write(target, remaining, *, intent):
        assert target == ApplicationBinding(session, application)
        assert intent == Intent("reopen")
        yield OperationLease("reopen-write", target, lambda: 2000)

    monkeypatch.setattr(controller.port.calls, "operation", open_write)
    target = {"session": session, "application": application}
    prepare = AsyncMock(return_value={
        "kind": "applicationReopen", "binding": target,
        "dispatch": "notDispatched" if case in {"race", "race-closed"} else "dispatched",
    })
    monkeypatch.setattr(controller.transport, "request", prepare)
    monkeypatch.setitem(controller.port._operations, "reopen-write", (controller.transport.session_identity, None))

    if case in {"legacy-driver", "root-gap"}:
        with pytest.raises(ComputerUseError) as refused:
            app.reopen()
        assert refused.value.code == ("unsupported_operation" if case == "legacy-driver" else "observation_incomplete")
        prepare.assert_not_awaited()
        return

    if case == "cancelled":
        receipts = []
        with pytest.raises(asyncio.CancelledError) as interrupted, listen_to_actions(receipts.append):
            app.reopen()
        assert interrupted.value.action_receipt["status"] == "dispatched"
        assert receipts == [interrupted.value.action_receipt]
        prepare.assert_awaited_once()
        return

    if case in {"ordinary", "passive-windowless"}:
        with pytest.warns(FutureWarning, match="background"):
            observation = app.read(view="tree", allow_foreground=True)
    else:
        result = app.reopen()
        observation = result.observation
        assert result.status == ("verified" if case in {"already-open", "race", "race-closed"} else "dispatched")

    if case in {"ordinary", "passive-windowless", "already-open"}:
        prepare.assert_not_awaited()
    else:
        prepare.assert_awaited_once_with(
            "reopenApplication", {"operation": "reopen-write"}, {"timeoutMs": 2000},
        )
    if case == "passive-windowless":
        assert "call app.reopen()" in observation.text
        directories.assert_awaited_once()
        return
    if case == "post-read-failure":
        assert result.observation is None and result.observation_status == "unavailable"
        assert "Application tree unavailable" in result.observation_error.detail
        return
    if case in {"budget", "permanently-empty", "race-closed"}:
        assert title not in observation.text
        assert "Directory partial" in observation.text
        assert reason in observation.text
        assert "call app.reopen()" not in observation.text
    else:
        assert title in observation.text
    expected_reads = {
        "ordinary": 1, "already-open": 1, "incomplete": 3, "delayed-leaf-gap": 3,
        "permanently-empty": 6,
    }.get(case, 2)
    assert [call.args for call in directories.await_args_list] == [(application,)] * expected_reads
