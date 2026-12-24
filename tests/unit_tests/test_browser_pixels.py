# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""CDP mouse pairing and dispatch facts, independent of a Playwright installation."""

import asyncio
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest
from computer_use_browser.backends.cdp import click
from computer_use_browser.protocols import Attempt, Rejected


def _fixture(side_effect=None):
    send = AsyncMock(side_effect=side_effect)
    return SimpleNamespace(session=SimpleNamespace(send=send)), Attempt(monotonic() + 2)


def _assert_one_pair(tab):
    event = {"button": "left", "clickCount": 1, "x": 35, "y": 42}
    assert tab.session.send.await_args_list == [
        call("Input.dispatchMouseEvent", {**event, "type": "mousePressed", "buttons": 1}),
        call("Input.dispatchMouseEvent", {**event, "type": "mouseReleased", "buttons": 0}),
    ]


def test_click_sends_one_pair_without_hover():
    tab, attempt = _fixture()
    assert asyncio.run(click(tab, 35, 42, attempt)) == {"coordinateSpace": "viewport_css", "x": 35, "y": 42}
    _assert_one_pair(tab)
    assert (attempt.dispatch, attempt.cleanup) == ("dispatched", "complete")


@pytest.mark.parametrize("error", [asyncio.CancelledError, TimeoutError])
def test_cancel_before_commit_sends_neither_press_nor_release(error):
    tab, attempt = _fixture()
    attempt.checkpoint = Mock(side_effect=error)
    with pytest.raises(Rejected):
        asyncio.run(click(tab, 35, 42, attempt))
    tab.session.send.assert_not_awaited()
    assert (attempt.dispatch, attempt.cleanup) == ("notDispatched", None)


@pytest.mark.parametrize(
    "replies,dispatch,cleanup,error",
    [
        ([RuntimeError("press"), {}], "unknown", "complete", "press"),
        ([RuntimeError("press"), RuntimeError("release")], "unknown", "unknown", "press"),
        ([{}, RuntimeError("release")], "partial", "unknown", "release"),
    ],
)
def test_missing_ack_never_replays_or_hides_the_first_failure(replies, dispatch, cleanup, error):
    tab, attempt = _fixture(replies)
    with pytest.raises(RuntimeError, match=error):
        asyncio.run(click(tab, 35, 42, attempt))
    _assert_one_pair(tab)
    assert (attempt.dispatch, attempt.cleanup) == (dispatch, cleanup)


@pytest.mark.parametrize("stage,dispatch", [("mousePressed", "unknown"), ("mouseReleased", "dispatched")])
def test_cancel_in_flight_finishes_only_the_original_release(stage, dispatch):
    async def run():
        started = asyncio.Event()
        finish = asyncio.Event()

        async def send(_method, params):
            if params["type"] == stage:
                started.set()
                await finish.wait()

        tab, attempt = _fixture(send)
        task = asyncio.create_task(click(tab, 35, 42, attempt))
        await started.wait()
        task.cancel()
        await asyncio.sleep(0)
        # The outer session can cancel again when its own budget expires.
        task.cancel()
        await asyncio.sleep(0)
        finish.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        _assert_one_pair(tab)
        assert (attempt.dispatch, attempt.cleanup) == (dispatch, "complete")

    asyncio.run(run())


@pytest.mark.parametrize(
    "stage,dispatch,cleanup",
    [("mousePressed", "unknown", "complete"), ("mouseReleased", "partial", "unknown")],
)
def test_lost_ack_is_bounded_and_not_retried(monkeypatch, stage, dispatch, cleanup):
    monkeypatch.setattr("computer_use_browser.backends.cdp.pixels._RELEASE_GRACE", 0.01)

    async def send(_method, params):
        if params["type"] == stage:
            await asyncio.Future()

    async def run():
        tab, attempt = _fixture(send)
        attempt.deadline = monotonic() + 0.05
        with pytest.raises(TimeoutError):
            await click(tab, 35, 42, attempt)
        _assert_one_pair(tab)
        assert (attempt.dispatch, attempt.cleanup) == (dispatch, cleanup)

    asyncio.run(run())
