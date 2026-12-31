# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Reuse native whole-window facts only against a matching generation.

A directory appChange stamp permits a direct lookup. A driver exposing only
nativeReadEvents must confirm the saved window's opaque change token on the
current lease before every hit. Neither path extends the entry's lifetime.
Without either source, a read always collects new facts.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from threading import RLock
from typing import TYPE_CHECKING, NamedTuple
from weakref import WeakKeyDictionary

from computer_use.diagnostics import diagnostic
from computer_use.errors import ComputerUseError
from computer_use.interaction.read.cache_policy import enabled, incremental

if TYPE_CHECKING:
    from computer_use.interaction.read.acquisition.facts.model import CollectedFacts

# The generation observed for the read currently in flight, published by the view pipeline.
GENERATION: ContextVar[dict | None] = ContextVar("native_tree_generation", default=None)
# Set while a member whose earlier capture was explicitly invalidated is collected again.
FORCED: ContextVar[bool] = ContextVar("native_tree_forced", default=False)
_DESKTOP = ContextVar("desktop_observation", default=None)

_TTL_S = 30.0
# A window subscription can omit provider notifications. Bound that risk
# independently of the directory generation and reserve time for a real walk.
_WINDOW_TTL_S = 1.0
_WALK_RESERVE_MS = 100
_MAX_PROBE_MS = 100
_MIN_PROBE_MS = 20
_write_epoch = object()
_lock = RLock()
_MAX_ENTRIES = 8
_entries: dict[tuple, tuple[float, CollectedFacts]] = {}
# Keep provider payloads out of native facts and use a separate eviction quota.
_surfaces = WeakKeyDictionary()
_hits = 0
_misses = 0

# Issue text the driver uses for a batch that stopped early for a reason that may pass:
# a spent collection budget, a native timeout, or content it could not enumerate yet.
_TRANSIENT_HINTS = (
    "budget", "deadline", "timeout", "timed out", "time limit", "clock",
    "exhausted", "unread", "not collected", "incomplete", "still collecting",
)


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


@dataclass
class DesktopObservation:
    """Evidence for pairing one window's UIA facts with a desktop frame."""

    epoch: object
    verified: bool = False
    collected: bool = False
    sampled_at: float | None = None
    on_sample: Callable[[DesktopObservation], None] | None = None


@contextmanager
def desktop_observation(epoch, on_sample=None):
    """Keep on-demand desktop facts local to one uninterrupted input epoch."""
    observation = DesktopObservation(epoch, on_sample=on_sample) if epoch is not None else None
    token = _DESKTOP.set(observation)
    try:
        yield observation
    finally:
        if observation is not None:
            observation.on_sample = None
        _DESKTOP.reset(token)


def desktop_epoch():
    observation = _DESKTOP.get()
    return observation.epoch if observation else None


def clear() -> None:
    """Drop every retained batch, for example when the driver session is replaced."""
    with _lock:
        global _write_epoch
        _write_epoch = object()
        _entries.clear()
        _surfaces.clear()


def discard(instance: str, *, session: str | None = None, surface: str | None = None) -> int:
    """Drop retained batches of one application instance, optionally limited to a single surface."""
    def matches(entry):
        if entry[3] != instance or (session is not None and entry[0] != session):
            return False
        return surface is None or entry[5] == surface

    with _lock:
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
    # The writer and observer connections have independent instance names.
    # No pending probe may publish a pre-input batch after this boundary.
    global _write_epoch
    with _lock:
        _write_epoch = object()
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
    """Identity of a whole-window collection with app or window freshness evidence."""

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
    write_epoch: object = None
    application: object = None
    desktop: object = None


def window_epoch():
    """Invalidate retained reads across independent observer and writer sessions."""
    return _write_epoch


def _requires_probe(key) -> bool:
    return isinstance(key, CacheKey) and key.token is None


def _obsolete(key):
    return isinstance(key, CacheKey) and key.write_epoch is not None and key.write_epoch is not _write_epoch


def window_lifetime() -> float:
    """Bound any event-backed snapshot independently of the session TTL."""
    return min(_WINDOW_TTL_S, _TTL_S)


def probe_timeout(expiry, remaining_ms):
    """Bound IPC separately from the 1 ms native event wait. Reserve a real walk."""
    ttl_ms = int((expiry - time.monotonic()) * 1000)
    allowance = min(_MAX_PROBE_MS, ttl_ms - 1, remaining_ms - _WALK_RESERVE_MS)
    return allowance if allowance >= _MIN_PROBE_MS else 0


