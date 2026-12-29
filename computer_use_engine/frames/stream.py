# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Synchronous subscription over a shared, latest-only capture ring."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import RLock

from computer_use.diagnostics import local_failure
from computer_use.session.image_coordinates import ImageCoordinates

from .layout import FLAG_ENDED, FLAG_GEOMETRY
from .metadata import ImageMetadata
from .ring import frame_clock_ns


@dataclass(frozen=True)
class Frame:
    """One captured image and the facts needed to use its pixels."""

    frame_id: str
    captured_at: float
    confirmed_at: float
    changed: bool
    kind: str
    window_id: int
    pid: int
    width: int
    height: int
    origin: tuple[float, float]
    scale: tuple[float, float]
    dirty: tuple[tuple[int, int, int, int], ...]
    pixels: bytes
    confirmed_monotonic: float | None = None
    _renderer: Callable | None = field(default=None, repr=False, compare=False)
    _content_key: object | None = field(default=None, repr=False, compare=False)
    captured_monotonic_ns: int | None = field(default=None, kw_only=True)
    confirmed_monotonic_ns: int | None = field(default=None, kw_only=True)
    read_started_monotonic_ns: int | None = field(default=None, kw_only=True, compare=False)

    @property
    def metadata(self) -> ImageMetadata:
        size = self.width, self.height
        return ImageMetadata(
            source="stream", kind=self.kind, frame_id=self.frame_id, content_version=self.frame_id,
            source_size=size, source_rect=(0, 0, *size), mapping=ImageCoordinates(size, size),
            window_id=self.window_id or None, pid=self.pid or None,
            captured_at=self.captured_at, confirmed_at=self.confirmed_at,
            captured_monotonic_ns=self.captured_monotonic_ns, confirmed_monotonic_ns=self.confirmed_monotonic_ns,
            read_started_monotonic_ns=self.read_started_monotonic_ns, changed=self.changed, dirty=self.dirty,
        )

    def screen_point(self, x, y):
        """Map a frame pixel to the screen point used by desktop clicks."""
        return (self.origin[0] + x / self.scale[0], self.origin[1] + y / self.scale[1])

    def rendering_context(self) -> tuple[object, Callable | None]:
        """Return the content owner and optional encoder used by the SDK output cache."""
        return self._content_key or self, self._renderer

    def render(self, spec):
        """Render these exact pixels using a generic image specification."""
        from .output import render_frame

        return render_frame(self, spec)


