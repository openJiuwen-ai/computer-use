# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Turn-local recovery from click / inspect / failed desktop input cycles."""

from collections import deque
from hashlib import sha256
from typing import NamedTuple

_REPLAN = (
    "Replan. The same click was dispatched and the same later input failed in two cycles. "
    "Check the application's window list for a new dialog and verify prior effects before any further input. "
    "Do not repeat that click sequence."
)


class _Step(NamedTuple):
    kind: str
    digest: bytes
    target: str | None = None
    reason: str | None = None


class WindowRecovery:
    """An intervening dispatch does not prove progress on a later, refused input."""

    def __init__(self, allow_global_input):
        self._allow_global_input = allow_global_input
        self._steps = deque(maxlen=12)
        self._pending = None
        self._changed = False

    def reset(self):
        self._steps.clear()
        self._pending = None
        self._changed = False

    def preview(self, changed):
        # A generation can cover several windows. It is a hint for the next
        # failed operation only, never authority to dispatch or reject input.
        self._changed = changed

    def before(self, code):
        # Require a new decision only for the very next, identical unconfirmed click.
        # Reads, corrected commands and new turns are always eligible.
        if self._pending is None:
            return None
        if self._pending == sha256(code.encode()).digest():
            return "This repeated script was not dispatched. " + _REPLAN
        self.reset()
        return None

    def observe(self, code, facts):
        progress = facts.progress
        changed, self._changed = self._changed, False
        if not progress or progress.get("completion") != "finished":
            self.reset()
            return None
        failure = facts.failure
        receipts = facts.receipts
        digest = sha256(code.encode()).digest()
        if progress.get("isError"):
            if not facts.failed_without_input or not failure:
                self.reset()
                return None
            target, reason = failure.get("target"), failure.get("code")
            if not target or not reason or target == "request":
                self.reset()
                return None
            step = _Step("failed", digest, target, reason)
        elif len(receipts) == 1 and receipts[0].get("intent") == "click" and receipts[0].get("status") == "dispatched":
            step = _Step("click", digest, receipts[0].get("target"))
        elif receipts or facts.has_input or facts.uncertain:
            self.reset()
            return None
        else:
            step = _Step("read", digest)
        self._steps.append(step)
        if step.kind != "failed":
            return None
        steps = list(self._steps)
        for length in range(2, len(steps) // 2 + 1):
            cycle = steps[-length:]
            if cycle[0].kind == "click" and cycle == steps[-2 * length:-length]:
                self._pending = cycle[0].digest
                return "repeated_cycle", _REPLAN + self._hint(step)
        hint = self._hint(step)
        if hint:
            return "desktop_point", hint
        if changed and step.reason == "stale_target":
            return "stale_view", (
                "The preview changed and the SDK rejected a stale target. Check for a new dialog or window "
                "and read the intended control there. Pixels alone cannot confirm earlier actions."
            )
        return None

    def _hint(self, step):
        if step.target != "Desktop" or step.reason != "stale_target":
            return ""
        guidance = (
            " For window pixels keep p = app.point((x, y), window=ref). "
            "computer.point requires a different image from computer.read(view='image')."
        )
        if self._allow_global_input:
            guidance += " For an intended foreground click use computer.click(target=p) with that same window point."
        return guidance
