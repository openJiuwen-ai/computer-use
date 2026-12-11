# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Slow hosts: refuse a doomed native call and accept `visual` at desktop scope."""

import asyncio
import importlib
import inspect

import pytest

from computer_use.client.computer import Computer
from computer_use.native import lifecycle as lifecycle_module
from computer_use.native.lifecycle import CallLifecycle


def _reload(monkeypatch, floor=None):
    if floor is None:
        monkeypatch.delenv("COMPUTER_USE_MIN_CALL_MS", raising=False)
    else:
        monkeypatch.setenv("COMPUTER_USE_MIN_CALL_MS", str(floor))
    return importlib.reload(lifecycle_module)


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
    _reload(monkeypatch, 1500)
    try:

        async def scenario():
            calls = CallLifecycle(PortStub())
            # Reloading the module rebinds the exception class, so resolve it here.
            deadline_error = lifecycle_module.NativeClaimDeadline
            with pytest.raises(deadline_error) as caught:
                with calls.claim(400) as remaining:
                    remaining()
            return calls, str(caught.value)

        calls, message = asyncio.run(scenario())
        assert "floor" in message
        assert calls.retired is False
    finally:
        _reload(monkeypatch)


def test_floor_is_off_by_default(monkeypatch):
    assert _reload(monkeypatch).MIN_CALL_MS == 0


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
