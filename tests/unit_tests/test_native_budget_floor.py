# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Slow hosts: refuse a doomed native call and accept `visual` at desktop scope."""

import asyncio
import inspect
import runpy
import os
import subprocess
import sys

import pytest

from computer_use.client.computer import Computer
from computer_use.native import lifecycle as lifecycle_module


def _configured_lifecycle(monkeypatch, floor=None):
    if floor is None:
        monkeypatch.delenv("COMPUTER_USE_MIN_CALL_MS", raising=False)
    else:
        monkeypatch.setenv("COMPUTER_USE_MIN_CALL_MS", str(floor))
    # A global reload changes NativeClaimDeadline's identity for consumers
    # that already imported it. Run the environment probe in its own namespace.
    return runpy.run_path(lifecycle_module.__file__)


class PortStub:
    class Connection:
        session_identity = None

        def close(self):
            raise AssertionError("a refused call must not close the connection")

    connection = Connection()

    class Calls:
        retired = False

    calls = Calls()


def test_call_below_floor_is_refused_without_retiring(monkeypatch):
    lifecycle = _configured_lifecycle(monkeypatch, 1500)

    async def scenario():
        calls = lifecycle["CallLifecycle"](PortStub())
        with pytest.raises(lifecycle["NativeClaimDeadline"]) as caught:
            with calls.claim(400) as remaining:
                remaining()
        return calls, str(caught.value)

    calls, message = asyncio.run(scenario())
    assert "floor" in message
    assert calls.retired is False


def test_floor_is_off_by_default(monkeypatch):
    assert _configured_lifecycle(monkeypatch)["MIN_CALL_MS"] == 0


@pytest.mark.parametrize("floor", [None, 1500])
def test_floor_at_import_preserves_live_deadline_handlers(floor):
    # Reloading lifecycle in this process changes the identity of the
    # exception already imported by directory-scope recovery.
    environment = os.environ.copy()
    environment.pop("COMPUTER_USE_MIN_CALL_MS", None)
    if floor is not None:
        environment["COMPUTER_USE_MIN_CALL_MS"] = str(floor)
    code = f"from computer_use.native.lifecycle import MIN_CALL_MS; assert MIN_CALL_MS == {floor or 0}"
    subprocess.run([sys.executable, "-c", code], env=environment, check=True)


def test_desktop_read_accepts_visual_for_parity():
    parameters = inspect.signature(Computer.read).parameters
    assert "visual" in parameters
    assert parameters["visual"].default == "never"


def test_millisecond_override_keeps_the_default_below_its_floor(monkeypatch):
    from computer_use.session.operations import env_milliseconds

    monkeypatch.delenv("CUA_TEST_BUDGET_MS", raising=False)
    assert env_milliseconds("CUA_TEST_BUDGET_MS", 1000) == 1000
    monkeypatch.setenv("CUA_TEST_BUDGET_MS", "not-a-number")
    assert env_milliseconds("CUA_TEST_BUDGET_MS", 1000) == 1000
    monkeypatch.setenv("CUA_TEST_BUDGET_MS", "0")
    assert env_milliseconds("CUA_TEST_BUDGET_MS", 1000) == 1000
    monkeypatch.setenv("CUA_TEST_BUDGET_MS", "2500")
    assert env_milliseconds("CUA_TEST_BUDGET_MS", 1000) == 2500


def test_millisecond_override_can_opt_into_zero(monkeypatch):
    from computer_use.session.operations import env_milliseconds

    monkeypatch.setenv("CUA_TEST_BUDGET_MS", "0")
    assert env_milliseconds("CUA_TEST_BUDGET_MS", 1500, floor=0) == 0
