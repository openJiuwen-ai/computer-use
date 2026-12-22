# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Collapse a repeated observation into an unchanged summary.

The agent pays tokens for every element line it receives, and a large share of reads
happen while nothing has changed. Once the tree collector already proves a read is
byte-identical to the previous one for the same application and view, the element lines
are pure repetition: the model still holds them in context, and their references are
still the ones it can act on.

This gate therefore never re-renders or re-collects anything; it only decides what the
observation reports. It is deliberately conservative:
    * only `tree` and `both` views of the same application and view kind are compared;
    * only exact equality of the rendered text (after normalizing only the reported capture
      interval) may collapse, so a changed window always arrives complete;
    * a retained summary expires quickly, after which the full text returns.
"""

from __future__ import annotations

import os
import re
import time

from computer_use.diagnostics import diagnostic
from computer_use.identity import WeakIdentityMap

_TTL_S = 30.0
_MAX_KEYS = 8
# The one rendered field that changes on every read is the capture interval reported for a
# historical window image. Only that field is normalized; every other number in the text --
# including a control whose own title happens to read "Duration 2.0 native ns" -- is compared
# byte for byte.
_CAPTURE_INTERVAL = re.compile(r"historical capture \(\d+\.\d+–\d+\.\d+ native ns\)")
_LAST: dict[tuple, tuple[float, str, str]] = {}
# Which reads asked the delivery layer to print the unchanged summary instead of the element
# lines. The observation object itself is never replaced: internal decisions, write receipts and
# the MCP renderer keep using the collected observation, with its full text and its own identity.
_SUMMARY = WeakIdentityMap()
_collapsed = 0


def enabled() -> bool:
    """Whether unchanged-summary delivery is switched on for this process."""
    return os.environ.get("COMPUTER_USE_DELIVERY_GATE") == "1"


def stats() -> dict:
    """Collapse counters and retained keys for diagnostics."""
    return {"retained": len(_LAST), "collapsed": _collapsed, "enabled": enabled()}


def digest(text: str) -> str:
    """Compare rendered text while normalizing only the reported capture interval."""
    import hashlib

    normalized = _CAPTURE_INTERVAL.sub("historical capture (<interval> native ns)", text)
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]


def _header(text: str) -> str:
    """Return the identifying first line of a rendered observation."""
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


def note(controller, instance, view: str, observation, *, full: bool = False):
    """Decide what the delivery layer prints for this observation, leaving the object untouched."""
    global _collapsed
    if not enabled() or view not in ("tree", "both"):
        return observation
    text = getattr(observation, "text", None) or ""
    if not text.strip():
        return observation
    key = (getattr(controller.transport, "session", None), getattr(instance, "selector", None), view)
    current, now = digest(text), time.monotonic()
    for stale in [entry for entry, (expiry, _, _) in _LAST.items() if expiry <= now]:
        _LAST.pop(stale, None)
    if full:
        # An explicit `full` request asks for the whole tree and is never folded, but what it
        # delivered is now the last thing the caller saw: a later plain read must compare against
        # this text, not against an older baseline it never observed.
        _remember(key, now, current, text)
        _SUMMARY.delete(observation)
        diagnostic({"kind": "observation_delivery_gate", "result": "full", "view": view, "baseline": "updated"})
        return observation
    retained = _LAST.get(key)
    if retained is not None and retained[1] == current:
        _collapsed += 1
        diagnostic({"kind": "observation_delivery_gate", "result": "unchanged", "view": view})
        _SUMMARY.set(observation, (
            f"{_header(text)}\n"
            "Tree: unchanged. Identical to the previous observation of this application; "
            "reuse the element references from that message, they still address the same elements."
        ))
        return observation
    _SUMMARY.delete(observation)
    _remember(key, now, current, text)
    diagnostic({"kind": "observation_delivery_gate", "result": "full", "view": view})
    return observation


def summary_for(observation) -> str | None:
    """The unchanged summary this read asked the text delivery to print, if any."""
    return _SUMMARY.get(observation) if enabled() else None


def _remember(key: tuple, now: float, current: str, text: str) -> None:
    """Retain what this application and view last delivered, bounding age and key count."""
    while len(_LAST) >= _MAX_KEYS and key not in _LAST:
        oldest = min(_LAST, key=lambda entry: _LAST[entry][0])
        _LAST.pop(oldest, None)
    _LAST[key] = (now + _TTL_S, current, text)
