# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run the public isolated SDK against a protocol peer without sending OS events."""

import asyncio
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use.protocol.execution import decode_begin


def begin_request(kind, params):
    return {
        "mode": "write",
        "target": {"session": "B", "global": True},
        "intent": {"kind": kind, "parameters": params, "globalInput": True},
    }


def gui_target():
    return {
        "session": "B",
        "instance": "app",
        "rootWindow": "window",
        "surface": "surface",
        "node": "field",
        "capture": None,
    }


@pytest.mark.parametrize(
    "kind,params",
    [
        ("replace", {"text": "updated"}),
        ("focus", {}),
        ("openMenu", {}),
        ("action", {"action": "AXPress"}),
    ],
)
def test_object_intent_on_global_channel_requires_original_isolated_binding(kind, params):
    with pytest.raises(ValueError):
        decode_begin(begin_request(kind, params))
    request = begin_request(kind, {**params, "isolatedTarget": {"target": gui_target(), "scope": "element"}})
    with pytest.raises(ValueError):
        decode_begin(request)
    assert decode_begin(request, isolated_desktop=True) == request


@pytest.mark.parametrize("update", [{"session": "A"}, {"surface": None}, {"node": None}])
def test_malformed_isolated_element_click_cannot_authorize_global_input(update):
    request = begin_request("click", {"isolatedTarget": {"target": {**gui_target(), **update}, "scope": "element"}})
    with pytest.raises(ValueError):
        decode_begin(request, isolated_desktop=True)


@pytest.mark.parametrize(
    "scope,kind,updates",
    [
        ("element", "click", {"rootWindow": None}),  # Menu item outside the window tree.
        ("window", "key", {"node": None}),
        ("container", "key", {}),
        ("closeControl", "click", {}),
        ("application", "key", {"rootWindow": None, "node": None}),
    ],
)
def test_only_isolated_peer_accepts_bound_foreground_scopes(scope, kind, updates):
    locator = {"target": {**gui_target(), **updates}, "scope": scope}
    request = begin_request(kind, {"isolatedTarget": locator})
    with pytest.raises(ValueError):
        decode_begin(request)
    assert decode_begin(request, isolated_desktop=True) == request


@pytest.mark.parametrize(
    "scope,kind,updates",
    [
        ("window", "key", {"rootWindow": None}),
        ("container", "key", {"node": None}),
        ("container", "replace", {}),
        ("closeControl", "click", {"rootWindow": None}),
        ("closeControl", "key", {}),
        ("application", "key", {"node": None}),
        ("application", "key", {"rootWindow": None}),
        ("application", "insert", {"rootWindow": None, "node": None}),
        ("desktop", "key", {}),
    ],
)
def test_isolated_scopes_require_their_own_binding(scope, kind, updates):
    request = begin_request(kind, {"isolatedTarget": {"target": {**gui_target(), **updates}, "scope": scope}})
    with pytest.raises(ValueError):
        decode_begin(request, isolated_desktop=True)


def test_close_command_keeps_the_original_unmodified_click():
    locator = {"target": gui_target(), "scope": "closeControl"}
    with pytest.raises(ValueError):
        decode_begin(begin_request("click", {"isolatedTarget": locator, "button": "right"}), isolated_desktop=True)


@pytest.fixture
def isolated_peer(tmp_path, monkeypatch):
    from computer_use.native import isolated_endpoint, isolated_screen_sharing

    monkeypatch.setattr(isolated_endpoint, "current_login", lambda uid: 55)
    log = tmp_path / "wire.jsonl"
    script = Path(__file__).resolve().parents[1] / "fixtures/global_input_driver.py"
    monkeypatch.setattr(isolated_screen_sharing, "ensure", AsyncMock(return_value=None))
    monkeypatch.setattr(isolated_screen_sharing, "stop", AsyncMock())

    def attach(proof, fault_file=None):
        async def driver_for(account, deadline):
            assert account == "test-agent"
            return {
                "command": sys.executable,
                "args": [str(script), str(log), "--isolated", json.dumps(proof)]
                + ([str(fault_file)] if fault_file else []),
                "isolatedUID": 502, "isolatedSession": 55,
            }

        monkeypatch.setattr(isolated_endpoint, "driver_for", driver_for)

    def requests():
        return [json.loads(line) for line in log.read_text().splitlines()]

    return attach, requests


@pytest.mark.parametrize("proof", [None, {"uid": 501, "securitySession": 55}, {"uid": 502, "securitySession": 44}])
def test_start_rejects_shared_or_wrong_user_driver_before_first_ui_request(isolated_peer, proof):
    from computer_use import AgentComputer, ComputerUseError

    attach, requests = isolated_peer
    attach(proof)
    with AgentComputer("test-agent") as desktop:
        with pytest.raises(ComputerUseError):
            desktop.start()
        with pytest.raises(ComputerUseError, match="start"):
            desktop.press_key("Return")
    assert [method for method, _ in requests()] == ["hello"]


