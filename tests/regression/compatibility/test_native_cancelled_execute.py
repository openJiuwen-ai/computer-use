# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A cancelled execute may return cleanup evidence over the still-open output pipe."""

import asyncio
import sys

import pytest
from computer_use.diagnostics import set_diagnostic_handler
from computer_use.native.connection import Connection

_DRIVER = r"""
import json, sys, time
from pathlib import Path

ready, mode = sys.argv[1:]
def send(id, **payload):
    print(json.dumps(dict(version=6, session="native", id=id, **payload)), flush=True)

hello = json.loads(sys.stdin.readline())
capabilities = ["cancel", "nativeOperations", "requestDedup", "nativeBoundContracts", "desktopCoordination"]
if mode != "old":
    capabilities.append("nativeCancelledExecuteReply")
send(hello["id"], result=dict(platform="macos", maxTimeoutMs=30000, globalInputAllowed=False,
                              capabilities=capabilities))
command = json.loads(sys.stdin.readline())
Path(ready).touch()
cancel = json.loads(sys.stdin.readline())
assert cancel == dict(version=6, session="native", cancel=command["id"])
assert sys.stdin.readline() == ""  # EOF interrupts a blocked main actor before the host waits.
if mode == "missing":
    time.sleep(10)
if mode == "truncated":
    print('{"version":', end="", flush=True)
else:
    send(command["id"], error=dict(code="cancelled", effect="none", target="request",
                                   detail="stopped before input", next="read"))
"""


@pytest.mark.parametrize("mode", ["reply", "missing", "truncated", "old"])
def test_cancel_native_input_drains_only_its_own_reply(tmp_path, monkeypatch, mode):
    monkeypatch.delenv("COMPUTER_USE_DEMO_FOREGROUND", raising=False)
    ready = tmp_path / "ready"
    events, invalidations = [], []
    driver = {"command": sys.executable, "args": ["-u", "-c", _DRIVER, str(ready), mode]}
    target = {
        "session": "native",
        "instance": "app",
        "rootWindow": "win",
        "surface": "win",
        "node": "button",
        "capture": None,
    }
    unit = {"kind": "native_action", "primitiveId": "action", "target": target, "foreground": False}

    async def check():
        connection = Connection(lambda: invalidations.append(True), driver, allow_global_input=False)
        set_diagnostic_handler(events.append)
        try:
            task = asyncio.create_task(connection.request("execute", {"operation": "op", "step": 1, "command": unit}))
            async with asyncio.timeout(3):
                while not ready.exists():
                    if task.done():
                        await task
                        pytest.fail("driver never started the request")
                    await asyncio.sleep(0.002)
            task.cancel("stop input")
            with pytest.raises(asyncio.CancelledError, match="stop input"):
                async with asyncio.timeout(2):
                    await task
            assert connection.session_identity is None
        finally:
            await connection.wait_closed()
            set_diagnostic_handler(None)
        assert len(invalidations) == 1

    asyncio.run(check())
    [end] = [event for event in events if event["kind"] == "command_end"]
    assert end["method"] == "execute"
    if mode == "reply":
        assert end["stage"] == "backend"
        assert end["failure"]["code"] == "cancelled" and end["failure"]["effect"] == "none"
    else:
        assert end["stage"] == "connection" and end["failure"]["effect"] == "possible"
    assert len([event for event in events if event["kind"] == "command_start"]) == 1
