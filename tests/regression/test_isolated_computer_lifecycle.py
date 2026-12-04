# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise both computers in a single SDK host without dispatching user input."""

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use import AgentComputer, Computer, ComputerUseError
from computer_use.client.execution import SessionExecutor, execution_scope
from computer_use.native import isolated_endpoint, isolated_screen_sharing
from computer_use.native.connection import Connection


@pytest.fixture
def isolated_driver(monkeypatch):
    uid = 502
    hello = {
        "session": "B",
        "platform": "macos",
        "capabilities": ("nativeIsolatedDesktopV1",),
        "isolatedDesktop": {"uid": uid, "securitySession": 440},
    }
    monkeypatch.setattr(isolated_endpoint, "driver_for", AsyncMock(return_value={"command": "test-B", "isolatedUID": uid, "isolatedSession": 440}))
    monkeypatch.setattr(isolated_endpoint, "current_login", lambda uid: 440)
    monkeypatch.setattr(isolated_screen_sharing, "ensure", AsyncMock(return_value=None))
    monkeypatch.setattr(isolated_screen_sharing, "stop", AsyncMock())

    async def connect(connection, timeout_ms=30000):
        assert connection.driver["command"] == "test-B"
        connection._hello = hello
        return hello

    monkeypatch.setattr(Connection, "connect", connect)
    return hello


def test_b_start_stop_and_terminal_close_do_not_close_the_shared_computer(isolated_driver):
    async def scenario():
        executor = SessionExecutor(loop=asyncio.get_running_loop())

        def script():
            with execution_scope(executor), Computer() as a, AgentComputer("agent") as b:
                a_app = a.app("Editor")
                with pytest.raises(ComputerUseError, match="start"):
                    b.app("Editor")
                with ThreadPoolExecutor(2) as callers:
                    list(callers.map(lambda _: b.start(), range(2)))
                old = b.app("Editor")
                b.start()
                assert b.app("Editor") is old
                assert old is not a_app
                isolated_screen_sharing.ensure.assert_awaited_once_with("agent")
                b.stop()
                with pytest.raises(RuntimeError, match="closed"):
                    old.read()
                with pytest.raises(ComputerUseError, match="start"):
                    b.read()
                assert a.app("Editor") is a_app
                b.start()
                assert b.app("Editor") is not old
            isolated_screen_sharing.stop.assert_not_awaited()
            with pytest.raises(RuntimeError, match="closed"):
                b.start()

        try:
            await asyncio.to_thread(script)
        finally:
            await executor.aclose()

    asyncio.run(scenario())


def test_stop_waits_for_in_flight_b_call_cleanup(isolated_driver):
    with AgentComputer("agent") as b:
        b.start()
        entered = threading.Event()
        cleaned = threading.Event()

        async def pending_read(request):
            entered.set()
            try:
                await asyncio.Future()
            finally:
                cleaned.set()

        b._controller.run = pending_read
        with ThreadPoolExecutor(1) as callers:
            reading = callers.submit(b.read)
            assert entered.wait(2)
            b.stop()
            assert cleaned.is_set()
            with pytest.raises(asyncio.CancelledError):
                reading.result(timeout=2)


def test_explicit_start_replaces_expired_grant_before_the_watcher_wakes(isolated_driver, monkeypatch, tmp_path):
    first, second = Mock(), Mock()
    alive = {first, second}
    monkeypatch.setattr(isolated_screen_sharing, "is_current", lambda account, grant: grant in alive)
    ensure = AsyncMock(side_effect=[first, second])
    monkeypatch.setattr(isolated_screen_sharing, "ensure", ensure)
    with AgentComputer("agent") as b:
        b.start()
        old = b.app("Editor")
        b.start()
        assert b.app("Editor") is old
        alive.remove(first)
        b.start()
        assert b.app("Editor") is not old
        with pytest.raises(RuntimeError, match="closed"):
            old.read()
        assert ensure.await_count == 2


def test_expired_grant_stops_new_requests_even_before_monitor_wakes(monkeypatch):
    async def scenario():
        grant = ("agent", "first-grant")
        driver = {"command": "unused", "isolatedUID": 502, "isolatedGrant": grant}
        conn = Connection(lambda: None, driver=driver)
        failure = RuntimeError("virtual grant ended")
        monkeypatch.setattr(isolated_screen_sharing, "verify", Mock(side_effect=failure))
        # An existing driver still has to match the active virtual Screen Sharing grant.
        conn._child = object()
        with pytest.raises(RuntimeError, match="virtual grant ended"):
            await conn._connect()
        isolated_screen_sharing.verify.assert_called_once_with(*grant)

        child = conn._child
        retired = Mock()
        monkeypatch.setattr(conn, "close", retired)
        monkeypatch.setattr(isolated_screen_sharing, "wait_lost", AsyncMock(return_value=None))
        await conn._watch_isolated_grant(child)
        retired.assert_called_once()
        # A late monitor from an old driver cannot retire a successor.
        conn._child = object()
        await conn._watch_isolated_grant(child)
        retired.assert_called_once()

    asyncio.run(scenario())


def test_errors_before_binding_keep_their_original_type_and_desktop(monkeypatch):
    monkeypatch.setattr(isolated_screen_sharing, "ensure", AsyncMock(return_value=Mock()))
    monkeypatch.setattr(isolated_endpoint, "driver_for", AsyncMock(side_effect=ValueError("unknown account")))
    monkeypatch.setattr(isolated_screen_sharing, "stop", AsyncMock(side_effect=OSError("holder unavailable")))
    with AgentComputer("agent") as b, Computer() as a:
        with pytest.raises(ValueError, match="unknown account") as start:
            b.start()
        assert start.value.desktop == "agent_computer"
        with pytest.raises(OSError, match="holder unavailable") as stop:
            b.stop()
        assert stop.value.desktop == "agent_computer"
        with pytest.raises(ComputerUseError) as shared:
            a.click()
        assert shared.value.desktop == "computer"


def test_repeated_stop_cannot_disconnect_a_new_owner(isolated_driver, monkeypatch):
    grant = Mock()
    monkeypatch.setattr(isolated_screen_sharing, "verify", lambda *_: None)
    monkeypatch.setattr(isolated_screen_sharing, "ensure", AsyncMock(return_value=grant))
    with AgentComputer("agent") as b:
        b.start()
        b.stop()
        b.stop()
    isolated_screen_sharing.stop.assert_awaited_once_with("agent", grant)


def test_start_does_not_publish_a_driver_if_b_logged_out_during_hello(isolated_driver, monkeypatch):
    monkeypatch.setattr(isolated_endpoint, "current_login", lambda _: 441)
    with AgentComputer("agent") as b:
        with pytest.raises(ComputerUseError, match="login changed") as refused:
            b.start()
        assert refused.value.effect == "none"
        with pytest.raises(ComputerUseError, match="start"):
            b.app("Editor")
