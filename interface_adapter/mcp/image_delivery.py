# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Fit encoded model images to the delivery budget and retain their inverse."""

import base64
import hashlib
import os
from dataclasses import dataclass, replace
from functools import cached_property
from math import prod

from computer_use.client.images import image_output_scope
from computer_use.interaction.read.delivery.screenshot import prepare_pixels, project_document
from computer_use.protocol.png import decode_png
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.images import presented_capture

from .output import OutputBuffer

__all__ = ["ImageDelivery", "image_byte_limit", "prepare_image", "project_document"]

# Base64 bytes one delivered image may occupy. Ordinary interface screenshots stay
# well below it; noisy or photographic frames are reduced to fit.
DEFAULT_IMAGE_BYTE_LIMIT = 1024 * 1024
IMAGE_BYTE_LIMIT_ENV = "COMPUTER_USE_IMAGE_MAX_BYTES"


@dataclass(frozen=True)
class ImageDelivery:
    """One output PNG and the exact source image whose coordinates it represents."""

    source: bytes | bytearray | memoryview
    png: bytes
    coordinates: ImageCoordinates
    members: tuple["ImageDelivery", ...] = ()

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


def fit_image(delivery, available, *, source_intact=True):
    """Fit from the source, preserving frozen historical pixels if their source was edited."""
    if delivery.base64_bytes <= available:
        return delivery
    max_bytes = available // 4 * 3
    if max_bytes > 0:
        source = delivery.source if source_intact else delivery.png
        max_edge = max(delivery.coordinates.delivered_size)
        area = prod(delivery.coordinates.delivered_size)
        # Measure a proportional reduction, then leave headroom for noisy RGBA
        # scanlines. Each attempt renders from the same pixels, never the last resize.
        for pixel_limit in (area * max_bytes // len(delivery.png), max_bytes // 6, 1):
            encoded, coordinates = prepare_pixels(source, budget=(max_edge, max(1, min(area, pixel_limit))))
            if len(encoded) <= max_bytes:
                if not source_intact:
                    coordinates = delivery.coordinates.followed_by(coordinates)
                return replace(delivery, png=encoded, coordinates=coordinates)
    raise RuntimeError(f"Output limit reached ({available} Base64 bytes for one image); this image could not fit.")


def image_byte_limit():
    """Return the Base64 bytes one image may occupy, as configured by the host.

    An empty, malformed or non-positive entry keeps the shipped default, so a bad
    entry never removes the cap. Hosts whose model gateway rejects large request
    bodies lower this to their gateway's request limit.
    """
    try:
        value = int(os.environ.get(IMAGE_BYTE_LIMIT_ENV, ""))
    except ValueError:
        return DEFAULT_IMAGE_BYTE_LIMIT
    return value if value > 0 else DEFAULT_IMAGE_BYTE_LIMIT


def prepare_image(
    png: bytes | bytearray | memoryview, *, max_dimension: int = 2048, max_pixels: int = 1536 * 1536
) -> ImageDelivery:
    """Fit the actual PNG and its Base64 transport before publishing any image geometry.

    The size limits decide the rendered pixels; the byte limits then bound the
    encoded result. One image may occupy at most ``image_byte_limit()`` Base64
    bytes, and never more than the room the output buffer leaves for it, so the
    smaller of the two applies here. The remaining budget of the current call is
    applied again when the image is delivered.
    """
    # Budget limits accept ordinary integers, as in the SDK coordinate contract.
    # pylint: disable-next=unidiomatic-typecheck
    if any(type(limit) is not int or limit <= 0 for limit in (max_dimension, max_pixels)):
        raise ValueError("Image delivery limits must be positive integers.")
    png = presented_capture(png)
    decode_png(base64.b64encode(png).decode("ascii"))
    encoded, coordinates = prepare_pixels(png, budget=(max_dimension, max_pixels))
    wire_limit = OutputBuffer.BYTE_LIMIT - 2 * OutputBuffer.TEXT_LIMIT
    return fit_image(ImageDelivery(png, encoded, coordinates), min(wire_limit, image_byte_limit()))
