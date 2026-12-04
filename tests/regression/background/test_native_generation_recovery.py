# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise lost replies and driver replacement through actual stdio, without OS input."""

import asyncio
import sys

import pytest
from computer_use import Computer, ComputerUseError
from computer_use.native.connection import Connection
from computer_use.session import events

_DRIVER = """
import json, signal, sys, time
from pathlib import Path

mode, log_path = sys.argv[1:]
log = Path(log_path)
session = "replacement" if log.exists() else "original"
# Let the old resource owner finish its cleanup after EOF even on POSIX.
signal.signal(signal.SIGTERM, signal.SIG_IGN)
def record(event):
    with log.open("a") as stream:
        print(session, event, file=stream)

for line in sys.stdin:
    request = json.loads(line)
    if "cancel" in request:
        continue
    method, params = request["method"], request["params"]
    record(method)
    if mode == "disconnect" and method != "hello":
        break
    if mode == "lost-directory" and method == "inspect" and session == "original":
        break
    if method == "hello":
        result = dict(platform="macos", globalInputAllowed=True, maxTimeoutMs=30000,
                      capabilities=["cancel", "requestDedup", "nativeOperations", "nativeDirectory",
                                    "nativeGlobalInput", "nativeBackgroundApplicationReopen", "nativeObservationPreparation",
                                    "nativePostwriteForegroundReturn"])
    elif method == "begin":
        assert params["target"]["session"] == session
        writable = params["mode"] == "write"
        result = dict(operation="admitted", target=params["target"], remainingMs=1000)
    elif method == "inspect":
        assert params["query"]["kind"] == "applications"
        result = dict(kind="applications", session=session, platform="macos", stopReasons=[],
                      observed=dict(id="directory", startedAt=0, completedAt=1),
                      applications=[dict(id="application", displayName="Test App", isRunning=True,
                                         path=None, identifier=None)])
    elif method == "execute":
        assert writable and params["command"]["kind"] == "global_input"
        result = dict(target=params["command"]["target"], dispatch="dispatched", detail="Recorded once",
                      preparation=[], confirmation="notRequested", cleanup="complete", errorCode=None,
                      retryReason=None, context=None)
    elif method == "finish":
        result = dict(cleanup="unknown" if writable and session == "original" else "complete")
    else:
        raise AssertionError(method)
    print(json.dumps(dict(id=request["id"], version=request["version"], session=session, result=result)), flush=True)
if mode == "recovery" and session == "original":
    while not log.with_suffix(".release").exists():
        time.sleep(0.01)
record("exit")
"""


def driver(mode, path):
    return {"command": sys.executable, "args": ["-u", "-c", _DRIVER, mode, str(path)]}


_WINDOW = {"session": "original", "instance": "app", "rootWindow": "window", "surface": "surface",
           "node": None, "capture": None}
_GLOBAL = {"session": "original", "global": True}


@pytest.mark.parametrize(("method", "params", "effect", "scope_cleanup"), [
    ("inspect", {"operation": "read", "target": {}, "query": {"kind": "applications"}}, "none", None),
    ("inspect", {"operation": "read", "target": {}, "query": {"kind": "surfaces", "application": "app"}}, "none", None),
    ("reopenApplication", {"operation": "read"}, "possible", None),
    ("prepareObservation", {"operation": "read", "target": _WINDOW}, "possible", None),
    ("begin", {"target": _GLOBAL, "mode": "write", "intent": {
        "kind": "key", "parameters": {"key": "Return"}, "globalInput": True}}, "none", "unknown"),
    ("begin", {"target": _WINDOW, "mode": "read", "intent": {
        "kind": "read", "parameters": {"windowVisibility": True}}}, "possible", "unknown"),
    ("execute", {"operation": "write", "step": 1, "command": {
        "kind": "global_input", "primitiveId": "global", "target": _GLOBAL, "foreground": False}}, "possible", None),
    ("finish", {"operation": "write"}, "possible", "unknown"),
    ("finishForegroundReturn", {"operation": "write"}, "possible", "unknown"),
])
def test_lost_reply_preserves_this_requests_effect_boundary(tmp_path, method, params, effect, scope_cleanup):
    async def run():
        connection = Connection(lambda: None, driver("disconnect", tmp_path / "requests"))
        try:
            with pytest.raises(ComputerUseError) as failed:
                await connection.request(method, params)
            assert failed.value.code == ("execution_failed" if effect == "none" else "execution_unknown")
            assert (failed.value.effect, failed.value.scope_cleanup) == (effect, scope_cleanup)
        finally:
            connection.close()
            await connection.wait_closed()
        assert f"original {method}" in (tmp_path / "requests").read_text().splitlines()

    asyncio.run(run())