def _retain(entries, key, expiry, value):
    while len(entries) >= _MAX_ENTRIES and key not in entries:
        oldest = min(entries, key=lambda entry: entries[entry][0])
        entries.pop(oldest, None)
    entries[key] = (expiry, value)


def _surface_enabled():
    return incremental() and not forced_generation()


def retain_surface(owner, epoch, expiry, value):
    """Publish only validated provider snapshots. Refresh never extends the lease."""
    with _lock:
        if _surface_enabled() and epoch is _write_epoch and expiry > time.monotonic():
            _retain(_surfaces, owner, expiry, (epoch, value))


def take_surface(owner):
    """Consume once so a failed or cancelled refresh cannot reuse its base."""
    with _lock:
        entry = _candidate(owner, _surfaces)
        _surfaces.pop(owner, None)
        if entry and _surface_enabled() and entry[1][0] is _write_epoch:
            return entry[1][1]
    return None


def _candidate(key, entries=None):
    entries = _entries if entries is None else entries
    with _lock:
        now = time.monotonic()
        for entry in [name for name, (expiry, _) in entries.items() if expiry <= now or _obsolete(name)]:
            entries.pop(entry, None)
        return entries.get(key)


def desktop_candidate(epoch) -> bool:
    """Hint for speculative encoding only. A real lookup must still verify the entry."""
    if epoch is None or not enabled():
        return False
    with _lock:
        for key, (expiry, _) in _entries.items():
            current = isinstance(key, CacheKey) and key.desktop is epoch and not _obsolete(key)
            if current and probe_timeout(expiry, _WALK_RESERVE_MS + _MAX_PROBE_MS):
                return True
    return False


def _hit(retained, plan):
    global _hits
    _hits += 1
    diagnostic({"kind": "native_tree_cache", "result": "hit", "entries": len(_entries), "hits": _hits})
    return replace(retained[1], profile=plan)


def lookup(key: CacheKey | tuple, plan) -> CollectedFacts | None:
    """Return the retained batch for this key while it is fresh and its generation still matches."""
    global _misses
    retained = None if _requires_probe(key) else _candidate(key)
    if retained is None:
        _misses += 1
        return None
    return _hit(retained, plan)


def _window_token(key, facts):
    capture = getattr(facts.reply, "capture", None)
    if capture is None or capture.session != key.session or capture.surface != key.surface:
        return None
    if tuple(capture.roots) != (key.node,):
        return None
    token = capture.change_token
    return token if isinstance(token, str) and token else None


def recoverable_probe_error(error):
    return error.scope_cleanup is None and error.code in {
        "stale_target",
        "observation_incomplete",
        "unsupported_operation",
        "blocked_by_modal",
    }


def unchanged(result):
    return (
        result.get("reason") == "timeout"
        and result.get("events") in ([], ())
        and not result.get("nextToken")
    )


def previous_window(target, stamp):
    """Find the latest same-session baseline for a new application stamp."""
    if not stamp.get("application") or stamp.get("session") != target.session:
        return None
    if not stamp.get("incarnation") or not stamp.get("token"):
        return None
    with _lock:
        for key, entry in reversed(_entries.items()):
            if not isinstance(key, CacheKey) or key.scope_kind != "window":
                continue
            if _obsolete(key) or key.application != stamp["application"]:
                continue
            if key.incarnation != stamp["incarnation"] or entry[1].profile.scope.target != target:
                continue
            if entry[0] > time.monotonic() and stamp["token"] != key.token:
                return key, entry
            break
    return None


def promote(key, entry, updated, reply, epoch):
    """Publish only if neither a write nor a replacement intervened. Keep the old expiry."""
    with _lock:
        if epoch is not _write_epoch or _candidate(key) is not entry:
            return None
        if updated != key and updated in _entries:
            return None
        del _entries[key]
        facts = replace(entry[1], reply=reply)
        _entries[updated] = (entry[0], facts)
    diagnostic({"kind": "native_tree_cache", "result": "refresh", "entries": len(_entries)})
    return facts


def invalidate(key, expected=None):
    """Discard a contradicted batch even if its replacement is incomplete."""
    with _lock:
        if expected is None or _entries.get(key) is expected:
            _entries.pop(key, None)


