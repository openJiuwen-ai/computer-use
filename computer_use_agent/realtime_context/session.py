# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One bounded, process-local context per authorized window generation."""

import asyncio
from collections import OrderedDict, deque
from threading import RLock
from uuid import uuid4

from .selection import Snapshot, reference, select
from .types import (
    Basis,
    Budget,
    Change,
    Config,
    Control,
    Event,
    Frame,
    Goal,
    Notice,
    Observation,
    Pointer,
    Published,
    Receipt,
    Scope,
    Speech,
    Text,
    now_ms,
)


class Session:
    """Publish synchronously from any thread. Snapshots do not consume other readers' history."""

    def __init__(self, session_id: str, scope: Scope, config: Config, budget: Budget):
        if not session_id or not isinstance(scope, Scope):
            raise ValueError("A session id and a concrete window scope are required")
        self.session_id = session_id
        self.scope = scope
        self.config = config
        self._budget = budget
        self._nonce = uuid4().hex
        self._lock = RLock()
        self._changes = deque()
        self._seen = {}
        self._waiters = {}
        self._seq = self._epoch = self._input = 0
        self._paused = self._closed = False
        self._control_at = -1
        self._frames = []
        self._size = 0
        self._points = []
        self._segments = OrderedDict()
        self._speech = self._partial = None
        self._text = self._goal = self._observation = None
        self._pending = {}
        self._last = None
        self._confirmed = OrderedDict()

    def _basis(self):
        return Basis(self._nonce, self._goal.version if self._goal else 0, self._epoch, self._paused, self._input)

    def is_current(self, basis: Basis) -> bool:
        """Check intent only. The engine must still validate the current receiver and geometry."""
        with self._lock:
            return not self._closed and not self._paused and self._basis() == basis

    def publish(self, event: Event) -> Published:
        if event.scope != self.scope:
            return Published(False, 0, "wrong_scope")
        if len(getattr(event, "text", "")) > self.config.max_text:
            return Published(False, 0, "text_limit")
        if isinstance(event, Frame):
            if len(event.data) > self.config.frame_bytes:
                return Published(False, 0, "frame_limit")
            signature = (event.at_ms, event.frame_id, event.mapping, event.mime, event.content_version)
        else:
            signature = event
        with self._lock:
            if self._closed:
                return Published(False, 0, "closed")
            previous = self._seen.get(event.event_id)
            if previous:
                reason = "duplicate" if previous[1] == signature else "id_conflict"
                return Published(False, previous[0], reason)
            reason = self._apply(event)
            if reason:
                return Published(False, 0, reason)
            self._seq += 1
            change = Change(
                self._seq,
                now_ms(),
                event.kind,
                event.at_ms,
                event.event_id,
                getattr(event, "frame_id", ""),
                None if isinstance(event, Frame) else event,
            )
            self._seen[event.event_id] = (change.seq, signature)
            self._changes.append(change)
            if len(self._changes) > self.config.history:
                del self._seen[self._changes.popleft().event_id]
            self._wake(event.kind)
            return Published(True, change.seq)

    def _apply(self, event):
        if isinstance(event, Frame):
            return self._frame(event)
        if isinstance(event, Pointer):
            self._points.append(event)
            self._points.sort(key=lambda p: p.at_ms)
            del self._points[: -self.config.pointers]
        elif isinstance(event, Speech):
            return self._transcript(event)
        elif isinstance(event, Control):
            if event.at_ms < self._control_at:
                return "stale_control"
            self._control_at = event.at_ms
            self._paused = event.action != "resume"
            self._epoch += 1
        elif isinstance(event, Goal):
            if event.version <= (self._goal.version if self._goal else 0):
                return "stale_goal"
            self._goal = event
        elif isinstance(event, Text):
            if self._text and event.at_ms < self._text.at_ms:
                return "stale_text"
            self._text = event
            self._input += 1
        elif isinstance(event, Observation):
            if not self._observation or event.at_ms >= self._observation.at_ms:
                self._observation = event
        elif isinstance(event, Receipt):
            return self._receipt(event)
        else:
            return "unsupported_event"
        return ""

    def _transcript(self, event):
        previous = self._segments.get(event.segment)
        for active in (self._speech, self._partial):
            if active and active.segment == event.segment:
                previous = active
        if previous:
            regression = previous.final and not event.final
            if regression or event.revision <= previous.revision:
                return "stale_revision"
        if self._speech and event.segment != self._speech.segment and event.span[0] < self._speech.span[0]:
            return "stale_segment"
        self._segments[event.segment] = event
        self._segments.move_to_end(event.segment)
        if len(self._segments) > self.config.history:
            self._segments.popitem(last=False)
        if not event.final:
            if not self._partial or event.span[0] >= self._partial.span[0]:
                self._partial = event
        else:
            if self._partial and (self._partial.segment == event.segment or self._partial.span[0] <= event.span[0]):
                self._partial = None
            self._speech = event
            self._input += 1
        return ""

    def _receipt(self, event):
        key = event.call_id
        if key in self._confirmed:
            return "already_resolved"
        previous = self._pending.get(key)
        if previous and (event.at_ms < previous.at_ms or event.stage == "requested"):
            return "stale_receipt"
        if event.effect in ("none", "confirmed"):
            self._pending.pop(key, None)
            self._confirmed[key] = True
            if len(self._confirmed) > self.config.history:
                self._confirmed.popitem(last=False)
        else:
            if not previous and len(self._pending) >= self.config.pending:
                return "pending_limit"
            self._pending[key] = event
        self._last = event
        return ""

    def _frame(self, event):
        if any(f.frame_id == event.frame_id for f in self._frames):
            return "frame_id_conflict"
        self._frames.append(event)
        self._frames.sort(key=lambda f: f.at_ms)
        self._size += len(event.data)
        if self._within_budget():
            return ""
        # On overflow keep the latest image, then a known referring observation.
        speech = self._partial or self._speech
        anchor = None
        if speech:
            points = [p for p in self._points if p.actor == "user"]
            match, _ = reference(self._frames, points, speech, self.config)
            if match:
                anchor = match.frame
        while not self._within_budget():
            index = 1 if len(self._frames) > 2 and self._frames[0] is anchor else 0
            self._size -= len(self._frames.pop(index).data)
        return ""

    def _within_budget(self):
        return len(self._frames) <= self.config.frames and self._size <= self.config.frame_bytes

    def _check(self, cursor, scope):
        if self._closed:
            raise RuntimeError("Context is closed")
        if scope is not None and scope != self.scope:
            raise ValueError("Scope does not belong to this context")
        if not 0 <= cursor <= self._seq:
            raise ValueError("Cursor outside this session")

    def snapshot(self, *, since: int = 0, budget: Budget | None = None, scope: Scope | None = None) -> Snapshot:
        with self._lock:
            self._check(since, scope)
            cut, basis = self._seq, self._basis()
            frames, points = tuple(self._frames), tuple(self._points)
            changes = tuple(change for change in self._changes if change.seq > since)
            gap = since < cut - len(self._changes)
            speech, partial = self._speech, self._partial
            text, goal, observation = self._text, self._goal, self._observation
            pending, last = tuple(self._pending.values()), self._last
        budget = budget or self._budget
        images, missing = select(frames, points, speech, self.config, budget)
        return Snapshot(
            self.session_id,
            self.scope,
            cut,
            basis,
            changes,
            gap,
            images,
            missing,
            speech,
            partial,
            text,
            goal,
            observation,
            pending,
            last,
            budget,
        )

    def _wake(self, kind=None):
        for signal, (loop, kinds) in tuple(self._waiters.items()):
            if kind is None or not kinds or kind in kinds:
                del self._waiters[signal]
                if not loop.is_closed():
                    try:
                        loop.call_soon_threadsafe(signal.set)
                    except RuntimeError:
                        if not loop.is_closed():
                            raise

    async def subscribe(self, *, after: int = 0, kinds=(), scope: Scope | None = None):
        """Replay retained changes, then wait. No task or per-subscriber frame queue."""
        loop = asyncio.get_running_loop()
        kinds = frozenset(kinds)
        while True:
            signal = asyncio.Event()
            with self._lock:
                if self._closed:
                    return
                self._check(after, scope)
                gap = after < self._seq - len(self._changes)
                found = frozenset(c.kind for c in self._changes if c.seq > after and (not kinds or c.kind in kinds))
                after = self._seq
                if not (found or gap):
                    self._waiters[signal] = (loop, kinds)
            if found or gap:
                yield Notice(after, found, gap)
                continue
            try:
                await signal.wait()
            finally:
                with self._lock:
                    self._waiters.pop(signal, None)

    def close(self):
        """Stop notifications and drop session references. Callers own any outstanding snapshots."""
        with self._lock:
            self._closed = True
            self._wake()
            self._changes.clear()
            self._seen.clear()
            self._frames.clear()
            self._points.clear()
            self._segments.clear()
            self._pending.clear()
            self._confirmed.clear()
            self._size = 0
            self._speech = self._partial = self._last = None
            self._text = self._goal = self._observation = None


def open_session(
    session_id: str, *, scope: Scope, config: Config | None = None, budget: Budget | None = None
) -> Session:
    return Session(session_id, scope, config or Config(), budget or Budget())
