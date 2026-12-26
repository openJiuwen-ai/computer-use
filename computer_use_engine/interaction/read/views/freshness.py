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

"""Interpret optional driver change tokens and bounded waits.

Event names are supplied by the driver and passed through unchanged.
A timeout establishes only that no change was reported during this wait.
"""

from __future__ import annotations

import os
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


def enabled() -> bool:
    """Whether a read may consult the app generation before collecting anything."""
    return os.environ.get("COMPUTER_USE_TREE_FRESHNESS") == "1"


@dataclass(frozen=True)
class Freshness:
    """Verdict for one wait: True when the retained tree must be re-read."""

    changed: bool
    reason: str
    events: tuple[str, ...] = ()
    token: str | None = None
    epoch: int | None = None
    elapsed_ms: int = 0
    source_node: str | None = None
    value_source: str | None = None
    focus_source: str | None = None

    @property
    def window_events(self) -> bool:
        """Whether the awaited events name a window-structure change rather than content."""
        return not _WINDOW_EVENTS.isdisjoint(self.events)


@dataclass(frozen=True)
class UnchangedObservation:
    """Observation delivered when no event advanced the generation the caller already saw.

    It carries no element lines: the retained numbers still address the same elements, so the
    caller keeps the references from the message that produced ``retained_text``.
    """

    text: str
    retained_token: str | None = None

    @property
    def preparation(self):
        """An unchanged read performed no foreground preparation."""
        return None

    @property
    def screenshot(self):
        """An unchanged read has no new pixels to deliver."""
        return None

    @property
    def visual(self):
        """An unchanged read has no new frame-scoped references."""
        return None

    def read_details(self, *, element: int | None = None, cursor: str | None = None, length: int = 4096):
        """Page the unchanged summary; it is shorter than any page size."""
        _ = element, cursor, length
        return _TextPage(self.text)


@dataclass(frozen=True)
class _TextPage:
    text: str

    @property
    def total(self) -> int:
        return len(self.text)

    @property
    def next(self) -> str | None:
        return None


def classify(sampled: Mapping, waited: Mapping) -> Freshness:
    """Interpret one generation wait against the sample whose token it continued.

    A generation that moved to another session, application or observer incarnation cannot be
    compared at all: the retained tree belongs to a different screen, so the caller re-reads.
    """
    # The driver omits availability when it answered the wait; only an explicit False
    # (an older driver that cannot observe generations) forces a re-read.
    if waited.get("available") is False or waited.get("reason") == "unavailable":
        return Freshness(changed=True, reason="unavailable")
    for key in ("session", "application", "incarnation"):
        if not sampled.get(key) or sampled.get(key) != waited.get(key):
            return Freshness(changed=True, reason=f"different_{key}")
    events = tuple(waited.get("events") or ())
    reason = waited.get("reason")
    stamped = Freshness(
        changed=True,
        reason=str(reason) if reason else "unknown",
        events=events,
        source_node=waited.get("sourceNode"),
        value_source=waited.get("valueSourceNode"),
        focus_source=waited.get("focusSourceNode"),
        token=waited.get("token"),
        epoch=app_change_epoch(waited, waited.get("token")),
        elapsed_ms=int(waited.get("elapsedMs") or 0),
    )
    if reason != "timeout":
        return stamped
    if stamped.epoch is None or stamped.token != sampled.get("token") or events:
        return replace(stamped, reason="inconsistent_timeout")
    return replace(stamped, changed=False)


def valid_baseline(sampled: Mapping) -> bool:
    """Window tokens are opaque. Application tokens include the observer epoch."""
    token = sampled.get("token")
    if sampled.get("available") is False or not isinstance(token, str) or not token:
        return False
    if "target" in sampled:
        return sampled["target"] is not None
    if not all(sampled.get(key) for key in ("application", "session", "incarnation")):
        return False
    return app_change_epoch(sampled, token) is not None


def _wait_budget(delay):
    # A standalone observer can share the MCP event loop with a foreground
    # render. Allow for scheduling and IPC without lengthening the native wait.
    margin = 300 if current_operation_budget() is None else _RESERVE_MS
    return delay + margin


async def _window_changes(port, sampled, delay):
    with port.calls.claim(_wait_budget(delay)) as remaining:
        async with port.calls.operation(sampled["target"], remaining) as read:
            result = await port.wait_for_change(read.token, read.target, sampled["token"], delay, read.remaining())
    return Freshness(
        changed=result["reason"] != "timeout",
        reason=result["reason"],
        events=tuple(result["events"]),
        source_node=result.get("sourceNode"),
        value_source=result.get("valueSourceNode"),
        focus_source=result.get("focusSourceNode"),
        token=result.get("nextToken"),
        elapsed_ms=result.get("elapsedMs", 0),
    )


async def await_changes(controller, sampled: Mapping, *, delay_ms: int = 120) -> Freshness:
    """Wait once for the next native generation event and report whether to re-read.

    Window reads carry their binding and token. Application reads continue
    the directory's appChange stamp without sampling the directory again.
    """
    if not valid_baseline(sampled):
        return Freshness(changed=True, reason="unavailable")
    budget = current_operation_budget()
    available = budget.target_available_ms() if budget is not None else None
    delay = min(delay_ms, _EVENT_WAIT_MAX_MS)
    if available is not None:
        delay = min(delay, max(available - _RESERVE_MS, 0))
    if delay < 1:
        return Freshness(changed=True, reason="insufficient_allowance")
    if "target" in sampled:
        return await _window_changes(controller.port, sampled, delay)
    started = monotonic()
    with controller.port.calls.claim(_wait_budget(delay)) as remaining:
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

    A timeout reports no observed change. An unperformed wait requires a fresh read.
    """
    for _ in range(max(limit, 1)):
        outcome = await await_changes(controller, sampled, delay_ms=delay_ms)
        yield outcome
        if outcome.changed:
            return
