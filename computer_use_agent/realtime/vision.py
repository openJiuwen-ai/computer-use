# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Sample one explicitly named window using the SDK's delivered image coordinates."""

import asyncio
import io
import math
from collections import deque
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from time import monotonic
from typing import TYPE_CHECKING

from computer_use.session.window_catalogue import native_window_identity
from PIL import Image

if TYPE_CHECKING:
    from .session import RealtimeSession

# Base64 encodes each three bytes as four bytes. The limit is on encoded data.
_MAX_JPEG_BYTES = 256 * 1024 // 4 * 3


@dataclass(frozen=True)
class Frame:
    """SDK pixel dimensions and transmitted pixel dimensions for the same window."""

    jpeg: bytes = field(repr=False)
    captured_at: float
    source_size: tuple[int, int]
    size: tuple[int, int]
    app_id: int
    window_ref: int
    # Local pixels for inspecting the same observation. Only encoded JPEGs go on the wire.
    source: bytes | None = field(default=None, repr=False, compare=False)
    epoch: int = 0
    origin: str = "live"

    @property
    def binding(self) -> tuple[int, int]:
        return self.app_id, self.window_ref

    def same_image(self, other):
        return (
            self.epoch == other.epoch
            and self.origin == other.origin
            and self.binding == other.binding
            and self.source_size == other.source_size
            and self.jpeg == other.jpeg
        )


def _jpeg(image, quality, subsampling):
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=quality, subsampling=subsampling)
    # Pillow's optimized RGB encoder reserves one byte per pixel. A noisy
    # 4:4:4 image can exceed that buffer. Only optimize promising near misses.
    if _MAX_JPEG_BYTES < output.tell() <= min(image.width * image.height, 2 * _MAX_JPEG_BYTES):
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=quality, subsampling=subsampling, optimize=True)
    return output.getvalue()


def _encode(image: Image.Image) -> tuple[bytes, tuple[int, int]]:
    bounds = (1920, 1080) if image.width >= image.height else (1080, 1920)
    image.thumbnail(bounds, Image.Resampling.LANCZOS)
    if image.has_transparency_data:
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    else:
        image = image.convert("RGB")
    image.info.clear()
    # Preserve one-pixel colored strokes with 4:4:4 where possible. Optimized
    # Huffman coding can fit dense controls without sacrificing pixel resolution.
    original = image
    while True:
        for quality, subsampling in ((88, 0), (68, 2)):
            jpeg = _jpeg(image, quality, subsampling)
            if len(jpeg) <= _MAX_JPEG_BYTES:
                return jpeg, image.size
        # Estimate a smaller pixel area with 5% headroom for uneven compression.
        # Resample the original to avoid accumulating blur across attempts.
        scale = min(0.9, max(0.5, math.sqrt(0.95 * _MAX_JPEG_BYTES / len(jpeg))))
        bounds = tuple(max(1, int(edge * scale)) for edge in image.size)
        image = original.copy()
        image.thumbnail(bounds, Image.Resampling.LANCZOS)


def encode_jpeg(data: bytes) -> bytes:
    """Encode an unannotated image, omitting its source metadata and never upscaling."""
    with Image.open(io.BytesIO(data)) as image:
        return _encode(image)[0]


