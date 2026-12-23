# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Follow one record without owning capture, polling, model calls or input."""

from dataclasses import dataclass
from math import isfinite
from typing import Literal

from .model import Box, Candidate, Target, TrackView, When


@dataclass(frozen=True)
class Decision:
    state: Literal["wait", "ready", "handoff"]
    reason: str
    frame_id: str
    at_ms: int
    candidate: Candidate | None = None
    box: Box | None = None  # projected into source coordinates
    stable_ms: int = 0
    score: float | None = None
    alternatives: tuple[Box, ...] = ()
    rechecked: bool = False


def _record(view, target):
    candidates = [c for c in view.candidates if not target.key or c.key == target.key]
    if not candidates:
        return None, "missing_identity"
    labels = set(target.labels)
    rows = [c for c in candidates if labels.issubset(c.labels)]
    if not rows:
        return None, "label_conflict" if target.key and any(c.labels for c in candidates) else "missing_labels"
    if len(rows) > 1:
        return None, "ambiguous"
    matches = [c for c in rows if not target.child or c.child == target.child]
    if not matches:
        return None, "action_changed" if any(c.child for c in rows) else "missing_child"
    return (matches[0], "") if len(matches) == 1 else (None, "ambiguous")


def _condition(candidate, when):
    tests = [(candidate.status, when.status), (candidate.enabled, when.enabled)]
    if candidate.visible is False:
        return "occluded"
    if any(expected is not None and actual is not None and actual != expected for actual, expected in tests):
        return "condition_false"
    if any(expected is not None and actual is None for actual, expected in tests):
        return "condition_unknown"
    return ""


class Watch:
    """One sequenced observer per target. Ready is advisory until recheck with a fresh observation."""

    def __init__(self, first: TrackView, target: Target, *, timeout_ms: int, when: When):
        if timeout_ms <= 0:
            raise ValueError("Timeout must be positive")
        self.target = target
        self.when = when
        self.deadline_ms = first.at_ms + timeout_ms
        self._scope = first.window, first.generation
        self._geometry = first.mapping, first.transform
        self._frame_ids = set()
        self._last_ms = -1
        self._start = None
        self._last = None
        self._tracker = None
        if target.box:
            from .pixels import PixelTracker

            if not first.png:
                raise ValueError("A visual binding requires the initial pixels")
            self._tracker = PixelTracker(first.png, target.box, container=target.container, anchor=target.anchor)
        self.update(first)

    @classmethod
    def bind(cls, first: TrackView, target: Target, *, timeout_ms: int = 30000, when: When | None = None):
        return cls(first, target, timeout_ms=timeout_ms, when=when or When())

    @property
    def scope(self) -> tuple[str, int]:
        return self._scope

    @property
    def latest(self) -> Decision:
        return self._last

    def _result(self, view, state, reason, candidate=None, **evidence):
        if state == "handoff" or (state == "wait" and reason != "stabilizing"):
            self._start = None
        box = view.transform.project(candidate.box) if candidate and candidate.box else None
        duration = view.at_ms - self._start if self._start is not None else 0
        self._last = Decision(state, reason, view.frame_id, view.at_ms, candidate, box, duration, **evidence)
        return self._last

    def _evaluate(self, view, rechecking):
        gap = view.discontinuity or view.at_ms - self._last_ms > self.when.max_gap_ms
        if gap:
            self._start = None
        self._last_ms = view.at_ms
        self._frame_ids.add(view.frame_id)
        evidence = {}
        if self._tracker:
            if not view.png:
                return self._result(view, "wait", "missing_pixels")
            if (view.mapping, view.transform) != self._geometry:
                return self._result(view, "handoff", "mapping_changed")
            match = self._tracker.update(view.png, discontinuity=gap)
            evidence = {"score": match.score, "alternatives": match.alternatives}
            if not match.box:
                return self._result(view, "handoff", match.reason, **evidence)
            candidate = Candidate(box=match.box)
        else:
            candidate, problem = _record(view, self.target)
            if problem:
                state = "wait" if problem.startswith("missing_") else "handoff"
                return self._result(view, state, problem)
        condition = _condition(candidate, self.when)
        if condition:
            return self._result(view, "wait", condition, candidate, **evidence)
        if self._start is None:
            self._start = view.at_ms
        if view.at_ms == self._start or view.at_ms - self._start < self.when.stable_ms:
            return self._result(view, "wait", "stabilizing", candidate, **evidence)
        return self._result(
            view, "ready", "verified" if rechecking else "stable", candidate, rechecked=rechecking, **evidence
        )

    def _accept(self, view: TrackView, rechecking: bool):
        if self._last and self._last.state == "handoff":
            return self._last
        if (view.window, view.generation) != self._scope:
            return self._result(view, "handoff", "window_changed")
        if view.at_ms >= self.deadline_ms:
            return self._result(view, "handoff", "deadline")
        if view.at_ms <= self._last_ms or view.frame_id in self._frame_ids:
            return Decision("wait", "stale_frame", view.frame_id, view.at_ms)
        return self._evaluate(view, rechecking)

    def update(self, view: TrackView) -> Decision:
        return self._accept(view, False)

    def recheck(self, decision: Decision, fresh: TrackView) -> Decision:
        if decision is not self._last or decision.state != "ready" or decision.rechecked:
            return Decision("wait", "superseded", fresh.frame_id, fresh.at_ms)
        return self._accept(fresh, True)


@dataclass(frozen=True)
class Motion:
    """A conservative margin for smooth motion, in projected source pixels."""

    error_px: float = 0.0
    speed_px_s: float = 0.0
    delivery_ms: int = 0

    def __post_init__(self):
        if any(not isfinite(v) or v < 0 for v in (self.error_px, self.speed_px_s, self.delivery_ms)):
            raise ValueError("Expected finite nonnegative motion bounds")

    def safe_point(self, decision: Decision, *, now_ms: int, exposed: bool) -> tuple[int, int] | None:
        box = decision.box
        if not box or not exposed:
            return None
        if not decision.rechecked or now_ms < decision.at_ms:
            return None
        margin = self.error_px + self.speed_px_s * (now_ms - decision.at_ms + self.delivery_ms) / 1000
        if margin >= min(box.width, box.height) // 2:
            return None
        return box.center
