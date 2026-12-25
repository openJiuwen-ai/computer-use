# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Render a delivered observation, never a newer window, under an output budget."""

from __future__ import annotations

import base64
import hashlib
import logging
import math
import threading
from dataclasses import dataclass, field
from io import BytesIO

from computer_use.errors import ComputerUseError
from computer_use.identity import WeakIdentityMap
from computer_use.protocol.primitives import is_exact_type
from computer_use.session.image_coordinates import ImageCoordinates
from PIL import Image

from .stream import Frame


@dataclass(frozen=True)
class ImageSpec:
    """Maximum pixel bounds and encoded byte budget, before transport packaging."""

    format: str = "png"
    max_size: tuple[int, int] | None = None
    max_bytes: int | None = None
    orient: bool = False

    def __post_init__(self):
        if self.format not in ("jpeg", "png"):
            raise ValueError("expected jpeg or png")
        if self.max_size is not None:
            pair = isinstance(self.max_size, tuple) and len(self.max_size) == 2
            if not pair or not all(is_exact_type(edge, int) and edge > 0 for edge in self.max_size):
                raise ValueError("max_size requires two positive integer bounds")
        if self.max_bytes is not None and (not is_exact_type(self.max_bytes, int) or self.max_bytes <= 0):
            raise ValueError("max_bytes must be a positive integer")
        if not isinstance(self.orient, bool):
            raise TypeError("orient must be boolean")

    def bounds(self, size):
        width, height = self.max_size or size
        if self.orient and (size[0] < size[1]) != (width < height):
            return height, width
        return width, height


@dataclass(frozen=True)
class RenderedImage:
    """Immutable output. Keep the original for a later detail view of these exact pixels."""

    data: bytes = field(repr=False)
    size: tuple[int, int]
    source_size: tuple[int, int]
    content_version: str
    source_rect: tuple[int, int, int, int]
    _source: Frame | bytes = field(repr=False, compare=False)
    window_size: tuple[float, float] | None = None

    @property
    def mapping(self):
        """Map delivered pixels into the actual crop, accounting for rounding on both axes."""
        left, top, right, bottom = self.source_rect
        return ImageCoordinates((right - left, bottom - top), self.size)

    def source_point(self, point):
        x, y = self.mapping.source_point(point)
        return x + self.source_rect[0], y + self.source_rect[1]


def image_version(data):
    """Identify an imported legacy image which has no stream content version."""
    return hashlib.sha256(data).hexdigest()


def verify_image(data, expected_sha256):
    """Check externally delivered pixels independently of any stream sequence."""
    return bool(data) and image_version(data) == expected_sha256


def _crop_rect(size, crop):
    width, height = size
    if crop is None:
        return 0, 0, width, height
    if len(crop) != 4 or any(not is_exact_type(edge, int) for edge in crop):
        raise ValueError("expected four integer crop coordinates")
    left, top, right, bottom = crop
    if not (0 <= left < right <= 1000 and 0 <= top < bottom <= 1000):
        raise ValueError("crop must lie within the original image")
    return left * width // 1000, top * height // 1000, (right * width + 999) // 1000, (bottom * height + 999) // 1000


def _encode(image, spec):
    image.thumbnail(spec.bounds(image.size), Image.Resampling.LANCZOS)
    if spec.format == "jpeg":
        if image.has_transparency_data:
            rgba = image.convert("RGBA")
            image = Image.new("RGB", rgba.size, "white")
            image.paste(rgba, mask=rgba.getchannel("A"))
        else:
            image = image.convert("RGB")
    image.info.clear()
    original = image
    while True:
        if spec.format == "png":
            target = BytesIO()
            image.save(target, format="PNG")
            data = target.getvalue()
            if spec.max_bytes is None or len(data) <= spec.max_bytes:
                return data, image.size
        else:
            # Preserve fine coloured strokes when they fit. Optimise near misses before resizing.
            for quality, sampling in ((88, 0), (68, 2)):
                target = BytesIO()
                image.save(target, format="JPEG", quality=quality, subsampling=sampling)
                data = target.getvalue()
                limit = spec.max_bytes
                if limit and limit < len(data) <= min(image.width * image.height, 2 * limit):
                    target = BytesIO()
                    image.save(target, format="JPEG", quality=quality, subsampling=sampling, optimize=True)
                    data = target.getvalue()
                if limit is None or len(data) <= limit:
                    return data, image.size
        if max(image.size) == 1:
            raise ValueError("encoded image cannot fit the byte limit")
        scale = min(0.9, max(0.5, math.sqrt(0.95 * spec.max_bytes / len(data))))
        bounds = tuple(max(1, int(edge * scale)) for edge in image.size)
        image = original.copy()
        image.thumbnail(bounds, Image.Resampling.LANCZOS)


