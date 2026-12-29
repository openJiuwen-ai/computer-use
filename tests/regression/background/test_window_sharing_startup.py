# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
import json
import os
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.errors import ComputerUseError
from computer_use.native import connection, macos_app


@pytest.mark.skipif(os.name != "posix", reason="The macOS launcher uses Unix sockets and pipes.")
@pytest.mark.parametrize(("picker_windows", "capture_args"), [
    (None, []),
    ((), ["--capture-picker-only"]),
    (((7801, 30378), (6819, 32051)),
     ["--capture-picker-only", "--capture-picker-window", "7801:30378", "--capture-picker-window", "6819:32051"]),
])
def test_macos_launch_routes_picker_configuration_only_to_the_broker_child(
    monkeypatch, tmp_path, picker_windows, capture_args,
):
    output = tmp_path / "argv.json"
    command = "import json, pathlib, sys; pathlib.Path(sys.argv[1]).write_text(json.dumps(sys.argv[2:]))"

    def launch(_bundle, *, pointer):
        assert pointer is None
        return [sys.executable, "-c", command, str(output)]

    monkeypatch.setattr(macos_app, "_launch", launch)

    async def run():
        async with asyncio.timeout(5):
            with pytest.raises(RuntimeError, match="exited before connecting"):
                await macos_app.start_app(tmp_path / "Driver.app", lifetime_fd=-1, picker_windows=picker_windows)

    asyncio.run(run())
    argv = json.loads(output.read_text())
    assert argv[:3] == ["-W", "--args", "--connect-stdio"]
    assert argv[4:] == capture_args


def test_host_prepares_exact_windows_on_the_owning_connection():
    prepare = AsyncMock()
    computer = SimpleNamespace(
        _executor=SimpleNamespace(run=lambda operation: asyncio.run(operation())),
        _controller=SimpleNamespace(transport=SimpleNamespace(_prepare_picker=prepare)),
    )
    macos_app.prepare_window_sharing(computer, [(7801, 30378), (6819, 32051), (7801, 30378)], timeout=90)
    prepare.assert_awaited_once_with(((7801, 30378), (6819, 32051)), 90)
    for invalid in ([], [(True, 30378)], [(7801, 1)], [(1 << 32, 30378)], [(7801, 30378), (7801, 32051)]):
        with pytest.raises(ValueError):
            macos_app.prepare_window_sharing(computer, invalid)
    prepare.assert_awaited_once()


def test_reaping_picker_driver_delivers_its_trailing_stream_stop_receipt(monkeypatch):
    recorded = []
    monkeypatch.setattr(connection, "diagnostic", recorded.append)

    async def run():
        conn = connection.Connection(lambda: None)
        stderr = asyncio.StreamReader()
        child = SimpleNamespace(pid=123, returncode=None, stdin=SimpleNamespace(close=lambda: None), stderr=stderr)

        def output():
            stderr.feed_data(b'{"kind":"window_sharing_stopped","window":47}\n')
            stderr.feed_eof()

        async def wait():
            child.returncode = 0
            asyncio.get_running_loop().call_later(0.03, output)
            return 0

        child.wait = wait
        conn._child = child
        conn._child_uses_eof = True
        conn._picker_windows = ()
        reader = conn._stderr_reader = asyncio.create_task(conn._read_stderr(child, {}))
        try:
            conn.close()
            async with asyncio.timeout(2):
                await conn.wait_closed()
            assert recorded == [
                {"kind": "backend_diagnostic", "pid": 123, "value": {"kind": "window_sharing_stopped", "window": 47}}
            ]
        finally:
            await reader

    asyncio.run(run())


