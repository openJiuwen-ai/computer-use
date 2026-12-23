# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One event-assisted suffix, retaining the first capture and original deadline."""

from __future__ import annotations

from asyncio import sleep
from dataclasses import dataclass
from time import monotonic
from typing import TYPE_CHECKING

from computer_use.diagnostics import diagnostic
from computer_use.interaction.read.acquisition.content import has_content_progress
from computer_use.interaction.read.acquisition.view_facts import captured_metadata
from computer_use.protocol.directory import app_change_epoch
from computer_use.session.operations import current_operation_budget

if TYPE_CHECKING:
    from collections.abc import Mapping

    from computer_use.interaction.read.accessibility.snapshot import ReadSnapshot
    from computer_use.protocol.png import PNG


_SETTLING_SECONDS = 0.4
# Share the former scoped clipboard handoff with the last read. The
# native command can already have spent some or all of this interval.
_PASTE_HANDOFF_SECONDS = 1.5
_LAYOUT_EVENTS = frozenset({"AXWindowCreated", "AXSheetCreated", "AXLayoutChanged", "AXMenuOpened"})
# NativeResponseCatalogueV1 compares this many nodes in the original
# window. Previous size only schedules a probe; never limit the actual read.
_RESPONSE_TREE_LIMIT = 256


def _can_overlap(controller):
    return {"nativePostwriteForegroundReturn", "nativeResponseCatalogueV1"}.issubset(controller.port.capabilities)


def _node_count(metadata):
    return metadata.node_count


