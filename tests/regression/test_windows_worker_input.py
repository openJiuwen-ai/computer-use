# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One cleanup owner per SDK driver, retained by the existing MCP supervisor."""

import asyncio
import os
import subprocess
import threading
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import ComputerUseError, windows_guard
from computer_use.native import connection
from computer_use_mcp.windows_input import GuardClient, WorkerGuards

KEY = "COMPUTER_USE_WINDOWS_INPUT_GUARD"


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
        await windows_guard._prepare_driver(env)
    assert env == {KEY: "unavailable"}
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
    monkeypatch.setattr(connection.asyncio, "create_subprocess_exec", spawn)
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
async def test_guard_wait_shares_the_original_native_connection_deadline(monkeypatch):
    sent = []
    client = GuardClient(sent.append)
    monkeypatch.delenv(KEY, raising=False)
    monkeypatch.setattr(connection, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(connection, "native_driver", lambda: {"command": __file__})
    monkeypatch.setattr(connection, "startup_provenance", lambda command: {})
    driver = connection.Connection(lambda: None)
    with (
        windows_guard._supervised_drivers(client.reserve),
        pytest.raises(ComputerUseError, match="budget exhausted"),
    ):
        await asyncio.wait_for(driver._connect(connection._now() + 20), 0.6)
    assert driver._child is None and not client.pending
    assert sent == [{"reserveInputGuard": 1}, {"releaseInputGuard": 1}]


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
