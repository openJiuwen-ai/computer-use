# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Fit encoded model images to the delivery budget and retain their inverse."""

import hashlib
from contextlib import closing
from dataclasses import dataclass, replace
from functools import cached_property
from io import BytesIO
from math import prod

from PIL import Image

from computer_use.client.images import image_output_scope
from computer_use.interaction.read.delivery.screenshot import prepare_pixels, project_document, screenshot_coordinates
from computer_use.protocol.png import png_size, validate_png
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.images import presented_capture
from computer_use.visual.render import render_marks
from computer_use.visual.rulers import render_screenshot

from .output import OutputBuffer

__all__ = ["ImageDelivery", "prepare_image", "project_document"]


@dataclass(frozen=True)
class ImageDelivery:
    """One output PNG and the exact source image whose coordinates it represents."""

    source: bytes | bytearray | memoryview
    png: bytes
    coordinates: ImageCoordinates
    members: tuple["ImageDelivery", ...] = ()
    # None keeps the OCR caption. An empty tuple denotes an explicit report
    # that all lines were covered, empty or unavailable on this frame.
    annotations: tuple[str, ...] | None = None

    @cached_property
    def digest(self):
        return hashlib.sha256(self.png).digest()

    @property
    def base64_bytes(self):
        return 4 * ((len(self.png) + 2) // 3)

    def output_key(self, scope):
        return (scope if scope is not None else ("source", id(self.source)), self.digest)


class ImageBudget:
    """Reserve each selected image once, including the leaves of a split window result."""

    def __init__(self, output):
        # Keep room for response text and its captions repeated in image metadata.
        self.remaining = output.remaining_bytes - output.remaining_text_bytes - output.TEXT_LIMIT
        self._reserved = set()
        self._scopes = {}

    def key(self, delivery):
        source = id(delivery.source)
        if source not in self._scopes:
            self._scopes[source] = image_output_scope(delivery.source)
        return delivery.output_key(self._scopes[source])

    def contains(self, delivery):
        return self.key(delivery) in self._reserved

    def reserve(self, delivery):
        for image in delivery.members or (delivery,):
            key = self.key(image)
            if key not in self._reserved:
                self._reserved.add(key)
                self.remaining -= image.base64_bytes

    def member_shares(self, images):
        """Keep full-size members when they fit; apportion a shortfall by encoded size."""
        costs = [0 if self.contains(image) else image.base64_bytes for image in images]
        pending = sum(costs)
        for cost in costs:
            available = self.remaining
            yield available if pending <= available or not cost else available * cost // pending
            pending -= cost


def _repack(png):
    """Try lossless compression before giving up any of the displayed grid."""
    buffer = BytesIO()
    with closing(Image.open(BytesIO(png))) as source:
        if source.mode == "RGBA" and source.getextrema()[3] == (255, 255):
            with closing(source.convert("RGB")) as opaque:
                opaque.save(buffer, format="PNG")
        else:
            source.save(buffer, format="PNG")
    return buffer.getvalue()


def fit_image(delivery, available, *, source_intact=True, visual=None):
    """Fit from the source, preserving frozen historical pixels if their source was edited."""
    if delivery.base64_bytes <= available:
        return delivery
    max_bytes = available // 4 * 3
    if max_bytes > 0:
        repacked = _repack(delivery.png)
        if len(repacked) <= max_bytes:
            return replace(delivery, png=repacked)
        source = delivery.source if source_intact else delivery.png
        max_edge = max(delivery.coordinates.delivered_size)
        area = prod(delivery.coordinates.delivered_size)
        # Measure a proportional reduction, then leave headroom for noisy RGBA
        # scanlines. Each attempt renders from the same pixels, never the last resize.
        proportional = area * max_bytes // len(delivery.png)
        if visual is not None:
            # Render badges once at the final grid, allowing for RGBA row filters.
            proportional = min(proportional, max_bytes * 99 // 400)
        for pixel_limit in (proportional, max_bytes // 6, 1):
            budget = (max_edge, max(1, min(area, pixel_limit)))
            if visual is None:
                encoded, coordinates = prepare_pixels(source, budget=budget)
            else:
                coordinates = screenshot_coordinates(source, budget=budget)
                marked = render_marks(source, visual, coordinates=coordinates)
                if marked is None:
                    continue
                encoded = memoryview(marked).tobytes()
            if len(encoded) <= max_bytes:
                if not source_intact:
                    coordinates = delivery.coordinates.followed_by(coordinates)
                return replace(delivery, png=encoded, coordinates=coordinates)
    raise RuntimeError("Output limit reached (8 MiB / 128 blocks); this image could not fit.")


_MAX_DIMENSION = 2048
_MAX_PIXELS = 1536 * 1536
_MAX_PNG_BYTES = (OutputBuffer.BYTE_LIMIT - 2 * OutputBuffer.TEXT_LIMIT) // 4 * 3


def visual_coordinates(png):
    """Use the same content grid and rulers for early OCR and final delivery."""
    coordinates = screenshot_coordinates(png, budget=(_MAX_DIMENSION, _MAX_PIXELS))
    return coordinates if coordinates.source_size != coordinates.delivered_size or any(coordinates.margins) else None


def prepare_image(
    png: bytes | bytearray | memoryview, *, max_dimension: int = _MAX_DIMENSION, max_pixels: int = _MAX_PIXELS,
    marked=None, visual=None,
) -> ImageDelivery:
    """Fit the actual PNG and its Base64 transport before publishing any image geometry."""
    # Budget limits accept ordinary integers, as in the SDK coordinate contract.
    # pylint: disable-next=unidiomatic-typecheck
    if any(type(limit) is not int or limit <= 0 for limit in (max_dimension, max_pixels)):
        raise ValueError("Image delivery limits must be positive integers.")
    png = presented_capture(png)
    # Validate the same immutable bytes used below, without a Base64 round trip.
    pixels = png if isinstance(png, bytes) else memoryview(png).tobytes()
    validate_png(pixels)
    coordinates = screenshot_coordinates(png, budget=(max_dimension, max_pixels))
    annotations = None
    if visual is not None and (marked is not None or not visual.elements):
        annotations = tuple(item.label for item in visual.elements)
    if marked is not None:
        size = png_size(marked)
        if (size["width"], size["height"]) != coordinates.delivered_size:
            # Redraw badges in the delivered frame. A badge painted before
            # resampling could become illegible or move onto its neighbour.
            marked = render_marks(pixels, visual, coordinates=coordinates, source=png)
    encoded = memoryview(marked).tobytes() if marked is not None else render_screenshot(pixels, coordinates)
    delivery = ImageDelivery(png, encoded, coordinates, annotations=annotations)
    return fit_image(
        delivery, 4 * (_MAX_PNG_BYTES // 3), source_intact=marked is None or visual is not None,
        visual=visual if marked is not None else None,
    )
