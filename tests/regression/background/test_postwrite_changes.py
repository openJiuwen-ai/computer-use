# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep optional App change waits inside the original collection budget."""

import asyncio
from contextlib import asynccontextmanager, contextmanager
from types import SimpleNamespace

import pytest
from computer_use.interaction.read.views.changes import PostwriteChanges
from computer_use.native.lifecycle import OperationLease


@pytest.mark.parametrize(
    ("entered_ms", "admission_ms", "lease_ms", "expected_delay"),
    [
        (380, 50, 450, None),
        (350, 20, 480, 30),
        (50, 30, 270, 20),
    ],
)
def test_postwrite_wait_spends_only_time_left_after_admission(
    monkeypatch, entered_ms, admission_ms, lease_ms, expected_delay,
):
    stamp = {"session": "session", "application": "app", "incarnation": "instance", "token": "instance:1"}
    clock_ms = entered_ms
    waits = []
    cleanup = []
    budget = SimpleNamespace(
        target_available_ms=lambda: 500 - (clock_ms - entered_ms), operation_id="call",
    )

    @contextmanager
    def claim(timeout_ms):
        assert timeout_ms == 500
        yield lambda: lease_ms

    @asynccontextmanager
    async def operation(target, remaining):
        nonlocal clock_ms
        clock_ms += admission_ms
        try:
            yield OperationLease("read", target, remaining)
        finally:
            cleanup.append(True)

    async def app_changes(_token, _target, application, timeout_ms, *, after, delay_ms):
        assert application == stamp["application"]
        assert after == stamp["token"]
        waits.append((timeout_ms, delay_ms))
        return {"reason": "timeout"}

    monkeypatch.setattr("computer_use.interaction.read.views.changes.monotonic", lambda: clock_ms / 1000)
    monkeypatch.setattr("computer_use.interaction.read.views.changes.current_operation_budget", lambda: budget)
    controller = SimpleNamespace(port=SimpleNamespace(
        calls=SimpleNamespace(claim=claim, operation=operation), app_changes=app_changes,
    ))
    assert asyncio.run(PostwriteChanges(stamp).wait(
        controller, {"appChange": stamp}, collection_ms=100, settling_started=0,
    )) == ()
    assert cleanup == [True]
    if expected_delay is None:
        assert waits == []
    else:
        (timeout, delay), = waits
        assert timeout == lease_ms
        assert expected_delay - 1 <= delay <= expected_delay