def test_shared_connection_rejects_an_isolated_hello_before_ui(isolated_peer):
    from computer_use.errors import ComputerUseError
    from computer_use.native import isolated_endpoint
    from computer_use.native.connection import Connection

    attach, requests = isolated_peer
    attach({"uid": 502, "securitySession": 55})
    driver = asyncio.run(isolated_endpoint.driver_for("test-agent", 1))
    driver.pop("isolatedUID")

    async def exercise():
        connection = Connection(lambda: None, driver=driver)
        try:
            with pytest.raises(ComputerUseError, match="shared desktop"):
                await connection.connect()
        finally:
            connection.close()
            await connection.wait_closed()

    asyncio.run(exercise())
    assert [method for method, _ in requests()] == ["hello"]


def test_closing_one_sdk_leaves_another_bound_driver_and_element_usable(isolated_peer):
    from computer_use import AgentComputer

    attach, requests = isolated_peer
    attach({"uid": 502, "securitySession": 55})
    with AgentComputer("test-agent") as first, AgentComputer("test-agent") as second:
        first.start()
        second.start()
        app = second.app("Stage Zero Fixture")
        app.read()
        field = app.element("Fixture field")
        assert first.press_key("Return").status == "dispatched"
        first.close()
        assert field.click().status == "dispatched"
        assert second.app("Stage Zero Fixture") is app
    assert [method for method, _ in requests()].count("hello") == 2


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS direct executable launch")
def test_shared_global_input_uses_own_driver_without_inherited_b_settings(tmp_path, monkeypatch):
    from computer_use import Computer
    from computer_use.native import connection, isolated_endpoint

    journal = tmp_path / "shared.jsonl"
    script = Path(__file__).resolve().parents[1] / "fixtures" / "global_input_driver.py"
    spec = {"command": sys.executable, "args": [str(script), str(journal), "--isolated", "null"]}
    monkeypatch.setattr(connection, "native_driver", lambda: spec)
    private = isolated_endpoint.isolated_desktop_environment(98)
    for key, value in private.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("CUA_TEST_INHERIT", "visible")
    spawn = asyncio.create_subprocess_exec

    async def launch(*args, **options):
        assert not private.keys() & options["env"].keys()
        assert options["env"]["CUA_TEST_INHERIT"] == "visible"
        return await spawn(*args, **options)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
    with Computer() as a:
        a.press_key("Return")
    writes = [params for method, params in map(json.loads, journal.read_text().splitlines()) if method == "execute"]
    assert [write["command"]["kind"] for write in writes] == ["global_input"]


def test_start_checks_grant_again_after_async_hello(isolated_peer, monkeypatch):
    from computer_use import AgentComputer, ComputerUseError
    from computer_use.native import isolated_screen_sharing

    attach, requests = isolated_peer
    attach({"uid": 502, "securitySession": 55})
    monkeypatch.setattr(isolated_screen_sharing, "ensure", AsyncMock(return_value=Mock()))
    checks = iter((None, RuntimeError("grant expired during hello")))

    def verify(*_):
        failure = next(checks)
        if failure:
            raise failure

    async def wait_for_loss(*_):
        await asyncio.Future()

    monkeypatch.setattr(isolated_screen_sharing, "verify", verify)
    monkeypatch.setattr(isolated_screen_sharing, "wait_lost", wait_for_loss)
    with AgentComputer("test-agent") as b, pytest.raises(ComputerUseError, match="expired during hello") as error:
        b.start()
    assert (error.value.effect, error.value.desktop) == ("none", "agent_computer")
    assert [method for method, _ in requests()] == ["hello"]