def test_independent_sdk_call_replaces_retired_generation_after_exit(tmp_path, monkeypatch):
    log = tmp_path / "requests"
    with Computer() as computer:
        computer._controller.transport.driver = driver("recovery", log)
        choice, = computer.list_apps()
        old_app = computer.app(choice.id)
        # Seed the same name-to-instance record that an observed window publishes.
        windows = computer._controller.interfaces.windows
        instance = windows.application("original", "application", choice.display_name)
        windows.remember_application_selector(choice.display_name, instance)
        old_named_app = computer.app(choice.display_name)
        with pytest.raises(ComputerUseError) as uncertain:
            computer.press_key("Return")
        assert uncertain.value.action_receipt.status == "dispatched"
        assert uncertain.value.scope_cleanup == "unknown"

        connection = computer._controller.transport
        try:
            with monkeypatch.context() as settings:
                settings.setitem(connection.driver, "timeoutMs", 30)
                with pytest.raises(ComputerUseError, match="previous driver is still stopping") as stopping:
                    computer.list_apps()
                assert stopping.value.effect == "none"
                assert "replacement hello" not in log.read_text()
        finally:
            log.with_suffix(".release").touch()
        replacement, = computer.list_apps()
        assert replacement.id != choice.id and replacement.display_name == choice.display_name
        assert computer.list_apps() == [replacement]
        assert computer.app(choice.display_name) is not old_named_app
        with pytest.raises(ComputerUseError) as stale:
            old_named_app.read()
        assert stale.value.code == "stale_target"
        with pytest.raises(ComputerUseError) as stale:
            old_app.read()
        assert stale.value.code == "stale_target"
        with pytest.raises(ComputerUseError) as stale:
            computer.app(choice.id)
        assert stale.value.code == "stale_target"
    requests = log.read_text().splitlines()
    assert requests.index("original exit") < requests.index("replacement hello")
    assert [entry for entry in requests if entry.endswith("execute")] == ["original execute"]
    assert requests.count("replacement begin") == requests.count("replacement inspect") == 2


def test_sdk_directory_disconnect_preserves_read_effect_through_uncertain_cleanup(tmp_path):
    with Computer() as computer:
        computer._controller.transport.driver = driver("lost-directory", tmp_path / "requests")
        with pytest.raises(ComputerUseError) as error:
            computer.list_apps()
        assert (error.value.effect, error.value.scope_cleanup) == ("none", "unknown")
        recovered, = computer.list_apps()
        assert recovered.display_name == "Test App"


def test_observation_listener_failure_during_retirement_preserves_receipt_and_releases_driver(tmp_path, monkeypatch):
    log = tmp_path / "requests"

    def listener(event):
        if event["kind"] == "invalidate":
            raise ValueError("Fixture listener is closed")

    with Computer() as computer:
        computer._controller.transport.driver = driver("listener", log)
        with monkeypatch.context() as settings:
            settings.setattr(events, "_observation_handler", listener)
            with pytest.raises(ComputerUseError) as error:
                computer.press_key("Return")
        assert error.value.action_receipt.status == "dispatched" and error.value.scope_cleanup == "unknown"
        assert computer.list_apps()[0].display_name == "Test App"
    requests = log.read_text().splitlines()
    assert requests.index("original exit") < requests.index("replacement hello")
