# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One-axis, bounded feedback corrections within a single existing drag gesture."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from math import isfinite
from typing import Literal, Protocol


def _finite(value):
    return type(value) in (int, float) and isfinite(value)


@dataclass(frozen=True)
class DragSample:
    """One acquisition in the original window, target and coordinate mapping (scope).

    seq increases on capture. All coordinates, including pointer, must already
    be in the gesture's input space. Native DragState.position is in screen
    points, so it cannot stand in for an image-space pointer. Use None when
    either landmark is lost or ambiguous.
    """

    seq: int
    scope: str
    pointer: tuple[float, float]
    position: float | None
    goal: float | None

    def __post_init__(self):
        if type(self.seq) is not int or self.seq < 0:
            raise ValueError("A drag sample requires a nonnegative capture sequence")
        if not isinstance(self.scope, str) or not self.scope:
            raise ValueError("A drag sample requires a scope")
        if not isinstance(self.pointer, tuple) or len(self.pointer) != 2 or not all(map(_finite, self.pointer)):
            raise ValueError("Expected a finite pointer pair")
        if any(value is not None and not _finite(value) for value in (self.position, self.goal)):
            raise ValueError("Landmarks must be finite or missing")

    @property
    def error(self) -> float | None:
        if self.position is None or self.goal is None:
            return None
        return self.goal - self.position


@dataclass(frozen=True, kw_only=True)
class ServoConfig:
    """Limits for a control with a known positive position-to-pointer response."""

    axis: Literal["x", "y"] = "x"
    gain: float = 0.6
    max_step: int = 12
    tolerance: float = 2.0
    max_moves: int = 6
    max_reads: int = 3
    reserve_ms: int = 100

    def __post_init__(self):
        if self.axis not in ("x", "y") or not _finite(self.gain) or self.gain <= 0:
            raise ValueError("Select axis x or y and a positive finite gain")
        if not _finite(self.tolerance) or self.tolerance < 0:
            raise ValueError("Tolerance must be finite and nonnegative")
        for value in (self.max_step, self.max_moves, self.max_reads, self.reserve_ms):
            if type(value) is not int or value <= 0:
                raise ValueError("Step, move, read and reserve limits must be positive integers")


@dataclass(frozen=True)
class ServoDecision:
    action: Literal["move", "read", "release", "stop"]
    reason: str
    target: tuple[float, float] | None = None


@dataclass(frozen=True)
class ServoResult:
    """The separate release receipt and post-release observation determine the outcome."""

    success: bool
    reason: str
    moves: tuple[object, ...]
    final: DragSample | None
    release_receipt: object


class DragServo:
    """Pure step controller, including for hosts requiring per-image delivery.

    Execute each move once, then supply fresh evidence from that gesture.
    A read requests only a new observation. On stop, clean up the original
    hold. On release, also check the final state with verify().
    """

    def __init__(self, config: ServoConfig = ServoConfig()):
        self.config = config
        self._last: DragSample | None = None
        self._pending = False
        self._increasing = 0
        self._stable = 0
        self._moves = 0
        self._reads = 0
        self._terminal: ServoDecision | None = None

    def _finish(self, reason):
        action = "release" if reason == "aligned" else "stop"
        self._terminal = ServoDecision(action, reason)
        return self._terminal

    def _read(self, reason):
        if self._reads >= self.config.max_reads:
            return self._finish("read_limit")
        self._reads += 1
        return ServoDecision("read", reason)

    def update(self, sample: DragSample) -> ServoDecision:
        if self._terminal is not None:
            return ServoDecision("stop", "finished")
        previous = self._last
        if previous is not None:
            if sample.scope != previous.scope:
                return self._finish("scope_changed")
            if sample.seq <= previous.seq:
                return self._read("stale_frame")
        self._last = sample
        error = sample.error
        if error is None:
            return self._finish("target_lost")
        if self._pending:
            # A moving pointer alone is not evidence of the object's response.
            if sample.position == previous.position:
                return self._read("awaiting_response")
            self._pending = False
            self._increasing = self._increasing + 1 if abs(error) > abs(previous.error) else 0
            if self._increasing >= 2:
                return self._finish("diverging")
        if abs(error) <= self.config.tolerance:
            self._stable += 1
            return self._finish("aligned") if self._stable >= 2 else self._read("confirm_alignment")
        return self._move(sample, error)

    def _move(self, sample, error):
        if self._moves >= self.config.max_moves:
            return self._finish("move_limit")
        step = self.config.max_step
        delta = max(-step, min(step, round(self.config.gain * error)))
        if delta == 0:
            return self._finish("below_resolution")
        x, y = sample.pointer
        target = (x + delta, y) if self.config.axis == "x" else (x, y + delta)
        self._stable = self._reads = 0
        self._moves += 1
        self._pending = True
        return ServoDecision("move", "correct", target)

    def verify(self, final: DragSample) -> str:
        """Only a subsequent measurement can confirm the release outcome."""
        if self._terminal is None or self._terminal.action != "release":
            return "not_aligned"
        if final.scope != self._last.scope:
            return "scope_changed"
        if final.seq <= self._last.seq:
            return "stale_verification"
        if final.error is None:
            return "target_lost"
        return "verified" if abs(final.error) <= self.config.tolerance else "changed_after_release"