def window_frame(pixels, captured_at, app_id, window_ref, *, epoch=0, origin="live"):
    """Keep the delivered image for optional detail reads and encode only once for the wire."""
    pixels = bytes(pixels)
    with Image.open(io.BytesIO(pixels)) as image:
        source_size = image.size
        jpeg, size = _encode(image)
    return Frame(jpeg, captured_at, source_size, size, app_id, window_ref, source=pixels, epoch=epoch, origin=origin)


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
    """Borrow one Computer. Its application and window references are session-scoped."""

    def __init__(self, computer, app_name: str, title: str, *, foreground=False, native_identity=None):
        if not app_name.strip() or not (title.strip() or foreground or native_identity):
            raise ValueError("Specify an application name and exact window title")
        self._computer = computer
        self._app_name = app_name
        self._title = title
        self._foreground = foreground
        self._native_identity = native_identity
        self._binding: tuple[int, int] | None = None
        self._last: Frame | None = None
        self._lock = asyncio.Lock()
        self.stage = "capture"

    @property
    def identified(self):
        """A trusted native identity can outlive a temporary absence from the catalogue."""
        return self._native_identity is not None

    @property
    def bound(self):
        return self._binding is not None

    def accepts_target(self, title, native_identity):
        """Do not discard a known identity if a later receipt temporarily lacks a title."""
        if native_identity:
            return native_identity == self._native_identity
        return self.identified or self._binding is not None or title == self._title

    def _match_native(self, catalogue):
        def candidates(snapshot):
            return [item for item in snapshot.windows if native_window_identity(item) == self._native_identity]

        matches = candidates(catalogue)
        if not matches:
            # Recheck once within this identity, even if a different window is visible.
            catalogue = self._computer.list_windows(app_name=self._app_name)
            matches = candidates(catalogue)
        if not catalogue.windows:
            raise RuntimeError("No visible windows for the selected application")
        if not any(native_window_identity(item) for item in catalogue.windows):
            raise RuntimeError("Native window identity is unavailable")
        if len(matches) != 1:
            raise RuntimeError("The original window disappeared or was replaced during capture")
        binding = matches[0].app_id, matches[0].window_ref
        if self._binding is not None and self._binding != binding:
            raise RuntimeError("The original window disappeared or was replaced during capture")
        self._binding = binding
        return binding

    def _bind_or_check(self) -> tuple[int, int]:
        self.stage = "catalogue"
        catalogue = self._computer.list_windows(app_name=self._app_name)
        if self.identified:
            return self._match_native(catalogue)
        if self._binding is not None and not catalogue.windows and not catalogue.stop_reasons:
            # A visible window can briefly disappear from the SDK catalogue.
            # Recheck metadata once. Never rebind by title or follow a new foreground app.
            catalogue = self._computer.list_windows(app_name=self._app_name)
        if catalogue.stop_reasons:
            raise RuntimeError("Window catalogue incomplete, cannot verify unique target")
        if not catalogue.windows:
            raise RuntimeError("No visible windows for the selected application")
        if self._binding is None:
            # Navigation can change the title even before the first capture returns.
            # Pin the SDK identities before reading pixels, independently of delivery.
            if self._foreground and not self._title:
                matches = [item for item in catalogue.windows if item.app_is_foreground]
            else:
                matches = [item for item in catalogue.windows if item.title == self._title]
            if len(matches) != 1:
                raise RuntimeError("Expected exactly one window with the requested title")
            self._binding = matches[0].app_id, matches[0].window_ref
            self._native_identity = native_window_identity(matches[0])
        elif not any((item.app_id, item.window_ref) == self._binding for item in catalogue.windows):
            raise RuntimeError("The original window disappeared or was replaced during capture")
        return self._binding

    async def pin(self):
        """Bind the initial window before connecting or waiting for the first utterance."""
        from computer_use.session.results import display_read_results

        def bind():
            with display_read_results(lambda _: None):
                self._bind_or_check()

        await _finish_read(bind)

    def _read(self):
        from computer_use.client.watch import host_frame_sampling
        from computer_use.session.results import display_read_results

        # Keep SDK catalogue and observation text (including other titles) out of CLI output.
        with display_read_results(lambda _: None):
            app_id, window_ref = self._bind_or_check()
            self.stage = "read"
            app = self._computer.app(app_id)
            captured_at = monotonic()
            with host_frame_sampling():
                pixels = app.read(view="image", window=window_ref).screenshot
            if not pixels:
                raise RuntimeError("The selected window did not provide a screenshot")
            self._bind_or_check()
        return pixels, captured_at, app_id, window_ref

    def _capture(self) -> Frame:
        pixels, captured_at, app_id, window_ref = self._read()
        self.stage = "encode"
        return window_frame(pixels, captured_at, app_id, window_ref)

    async def capture(self) -> Frame:
        """Capture only the selected window, never the app composite or the full screen."""
        async with self._lock:
            self._last = await _finish_read(self._capture)
            return self._last

    async def check_target(self, reference: Frame | None = None) -> None:
        """Check against the submitted frame or, by default, the latest local capture."""
        async with self._lock:
            if self._last is None:
                raise RuntimeError("Capture a frame before checking its target")
            if reference is None:
                reference = self._last
            if reference.binding != self._last.binding:
                raise RuntimeError("The submitted frame belongs to another window")
            pixels, *_ = await _finish_read(self._read)
            with Image.open(io.BytesIO(pixels)) as image:
                if image.size != reference.source_size:
                    raise RuntimeError("Window image size changed since the reference frame")


class FrameSampler:
    """Pull only when due. Drop concurrent requests instead of queuing stale captures."""

    def __init__(self, source: WindowSource, fps: float = 1.0):
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError("Frame rate must be positive and finite")
        self._source = source
        self._interval = 1 / fps
        self._next_at = 0.0
        self._busy = False
        self._previous = None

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
            frame = await self._source.capture()
            self._next_at = monotonic() + self._interval
            if frame is None:
                self._previous = None
                return None
            if not force and self._previous is not None and frame.same_image(self._previous):
                return None
            self._previous = frame
            return frame
        finally:
            self._busy = False


class ActionVision:
    """Keep recent changes while tools run. Only submitted frames can guide the next action."""

    def __init__(self, sampler: FrameSampler, *, on_sent: Callable[[float], None] | None = None):
        self.sampler = sampler
        self.reference: Frame | None = None
        self._on_sent = on_sent
        self.final_observed = False
        self._changes: deque[Frame] = deque(maxlen=4)

    def submitted(self, frame: Frame):
        self.reference = frame
        if self._on_sent is not None:
            self._on_sent(frame.captured_at)

    async def sample_final(self, *, force=False):
        return await self.sampler.sample(force=force, final=True)

    async def _watch(self, stop: asyncio.Event):
        while not stop.is_set():
            frame = await self.sampler.sample()
            if frame is not None:
                self._changes.append(frame)
            try:
                await asyncio.wait_for(stop.wait(), timeout=self.sampler.interval)
            except TimeoutError:
                continue

    @asynccontextmanager
    async def during_action(self):
        """Join the reader before the final sample, including on cancellation and tool failure."""
        self.final_observed = False
        stop = asyncio.Event()
        reader = asyncio.create_task(self._watch(stop))
        try:
            yield
        except BaseException:
            stop.set()
            await asyncio.gather(reader, return_exceptions=True)
            raise
        stop.set()
        await reader
        final = await self.sample_final()
        if final is not None:
            self._changes.append(final)

    async def submit(self, session: "RealtimeSession", results: dict[str, str], *, speech=()):
        extra = {"speech": speech} if speech else {}
        if self._changes:
            await session.submit_results(results, frames=tuple(frame.jpeg for frame in self._changes), **extra)
            for frame in self._changes:
                self.submitted(frame)
            self._changes.clear()
        else:
            await session.submit_results(results, **extra)
        # A successful final sample may be byte-identical to the previously submitted image.
        self.final_observed = self.reference is not None
