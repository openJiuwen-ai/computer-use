# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bounded observation following a motion, independent of the input receipt."""

import asyncio
import time

from computer_use.session.operations import current_operation_budget

from .motion import innermost, intersect


def local_state(points, items):
    """Sample visible content near fingers, ignoring unrelated clocks and progress views.

    Each item consists of (visible rect, is a scroller, value/selection). Native
    object identities can be recreated at each read, so they are not sampled.
    """
    scrollers = [rect for rect, scroll, _ in items if scroll]
    regions = []
    for point in points:
        x, y = point
        container = innermost(scrollers, point)
        if container:
            w, h = ((container[i + 2] - container[i]) / 3 for i in (0, 1))
            area = intersect(container, (x - w, y - h, x + w, y + h))
        else:
            # Even a custom view without a scroll role can change value
            # under the finger. Keep its own state, ignore its ancestors'.
            container = innermost((r for r, _, _ in items), point)
            area = (x - 1, y - 1, x + 1, y + 1)
        regions.append((area, container))

    result = []
    for rect, _, state in items:
        for area, container in regions:
            left, top, right, bottom = intersect(rect, area)
            if left >= right or top >= bottom:
                continue
            if container and rect != container and intersect(rect, container) == container:
                continue
            result.append((rect, state))
            break
    return result


class MotionWatch:
    """Keep a short-lived observation request for global input, which has no implicit read."""

    def __init__(self):
        self.pending = None

    def mark(self, screen, points, *, timeout=1.8):
        self.pending = (screen, tuple(dict.fromkeys(points)), time.monotonic() + timeout) if points else None

    def take(self, screen):
        pending, self.pending = self.pending, None
        if not pending or pending[0] != screen or time.monotonic() >= pending[2]:
            return None
        return pending[1], pending[2]


async def steady(watch, sample, signature, *, quiet=0.12, decelerating=False):
    """Return the newest sample, even if animation outlives the observation budget."""
    points, end = watch
    budget = current_operation_budget()
    start = time.monotonic()
    previous, since = None, start
    while True:
        at = time.monotonic()
        value = await sample()
        state = signature(value, points)
        # A None signature is positive evidence of an unfinished transition.
        if state is None or previous is None or state != previous:
            previous, since = state, at
        # After sustained deceleration, sub-pixel travel can produce several
        # identical integer layouts before the final snap. Only lengthen the
        # quiet period for measured, prolonged motion.
        elif at - since >= quiet and (not decelerating or at - since >= min(0.75, (since - start) / 3)):
            return value, True
        now = time.monotonic()
        remaining = budget.remaining() if budget else None
        # Reserve the cost of a further sample and final foreground check.
        interval = max(0, 0.05 - (now - at))
        need = (now - at) + interval + 0.05
        if now + need >= end or (remaining is not None and remaining <= need * 1000):
            return value, False
        if interval:
            await asyncio.sleep(interval)
