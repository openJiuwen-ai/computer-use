# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Send one paired viewport click over the existing, target-scoped CDP connection."""

import asyncio

from ...protocols import Attempt

# Mandatory release may outlive the operation. No new press can use this grace.
_RELEASE_GRACE = 0.5


async def _release(session, point: dict, attempt: Attempt) -> None:
    await session.send("Input.dispatchMouseEvent", {**point, "type": "mouseReleased", "buttons": 0})
    attempt.cleanup = "complete"
    # A release acknowledgement alone cannot establish that the press succeeded.
    if attempt.dispatch == "partial":
        attempt.dispatch = "dispatched"


async def _settle(release: asyncio.Task) -> None:
    """Drain the one outstanding release, even if both driver and host time out."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + _RELEASE_GRACE
    while not release.done():
        remaining = deadline - loop.time()
        if remaining <= 0:
            break
        try:
            await asyncio.wait([release], timeout=remaining)
        except asyncio.CancelledError:
            # The original timeout/cancellation is raised by click after cleanup.
            continue
    if not release.done():
        release.cancel()
    await asyncio.gather(release, return_exceptions=True)


async def click(tab, x: int, y: int, attempt: Attempt) -> dict:
    """Use a previously validated CSS point. CDP acknowledgements describe dispatch only."""
    session = tab.session
    point = {"button": "left", "clickCount": 1, "x": x, "y": y}
    release = None
    timeout_ms = attempt.begin_write()
    attempt.cleanup = "unknown"
    try:
        async with asyncio.timeout(timeout_ms / 1000):
            await session.send("Input.dispatchMouseEvent", {**point, "type": "mousePressed", "buttons": 1})
            attempt.dispatch = "partial"
            release = asyncio.create_task(_release(session, point, attempt))
            await asyncio.shield(release)
    except BaseException:
        # Losing a response does not undo input. Pair a possible press, but never
        # re-send an in-flight release, which can itself trigger a page handler.
        if release is None:
            release = asyncio.create_task(_release(session, point, attempt))
        await _settle(release)
        raise
    return {"x": x, "y": y, "coordinateSpace": "viewport_css"}
