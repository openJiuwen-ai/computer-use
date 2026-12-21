# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Sample one explicitly named window using the SDK's delivered image coordinates."""

import asyncio
import io
import math
from dataclasses import dataclass, field
from time import monotonic

from PIL import Image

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

    @property
    def binding(self) -> tuple[int, int]:
        return self.app_id, self.window_ref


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
    # Keep text sharp at normal resolutions. On noisy captures trade some resolution
    # for quality instead of sending an oversized frame or truncating the JPEG.
    while True:
        for quality in (88, 68):
            output = io.BytesIO()
            image.save(output, format="JPEG", quality=quality)
            if output.tell() <= _MAX_JPEG_BYTES:
                return output.getvalue(), image.size
        image.thumbnail(tuple(max(1, edge * 3 // 4) for edge in image.size), Image.Resampling.LANCZOS)


def encode_jpeg(data: bytes) -> bytes:
    """Encode an unannotated image, omitting its source metadata and never upscaling."""
    with Image.open(io.BytesIO(data)) as image:
        return _encode(image)[0]


class WindowSource:
    """Borrow one Computer. Its application and window references are session-scoped."""

    def __init__(self, computer, app_name: str, title: str):
        if not app_name.strip() or not title.strip():
            raise ValueError("Specify an application name and exact window title")
        self._computer = computer
        self._app_name = app_name
        self._title = title
        self._last: Frame | None = None
        self._lock = asyncio.Lock()

    def _resolve(self) -> tuple[int, int]:
        catalogue = self._computer.list_windows(app_name=self._app_name)
        if catalogue.stop_reasons:
            raise RuntimeError("Window catalogue incomplete, cannot verify unique target")
        matches = [item for item in catalogue.windows if item.title == self._title]
        if len(matches) != 1:
            raise RuntimeError("Expected exactly one window with the requested title")
        binding = matches[0].app_id, matches[0].window_ref
        if self._last is not None and binding != self._last.binding:
            raise RuntimeError("The original window was replaced")
        return binding

    def _read(self):
        from computer_use.session.results import display_read_results

        # Keep SDK catalogue and observation text (including other titles) out of CLI output.
        with display_read_results(lambda _: None):
            app_id, window_ref = self._resolve()
            app = self._computer.app(app_id)
            captured_at = monotonic()
            pixels = app.read(view="image", window=window_ref).screenshot
            if not pixels:
                raise RuntimeError("The selected window did not provide a screenshot")
            # A title can change while the app is responding to the capture request.
            if self._resolve() != (app_id, window_ref):
                raise RuntimeError("The selected window changed during capture")
        return pixels, captured_at, app_id, window_ref

    def _capture(self) -> Frame:
        pixels, captured_at, app_id, window_ref = self._read()
        with Image.open(io.BytesIO(pixels)) as image:
            source_size = image.size
            jpeg, size = _encode(image)
        return Frame(jpeg, captured_at, source_size, size, app_id, window_ref)

    async def capture(self) -> Frame:
        """Capture only the selected window, never the app composite or the full screen."""
        async with self._lock:
            self._last = await asyncio.to_thread(self._capture)
            return self._last

    async def check_target(self) -> None:
        """Recheck identity and SDK pixel dimensions before acting on a sampled frame."""
        async with self._lock:
            if self._last is None:
                raise RuntimeError("Capture a frame before checking its target")
            pixels, *_ = await asyncio.to_thread(self._read)
            with Image.open(io.BytesIO(pixels)) as image:
                if image.size != self._last.source_size:
                    raise RuntimeError("Window image size changed since the last frame")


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

    async def sample(self, *, force: bool = False) -> Frame | None:
        """Force can seed a new turn even when its first image is unchanged."""
        if self._busy or (not force and monotonic() < self._next_at):
            return None
        self._busy = True
        try:
            frame = await self._source.capture()
            self._next_at = monotonic() + self._interval
            key = (frame.binding, frame.source_size, frame.jpeg)
            if not force and key == self._previous:
                return None
            self._previous = key
            return frame
        finally:
            self._busy = False
