# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One cleanup owner per SDK driver, retained by the existing MCP supervisor."""

import asyncio
import os
import subprocess
import sys
import threading
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use import windows_guard
from computer_use.native import connection
from computer_use_mcp.windows_input import GuardClient, WorkerGuards

KEY = "COMPUTER_USE_WINDOWS_INPUT_GUARD"


@pytest.mark.anyio
@pytest.mark.parametrize("already_exited", [True, False])
async def test_missing_windows_exit_notification_retires_only_the_original_child(monkeypatch, already_exited):
    # POWER, CPython 3.11.15: all three pipes at EOF and the actual handle
    # signalled exit 0, but Process.wait() and returncode remained pending.
    monkeypatch.setattr(connection, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(connection, "driverTerminationGraceMs", 10)
    monkeypatch.setattr(connection.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    monkeypatch.setattr(connection, "startup_provenance", lambda command: {})
    child = Mock(returncode=None, pid=1337, wait=asyncio.Event().wait)
    process = child
    process.poll.side_effect = lambda: 0 if already_exited or child.kill.called else None
    child.stdout.read = child.stderr.read = asyncio.Event().wait
    driver = connection.Connection(lambda: None, {"command": __file__})
    monkeypatch.setattr(connection, "start_windows_driver", AsyncMock(return_value=child))
    monkeypatch.setattr(
        connection.asyncio, "create_subprocess_exec",
        AsyncMock(side_effect=AssertionError("the IOCP process watcher can strand event loop shutdown")),
    )
    released = []

    def track(child, *args):
        task = driver._track(driver._watch(child))
        task.add_done_callback(lambda _: released.append(process.poll()))
        return task

    monkeypatch.setattr(driver, "_track_child", track)
    await driver._connect()
    driver.close()
    try:
        await asyncio.wait_for(driver.wait_closed(), 0.5)
        assert released == [0]
        assert child.kill.call_count == int(not already_exited)
        child.close_pipes.assert_called_once()
        assert not driver._readers
    finally:
        for task in (*driver._readers, driver._retiring):
            if task:
                task.cancel()


@pytest.mark.anyio
async def test_driver_reconnect_and_worker_death_each_close_only_their_own_guard(monkeypatch):
    live = set()
    offered = []
    previous = os.environ.get(KEY)

    @contextmanager
    def guard():
        endpoint = f"{1 + len(offered)}:" + "b" * 32
        live.add(endpoint)
        offered.append(endpoint)
        try:
            yield {KEY: endpoint, "PRIVATE": "do not forward"}
        finally:
            live.remove(endpoint)

    monkeypatch.setattr(windows_guard, "windows_input_guard", guard)
    supervisor = WorkerGuards()
    client = GuardClient(lambda request: supervisor.handle(request, client.receive))
    env1, env2 = {}, {}
    with windows_guard._supervised_drivers(client.reserve):
        finish = await windows_guard._prepare_driver(env1)
        assert live == {env1[KEY]} and len(env1) == 1
        endpoint = {KEY: "already-owned"}
        assert await windows_guard._prepare_driver(endpoint) is None and endpoint[KEY] == "already-owned"
        # A new native connection can coexist with a retiring one.
        await windows_guard._prepare_driver(env2)
        assert live == {env1[KEY], env2[KEY]} and len(live) == 2
        finish()
        for _ in range(100):
            if len(live) == 1:
                break
            await asyncio.sleep(0.005)
        assert live == {env2[KEY]}
        # A dying child cannot send a final release.
        await supervisor.close()
    assert not live and len(offered) == 2 and os.environ.get(KEY) == previous
    assert await windows_guard._prepare_driver({}) is None


@pytest.mark.anyio
async def test_guard_startup_failure_is_local_to_directed_input(monkeypatch):
    @contextmanager
    def unavailable():
        raise OSError("private")
        yield

    monkeypatch.setattr(windows_guard, "windows_input_guard", unavailable)
    supervisor = WorkerGuards()
    client = GuardClient(lambda request: supervisor.handle(request, client.receive))
    env = {}
    with windows_guard._supervised_drivers(client.reserve):
        reservation = await windows_guard._prepare_driver(env)
    assert env == {KEY: "pending"}
    reservation()
    await supervisor.close()


@pytest.mark.anyio
async def test_lost_guard_reply_retires_its_owner():
    sent = []
    client = GuardClient(sent.append)
    pending = asyncio.create_task(client.reserve())
    await asyncio.sleep(0)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending
    assert sent == [{"reserveInputGuard": 1}, {"releaseInputGuard": 1}]
    client.receive({"inputGuard": 1, "endpoint": "1:" + "c" * 32})
    assert not client.pending


@pytest.mark.anyio
@pytest.mark.parametrize("fails", [False, True])
async def test_supervised_driver_releases_on_exit_or_failed_launch(monkeypatch, fails):
    sent = []
    endpoint = "19:" + "c" * 32

    def send(message):
        sent.append(message)
        if "reserveInputGuard" in message:
            client.receive({"inputGuard": message["reserveInputGuard"], "endpoint": endpoint})

    client = GuardClient(send)
    monkeypatch.delenv(KEY, raising=False)
    monkeypatch.setattr(connection, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(connection, "native_driver", lambda: {"command": __file__})
    monkeypatch.setattr(connection, "startup_provenance", lambda command: {})
    monkeypatch.setattr(connection.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    spawn = AsyncMock(side_effect=OSError("launch") if fails else None)
    monkeypatch.setattr(connection, "start_windows_driver", spawn)
    driver = connection.Connection(lambda: None)
    exited = asyncio.get_running_loop().create_future()
    monkeypatch.setattr(driver, "_track_child", lambda child, command, origin: exited)
    with windows_guard._supervised_drivers(client.reserve):
        if fails:
            with pytest.raises(OSError, match="launch"):
                await driver._connect()
        else:
            await driver._connect()
            assert sent == [{"reserveInputGuard": 1}]
            exited.set_result(None)
            await asyncio.sleep(0)
    assert spawn.await_args.kwargs["env"][KEY] == endpoint
    assert sent == [{"reserveInputGuard": 1}, {"releaseInputGuard": 1}]
    assert KEY not in os.environ


@pytest.mark.anyio
@pytest.mark.parametrize("legacy, disconnected", [(False, False), (False, True), (True, False)])
async def test_slow_guard_allows_reads_and_only_binds_its_own_live_driver(monkeypatch, legacy, disconnected):
    sent = []
    client = GuardClient(sent.append)
    monkeypatch.delenv(KEY, raising=False)
    monkeypatch.setattr(connection, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(connection, "native_driver", lambda: {"command": __file__})
    monkeypatch.setattr(connection, "startup_provenance", lambda command: {})
    driver = connection.Connection(lambda: None)
    monkeypatch.setattr(connection.subprocess, "CREATE_NO_WINDOW", 0, raising=False)
    launch = AsyncMock(return_value=Mock())
    monkeypatch.setattr(connection, "start_windows_driver", launch)
    exited = asyncio.get_running_loop().create_future()
    monkeypatch.setattr(driver, "_track_child", lambda child, command, origin: exited)
    writes = []
    monkeypatch.setattr(driver, "_write", writes.append)
    with windows_guard._supervised_drivers(client.reserve):
        await asyncio.wait_for(driver._connect(connection._now() + 20), 0.3)
        assert launch.await_args.kwargs["env"][KEY] == "pending"
    driver._hello = {"session": "original", "capabilities": [] if legacy else ["nativeDeferredInputGuardV1"]}
    assert (await driver.request(None, {}, {"timeoutMs": 50}))["session"] == "original"
    if disconnected:
        driver._child = Mock()
    endpoint = "37:" + "c" * 32
    client.receive({"inputGuard": 1, "endpoint": endpoint})
    for _ in range(5):
        await asyncio.sleep(0)
    assert writes == ([] if legacy or disconnected else [
        {"version": driver.protocol_version, "session": "original", "inputGuard": endpoint}
    ])
    exited.set_result(None)
    await asyncio.sleep(0)
    assert sent == [{"reserveInputGuard": 1}, {"releaseInputGuard": 1}]
    assert not client.pending


@pytest.mark.skipif(sys.platform != "win32", reason="Windows overlapped pipes and process handles")
@pytest.mark.anyio
async def test_windows_close_keeps_exit_wait_and_pipe_reads_independent(monkeypatch):
    monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(side_effect=AssertionError("unexpected waiter")))
    child = await connection.start_windows_driver(
        sys.executable,
        "-I",
        "-c",
        "import sys; data=sys.stdin.buffer.read(); sys.stdout.buffer.write(data); sys.stderr.write('diagnostic')",
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    # Timing out one caller cannot cancel the underlying process handle.
    try:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(child.wait(), 0.01)
        data = b"driver frame\n" * 50000
        child.stdin.write(data)
        child.stdin.close()
        output, diagnostic, code = await asyncio.wait_for(
            asyncio.gather(child.stdout.read(), child.stderr.read(), child.wait()), 10,
        )
        assert (output, diagnostic, code, child.poll()) == (data, b"diagnostic", 0, 0)
        assert await child.wait() == 0
    finally:
        if child.poll() is None:
            child.kill()
        child.close_pipes()


@pytest.mark.anyio
async def test_failed_guard_can_retry_before_first_binding_and_only_once():
    endpoint = "123:" + "a" * 32
    releases, bound = [], []
    reserve = AsyncMock(side_effect=[(None, None), (endpoint, lambda: releases.append(1))])
    with windows_guard._supervised_drivers(reserve):
        reservation = await windows_guard._prepare_driver({})
    reservation.bind(bound.append, retry=False)
    assert reserve.await_count == 1 and not bound
    for _ in range(3):
        reservation.bind(bound.append, retry=True)
        await asyncio.sleep(0)
    assert reserve.await_count == 2 and bound == [endpoint]
    reservation()
    reservation()
    assert releases == [1]


@pytest.mark.anyio
async def test_late_guard_handshake_closes_even_if_supervisor_task_is_cancelled(monkeypatch):
    starting, resume, closed = threading.Event(), threading.Event(), threading.Event()
    replies = []

    @contextmanager
    def guard():
        starting.set()
        assert resume.wait(3)
        try:
            yield {KEY: "5:" + "a" * 32}
        finally:
            closed.set()

    monkeypatch.setattr(windows_guard, "windows_input_guard", guard)
    supervisor = WorkerGuards()
    supervisor.handle({"reserveInputGuard": 1}, replies.append)
    task = supervisor._active[1][1]
    try:
        assert await asyncio.to_thread(starting.wait, 3)
        task.cancel()
        await asyncio.sleep(0)
    finally:
        resume.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert closed.is_set() and not replies and not supervisor._active
    await supervisor.close()


@pytest.mark.anyio
@pytest.mark.parametrize("error", [RuntimeError("private cleanup detail"), subprocess.TimeoutExpired("private", 1)])
async def test_guard_cleanup_failure_is_reported_after_early_release(monkeypatch, error):
    @contextmanager
    def guard():
        yield {KEY: "7:" + "a" * 32}
        raise error

    monkeypatch.setattr(windows_guard, "windows_input_guard", guard)
    supervisor = WorkerGuards()
    client = GuardClient(lambda request: supervisor.handle(request, client.receive))
    _, release = await client.reserve()
    release()
    with pytest.raises(RuntimeError, match="cleanup could not be confirmed") as exc:
        await supervisor.close()
    assert "private" not in str(exc.value)
    assert not supervisor._active
