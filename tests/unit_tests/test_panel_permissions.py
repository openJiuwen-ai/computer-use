# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local permissions belong to the panel, independently of the active model."""

import asyncio
import json
import subprocess
import sys
import threading
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from computer_use.paths import MACOS_PARENT_DRIVER
from computer_use_native_tools import native

from computer_use_agent.cli import live

pytestmark = pytest.mark.usefixtures("isolated_realtime")
_STATUS = {"accessibility": True, "screenCapture": False, "input": True}


def frame(**event):
    return json.dumps(event).encode() + b"\n"


@asynccontextmanager
async def ordinary(send):
    yield SimpleNamespace(busy=False, submit=Mock())


@pytest.mark.parametrize("normal", [ordinary, None], ids=["ordinary", "unconfigured_realtime"])
def test_local_permissions_and_explicit_guide_in_both_modes(normal, monkeypatch):
    probe = Mock(return_value={**_STATUS, "executable": "private-path"})
    monkeypatch.setattr(native, "read_permissions", probe)
    reports = asyncio.Queue()

    async def commands():
        initial = await reports.get()
        if normal is None:
            assert not initial["configured"]
        for action in ("check_permissions", "open_permission_guide"):
            request = str(uuid4()).upper()
            yield frame(action=action, request=request)
            result = await asyncio.wait_for(reports.get(), 1)
            assert result == {"type": "permissions", "request": request, **_STATUS}

    asyncio.run(live.serve(commands(), lambda line: reports.put_nowait(json.loads(line)), normal=normal))
    assert [call.kwargs["request"] for call in probe.call_args_list] == [False, True]
    assert all(0 < call.kwargs["timeout"] <= 10 for call in probe.call_args_list)


@pytest.mark.parametrize(
    ("changes", "pane"),
    [
        ({}, "Privacy_ScreenCapture"),
        ({"accessibility": False}, "Privacy_Accessibility"),
        ({"input": False, "screenCapture": True}, "Privacy_Accessibility"),
        ({"screenCapture": True}, None),
    ],
)
def test_parent_panel_opens_only_the_requested_missing_settings(monkeypatch, tmp_path, changes, pane):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "private")
    status = {**_STATUS, **changes}
    response = {**status, "executable": str(tmp_path / MACOS_PARENT_DRIVER)}
    monkeypatch.setattr(native, "read_permissions", Mock(return_value=response))
    launch = Mock()
    monkeypatch.setattr(subprocess, "run", launch)
    live._driver_permissions(False)
    launch.assert_not_called()
    result = live._driver_permissions(True)
    if pane:
        launch.assert_called_once()
        assert launch.call_args.args[0] == [
            "/usr/bin/open",
            "x-apple.systempreferences:com.apple.preference.security?" + pane,
        ]
        assert "DASHSCOPE_API_KEY" not in launch.call_args.kwargs["env"]
        assert launch.call_args.kwargs["check"] and 0 < launch.call_args.kwargs["timeout"] <= 4
    else:
        launch.assert_not_called()
    assert result == {**status, "parentDriver": True}
    launch.reset_mock()
    response["executable"] = "/tmp/Jiuwen CUA.app/Contents/MacOS/computer-use-driver"
    assert live._driver_permissions(True) == status
    launch.assert_not_called()


@pytest.mark.parametrize("status", [RuntimeError("private-info"), {"input": True}, {**_STATUS, "input": "no"}])
def test_driver_errors_are_not_denials_or_disclosable_diagnostics(monkeypatch, status):
    probe = Mock(side_effect=[status])
    monkeypatch.setattr(native, "read_permissions", probe)
    reports = asyncio.Queue()

    async def commands():
        await reports.get()
        request = str(uuid4())
        yield frame(action="check_permissions", request=request)
        result = await asyncio.wait_for(reports.get(), 1)
        assert result == {"type": "permissions", "request": request, "error": result["error"]}
        assert result["error"] and "private-info" not in result["error"]

    asyncio.run(live.serve(commands(), lambda line: reports.put_nowait(json.loads(line)), normal=ordinary))


def test_probe_does_not_block_stop_or_cross_model_commands(monkeypatch):
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "fixture")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "private-value")
    waiting = threading.Event()
    release = threading.Event()
    calls, reports = [], asyncio.Queue()

    def probe(*, request, timeout):
        calls.append(request)
        waiting.set()
        if not release.wait(2):
            raise TimeoutError
        return _STATUS

    monkeypatch.setattr(native, "read_permissions", probe)

    @asynccontextmanager
    async def normal(send):
        yield SimpleNamespace(busy=False, submit=calls.append)

    async def commands():
        await reports.get()
        request = str(uuid4())
        yield frame(action="check_permissions", request=request)
        try:
            assert await asyncio.to_thread(waiting.wait, 1)
            yield frame(type="stop")
            assert calls == [False, None]
            yield frame(action="switch_mode", mode="realtime", request="switch")
            mode = await asyncio.wait_for(reports.get(), 1)
            assert mode["mode"] == "realtime"
            assert reports.empty()
            yield frame(action="open_permission_guide", generation=mode["generation"], request=str(uuid4()))
        finally:
            release.set()
        status = await asyncio.wait_for(reports.get(), 1)
        assert status == {"type": "permissions", "request": request, **_STATUS}
        again = str(uuid4())
        yield frame(action="check_permissions", request=again)
        assert (await asyncio.wait_for(reports.get(), 1))["request"] == again

    asyncio.run(live.serve(commands(), lambda line: reports.put_nowait(json.loads(line)), normal=normal))
    assert calls == [False, None, False]


def test_malformed_or_model_scoped_commands_cannot_open_guide(monkeypatch):
    probe = Mock()
    monkeypatch.setattr(native, "read_permissions", probe)
    events = []

    async def commands():
        for change in ({"generation": None}, {"request": ""}, {"request": 1}, {"path": "/tmp/x"}, {"type": "text"}):
            yield frame(**{"action": "open_permission_guide", "request": str(uuid4()), **change})
        await asyncio.sleep(0)

    asyncio.run(live.serve(commands(), lambda line: events.append(json.loads(line)), normal=ordinary))
    probe.assert_not_called()
    assert [event["type"] for event in events] == ["status"]


def test_busy_check_rejects_more_work_and_panel_exit_discards_late_results(monkeypatch):
    entered, release = threading.Event(), threading.Event()
    events = []
    calls = []

    def probe(*, request, timeout):
        calls.append(request)
        entered.set()
        release.wait(2)
        return _STATUS

    monkeypatch.setattr(native, "read_permissions", probe)

    async def commands():
        yield frame(action="check_permissions", request=str(uuid4()))
        assert await asyncio.to_thread(entered.wait, 1)
        request = str(uuid4())
        yield frame(action="open_permission_guide", request=request)
        assert events[-1]["request"] == request and events[-1]["error"]

    async def run():
        try:
            await asyncio.wait_for(live.serve(commands(), lambda b: events.append(json.loads(b)), normal=ordinary), 1)
        finally:
            release.set()
        await asyncio.sleep(0)

    asyncio.run(run())
    assert calls == [False]
    assert [event["type"] for event in events] == ["status", "permissions"]