@pytest.mark.parametrize("reply", [
    {"status": "ready", "count": 1, "windows": [{"windowID": 7801, "pid": 30378}]},
    {"status": "ready", "count": 2, "windows": [{"windowID": 7801, "pid": 30378}]},
    {"status": "ready", "count": 1, "windows": [{"windowID": 7801, "pid": 30379}]},
    {"status": "ready", "count": 1, "windows": [{"windowID": 6819, "pid": 30378}]},
    {"status": "ready", "count": 1},
    {"status": "failed", "reason": "User cancelled the window picker."},
    None,
], ids=["ready", "wrong-count", "wrong-owner", "wrong-window", "missing-window-evidence", "cancelled", "timed-out"])
def test_explicit_picker_waits_for_current_driver_and_never_reopens_on_reconnect(monkeypatch, tmp_path, reply):
    driver = tmp_path / "Driver.app" / "Contents" / "MacOS" / "driver"
    driver.parent.mkdir(parents=True)
    driver.touch()
    monkeypatch.delenv("COMPUTER_USE_POINTER", raising=False)
    monkeypatch.setattr(connection.sys, "platform", "darwin")
    monkeypatch.setattr(connection, "native_driver", lambda: {"command": str(driver)})
    monkeypatch.setattr(connection, "startup_provenance", lambda _: {})

    class App:
        def __init__(self, pid):
            self.pid = pid
            self.returncode = None
            self.finished = asyncio.Event()
            self.stdout, self.stderr = asyncio.StreamReader(), asyncio.StreamReader()
            self.stdin = SimpleNamespace(close=self.close, write=self.write, is_closing=lambda: self.returncode is not None)

        def write(self, data):
            hello = json.loads(data)
            assert hello["method"] == "hello"
            response = {
                "version": hello["version"], "session": f"session-{self.pid}", "id": 0,
                "result": {
                    "platform": "macos", "globalInputAllowed": hello["params"]["globalInputAllowed"],
                    "maxTimeoutMs": 30000, "capabilities": ["cancel", "requestDedup", "nativeOperations"],
                },
            }
            self.stdout.feed_data((json.dumps(response) + "\n").encode())

        def close(self):
            self.returncode = 0
            self.finished.set()
            self.stdout.feed_eof()
            self.stderr.feed_eof()

        async def wait(self):
            await self.finished.wait()
            return self.returncode

        def pick(self, status):
            self.stderr.feed_data((json.dumps({"kind": "picker_setup", **status}) + "\n").encode())

    async def run():
        launched = asyncio.Event()
        apps, modes = [], []

        async def start(bundle, *, lifetime_fd, picker_windows, pointer):
            assert pointer is None
            assert bundle == driver.parents[2]
            modes.append(picker_windows)
            app = App(200 + len(apps))
            apps.append(app)
            launched.set()
            return app

        monkeypatch.setattr(macos_app, "start_app", start)
        conn = connection.Connection(lambda: None)
        targets = ((7801, 30378),)
        operation = asyncio.create_task(conn._prepare_picker(targets, 0.05 if reply is None else 1))
        try:
            async with asyncio.timeout(5):
                await launched.wait()
                old = App(199)
                old.pick({"status": "ready", "count": 1, "windows": [{"windowID": 7801, "pid": 30378}]})
                old.close()
                await conn._read_stderr(old, {})
                assert not operation.done()
                with pytest.raises(ComputerUseError, match="another system call"):
                    await conn.connect()
                if reply is not None:
                    apps[0].pick(reply)
                if reply is None:
                    with pytest.raises(TimeoutError):
                        await operation
                elif reply.get("count") == 1 and reply.get("windows") == [{"windowID": 7801, "pid": 30378}]:
                    await operation
                    assert conn._child is apps[0]
                    conn.close()
                else:
                    with pytest.raises(ComputerUseError, match=reply.get("reason", "did not confirm")):
                        await operation
                await conn.wait_closed()
                assert apps[0].returncode == 0
                # A fresh handshake on the same Connection carries the
                # restricted mode, but no longer carries picker targets.
                await conn.connect()
                assert modes == [targets, ()]
                with pytest.raises(ComputerUseError, match="fresh Computer"):
                    await conn._prepare_picker(targets, 1)
        finally:
            if not operation.done():
                operation.cancel()
            await asyncio.gather(operation, return_exceptions=True)
            if conn._child is not None:
                conn.close()
            await conn.wait_closed()

    asyncio.run(run())
