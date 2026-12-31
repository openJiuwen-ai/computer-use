"""One background sampler and one ordered writer for a shared desktop."""

from __future__ import annotations

import math
import sys
import threading
import time
import traceback
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import chain
from pathlib import Path

from computer_use import ActionImpact, Frame

from .desktop import Desktop, Observation, Screenshot
from .protocol import lines, parse

MENU_SETTLE_MS = 330
_CLICK_FOCUS_SECONDS = 0.20


@dataclass(frozen=True, slots=True)
class Receipt:
    request: str
    frame_id: int
    started_ns: int
    dispatch_ns: int | None
    finished_ns: int
    status: str
    detail: str
    code: str | None = None
    effect: str | None = None
    impact: ActionImpact | None = field(default=None, repr=False)
    action_receipt: object | None = field(default=None, repr=False)
    feedback: dict = field(default_factory=dict, repr=False)
    _owner: object = field(default=None, repr=False)
    failure: dict | None = field(default=None, repr=False, compare=False)

    def belongs_to(self, owner: object) -> bool:
        return self._owner is owner

    @property
    def ok(self) -> bool:
        """Whether the SDK accepted the operation. Task success needs separate evidence."""
        return self.status in {"verified", "dispatched", "requested", "read"}


@dataclass(frozen=True, slots=True)
class Event:
    seq: int
    at_ns: int
    kind: str
    frame_id: int | None
    request: str = ""
    detail: str = ""
    receipt: Receipt | None = None
    started_ns: int | None = None
    image_id: str | None = None
    confirmed_at: float | None = None


