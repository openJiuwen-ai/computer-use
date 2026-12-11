# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Fit encoded model images to the delivery budget and retain their inverse."""

import base64
from dataclasses import dataclass
from math import prod

from computer_use.interaction.read.delivery.screenshot import prepare_pixels, project_document
from computer_use.protocol.png import decode_png
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.images import presented_capture

from .output import OutputBuffer

__all__ = ["ImageDelivery", "prepare_image", "project_document"]


@dataclass(frozen=True)
class ImageDelivery:
    """One output PNG and the exact source image whose coordinates it represents."""

    source: bytes | bytearray | memoryview
    png: bytes
    coordinates: ImageCoordinates
    members: tuple["ImageDelivery", ...] = ()


def prepare_image(
    png: bytes | bytearray | memoryview, *, max_dimension: int = 2048, max_pixels: int = 1536 * 1536
) -> ImageDelivery:
    """Fit the actual PNG and its Base64 transport before publishing any image geometry."""
    # Budget limits accept ordinary integers, as in the SDK coordinate contract.
    # pylint: disable-next=unidiomatic-typecheck
    if any(type(limit) is not int or limit <= 0 for limit in (max_dimension, max_pixels)):
        raise ValueError("Image delivery limits must be positive integers.")
    png = presented_capture(png)
    decode_png(base64.b64encode(png).decode("ascii"))
    # Reserve room for response text and the caption repeated in image metadata.
    max_bytes = (OutputBuffer.BYTE_LIMIT - 2 * OutputBuffer.TEXT_LIMIT) // 4 * 3
    encoded, coordinates = prepare_pixels(png, budget=(max_dimension, max_pixels))
    if len(encoded) > max_bytes:
        # Start from the native source each time. Measure the encoded result before
        # committing the text geometry or inverse map. The fallback leaves room
        # beyond four RGBA bytes per pixel for row filters and PNG overhead.
        area = prod(coordinates.delivered_size)
        for pixel_limit in (area * max_bytes // len(encoded), max_bytes // 6):
            encoded, coordinates = prepare_pixels(png, budget=(max_dimension, min(max_pixels, pixel_limit)))
            if len(encoded) <= max_bytes:
                break
        else:
            raise ValueError("Encoded screenshot exceeds the MCP image output budget.")
    return ImageDelivery(png, encoded, coordinates)