class _Outputs:
    """Only hold derived bytes while the requesting frame is alive, never the frame itself."""

    def __init__(self):
        self.lock = threading.Lock()
        self.results = {}

    def obtain(self, frame, rect, spec):
        with self.lock:
            key = rect, spec
            if key not in self.results:
                value = _convert(frame, rect, spec)
                if sum(len(entry[0]) for entry in self.results.values()) + len(value[0]) > 16 * 1024 * 1024:
                    self.results.clear()
                if len(self.results) >= 8:
                    self.results.clear()
                if len(value[0]) <= 16 * 1024 * 1024:
                    self.results[key] = value
                return value
            return self.results[key]


_frames = WeakIdentityMap()
_registration = threading.Lock()


def _convert(frame, rect, spec):
    size = frame.width, frame.height
    _, renderer = frame.rendering_context()
    if renderer and rect == (0, 0, *size):
        encoded = renderer(frame, spec)
        if encoded is not None:
            return encoded
    # The source may have advanced in the service. Use the retained pixels, never a new snapshot.
    with Image.frombytes("RGBA", size, frame.pixels, "raw", "BGRA") as image:
        return _encode(image.crop(rect) if rect != (0, 0, *size) else image, spec)


def render_frame(frame: Frame, spec: ImageSpec, *, crop=None) -> RenderedImage:
    size = frame.width, frame.height
    rect = _crop_rect(size, crop)
    owner, _ = frame.rendering_context()
    with _registration:
        outputs = _frames.get(owner)
        if outputs is None:
            outputs = _Outputs()
            _frames.set(owner, outputs)
    data, delivered = outputs.obtain(frame, rect, spec)
    return RenderedImage(data, delivered, size, frame.frame_id, rect, frame)


def render_image(data, spec: ImageSpec, *, crop=None) -> RenderedImage:
    """Accept a frame or a delivered image. Crop coordinates use 0..1000 of the original."""
    if isinstance(data, RenderedImage):
        data = data._source
    if isinstance(data, Frame):
        return render_frame(data, spec, crop=crop)
    source = bytes(data)
    with Image.open(BytesIO(source)) as image:
        size = image.size
        rect = _crop_rect(size, crop)
        encoded, delivered = _encode(image.crop(rect) if crop is not None else image, spec)
    return RenderedImage(encoded, delivered, size, image_version(source), rect, source)


def native_renderer(controller, subscription):
    """Ask the authenticated producer for a cached conversion of the same sequence."""
    from computer_use.client.computer import executor_for_controller

    executor = executor_for_controller(controller)
    session = getattr(controller.transport, "session_identity", None)

    def render(frame, spec):
        width, height = spec.bounds((frame.width, frame.height))
        # Allow local conversion for large outputs beyond the frame service's transport limit.
        budget = min(spec.max_bytes or 0x7FFFFFFF, 0x7FFFFFFF)
        params = {
            "action": "render", "subscription": subscription, "sequence": int(frame.frame_id.rsplit(":", 1)[1]),
            "format": spec.format, "maxWidth": min(width, frame.width), "maxHeight": min(height, frame.height),
            "maxBytes": budget,
        }

        async def fetch():
            transport = controller.transport
            # A retained frame remains usable after the reader has gone away. Avoid
            # opening a new session or interrupting an unrelated native operation.
            expired = session != getattr(transport, "session_identity", None)
            if expired or getattr(transport, "request_in_flight", False):
                return None
            return await transport.request("frameStream", params, {"timeoutMs": 1500})

        try:
            reply = executor.run(fetch)
            if not reply or not reply.get("image"):
                return None
            data = base64.b64decode(reply["image"], validate=True)
            with Image.open(BytesIO(data)) as delivered:
                fits = delivered.width <= params["maxWidth"] and delivered.height <= params["maxHeight"]
                if delivered.format.lower() == spec.format and fits and len(data) <= budget:
                    return data, delivered.size
        except (ComputerUseError, RuntimeError, OSError, ValueError):
            logging.getLogger(__name__).debug("Render retained pixels locally", exc_info=True)
        return None

    return render