class Runtime:
    """Use as a context manager. Share one instance and pass the decision frame explicitly."""

    def __init__(
        self,
        mode: str = "hybrid",
        *,
        app: str | None = None,
        title: str | None = None,
        interval: float | None = 0.18,
        prefer_diff: bool = False,
        allow_image_fallback: bool = False,
        activate_controls: bool = False,
        task_pointer: bool = False,
        thumbnail_size: tuple[int, int] | None = None,
        action_gap: float = 0.05,
        max_side: int = 1600,
        history: int = 2048,
        frame_history: int = 8,
    ):
        if mode not in {"ax", "image", "hybrid"}:
            raise ValueError("Expected ax, image or hybrid")
        if bool(app) != bool(title) or (app and mode != "hybrid"):
            raise ValueError("Window scope requires an app, an exact title and hybrid mode")
        if interval is not None and (not math.isfinite(interval) or interval <= 0):
            raise ValueError("Expected a finite positive sample interval in seconds")
        if not math.isfinite(action_gap) or action_gap < 0:
            raise ValueError("Expected a finite nonnegative action gap in seconds")
        if not all(isinstance(n, int) and n > 0 for n in (max_side, history, frame_history)):
            raise ValueError("Expected positive image and history limits")
        if thumbnail_size is not None and (
            len(thumbnail_size) != 2
            or not all(isinstance(n, int) and not isinstance(n, bool) and n > 0 for n in thumbnail_size)
        ):
            raise ValueError("Expected a positive thumbnail width and height")
        self._thumbnail_size = thumbnail_size
        self._activate_controls = activate_controls
        self._task_pointer = task_pointer
        # A patch is only meaningful when the caller sees every observation.
        if prefer_diff and interval is not None:
            raise ValueError("SDK diffs require on-demand observation (interval=None)")
        self._prefer_diff = prefer_diff
        self._allow_image_fallback = allow_image_fallback
        self._app, self._title = app, title
        self._requested = False
        self._mode, self._max_side = mode, max_side
        self._interval, self._gap = interval, action_gap
        self._owner = object()
        self._state = threading.Condition()
        self._batch = threading.Lock()
        self._input = threading.Lock()
        self._capture = threading.Lock()
        self._closed = False
        self._desktop: Desktop | None = None
        self._thread = None
        self._events = deque(maxlen=history)
        self._cursor = 0
        self._frames = deque(maxlen=frame_history)
        self._error = None
        # Timestamps measure latency. Receipt order determines freshness even
        # when the clock returns the same tick for two samples.
        self._epoch = 0
        self._published_epoch = -1
        self._floor = 0.0
        self._ready = 0.0
        self._keyboard_ready = 0.0

    def __enter__(self):
        with self._state:
            if self._closed or self._thread:
                raise RuntimeError("Runtime instances are single-use")
            self._desktop = Desktop(
                self._mode,
                self._max_side,
                app=self._app,
                title=self._title,
                prefer_diff=self._prefer_diff,
                allow_image_fallback=self._allow_image_fallback,
                on_demand=self._interval is None,
                thumbnail_size=self._thumbnail_size,
                activate_controls=self._activate_controls,
                task_pointer=self._task_pointer,
            )
            self._thread = threading.Thread(target=self._sample, name="computer-use-observer", daemon=True)
            try:
                self._thread.start()
            except BaseException:
                self._closed = True
                self._desktop.close()
                raise
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        """Wake observers and finish any in-flight SDK call. Never wait for a network iterator."""
        with self._state:
            if self._closed:
                return
            self._closed = True
            self._state.notify_all()
        if self._thread:
            self._thread.join()
            with self._input:
                self._desktop.close()

    def _active(self):
        if self._closed or not self._thread:
            raise RuntimeError("Runtime is not active. Use 'with Runtime(...) as runtime'")

    def _wait(self, ready, timeout):
        # On Windows before Python 3.13 Condition.wait_for uses a coarse clock.
        # A notification from the other lane must not shorten this deadline.
        deadline = None if timeout is None else time.perf_counter() + timeout
        while not ready():
            remaining = None if deadline is None else deadline - time.perf_counter()
            if remaining is not None and remaining <= 0:
                return False
            self._state.wait(remaining)
        return True

    def _record(self, kind, frame_id, **fields):
        with self._state:
            self._cursor += 1
            event = Event(self._cursor, time.perf_counter_ns(), kind, frame_id, **fields)
            self._events.append(event)
            return event

    def events_since(self, cursor: int = 0) -> tuple[Event, ...]:
        """Return retained events newer than cursor. A sequence gap indicates eviction."""
        with self._state:
            return tuple(event for event in self._events if event.seq > cursor)

    def frames_since(self, frame_id: int = 0) -> tuple[Observation, ...]:
        """Nonblocking access to recent samples, including intermediate feedback during inference."""
        with self._state:
            return tuple(frame for frame in self._frames if frame.id > frame_id)

    def _sample(self):
        seq = 0
        while True:
            with self._state:
                if self._closed:
                    return
                if self._interval is None:
                    self._state.wait_for(lambda: self._closed or self._requested)
                    if self._closed:
                        return
                    self._requested = False
                floor, epoch = self._floor, self._epoch
                began = time.perf_counter_ns()
            seq += 1
            try:
                with self._capture:
                    frame = self._desktop.sample(self._owner, seq, floor)
                error = None
            except Exception as exc:  # noqa: BLE001 - publish failures to observers instead of losing the worker
                frame = None
                error = exc
            with self._state:
                if self._closed:
                    return
                detail = f"{type(error).__name__}: {error}" if error is not None else ""
                if epoch != self._epoch:
                    # The input crossed this sample. It cannot be the post-input observation.
                    self._record("crossed", seq, started_ns=began, detail=detail)
                    self._requested = True
                    continue
                self._error = error
                if frame is None:
                    self._record("capture_error", seq, started_ns=began, detail=detail)
                else:
                    self._published_epoch = epoch
                    self._frames.append(frame)
                    pixels = frame.image.frame if frame.image else None
                    self._record(
                        "observation",
                        seq,
                        started_ns=began,
                        detail="\n".join(frame.issues),
                        image_id=pixels.frame_id if pixels else None,
                        confirmed_at=pixels.confirmed_at if pixels else None,
                    )
                self._state.notify_all()
                if self._interval is None:
                    continue
                remaining = self._interval - (time.perf_counter_ns() - began) / 1e9
                self._wait(lambda epoch=epoch: self._closed or epoch != self._epoch, timeout=max(0, remaining))

    @property
    def scope(self) -> str:
        """The requested device scope, fixed for this runtime."""
        return "window" if self._app else "desktop"

    def latest_image(self) -> Frame | Screenshot:
        """Read only pixels after the last dispatch. This does not publish a decision frame."""
        with self._input, self._capture:
            with self._state:
                self._active()
                floor = self._floor
            return self._desktop.latest_image(floor)

    def observe(self, *, after: Observation | Receipt | None = None, timeout: float | None = None) -> Observation:
        """Return a published sample, waiting for one begun after the specified frame or receipt."""
        if after is not None and not after.belongs_to(self._owner):
            raise ValueError("Observation or receipt belongs to another runtime")
        with self._state:
            self._active()

            def ready():
                return (
                    self._closed
                    or self._error
                    or (
                        self._published_epoch == self._epoch
                        and (not isinstance(after, Observation) or self._frames[-1].id > after.id)
                    )
                )

            if self._interval is None and (self._error or not ready()):
                self._error = None
                self._requested = True
                self._state.notify_all()
            if not self._wait(ready, timeout):
                raise TimeoutError("No matching desktop observation yet")
            self._active()
            if self._error is not None:
                raise RuntimeError(f"{type(self._error).__name__}: {self._error}") from self._error
            return self._frames[-1]

    def execute(self, line: str, *, frame: Observation, cancel: threading.Event | None = None) -> Receipt:
        """Execute exactly one command relative to the frame supplied to the decision maker."""
        with self._batch:
            return self._execute(line, frame, cancel)

    def execute_stream(self, chunks: Iterable[str], *, frame: Observation) -> tuple[Receipt, ...]:
        """Take text deltas. The first complete line acquires the writer until batch completion."""
        return self.execute_batch(lines(chunks), frame=frame)

    def execute_batch(self, commands: Iterable[str], *, frame: Observation) -> tuple[Receipt, ...]:
        """Consume complete commands in order. Return control on the first tool failure."""
        if isinstance(commands, str):
            raise TypeError("Pass an iterable of command lines or use execute_stream for text")
        source = iter(commands)
        try:
            first = next(source)
        except StopIteration:
            return ()
        results = []
        with self._batch:
            for line in chain((first,), source):
                receipt = self._execute(line, frame)
                results.append(receipt)
                if not receipt.ok:
                    break
        return tuple(results)

    def _execute(self, line: str, frame: Observation, cancel=None) -> Receipt:
        with self._input:
            with self._state:
                self._active()
                if not frame.belongs_to(self._owner):
                    raise ValueError("Decision frame belongs to another runtime")
                started = self._record("request", frame.id, request=line).at_ns
            dispatch = None
            feedback = {}
            effect = code = impact = action_receipt = failure = None
            try:
                command = parse(line)
                lookup = command.op in {"list_apps", "list_windows"}
                if not lookup:
                    with self._state:
                        ready = self._ready
                        if command.op in {"type", "paste", "key"}:
                            ready = max(ready, self._keyboard_ready)
                        self._wait(lambda: self._closed, ready - time.perf_counter())
                        self._active()
                with self._desktop.prepare(command, frame) as (send, feedback):
                    with self._state:
                        self._active()
                        if cancel is not None and cancel.is_set():
                            raise RuntimeError("Input cancelled before dispatch")
                        if not lookup:
                            dispatch = self._record("dispatch", frame.id, request=line).at_ns
                    result = send()
                    if lookup:
                        status, detail = "read", ""
                        feedback["result"] = result
                    elif isinstance(result, dict):
                        status = result.pop("status")
                        detail = result.get("method", "")
                        feedback.update(result)
                    elif command.op == "open" and command.window is None:
                        status, detail = "requested", str(result.preparation or "Foreground read returned")
                    else:
                        status, detail, impact = result.status, result.detail, result.impact
                        feedback["observation"] = getattr(result, "observation_status", None)
                        reason = getattr(result, "observation_error", None)
                        if reason:
                            feedback["observation_error"] = str(reason)
            except Exception as error:  # noqa: BLE001 - a failed SDK call may have already sent input
                status = "error"
                # No exception text, source lines, arguments or live traceback references on the log channel.
                failure = {
                    "type": type(error).__name__,
                    "frames": [
                        f"{Path(f.f_code.co_filename).name}:{line} {f.f_code.co_name}"
                        for f, line in traceback.walk_tb(error.__traceback__)
                    ],
                }
                code = getattr(error, "code", type(error).__name__)
                detail = str(error) or type(error).__name__
                effect = getattr(error, "effect", "unknown" if dispatch else "none")
                impact = getattr(error, "impact", None)
                action_receipt = getattr(error, "action_receipt", None)
                activation = getattr(error, "activation", None)
                if activation:
                    feedback["activation"] = activation
            if feedback.get("method") == "Element.activate":
                # A preference cannot prove how the original element was activated.
                steps = (attempt.actual for attempt in getattr(impact, "attempts", ()) if attempt.actual)
                effects = (effect for step in steps for effect in step.effects)
                invoked = {e.mechanism for e in effects if e.stage == "input" and e.state == "invoked"}
                feedback["semantic"] = "AXPress" in invoked if invoked else None
            with self._state:
                finished = time.perf_counter_ns()
                if dispatch is not None:
                    # Top up only the time until the next input. Observations need not wait.
                    gap = self._gap
                    menu_click = command.op == "click" and not command.button and feedback.get("role") == "menu_item"
                    if menu_click and status in {"verified", "dispatched"}:
                        gap = max(gap, MENU_SETTLE_MS / 1000)
                    now = time.perf_counter()
                    self._ready = now + gap
                    # A global click may have returned before AppKit installs the new key receiver.
                    # Charge only the unelapsed part to keyboard input, never to reads or more clicks.
                    if sys.platform == "darwin" and not self._app and command.op in {"click", "double", "right_click"}:
                        self._keyboard_ready = now + _CLICK_FOCUS_SECONDS
                    self._floor = time.time()
                receipt = Receipt(
                    line,
                    frame.id,
                    started,
                    dispatch,
                    finished,
                    status,
                    detail,
                    code=code,
                    effect=effect,
                    impact=impact,
                    action_receipt=action_receipt,
                    feedback=feedback,
                    _owner=self._owner,
                    failure=failure,
                )
                self._record("receipt", frame.id, request=line, receipt=receipt)
                self._epoch += 1
                self._error = None
                self._state.notify_all()
                return receipt
