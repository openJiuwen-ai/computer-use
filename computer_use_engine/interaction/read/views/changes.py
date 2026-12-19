# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One event-assisted suffix, retaining the first capture and original deadline."""

from __future__ import annotations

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


def _node_count(metadata):
    return metadata.node_count


@dataclass(frozen=True)
class PostwriteChanges:
    """Captured pre-input content and an optional pre-armed native watcher."""

    baseline: Mapping[str, str] | None
    before_tree: ReadSnapshot | None = None
    before_image: PNG | None = None
    recover_window_layout: bool = False
    response_watched: bool = False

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

    async def wait(self, controller, directory, *, collection_ms, settling_started):
        """Wake only for a real later event; unsupported/no-change never polls UI."""
        # A protected click already consumed this event wait. Two
        # successive toggles may legitimately restore the initial tree.
        if self.response_watched:
            return ()
        _, events = await self._wait_after(
            controller, directory.get("appChange"), collection_ms=collection_ms, settling_started=settling_started,
        )
        return events

    async def watch_click(self, controller, *, settling_started):
        """Keep the click's existing foreground lease while the application responds.

        The watcher was armed *before* the input. Preparation/focus events may
        precede the actual response. A second wait shares the same allowance.
        An unsupported watch falls back to the original in-call observation.
        """
        after = self.baseline
        for _ in range(2):
            change, events = await self._wait_after(
                controller, after, collection_ms=0, settling_started=settling_started,
            )
            if change is None:
                return None
            if change["reason"] == "timeout" or set(events).difference({
                "AXFocusedUIElementChanged", "AXMainWindowChanged", "AXFocusedWindowChanged",
            }):
                return events
            after = change
        return None

    async def _wait_after(self, controller, sampled, *, collection_ms, settling_started):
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
        settling_deadline = settling_started + 0.4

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
