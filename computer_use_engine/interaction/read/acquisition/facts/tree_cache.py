# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bounded reuse of one collected native tree batch while the application generation is unchanged.

The driver already keeps a process-lifetime ``NativeAppObserver`` per application and stamps
every ``roots``/``surfaces`` reply with ``appChange.token`` (``<incarnation>:<epoch>``). The
epoch advances only on real AX notifications, so the token is a change signal, never a read
counter. This module turns that token into a cache key for the expensive full-window
``nodes`` walk: the same generation means "nothing was reported since the last collection",
so the previous batch may be replayed instead of walking the tree again.

Correctness boundaries:
    * The token is only necessary evidence, not sufficient: applications that do not post
      notifications can keep one epoch while their content changes. The caller therefore
      only reuses a batch when no write happened in this read (``reading_write_result``) and
      the observation is still within its short lifetime.
    * Only whole-window collections are reusable. Element-scoped, paged and post-write reads
      always collect fresh facts.
"""

from __future__ import annotations

import os
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import replace
from typing import TYPE_CHECKING, NamedTuple

from computer_use.diagnostics import diagnostic

if TYPE_CHECKING:
    from computer_use.interaction.read.acquisition.facts.model import CollectedFacts

# The generation observed for the read currently in flight, published by the view pipeline.
GENERATION: ContextVar[dict | None] = ContextVar("native_tree_generation", default=None)
# Set while a member whose earlier capture was explicitly invalidated is collected again.
FORCED: ContextVar[bool] = ContextVar("native_tree_forced", default=False)

_TTL_S = 30.0
_MAX_ENTRIES = 8
_entries: dict[tuple, tuple[float, CollectedFacts]] = {}
_hits = 0
_misses = 0

# Issue text the driver uses for a batch that stopped early for a reason that may pass:
# a spent collection budget, a native timeout, or content it could not enumerate yet.
_TRANSIENT_HINTS = (
    "budget", "deadline", "timeout", "timed out", "time limit", "clock",
    "exhausted", "unread", "not collected", "incomplete", "still collecting",
)


def enabled() -> bool:
    """Whether tree reuse is switched on for this process.

    Reuse is on unless the operator sets ``COMPUTER_USE_TREE_CACHE=0``: an unchanged
    interface must not be captured twice, so the default has to be the cheap path.
    """
    return os.environ.get("COMPUTER_USE_TREE_CACHE", "1") != "0"


def generation() -> dict | None:
    """The app generation published for the read in flight, when the provider reported one."""
    return GENERATION.get()


def publish(value: dict | None):
    """Publish the read's app generation; returns the reset token for the caller's context."""
    return GENERATION.set(value)


def release(token) -> None:
    """Stop publishing a generation once the read that owned it has finished."""
    GENERATION.reset(token)


def republish(value: dict | None) -> None:
    """Replace the generation in flight after the read's own directory moved on.

    One read can re-query its directory: a closed menu host, a window transition, or a real
    change wakes a refresh that returns a newer ``appChange`` token. The members collected
    after that point must be compared against the generation that produced them, otherwise a
    re-collected window would hit the batch retained under the older token and replay content
    the directory has already declared gone.
    """
    if value is not None:
        GENERATION.set(value)


@contextmanager
def forced():
    """Collect one member again while telling the fact stage that its retained batch is void."""
    token = FORCED.set(True)
    try:
        yield
    finally:
        FORCED.reset(token)


def forced_generation() -> bool:
    """Whether the member in flight had its earlier capture explicitly invalidated."""
    return FORCED.get()


def clear() -> None:
    """Drop every retained batch, for example when the driver session is replaced."""
    _entries.clear()


def discard(instance: str, *, session: str | None = None, surface: str | None = None) -> int:
    """Drop retained batches of one application instance, optionally limited to a single surface."""
    def matches(entry):
        if entry[3] != instance or (session is not None and entry[0] != session):
            return False
        return surface is None or entry[5] == surface

    stale = [entry for entry in _entries if matches(entry)]
    for entry in stale:
        _entries.pop(entry, None)
    if stale:
        diagnostic({"kind": "native_tree_cache", "result": "discard", "instance": instance, "entries": len(stale)})
    return len(stale)


def forget_target(target) -> int:
    """Invalidate the tree of a target whose input may have been dispatched.

    A generation token only proves "no notification reached the observer", which is weaker than
    "the value did not change": a write the observer does not report leaves the pre-write batch
    fresh under the very same token. Invalidating the application's batch before the input is
    dispatched keeps the next read from replaying values from before the write, including paths
    where the write has no automatic post-write observation.
    """
    instance = getattr(target, "instance", None)
    if not isinstance(instance, str) or not instance:
        return 0
    session = getattr(target, "session", None)
    return discard(instance, session=session if isinstance(session, str) else None)


def retainable(facts) -> bool:
    """Whether a collected batch may be reused later without hiding content that was cut short.

    A batch clipped by a spent collection budget, a timeout, or a node the driver could not
    enumerate yet is still delivered as this read's answer, but it must never become the next
    read's answer: the missing part would then persist for as long as the generation does.
    """
    capture = getattr(facts.reply, "capture", None)
    issues = getattr(capture, "collection_issues", None)
    if not callable(issues):
        return True
    try:
        reported = issues() or ()
    except (RuntimeError, TypeError, ValueError):
        return True
    for issue in reported:
        text = " ".join(str(part) for part in issue) if isinstance(issue, (tuple, list)) else str(issue)
        if any(hint in text.lower() for hint in _TRANSIENT_HINTS):
            diagnostic({"kind": "native_tree_cache", "result": "skip", "issue": text[:120]})
            return False
    return True


def stats() -> dict:
    """Retained-entry and hit counters for diagnostics."""
    return {"entries": len(_entries), "hits": _hits, "misses": _misses, "enabled": enabled()}


class CacheKey(NamedTuple):
    """Identity of one whole-window collection inside an unchanged application generation."""

    session: object
    token: object
    incarnation: object
    instance: object
    root_window: object
    surface: object
    node: object
    fields: tuple
    max_nodes: object
    max_depth: object
    scope_kind: object
    options: str


def lookup(key: CacheKey | tuple, plan) -> CollectedFacts | None:
    """Return the retained batch for this key while it is fresh and its generation still matches."""
    global _hits, _misses
    expired = [entry for entry, (expiry, _) in _entries.items() if expiry <= time.monotonic()]
    for entry in expired:
        _entries.pop(entry, None)
    retained = _entries.get(key)
    if retained is None:
        _misses += 1
        return None
    _hits += 1
    # The profile carries the current request scope; the batch itself is the retained one.
    diagnostic({"kind": "native_tree_cache", "result": "hit", "entries": len(_entries), "hits": _hits})
    return replace(retained[1], profile=plan)


def store(key: CacheKey | tuple, facts: CollectedFacts) -> None:
    """Retain this batch for the current generation, bounding both age and entry count."""
    while len(_entries) >= _MAX_ENTRIES:
        oldest = min(_entries, key=lambda entry: _entries[entry][0])
        _entries.pop(oldest, None)
    _entries[key] = (time.monotonic() + _TTL_S, facts)
    diagnostic({"kind": "native_tree_cache", "result": "store", "entries": len(_entries), "token": key[1]})
