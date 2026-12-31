# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Only a positively identified exit on the original background dialog can need a paint."""

import asyncio
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from computer_use_browser.backends.cdp.dialog import settle_dialog
from computer_use_browser.protocols import Attempt, Rejected


def _case(*, pending=True, frame="doc", control=None):
    commands = []
    access = SimpleNamespace(interactive=True, check=Mock())
    attempt = Attempt(monotonic() + 10, dispatch="dispatched", cleanup="complete")

    async def send(method, params):
        if method == "Runtime.callFunctionOn":
            assert params["objectId"] == "button"
            return {"result": {"value": pending and not commands}}
        assert method == "Emulation.setFocusEmulationEnabled"
        commands.append(params["enabled"])
        if control:
            await control(params["enabled"])

    tab = SimpleNamespace(access=access, session=SimpleNamespace(send=send),
                          frame=AsyncMock(return_value={"loaderId": frame}))
    return tab, attempt, commands


@pytest.mark.parametrize(
    "skip", ["none", "dispatch", "cleanup", "inactive", "expired", "old", "no_animation", "budget"]
)
def test_only_approved_confirmed_dialog_exit_can_need_a_paint(skip):
    tab, attempt, commands = _case(pending=skip != "no_animation", frame="next" if skip == "old" else "doc")
    if skip == "dispatch":
        attempt.dispatch = "unknown"
    if skip == "cleanup":
        attempt.cleanup = "unknown"
    if skip == "inactive":
        tab.access.interactive = False
    if skip == "expired":
        tab.access.check.side_effect = Rejected("access_expired")
    if skip == "budget":
        attempt.deadline = monotonic() + 0.05
    previous = attempt.dispatch, attempt.cleanup
    asyncio.run(settle_dialog(tab, "button", "doc", attempt))
    assert commands == ([True, False] if skip == "none" else [])
    assert (attempt.dispatch, attempt.cleanup) == previous


@pytest.mark.parametrize("cause", ["cancel", "takeover", "navigate", "runtime", "cleanup"])
def test_restore_emulation_even_on_interruption_or_navigation(cause):
    async def control(on):
        if on and cause == "cancel":
            raise asyncio.CancelledError()
        if on and cause == "runtime":
            raise RuntimeError()
        if not on and cause == "cleanup":
            raise TimeoutError()
        if on and cause == "navigate":
            tab.frame.side_effect = Rejected("document_changed")
        if on and cause == "takeover":
            attempt.checkpoint = Mock(side_effect=Rejected("page_user_intervened"))

    tab, attempt, commands = _case(control=control)
    if cause in ("cancel", "takeover"):
        with pytest.raises(asyncio.CancelledError if cause == "cancel" else Rejected):
            asyncio.run(settle_dialog(tab, "button", "doc", attempt))
    else:
        asyncio.run(settle_dialog(tab, "button", "doc", attempt))
    assert commands == [True, False]
    assert attempt.dispatch == "dispatched"
    assert attempt.cleanup == ("unknown" if cause == "cleanup" else "complete")


def test_cancel_during_restore_does_not_leave_an_override_on_the_tab():
    async def run():
        started, release = asyncio.Event(), asyncio.Event()

        async def control(on):
            if not on:
                started.set()
                await release.wait()

        tab, attempt, commands = _case(control=control)
        job = asyncio.create_task(settle_dialog(tab, "button", "doc", attempt))
        await asyncio.wait_for(started.wait(), timeout=2)
        job.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await job
        assert commands == [True, False]
        assert attempt.cleanup == "complete"

    asyncio.run(run())


def test_intervention_during_dialog_check_never_enables_emulation():
    tab, attempt, commands = _case()
    original = tab.session.send

    async def send(method, params):
        reply = await original(method, params)
        if method == "Runtime.callFunctionOn":
            attempt.checkpoint = Mock(side_effect=Rejected("page_user_intervened"))
        return reply

    tab.session.send = send
    with pytest.raises(Rejected, match="page_user_intervened"):
        asyncio.run(settle_dialog(tab, "button", "doc", attempt))
    assert commands == []
