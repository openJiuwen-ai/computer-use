# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Window sampling and per-consumer delivery policies for ordinary and realtime agents."""

import asyncio
import math
from dataclasses import dataclass, field
from functools import partial
from time import monotonic
from typing import NamedTuple

from computer_use.frames.observation import WindowObservation
from computer_use.frames.output import ImageSpec, image_version, render_image

# Respect a 256 KiB Base64 wire budget. The SDK accepts the original byte limit.
MODEL_IMAGE = ImageSpec(format="jpeg", max_size=(1920, 1080), max_bytes=256 * 1024 // 4 * 3, orient=True)


class _DeliveryKey(NamedTuple):
    epoch: int
    origin: str
    binding: tuple[int, int]
    source_size: tuple[int, int]
    size: tuple[int, int]
    content_version: str


@dataclass(frozen=True)
class Frame:
    """One model candidate. Refer to the SDK result for detail views of the same original."""

    jpeg: bytes = field(repr=False, compare=False)
    captured_at: float
    source_size: tuple[int, int]
    size: tuple[int, int]
    app_id: int
    window_ref: int
    source: object | None = field(default=None, repr=False, compare=False)
    epoch: int = 0
    origin: str = "live"
    content_version: str = ""

    def __post_init__(self):
        if not self.content_version:
            object.__setattr__(self, "content_version", image_version(self.jpeg))

    @property
    def binding(self):
        return self.app_id, self.window_ref

    @property
    def key(self):
        return _DeliveryKey(self.epoch, self.origin, self.binding, self.source_size, self.size, self.content_version)

    def same_image(self, other):
        return self.key == other.key


def _candidate(image, captured_at, binding, **kwargs):
    return Frame(
        image.data,
        captured_at,
        image.source_size,
        image.size,
        *binding,
        source=image,
        content_version=image.content_version,
        **kwargs,
    )


def window_frame(pixels, captured_at, app_id, window_ref, *, epoch=0, origin="live"):
    """Import a previously verified SDK tool image without observing another window."""
    image = render_image(pixels, MODEL_IMAGE)
    return _candidate(image, captured_at, (app_id, window_ref), epoch=epoch, origin=origin)


async def _finish_read(operation):
    # A cancelled await cannot stop a synchronous SDK read. Keep the source locked
    # until it returns so a later sample or Computer.close() cannot race the worker.
    worker = asyncio.create_task(asyncio.to_thread(operation))
    try:
        return await asyncio.shield(worker)
    except asyncio.CancelledError:
        while not worker.done():
            try:
                await asyncio.wait((worker,))
            except asyncio.CancelledError:
                continue
        if not worker.cancelled():
            worker.exception()
        raise


class WindowSource:
    """Keep synchronous observation on the SDK executor and serialize cancellation with closing."""

    def __init__(self, computer, app_name, title, *, foreground=False, native_identity=None, fps=1, spec=MODEL_IMAGE):
        self.window = WindowObservation(
            computer, app_name, title, foreground=foreground, native_identity=native_identity
        )
        self.fps = fps
        self.spec = spec
        self._lock = asyncio.Lock()
        self._last_target = None

    async def pin(self):
        async with self._lock:
            await _finish_read(self.window.pin)

    async def close(self):
        async with self._lock:
            await _finish_read(self.window.close)
            self._last_target = None

    @property
    def _rate(self):
        return max(1, min(60, math.ceil(self.fps)))

    async def capture(self, *, final=False):
        async with self._lock:
            read = partial(self.window.read, self.spec, fps=self._rate, final=final)
            image, captured, binding = await _finish_read(read)
            self._last_target = binding, getattr(image, "window_size", None) or image.source_size
            return _candidate(image, captured, binding)

    async def check_target(self, reference=None):
        """Recheck the submitted frame's identity and size even after a later unsent sample."""
        async with self._lock:
            if not self._last_target:
                raise RuntimeError("Capture a frame before checking its target")
            binding, size = self._last_target
            if reference is not None:
                if binding != reference.binding:
                    raise RuntimeError("The submitted frame belongs to another window")
                size = getattr(reference.source, "window_size", None) or reference.source_size
            current = await _finish_read(partial(self.window.current_size, fps=self._rate))
            if current != size:
                raise RuntimeError("Window image size changed since the reference frame")


class DeliveryCursor:
    """A sampled version is provisional until the consumer acknowledges successful delivery."""

    def __init__(self):
        self.staged = None
        self.delivered = None

    def offer(self, version, *, force=False):
        if not force and version == (self.staged if self.staged is not None else self.delivered):
            return False
        self.staged = version
        return True

    def sent(self, version):
        self.delivered = version
        if self.staged == version:
            self.staged = None

    def discard(self, version=None):
        if version is None or self.staged == version:
            self.staged = None


class FrameSampler:
    """Pull only when due. Drop concurrent requests instead of queuing stale captures."""

    def __init__(self, source: WindowSource, fps: float = 1.0):
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError("Frame rate must be positive and finite")
        self._source = source
        self._interval = 1 / fps
        self._next_at = 0.0
        self._busy = False
        self.cursor = DeliveryCursor()
        if isinstance(source, WindowSource):
            source.fps = fps

    @property
    def interval(self) -> float:
        """Minimum seconds between regular samples."""
        return self._interval

    async def sample(self, *, force: bool = False, final: bool = False) -> Frame | None:
        """Force sends even an unchanged first frame. Final skips only the interval."""
        if self._busy:
            return None
        if not force and not final and monotonic() < self._next_at:
            return None
        self._busy = True
        try:
            frame = await self._source.capture(final=True) if final else await self._source.capture()
            self._next_at = monotonic() + self._interval
            if frame is None:
                self.cursor.discard()
                return None
            return frame if self.cursor.offer(frame.key, force=force) else None
        finally:
            self._busy = False


class ActionVision:
    """Track the latest candidate frame and sample the final state after an action."""

    def __init__(self, sampler: FrameSampler, *, continuous=True):
        self.sampler = sampler
        self.continuous = continuous
        self.reference: Frame | None = None
        self.final_observed = False

    @staticmethod
    def current(frame):
        return True

    def sent(self, frame):
        if self.current(frame) and self.sampler is not None:
            self.sampler.cursor.sent(frame.key)

    def discard(self, frame=None):
        if self.sampler is not None:
            self.sampler.cursor.discard(frame.key if frame is not None else None)

    async def sample_final(self, *, force=False):
        return await self.sampler.sample(force=force, final=True)