@pytest.mark.parametrize("managed", [False, True], ids=["manual", "automatic"])
@pytest.mark.parametrize("fault", ["revoke", "partial"])
def test_start_replaces_only_a_revoked_native_endpoint(isolated_peer, tmp_path, monkeypatch, managed, fault):
    from computer_use import AgentComputer, Computer, ComputerUseError
    from computer_use.native import isolated_screen_sharing

    attach, requests = isolated_peer
    fault_file = tmp_path / "fault"
    attach({"uid": 502, "securitySession": 55}, fault_file)
    if managed:
        async def wait_lost(*_):
            await asyncio.Future()

        monkeypatch.setattr(isolated_screen_sharing, "ensure", AsyncMock(return_value=Mock()))
        monkeypatch.setattr(isolated_screen_sharing, "is_current", lambda *_: True)
        monkeypatch.setattr(isolated_screen_sharing, "verify", lambda *_: None)
        monkeypatch.setattr(isolated_screen_sharing, "wait_lost", wait_lost)
    with Computer() as a, AgentComputer("test-agent") as b:
        shared = a.app("Stage Zero Fixture")
        b.start()
        old = b.app("Stage Zero Fixture")
        old.read()
        field = old.element("Fixture field")

        fault_file.write_text("unavailable")
        with pytest.raises(ComputerUseError) as transient:
            b.press_key("Return")
        assert (transient.value.code, transient.value.effect) == ("desktop_unavailable", "none")
        fault_file.unlink()
        b.start()
        assert b.app("Stage Zero Fixture") is old
        assert field.click().status == "dispatched"

        fault_file.write_text(fault)
        with pytest.raises(ComputerUseError) as interrupted:
            b.press_key("Return")
        assert interrupted.value.effect == ("partial" if fault == "partial" else "none")
        assert interrupted.value.code == "desktop_unavailable"
        if fault == "partial":
            assert interrupted.value.impact["attempts"][0]["actual"]["effects"][0]["transport"] == "sessionEvent"
            assert requests()[-1][0] == "finish"
        fault_file.unlink()
        b.start()
        assert b.app("Stage Zero Fixture") is not old
        with pytest.raises(RuntimeError, match="closed"):
            old.read()
        with pytest.raises(RuntimeError, match="closed"):
            field.click()
        assert a.app("Stage Zero Fixture") is shared
        assert b.press_key("Return").status == "dispatched"
        methods = [method for method, _ in requests()]
        assert methods.count("hello") == 2
        assert methods.count("execute") == (3 if fault == "partial" else 2)
        assert isolated_screen_sharing.ensure.await_count == 2


def test_explicit_restart_waits_for_revoked_writes_terminal_receipt(isolated_peer, tmp_path, monkeypatch):
    from computer_use import AgentComputer, ComputerUseError
    from computer_use.native.connection import Connection

    attach, requests = isolated_peer
    fault_file = tmp_path / "fault"
    attach({"uid": 502, "securitySession": 55}, fault_file)
    finishing, restarting, release = threading.Event(), threading.Event(), threading.Event()
    request, retire = Connection.request, AgentComputer._retire

    async def hold_finish(self, method, *args, **kwargs):
        if method == "finish" and self.isolated_revoked:
            finishing.set()
            assert await asyncio.to_thread(release.wait, 5)
        return await request(self, method, *args, **kwargs)

    async def observe_restart(self, **kwargs):
        restarting.set()
        return await retire(self, **kwargs)

    monkeypatch.setattr(Connection, "request", hold_finish)
    monkeypatch.setattr(AgentComputer, "_retire", observe_restart)
    with AgentComputer("test-agent") as b, ThreadPoolExecutor(2) as callers:
        b.start()
        fault_file.write_text("partial")
        writing = callers.submit(b.press_key, "Return")
        try:
            assert finishing.wait(5)
            attaching = callers.submit(b.start)
            assert restarting.wait(5)
        finally:
            release.set()
        with pytest.raises(ComputerUseError) as interrupted:
            writing.result(timeout=5)
        assert (interrupted.value.effect, interrupted.value.code) == ("partial", "desktop_unavailable")
        attaching.result(timeout=5)
        assert [method for method, _ in requests()] == ["hello", "begin", "execute", "finish", "hello"]


def test_public_click_and_keyboard_use_one_bound_foreground_command_per_call(isolated_peer):
    from computer_use import AgentComputer

    attach, requests = isolated_peer
    attach({"uid": 502, "securitySession": 55})
    with AgentComputer("test-agent") as desktop:
        desktop.start()
        app = desktop.app("Stage Zero Fixture")
        app.read()
        field = app.element("Fixture field")
        click = field.click()
        replaced = field.type_text("known text", replace=True)
        (window,) = desktop.list_windows(app_name="Stage Zero Fixture").windows
        window_key = app.press_key("Return", window=window.window_ref)
        key = desktop.press_key("Return")
        for result in (click, replaced, window_key, key):
            assert result.status == "dispatched"
            assert result.impact.attempts[0].actual.effects[0].transport == "sessionEvent"
    messages = requests()
    writes = [p for method, p in messages if method == "begin" and p["mode"] == "write"]
    assert [w["intent"]["kind"] for w in writes] == ["click", "replace", "key", "key"]
    for write in writes:
        assert write["target"].get("global") is True
        assert write["intent"]["globalInput"] is True
    for write in writes[:2]:
        locator = write["intent"]["parameters"]["isolatedTarget"]
        assert locator["scope"] == "element"
        assert locator["target"]["node"] == "button-node"
        assert locator["target"]["session"] == write["target"]["session"]
    window_locator = writes[2]["intent"]["parameters"]["isolatedTarget"]
    assert window_locator["scope"] == "window"
    assert window_locator["target"]["rootWindow"] == "window:fixture"
    assert "isolatedTarget" not in writes[3]["intent"]["parameters"]
    commands = [p["command"]["kind"] for method, p in messages if method == "execute"]
    assert commands == ["global_input"] * 4