class FrameStream:
    """Each subscription has its own cursor, including when sharing a producer."""

    def __init__(
        self, ring, stop, *, renderer=None, validate=None, renew=None, confirm=None, monotonic=True, max_age_ns=None,
    ):
        self._ring = ring
        self._stop = stop
        self._renderer = renderer
        self._validate = validate
        self._renew = renew
        self._confirm = confirm
        self._max_age_ns = max_age_ns
        self._monotonic = monotonic
        self._lock = RLock()
        self._closed = False
        self._invalid = False
        self._seen = 0

    @property
    def ring_name(self):
        self._check()
        return self._ring.name

    def checkpoint(self):
        """Mark the instant after an action in the native monotonic time base."""
        with self._lock:
            self._check()
            if not self._monotonic:
                raise local_failure("driver cannot confirm post-action frames", "unsupported_operation")
            return frame_clock_ns()

    def latest(self, timeout=1.0, *, confirmed_after=None):
        """Return the latest frame, optionally confirmed after a checkpoint (even if unchanged)."""
        if confirmed_after is not None:
            if not self._monotonic:
                raise local_failure("driver cannot confirm post-action frames", "unsupported_operation")
            if isinstance(confirmed_after, bool) or not isinstance(confirmed_after, int) or confirmed_after <= 0:
                raise local_failure("confirmed_after must be a checkpoint from this host")
        frame = self._wait(timeout, confirmed_after=confirmed_after)
        if frame is None:
            message = "no frame arrived" if confirmed_after is None else "no frame confirmed after the checkpoint"
            raise local_failure(message, "observation_unavailable")
        return frame

    def wait_changed(self, *, after, timeout=1.0):
        """Wait for a different content version, returning None on timeout."""
        with self._lock:
            self._check()
            name, _, seq = after.rpartition(":") if isinstance(after, str) else ("", "", "")
            valid_sequence = seq.isdecimal() and len(seq) <= 20 and int(seq) > 0
            if name != self._ring.generation or not valid_sequence:
                raise local_failure("frame does not belong to this stream generation", "stale_target")
        return self._wait(timeout, after=int(seq))

    def _check(self):
        if self._invalid:
            raise local_failure("the original frame stream session ended", "stale_target")
        if self._closed:
            raise local_failure("frame stream is closed")
        if self._validate is not None:
            self._validate()

    def _wait(self, timeout, *, after=None, confirmed_after=None, utc_floor=None):
        if not math.isfinite(timeout):
            raise local_failure("timeout must be finite")
        # Native marks may use QPC on Python versions whose event loop uses GetTickCount64.
        started_ns = frame_clock_ns()
        # Quiet displays can stop delivering frames before the final repaint.
        # Pin the cutoff once, so a slow sample need not chase a moving deadline.
        # wait_changed retains its content-version semantics.
        if after is None and self._max_age_ns is not None:
            confirmed_after = max(1, confirmed_after or 0, started_ns - self._max_age_ns)
        started = time.monotonic()
        deadline = started + max(0.0, timeout)
        # The desktop's wall-clock barrier can predate this read. Use QPC
        # only to request an additional sample if no qualifying frame arrives.
        checkpoint = started_ns if utc_floor is not None else confirmed_after
        confirm = self._confirm if checkpoint is not None else None
        confirm_at = started + 0.025
        retry = False
        while True:
            with self._lock:
                self._check()
                try:
                    header = self._ring.header()
                    if header["flags"] & FLAG_ENDED:
                        raise local_failure("the original frame stream ended", "stale_target")
                    self._ring.check_producer(header)
                    if header["flags"] & FLAG_GEOMETRY:
                        if self._renew is None:
                            raise RuntimeError("frame geometry changed")
                        self._ring, self._renderer = self._renew(self._ring, deadline)
                        self._seen, after = 0, None
                    slot = self._ring.latest(after=after, confirmed_after=confirmed_after, utc_floor=utc_floor)
                    self._check()
                except (RuntimeError, OSError, ValueError) as error:
                    raise local_failure(str(error), "observation_unavailable") from error
                finally:
                    if self._invalid:
                        self.close_ring()
                if slot is not None:
                    return self._frame(slot, started_ns)
            now = time.monotonic()
            remaining = deadline - now
            if confirm is not None and now >= confirm_at and remaining > 0.04:
                # Always check the ring first. An idle producer can request
                # one retry within this wait, using the original checkpoint.
                delay = confirm(checkpoint, deadline)
                if retry or delay is None:
                    confirm = None
                else:
                    confirm_at = time.monotonic() + delay
                    retry = True
                continue
            if remaining <= 0:
                return None
            time.sleep(min(0.005, remaining))

    def _frame(self, slot, started_ns):
        header = slot["header"]
        seq = slot["seq"]
        changed = seq != self._seen
        dirty = slot["dirty"] if changed else ()
        if changed and (seq != self._seen + 1 or not dirty):
            # Dirty rectangles describe one increment only. A slow reader can
            # never infer that it saw every intervening update.
            dirty = ((0, 0, header["width"], header["height"]),)
        self._seen = seq
        timed = self._monotonic and slot["confirmed"]
        confirmed_ns = header["confirmed_monotonic_ns"] if timed else None
        return Frame(
            frame_id=f"{self._ring.generation}:{seq}",
            captured_at=slot["captured_ns"] / 1_000_000_000,
            confirmed_at=slot["confirmed_ns"] / 1_000_000_000,
            confirmed_monotonic=confirmed_ns / 1_000_000_000 if confirmed_ns else None,
            confirmed_monotonic_ns=confirmed_ns or None,
            captured_monotonic_ns=(header["captured_monotonic_ns"] or None) if timed else None,
            read_started_monotonic_ns=started_ns,
            changed=changed,
            kind=header["kind"],
            window_id=header["window_id"],
            pid=header["pid"],
            width=header["width"],
            height=header["height"],
            origin=header["origin"],
            scale=header["scale"],
            dirty=dirty,
            pixels=slot["pixels"],
            _renderer=self._renderer,
            _content_key=slot["content_key"],
        )

    def invalidate(self):
        """Never block the session loop on a caller awaiting a geometry refresh."""
        self._invalid = True
        if self._lock.acquire(blocking=False):
            try:
                self.close_ring()
            finally:
                self._lock.release()

    def mark_closed(self):
        """Stop serving frames. Native capture is stopped by the session."""
        with self._lock:
            self._closed = True

    def close_ring(self):
        """Release the local mapping after native capture has stopped."""
        with self._lock:
            if self._ring is not None:
                self._ring.close()
                self._ring = None

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
        try:
            self._stop()
        finally:
            self.close_ring()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
