# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A completed read may lose its driver before the caller resumes from finish."""

import asyncio
from contextlib import nullcontext
from unittest.mock import AsyncMock

import pytest
from compat_application_fixtures import ref, setup, surface
from compat_read_fixtures import snapshot
from computer_use import ComputerUseError
from computer_use.interaction.read.accessibility.frame import NativeReadCapture
from computer_use.native.contracts import Binding, Cleanup, OpenedOperation
from computer_use.session import events
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.results import result_receipt


@pytest.mark.parametrize("stage", ["desktop", "window", "postwrite", "batch"])
@pytest.mark.parametrize("session", ["session", None, "replacement", "reused"])
def test_late_finish_preserves_receipts_without_restoring_an_expired_view(native_read, monkeypatch, stage, session):
    controller, app = setup(surface("a"))
    connection, port = controller.transport, controller.port
    connection.retain_session = lambda _: nullcontext()
    directory = app._instance.directory
    controller.reader.directory.scoped_surfaces = AsyncMock(return_value=directory)
    emitted, receipts, finished = [], [], []
    monkeypatch.setattr(events, "_observation_handler", emitted.append)

    async def begin(target, timeout, **options):
        port.calls.check_begin("read", "read", target)
        return OpenedOperation(str(len(finished) + 1), target)

    async def finish(token):
        finished.append(token)
        # A final directory refresh can retire the session after the tree itself was read.
        if len(finished) == (2 if stage in ("postwrite", "batch") else 1) and session != "session":
            connection.session = "session" if session == "reused" else session
            connection.session_identity = (2, connection.session) if session else None
            controller.invalidate()
        return Cleanup.COMPLETE

    port.begin_read, port.finish = begin, finish
    port.connect = AsyncMock(return_value=Binding("session", None, None, None))
    port.directory = AsyncMock(return_value=directory)
    port.nodes = AsyncMock(side_effect=lambda _, target, *a, **k: NativeReadCapture(snapshot(target).capture))
    port.capture = AsyncMock(return_value={
        "binding": {"session": "session"}, "desktopRef": "pixels", "screenshot": None,
        "observed": {"id": "desktop", "startedAt": 1, "completedAt": 2},
        "observation": {"frontmost": None, "windows": [], "omittedWindows": 0},
    })
    if stage in ("desktop", "window"):
        with nullcontext() if session == "session" else pytest.raises(ComputerUseError, match="session"):
            if stage == "desktop":
                asyncio.run(controller.interfaces.read_desktop("image", False))
            else:
                app.read(window=ref(app, "a"))
        assert finished == ["1"]
        if stage == "window" and session != "session":
            assert not app._instance.refs
        if stage == "desktop" and session != "session":
            with pytest.raises(ComputerUseError):
                controller.desktop.observed("pixels")
    else:
        member = WindowIdentity.of(app._instance.members["a"])
        app._instance.refs["10"] = {
            "binding": Binding("session", member.instance, member.window, member.surface, "save"),
            "window_identity": member, "scope_kind": "window", "container": False,
        }
        controller.engine.execute = AsyncMock(return_value={"status": "dispatched", "target": "Save", "detail": "Sent."})
        with events.listen_to_actions(receipts.append), app.batch() if stage == "batch" else nullcontext() as batch:
            clicked = app.element(10).click()
        result = batch.last_result if batch else clicked
        assert finished == ["1", "2"]
        controller.engine.execute.assert_awaited_once()
        assert receipts == [result_receipt(clicked)] == [result_receipt(result)]
        if session == "session":
            assert result.observation_status == "available"
        else:
            assert result.observation is None and result.observation_status == "unavailable"
            assert result.observation_error["session_usable"] is False
    assert len([event for event in emitted if event["kind"] == "observed"]) == int(session == "session")
    assert not port.calls.busy and not port.calls.retired