async def lookup_verified(key: CacheKey, plan, port, timeout_ms: int) -> CollectedFacts | None:
    """Probe with the same read lease. A change, expired subscription or write forces collection."""
    global _misses
    if forced_generation():
        invalidate(key)
        return None
    if not _requires_probe(key):
        return lookup(key, plan)
    entry = _candidate(key)
    if entry is not None:
        token = _window_token(key, entry[1])
        read = plan.scope.request.read
        allowance = probe_timeout(entry[0], timeout_ms)
        if token and allowance:
            try:
                # Desktop validation reads the current sequence, without
                # sleeping for a future notification on a quiet window.
                delay = 0 if key.desktop is not None else 1
                result = await port.wait_for_change(read.token, plan.scope.target, token, delay, allowance)
            except ComputerUseError as error:
                if not recoverable_probe_error(error):
                    raise
                result = {}
            if key.desktop is None and incremental() and result.get("reason") == "event":
                from computer_use.interaction.read.acquisition.facts.refresh import window_reply

                reply = await window_reply(port, plan, entry, result)
                if reply is not None:
                    updated = promote(key, entry, key, reply, key.write_epoch)
                    if updated is not None:
                        return replace(updated, profile=plan)
            with _lock:
                valid = unchanged(result) and key.write_epoch is _write_epoch and _candidate(key) is entry
            if valid:
                return _hit(entry, plan)
        invalidate(key, entry)
    _misses += 1
    return None


def store(key: CacheKey | tuple, facts: CollectedFacts) -> None:
    """Retain this batch for the current generation, bounding both age and entry count."""
    window = _requires_probe(key)
    token = _window_token(key, facts) if window else key[1]
    lifetime = window_lifetime() if window or incremental() else _TTL_S
    with _lock:
        if _obsolete(key):
            return
        if window and (key.write_epoch is None or not token):
            return
        if window and key.desktop is not None:
            # Retired input epochs will never be looked up again. Do not let
            # them displace current batches from other sessions.
            for prior in tuple(_entries):
                same_session = isinstance(prior, CacheKey) and prior.session == key.session
                if same_session and prior.desktop is not None and prior.desktop is not key.desktop:
                    del _entries[prior]
        _retain(_entries, key, time.monotonic() + lifetime, facts)
    diagnostic({"kind": "native_tree_cache", "result": "store", "entries": len(_entries), "token": token})


_tracked = ContextVar("delivery_window_batches", default=None)


@contextmanager
def track_window():
    """Scope evidence to this publication, including child collection tasks."""
    reset = _tracked.set([])
    try:
        yield
    finally:
        _tracked.reset(reset)


def record_batch(key, facts, *, reused=False):
    observation = _DESKTOP.get()
    if observation is not None:
        current = isinstance(key, CacheKey) and key.desktop is observation.epoch
        observation.verified = reused and current and not observation.collected
        # Even with retention disabled a live whole-window reply is a
        # sampling boundary. It cannot authorize a later cache hit.
        if key is None and not reused:
            current = facts.profile.scope.request.scope_kind == "window" and facts.profile.options.get("visible_only")
        # The full provider reply is now available. Numbering and rendering
        # run later and do not sample the UI again. Another batch invalidates
        # this boundary, as does a retained reply from an earlier read.
        observation.sampled_at = time.time() if current and not reused and not observation.collected else None
        observation.collected = True
        if observation.sampled_at is not None and observation.on_sample is not None:
            observation.on_sample(observation)
    batches = _tracked.get()
    if batches is not None and len(batches) < 2:
        batches.append((key, facts.reply))
    return facts


def window_evidence():
    """Only one complete, still retained batch can authorize window replay."""
    batches = _tracked.get()
    if not batches or len(batches) != 1:
        return None
    key, reply = batches[0]
    if not _requires_probe(key):
        return None
    entry = _candidate(key)
    if entry is None or entry[1].reply is not reply:
        return None
    return {
        "target": entry[1].profile.scope.target,
        "token": _window_token(key, entry[1]),
        "cache_key": key,
        "expiry": entry[0],
    }


def current_window(evidence):
    key = evidence["cache_key"]
    if not enabled() or key.write_epoch is not window_epoch():
        return False
    entry = _candidate(key)
    return entry is not None and entry[0] == evidence["expiry"] and _window_token(key, entry[1]) == evidence["token"]
