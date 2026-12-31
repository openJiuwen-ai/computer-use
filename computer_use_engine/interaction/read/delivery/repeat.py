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
from copy import deepcopy

from computer_use.diagnostics import diagnostic
from computer_use.errors import ComputerUseError
from computer_use.identity import WeakIdentityMap
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.delivery import patch

_TTL_S = 30.0
_MAX_KEYS = 8
# The one rendered field that changes on every read is the capture interval reported for a
# historical window image. Only that field is normalized; every other number in the text --
# including a control whose own title happens to read "Duration 2.0 native ns" -- is compared
# byte for byte.
_CAPTURE_INTERVAL = re.compile(r"historical capture \(\d+\.\d+–\d+\.\d+ native ns\)")
# expiry, digest, rendered text, and the app generation this text was collected at.
_LAST: dict[tuple, tuple[float, str, str, dict | None, object]] = {}
# How many reads in a row were answered without collecting; a real read clears it.
_REPLAYS: dict[tuple, int] = {}
_MAX_REPLAYS = 3
_replayed = 0
# Which reads asked the delivery layer to print the unchanged summary instead of the element
# lines. The observation object itself is never replaced: internal decisions, write receipts and
# the MCP renderer keep using the collected observation, with its full text and its own identity.
_SUMMARY = WeakIdentityMap()
_collapsed = 0


def enabled() -> bool:
    """Whether unchanged-summary delivery is switched on for this process.

    On by default: an unchanged read must not be paid for twice. ``COMPUTER_USE_DELIVERY_GATE=0``
    restores the older full-repeat text for callers that depend on it.
    """
    return os.environ.get("COMPUTER_USE_DELIVERY_GATE", "1") != "0"


def stats() -> dict:
    """Collapse counters and retained keys for diagnostics."""
    return {
        "retained": len(_LAST), "collapsed": _collapsed, "replayed": _replayed, "enabled": enabled(),
    }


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


def unchanged_summary(text: str) -> str:
    """The one summary a read may deliver without collecting anything."""
    return (
        f"{_header(text)}\n"
        "Tree: unchanged. Identical to the previous observation of this application; "
        "reuse the element references from that message, they still address the same elements."
    )


def can_fold(age: float) -> bool:
    """Check the shared delivery policy, independently of a producer's identity rules."""
    return enabled() and 0 <= age < _TTL_S


def from_baseline(previous: str, text: str, *, age: float) -> tuple[str, str]:
    """Select delivery for an explicitly acknowledged tree without publishing a read."""
    if not text.strip():
        return "full", text
    if can_fold(age) and digest(previous) == digest(text):
        return "unchanged", unchanged_summary(text)
    rendered = patch.from_baseline(previous, text, age=age)
    if rendered and len(rendered) < len(text):
        return "patch", rendered
    return "full", text


def note(controller, instance, view: str, observation, *, full: bool = False, generation: dict | None = None):
    """Decide what the delivery layer prints for this observation, leaving the object untouched."""
    global _collapsed
    if view not in ("tree", "both") or not (enabled() or patch.enabled()):
        return observation
    text = getattr(observation, "text", None) or ""
    if not text.strip():
        return observation
    key = _key(controller, instance, view)
    current, now = digest(text), time.monotonic()
    if not enabled():
        return _note_patch(key, view, observation, text, full=full, generation=generation, now=now)
    for stale in [entry for entry, retained in _LAST.items() if retained[0] <= now]:
        _LAST.pop(stale, None)
        _REPLAYS.pop(stale, None)
    if full:
        # An explicit `full` request asks for the whole tree and is never folded, but what it
        # delivered is now the last thing the caller saw: a later plain read must compare against
        # this text, not against an older baseline it never observed.
        _remember(key, now, current, text, generation)
        _SUMMARY.delete(observation)
        if patch.enabled():
            patch.record(key, text, now=now)
        diagnostic({"kind": "observation_delivery_gate", "result": "full", "view": view, "baseline": "updated"})
        return observation
    retained = _LAST.get(key)
    if retained is not None and retained[1] == current:
        _collapsed += 1
        # Refresh the proof after a real read without extending the text lifetime.
        _LAST[key] = (*retained[:3], generation, tree_cache.window_epoch())
        _REPLAYS[key] = 0
        diagnostic({"kind": "observation_delivery_gate", "result": "unchanged", "view": view})
        _SUMMARY.set(observation, unchanged_summary(text))
        if patch.enabled():
            # What this read delivered is the unchanged text, so a later change is differenced
            # against the full tree the caller already holds, not against an older baseline.
            patch.record(key, retained[2], now=now)
        return observation
    _SUMMARY.delete(observation)
    _remember(key, now, current, text, generation)
    if patch.enabled():
        return _note_patch(key, view, observation, text, full=False, generation=generation, now=now)
    diagnostic({"kind": "observation_delivery_gate", "result": "full", "view": view})
    return observation