class _Gesture(Protocol):
    def status(self) -> Mapping:
        """Return the active gesture identity, phase and remaining time."""

    def move_and_observe(self, target: tuple[float, float]):
        """Move the held pointer and collect a new observation."""

    def release(self):
        """Release the current gesture once."""


class _HeldDrag:
    def __init__(self, gesture, controller, observe, measure, cancelled):
        self.gesture = gesture
        self.controller = controller
        self.observe = observe
        self.measure = measure
        self.cancelled = cancelled
        self.moves = []
        self.identity = None
        self.release_receipt = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        # Preserve the first failure and its drag_feedback on ordinary cleanup
        # errors. Never suppress a new cancellation or process exit on release.
        try:
            self.release_receipt = self.gesture.release()
        except Exception as cleanup_error:
            if exc is None:
                raise
            exc.add_note(f"Drag release also failed: {type(cleanup_error).__name__}: {cleanup_error}")

    def _check(self, state):
        if not isinstance(state, Mapping) or state.get("state") != "holding":
            return "hold_lost"
        identity = state.get("gestureId")
        if not identity or self.identity is not None and identity != self.identity:
            return "gesture_changed"
        self.identity = identity
        remaining = state.get("remainingMs")
        if not _finite(remaining) or remaining <= self.controller.config.reserve_ms:
            return "expiring"
        return None

    def _guard(self):
        if self.cancelled():
            return "cancelled"
        reason = self._check(self.gesture.status())
        return "cancelled" if self.cancelled() else reason

    def drive(self):
        reason = self._guard()
        if reason:
            return reason
        observation = self.observe()
        while not self.cancelled():
            decision = self.controller.update(self.measure(observation))
            if decision.action == "stop":
                return decision.reason
            # Measuring a frame may itself span a cancellation or native expiry.
            reason = self._guard()
            if reason:
                return reason
            if decision.action == "release":
                return decision.reason
            if decision.action == "read":
                observation = self.observe()
                continue
            feedback = self.gesture.move_and_observe(decision.target)
            self.moves.append(feedback)
            if getattr(feedback, "gesture_error", None) is not None:
                return "hold_lost"
            reason = self._check(feedback.gesture)
            if reason:
                return reason
            if getattr(feedback, "observation_error", None) is not None or feedback.observation is None:
                return "observation_incomplete"
            observation = feedback.observation
        return "cancelled"


def run_servo(
    gesture: _Gesture,
    *,
    observe: Callable,
    measure: Callable,
    config: ServoConfig = ServoConfig(),
    cancelled: Callable[[], bool] = lambda: False,
) -> ServoResult:
    """Take ownership of a bound hold, move with feedback and release once.

    Pass an App drag or an equivalent synchronous adapter. observe() reads
    the same window, including after release. measure(observation) converts an
    SDK observation or adapter view into a DragSample. Callbacks must be
    bounded. The original gesture retains all SDK dispatch/delivery checks.
    If the host must first deliver each image, use DragServo one step at a time.
    """
    controller = DragServo(config)
    with _HeldDrag(gesture, controller, observe, measure, cancelled) as held:
        reason = held.drive()
    receipt = held.release_receipt
    if reason == "cancelled" or cancelled():
        return ServoResult(False, "cancelled", tuple(held.moves), None, receipt)
    final = measure(observe())
    if reason == "aligned":
        reason = controller.verify(final)
    return ServoResult(reason == "verified", reason, tuple(held.moves), final, receipt)
