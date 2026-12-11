# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Fit encoded model images to the delivery budget and retain their inverse."""

import base64
from dataclasses import dataclass

from computer_use.interaction.read.delivery.screenshot import prepare_pixels, project_document
from computer_use.protocol.png import decode_png
from computer_use.session.image_coordinates import ImageCoordinates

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
    """Resize once before publication; never derive a map from a nominal ratio."""
    # Budget limits accept ordinary integers, as in the SDK coordinate contract.
    # pylint: disable-next=unidiomatic-typecheck
    if any(type(limit) is not int or limit <= 0 for limit in (max_dimension, max_pixels)):
        raise ValueError("Image delivery limits must be positive integers.")
    decode_png(base64.b64encode(png).decode("ascii"))
    encoded, coordinates = prepare_pixels(png, budget=(max_dimension, max_pixels))
    return ImageDelivery(png, encoded, coordinates)