def _note_patch(key, view: str, observation, text: str, *, full: bool, generation: dict | None, now: float):
    """Report a small change as a patch; every other outcome keeps the full text."""
    if full:
        patch.record(key, text, now=now)
        _SUMMARY.delete(observation)
        diagnostic({"kind": "observation_patch", "result": "full", "view": view, "baseline": "updated"})
        return observation
    rendered = patch.patch(key, text, now=now)
    if rendered is None:
        patch.record(key, text, now=now)
        diagnostic({"kind": "observation_patch", "result": "full", "view": view})
        return observation
    _SUMMARY.set(observation, rendered)
    patch.record(key, text, now=now)
    diagnostic({"kind": "observation_patch", "result": "patch", "view": view, "chars": len(rendered)})
    return observation


def summary_for(observation) -> str | None:
    """The unchanged or patch summary this read asked the text delivery to print, if any."""
    return _SUMMARY.get(observation) if (enabled() or patch.enabled()) else None


def _remember(key: tuple, now: float, current: str, text: str, generation: dict | None = None) -> None:
    """Retain what this application and view last delivered, bounding age and key count."""
    while len(_LAST) >= _MAX_KEYS and key not in _LAST:
        oldest = min(_LAST, key=lambda entry: _LAST[entry][0])
        _LAST.pop(oldest, None)
        _REPLAYS.pop(oldest, None)
    _LAST[key] = (now + _TTL_S, current, text, generation, tree_cache.window_epoch())
    _REPLAYS[key] = 0


def _key(controller, instance, view: str) -> tuple:
    return (getattr(controller.transport, "session", None), getattr(instance, "selector", None), view)


def window_generation(directory):
    """A window subscription covers neither a second window nor directory changes."""
    evidence = tree_cache.window_evidence()
    if not evidence or not directory or directory.get("appChange"):
        return None
    surfaces = directory.get("surfaces", ())
    if len(surfaces) != 1 or directory.get("stopReasons") or not directory.get("rootDiscoveryComplete"):
        return None
    target = evidence["target"]
    row = surfaces[0]
    identity = tuple(row.get(k) for k in ("instance", "window", "surface", "node"))
    if directory.get("session") != target.session or not directory.get("application"):
        return None
    if identity != (target.instance, target.root_window, target.surface, target.node):
        return None
    return dict(evidence, inventory=deepcopy(_inventory(directory)))


def _inventory(directory):
    return {k: v for k, v in directory.items() if k != "observed"}


async def _verify(controller, stamp, directory):
    from computer_use.interaction.read.views import freshness

    if "target" not in stamp:
        return await freshness.await_changes(controller, stamp) if directory is None else None
    if directory is None or stamp.get("inventory") != _inventory(directory):
        return None
    if "nativeReadEvents" not in controller.transport.capabilities or not tree_cache.current_window(stamp):
        return None
    try:
        verdict = await freshness.await_changes(controller, stamp, delay_ms=1)
    except ComputerUseError as error:
        if not tree_cache.recoverable_probe_error(error):
            raise
        return None
    if verdict.events or verdict.token or not tree_cache.current_window(stamp):
        return None
    return verdict


async def replay(controller, instance, view: str, *, full: bool, menu_path=None, related=None, directory=None):
    """Verify application evidence before discovery or window evidence after discovery.

    Replays skip tree collection. A real read refreshes the proof, and the
    replay count bounds reuse even when providers fail to notify.
    """
    global _replayed
    from computer_use.interaction.read.views import freshness  # pylint: disable=import-outside-toplevel

    if not enabled() or not freshness.enabled() or view != "tree":
        # A read that also asked for pixels cannot be answered without a new capture.
        return None
    if full or menu_path is not None or related is not None:
        return None
    key = _key(controller, instance, view)
    entry = _LAST.get(key)
    if entry is None or entry[0] <= time.monotonic() or not isinstance(entry[3], dict):
        return None
    if entry[4] is not tree_cache.window_epoch() or _REPLAYS.get(key, 0) >= _MAX_REPLAYS:
        return None
    verdict = await _verify(controller, entry[3], directory)
    if verdict is None or _LAST.get(key) is not entry or entry[0] <= time.monotonic():
        return None
    if entry[4] is not tree_cache.window_epoch() or verdict.changed or verdict.reason != "timeout":
        diagnostic({
            "kind": "observation_replay", "result": "collect", "reason": verdict.reason,
            "events": verdict.events, "elapsedMs": verdict.elapsed_ms,
        })
        return None
    _replayed += 1
    _REPLAYS[key] = _REPLAYS.get(key, 0) + 1
    diagnostic({
        "kind": "observation_replay", "result": "unchanged", "view": view,
        "token": verdict.token, "elapsedMs": verdict.elapsed_ms, "replays": _REPLAYS[key],
    })
    return freshness.UnchangedObservation(unchanged_summary(entry[2]), verdict.token or entry[3].get("token"))
