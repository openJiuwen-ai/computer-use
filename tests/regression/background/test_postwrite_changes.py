# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep optional App change waits inside the original collection budget."""

import asyncio
from contextlib import asynccontextmanager, contextmanager
from types import SimpleNamespace

import pytest
from computer_use.interaction.read.views import changes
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


@pytest.mark.parametrize(
    ("notice", "elapsed", "expected", "calls"),
    [
        ("AXLayoutChanged", 0.1, 0.5, 1),
        ("AXSheetCreated", 0.1, 0.5, 1),
        ("late", 0.1, 0.75, 2),
        ("valueOnly", 0.1, 1.5, 2),
        ("silent", 0.1, 1.5, 2),
        ("silent", 1.25, 1.5, 0),
        ("silent", 1.6, 1.6, 0),
        ("failed", 0.1, 1.5, 1),
    ],
)
def test_field_layout_shares_the_original_paste_interval(monkeypatch, notice, elapsed, expected, calls):
    now = elapsed
    stamp = {"token": "input"}
    tokens = []

    async def sleep(seconds):
        nonlocal now
        now += seconds

    async def watch(self, controller, after, **options):
        tokens.append(after["token"])
        if notice == "failed":
            raise TimeoutError
        if after is stamp:
            event = notice if notice.startswith("AX") else "AXValueChanged"
            return {"token": "edit"}, (event,)
        await sleep(0.25)
        if notice == "valueOnly":
            return {"token": "status"}, ("AXValueChanged",)
        return {"token": "response"}, ("AXSheetCreated",) if notice == "late" else ()

    monkeypatch.setattr(changes, "monotonic", lambda: now)
    monkeypatch.setattr(changes, "sleep", sleep)
    monkeypatch.setattr(PostwriteChanges, "_wait_after", watch)
    controller = SimpleNamespace(port=SimpleNamespace(capabilities={"nativeAppChangeEvents"}))
    response = changes.InputResponse.after_edit(0)
    pending = PostwriteChanges(stamp, response=response)
    if response.collecting_early():
        asyncio.run(pending.settle_response(controller))
    assert now == pytest.approx(expected)
    assert tokens == ["input", "edit"][:calls]
    assert not response.collecting_early()


@pytest.mark.parametrize("explicit_ms", [0, 100, 500, 1400])
def test_paste_observation_keeps_room_for_collection_and_cannot_restart_after_sleep(monkeypatch, explicit_ms):
    now = 10.0
    monkeypatch.setattr(changes, "monotonic", lambda: now)
    monkeypatch.setattr(
        changes, "current_operation_budget", lambda: SimpleNamespace(available_ms=lambda: explicit_ms),
    )
    response = changes.InputResponse.after_edit(now)
    assert response.layout_until == pytest.approx(now + explicit_ms / 2000)
    now += explicit_ms / 1000
    assert not response.collecting_early()


def test_field_response_cancellation_is_not_an_unavailable_observer(monkeypatch):
    now = 10.0
    monkeypatch.setattr(changes, "monotonic", lambda: now)
    response = changes.InputResponse.after_edit(now)
    now += 0.45

    async def cancelled(*args, **kwargs):
        raise asyncio.CancelledError

    monkeypatch.setattr(PostwriteChanges, "_wait_after", cancelled)
    controller = SimpleNamespace(port=SimpleNamespace(capabilities={"nativeAppChangeEvents"}))
    pending = PostwriteChanges({"token": "input"}, response=response)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(pending.settle_response(controller))
