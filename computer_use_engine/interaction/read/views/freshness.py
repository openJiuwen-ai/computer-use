# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Decide from native App events whether a delivered tree still describes the same screen.

The driver keeps one ``NativeAppObserver`` per application and stamps every directory read
with ``appChange.token`` (``<incarnation>:<epoch>``). ``kind="waitAppChange"`` turns that
stamp into a bounded wait: it returns ``reason="event"`` with the AX notification kinds that
woke it, or ``reason="timeout"`` when the generation did not move within the allowance.

This module only answers one question — "may the caller keep the tree it already has, or
must it read again"? It does not collect, retain or deliver anything, so it stays usable
before a streaming transport exists and independently of the tree cache's retention policy.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from time import monotonic
from typing import TYPE_CHECKING

from computer_use.diagnostics import diagnostic
from computer_use.protocol.directory import app_change_epoch
from computer_use.session.operations import current_operation_budget

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping

# The protocol admits event waits of 1..400 ms only.
_EVENT_WAIT_MAX_MS = 400
# Kept back from an operation allowance so the caller can still act on the verdict.
_RESERVE_MS = 50
# Structure events invalidate the window inventory, not just the content of one subtree.
_WINDOW_EVENTS = frozenset({"AXWindowCreated", "AXSheetCreated", "AXUIElementDestroyed"})


@dataclass(frozen=True)
class Freshness:
    """Verdict for one wait: True when the retained tree must be re-read."""

    changed: bool
    reason: str
    events: tuple[str, ...] = ()
    token: str | None = None
    epoch: int | None = None
    elapsed_ms: int = 0

    @property
    def window_events(self) -> bool:
        """Whether the awaited events name a window-structure change rather than content."""
        return not _WINDOW_EVENTS.isdisjoint(self.events)


def classify(sampled: Mapping, waited: Mapping) -> Freshness:
    """Interpret one generation wait against the sample whose token it continued.

    A generation that moved to another session, application or observer incarnation cannot be
    compared at all: the retained tree belongs to a different screen, so the caller re-reads.
    """
    # The driver omits availability when it answered the wait; only an explicit False
    # (an older driver that cannot observe generations) forces a re-read.
    if waited.get("available") is False:
        return Freshness(changed=True, reason="unavailable")
    for key in ("session", "application", "incarnation"):
        if sampled.get(key) != waited.get(key):
            return Freshness(changed=True, reason=f"different_{key}")
    events = tuple(waited.get("events") or ())
    reason = waited.get("reason")
    stamped = Freshness(
        changed=True,
        reason=str(reason) if reason else "unknown",
        events=events,
        token=waited.get("token"),
        epoch=app_change_epoch(waited, waited.get("token")),
        elapsed_ms=int(waited.get("elapsedMs") or 0),
    )
    if reason == "timeout":
        return replace(stamped, changed=False)
    if reason == "event" and events:
        return stamped
    # An event without kinds, or a reason this module does not know, is not evidence of sameness.
    return stamped


async def await_changes(controller, sampled: Mapping, *, delay_ms: int = 120) -> Freshness:
    """Wait once for the next native generation event and report whether to re-read.

    ``sampled`` is a directory read whose ``appChange`` stamp the wait continues, so the
    caller keeps the batch it already holds instead of sampling again just to get a token.
    """
    budget = current_operation_budget()
    available = budget.target_available_ms() if budget is not None else None
    delay = min(delay_ms, _EVENT_WAIT_MAX_MS)
    if available is not None:
        delay = min(delay, max(available - _RESERVE_MS, 0))
    if delay < 1:
        return Freshness(changed=False, reason="insufficient_allowance")
    started = monotonic()
    with controller.port.calls.claim(delay + _RESERVE_MS) as remaining:
        async with controller.port.calls.operation(None, remaining) as read:
            waited = await controller.port.app_changes(
                read.token,
                read.target,
                sampled["application"],
                read.remaining(),
                after=sampled["token"],
                delay_ms=delay,
            )
    outcome = replace(classify(sampled, waited), elapsed_ms=int((monotonic() - started) * 1000))
    diagnostic(
        {
            "kind": "tree_freshness_wait",
            "application": sampled.get("application"),
            "delayMs": delay,
            "changed": outcome.changed,
            "reason": outcome.reason,
            "events": outcome.events,
            "elapsedMs": outcome.elapsed_ms,
        }
    )
    return outcome


async def follow(controller, sampled: Mapping, *, delay_ms: int = 120, limit: int = 4) -> AsyncIterator[Freshness]:
    """Yield verdicts for consecutive waits, stopping on the first change or at ``limit``.

    Streaming callers use this to keep a tree valid without re-reading: every timeout proves
    the generation did not move during that window, so nothing new has to be delivered.
    """
    for _ in range(max(limit, 1)):
        outcome = await await_changes(controller, sampled, delay_ms=delay_ms)
        yield outcome
        if outcome.changed or outcome.reason == "insufficient_allowance":
            return