@dataclass
class InputResponse:
    """The remaining foreground monitor and any outstanding read delay."""

    until: float
    wait: bool = True
    presentation: bool = False
    monitor_until: float | None = None
    layout_until: float | None = None

    @property
    def release_at(self):
        return self.until if self.monitor_until is None else self.monitor_until

    @classmethod
    def native_visual(cls):
        """Windows owns rendering time. This limit only bounds an idle desktop monitor."""
        # A subsequent addressed write joins the previous monitor immediately.
        # A read samples the native worker's live input clock even after release.
        return cls(monotonic() + 0.5, wait=False)

    @classmethod
    def after_edit(cls, started, *, ownership_lost=False):
        """Return clipboard ownership immediately. Observe any following UI on the final read."""
        now = monotonic()
        budget = current_operation_budget()
        hard = budget.available_ms() if budget is not None else None
        end = (now if started is None else started) + _PASTE_HANDOFF_SECONDS
        # Leave at least half an explicit deadline for the actual collection.
        if hard is not None:
            end = min(end, now + hard / 2000)
        # A user copy ends the original lease. Keep only the ordinary UI
        # response, without waiting for a clipboard we no longer control.
        return cls(min(end, now + _SETTLING_SECONDS), layout_until=None if ownership_lost else end)

    @classmethod
    def protected(cls, controller, started, *, presentation=False):
        """Share the original click's interval with the following script read."""
        budget = current_operation_budget()
        if budget is None or not _can_overlap(controller):
            return None
        available = budget.target_available_ms()
        now = monotonic()
        # The separate script read can collect during this interval. Keeping
        # the serial wait's half-target reserve here would check a cold click
        # too soon. An explicit deadline still needs room for cleanup.
        monitor = started + _SETTLING_SECONDS
        hard = budget.available_ms()
        if hard is not None:
            monitor = min(monitor, now + (hard - hard // 2) / 1000)
        until = min(monitor, now + available / 1000)
        if until <= monotonic():
            return None
        return cls(until, wait=not presentation, presentation=presentation, monitor_until=monitor)

    async def check_presentation(self, controller, related, directory):
        """An already buffered editor selection can precede a workspace switch."""
        if not self.presentation:
            return False
        self.presentation = False
        if not related.new_surfaces(directory) or monotonic() >= self.until:
            return False
        try:
            await related.changes._wait_after(  # pylint: disable=protected-access
                controller, directory.get("appChange"), collection_ms=0, settling_deadline=self.until,
            )
        except Exception as error:  # noqa: BLE001 - an optional event never replaces a live observation
            diagnostic({"kind": "foreground_observation_fallback", "reason": type(error).__name__})
        return True

    def collecting_early(self):
        return self.wait and monotonic() < (self.until if self.layout_until is None else self.layout_until)

    async def settle(self, *, without_capture=False):
        """Keep the writer through the response when a read will not be doing so."""
        if not self.wait:
            return
        remaining = (self.release_at if without_capture else self.until) - monotonic()
        if remaining <= 0:
            return
        budget = current_operation_budget()
        if budget is not None:
            available = budget.available_ms()
            if available is not None:
                remaining = min(remaining, available / 1000)
        if remaining > 0:
            await sleep(remaining)


@dataclass(frozen=True)
class PostwriteChanges:
    """Captured pre-input content and an optional pre-armed native watcher."""

    baseline: Mapping[str, str] | None
    before_tree: ReadSnapshot | None = None
    before_image: PNG | None = None
    recover_window_layout: bool = False
    response_watched: bool = False
    response: InputResponse | None = None

    @property
    def can_compare_tree(self):
        return self.before_tree is not None and captured_metadata(self.before_tree).node_count <= _RESPONSE_TREE_LIMIT

    def can_start_tree(self, directory):
        # A visual-only source or an incomplete walk cannot establish that
        # early content is current. Collect it once at the original boundary.
        token = directory.get("responseRevision")
        return self.can_compare_tree and isinstance(token, str) and bool(token)

    def needs_response_tree(self, part, sampled, current):
        """A changed receipt alone cannot rule out a subsequent embedded dialog."""
        token = sampled.get("responseRevision")
        stable = (
            isinstance(token, str) and token and token == current.get("responseRevision")
            and sampled.get("appChange") == current.get("appChange") and sampled.get("appChange") is not None
        )
        return not stable or part.tree is None or bool(part.gaps) or self.needs_observation(part)

    def has_late_window_layout(self, first, item, sampled, current):
        """Use an original-window notification to recover an otherwise unchanged tree."""
        if not self.recover_window_layout or self.before_tree is None:
            return False
        if first is None or first.tree is None:
            return False
        capture = captured_metadata(first.tree)
        before = captured_metadata(self.before_tree)
        if not (capture.roots == before.roots == (first.target.node,) and capture.session == before.session):
            return False
        initial, latest = sampled.get("appChange"), current.get("appChange")
        if initial is None or latest is None or self.baseline is None:
            return False
        if any(
            (
                self.baseline.get(key) != initial.get(key) or initial.get(key) != latest.get(key)
                for key in ("session", "application", "incarnation")
            )
        ):
            return False
        sent = app_change_epoch(self.baseline, self.baseline.get("token"))
        sampled_at = app_change_epoch(initial, initial.get("token"))
        latest_at = app_change_epoch(latest, latest.get("token"))
        layout = app_change_epoch(latest, item.get("windowLayoutToken"))
        return None not in (sent, sampled_at, latest_at, layout) and sent <= sampled_at < layout <= latest_at

    def needs_observation(self, part):
        """Unknown capture coverage cannot discharge an unconfirmed write's event debt.

        This is advisory read scheduling, not identity equivalence or input
        permission. Only positive UI-content progress suppresses the suffix.
        The native wait independently validates the exact App incarnation.
        """
        if part is None:
            return True
        if part.tree is not None:
            progressed = has_content_progress(self.before_tree, part.tree)
            before = captured_metadata(self.before_tree) if self.before_tree is not None else None
            after = captured_metadata(part.tree)
            diagnostic({
                "kind": "postwrite_change_decision", "contentProgress": progressed,
                "beforeRoots": before.roots if before is not None else (),
                "afterRoots": after.roots,
                "beforeNodes": _node_count(before) if before is not None else 0,
                "afterNodes": _node_count(after),
                "reason": "observed_content_progress" if progressed else "no_confirmed_content_progress",
            })
            return not progressed
        if self.before_image is not None and part.image is not None:
            return self.before_image == part.image.image
        return True

    async def settle_response(self, controller):
        """Recheck the catalogue after the edit and its containing UI have had time to respond."""
        response = self.response
        await response.settle()
        end, response.layout_until = response.layout_until, None
        if end is None or monotonic() >= end:
            return
        # The edit and a later progress label can both post value changes.
        # Check queued events and allow one later notification to show
        # that the containing UI has responded.
        after = self.baseline
        if after is not None and "nativeAppChangeEvents" in controller.port.capabilities:
            try:
                deadline = min(end, response.until + _SETTLING_SECONDS)
                for _ in range(2):
                    after, events = await self._wait_after(
                        controller, after, collection_ms=0, settling_deadline=deadline,
                    )
                    if not events:
                        break
                    if _LAYOUT_EVENTS.intersection(events):
                        return
            except Exception as error:  # noqa: BLE001 - a missing hint cannot replace a live read
                diagnostic({"kind": "postwrite_change_skipped", "reason": type(error).__name__})
        # With no other feedback retain the original handoff boundary, even
        # if the UI never posted a notification for a delayed sheet.
        response.until = end
        await response.settle()

    async def wait(self, controller, directory, *, collection_ms, settling_started):
        """Wake only for a real later event; unsupported/no-change never polls UI."""
        # A protected click already consumed this event wait. Two
        # successive toggles may legitimately restore the initial tree.
        if self.response_watched:
            return ()
        _, events = await self._wait_after(
            controller, directory.get("appChange"), collection_ms=collection_ms,
            settling_deadline=settling_started + _SETTLING_SECONDS,
        )
        return events

    async def watch_click(self, controller, *, settling_started):
        """Keep the click's existing foreground lease while the application responds.

        The watcher was armed *before* the input. Preparation/focus events may
        precede the actual response. A second wait shares the same allowance.
        An unsupported watch falls back to the original in-call observation.
        """
        after = self.baseline
        overlap = _can_overlap(controller)
        end = settling_started + _SETTLING_SECONDS
        budget = current_operation_budget()
        if overlap and budget is not None and not budget.target_available_ms():
            # A slow input spent its optional wait. Keep restoration through
            # the next capture without forcing an extra immediate observation.
            # The idle alarm is only a maximum lease, never a new wait.
            return InputResponse(end, wait=False)
        for attempt in range(2):
            change, events = await self._wait_after(
                controller, after, collection_ms=0, settling_deadline=end,
            )
            if change is None:
                return None
            # Only element focus/selection already queued on entry can be
            # shared. A notification that woke a suspended waiter may itself
            # come from a new window whose workspace activation is in flight.
            # Keep that presentation check and restitution inside the click.
            immediate = not attempt and overlap and change.get("elapsedMs") == 0
            if (
                immediate and "AXFocusedUIElementChanged" in events
                and set(events).issubset({"AXFocusedUIElementChanged", "AXSelectedTextChanged"})
            ):
                response = InputResponse.protected(
                    controller, settling_started, presentation="AXSelectedTextChanged" in events,
                )
                if response is not None:
                    return response
            if change["reason"] == "timeout" or set(events).difference({
                "AXFocusedUIElementChanged", "AXMainWindowChanged", "AXFocusedWindowChanged",
            }):
                return events
            after = change
        return None

    async def _wait_after(self, controller, sampled, *, collection_ms, settling_deadline):
        budget = current_operation_budget()
        unavailable = (
            "missing_operation_budget" if budget is None else "missing_write_epoch" if self.baseline is None
            else "missing_read_epoch" if sampled is None
            else "different_app_incarnation" if any(
                sampled.get(key) != self.baseline.get(key) for key in ("session", "application", "incarnation")
            ) else None
        )
        if unavailable is not None:
            diagnostic({"kind": "postwrite_change_skipped", "reason": unavailable})
            return None, ()
        # An application-wide notification also covers sibling windows and
        # intermediate focus changes. Start after the batch's sampled token.
        # Optional settling must not grow merely because a slow but useful
        # collection may finish after the one-second latency target.
        available = budget.target_available_ms()
        # Retain at least the actual first collection's cost, and half the
        # remaining call for new facts/pixels/publication. This is a reserve,
        # never a duration we deliberately sleep or a fresh operation deadline.
        reserve = max(collection_ms, available // 2)

        def wait_limit(remaining_ms):
            return min(int((settling_deadline - monotonic()) * 1000), remaining_ms - reserve)

        delay = wait_limit(available)
        if delay > 0:
            with controller.port.calls.claim(available) as remaining:
                async with controller.port.calls.operation(None, remaining) as read:
                    # Admission spends the same settling allowance and can narrow the native deadline.
                    timeout = read.remaining()
                    available = min(budget.target_available_ms(), timeout)
                    delay = wait_limit(available)
                    if delay > 0:
                        changed = await controller.port.app_changes(
                            read.token, read.target, sampled["application"], timeout,
                            after=sampled["token"], delay_ms=delay,
                        )
        if delay < 1:
            diagnostic({
                "kind": "postwrite_change_skipped", "operationId": budget.operation_id,
                "reason": "reserve_for_captured_content", "availableMs": available, "recollectionReserveMs": reserve,
            })
            return None, ()
        events = ()
        same_source = changed["reason"] in ("timeout", "event") and all(
            changed.get(key) == sampled.get(key) for key in ("session", "application", "incarnation")
        )
        if same_source and changed["reason"] == "event":
            events = tuple(changed["events"])
        diagnostic({
            "kind": "postwrite_change_wait", "operationId": budget.operation_id,
            "availableMs": available, "recollectionReserveMs": reserve, "waitLimitMs": delay,
            "reason": changed["reason"], "events": events,
        })
        return changed if same_source else None, events
