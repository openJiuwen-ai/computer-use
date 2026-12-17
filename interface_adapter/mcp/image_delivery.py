# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Fit encoded model images to the delivery budget and retain their inverse."""

import math
from contextlib import closing
from dataclasses import dataclass, replace
from io import BytesIO

from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.identity import freeze
from computer_use.protocol.png import png_size, validate_png
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.visual.render import render_marks
from PIL import Image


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


def project_document(document, coordinates: ImageCoordinates, *, independent_windows=False):
    """Project only image-space presentation facts; preserve source identity.

    Desktop facts are structured all the way to this delivery boundary. Never
    infer coordinates from rendered strings or rewrite the native catalogue.
    Window source captures, AX screen geometry and preview grids are distinct
    spaces and are deliberately not transformed here.
    """
    if not isinstance(document, DisplayDocument):
        return document

    def project(value):
        if isinstance(value, DisplayText):
            if independent_windows and value.kind == "image_header":
                return DisplayText("literal", (
                    "Screenshots: separate window images. Use each image's own pixels and caption window reference.",
                ))
            if value.kind == "desktop":
                desktop, *references = value.values
                canvas = desktop["canvas"]
                if (canvas["width"], canvas["height"]) != coordinates.source_size:
                    raise ValueError("Desktop presentation does not belong to the delivered source image.")
                projected = dict(
                    desktop,
                    canvas=dict(width=coordinates.delivered_size[0], height=coordinates.delivered_size[1]),
                    displays=[
                        dict(item, rect=coordinates.delivered_rect(item["rect"])) for item in desktop["displays"]
                    ],
                    windows=[dict(item, rect=coordinates.delivered_rect(item["rect"])) for item in desktop["windows"]],
                )
                return replace(value, values=(freeze(projected), *references))
            return replace(value, values=tuple(project(item) for item in value.values))
        if isinstance(value, tuple):
            return tuple(project(item) for item in value)
        return value

    return replace(document, parts=tuple(project(part) for part in document.parts))


# Reserve ordinary text, image context and an action receipt in the response.
# Limits apply to base64, whereas actual fitting and validation use PNG bytes.
_MAX_PNG_BYTES = ((8 * 1024 * 1024 - 256 * 1024) // 4) * 3
_MAX_DIMENSION = 2048
_MAX_PIXELS = 1536 * 1536


def _grid(width, height, max_dimension, max_pixels):
    scale = min(1, max_dimension / max(width, height), math.sqrt(max_pixels / (width * height)))
    fitted = max(1, math.floor(width * scale)), max(1, math.floor(height * scale))
    return scale, ImageCoordinates((width, height), fitted)


def visual_coordinates(png):
    """Choose the first output grid before the SDK draws any numbered badges."""
    size = png_size(png)
    _, coordinates = _grid(size["width"], size["height"], _MAX_DIMENSION, _MAX_PIXELS)
    return coordinates if coordinates.source_size != coordinates.delivered_size else None


def _encoded(png, coordinates, marked, visual, registered_source):
    size = coordinates.delivered_size
    same_grid = coordinates.source_size == size
    if marked is not None:
        dimensions = png_size(marked)
        same_grid = (dimensions["width"], dimensions["height"]) == size
    if same_grid:
        candidate = marked if marked is not None else png
        if len(candidate) <= _MAX_PNG_BYTES:
            return candidate if isinstance(candidate, bytes) else memoryview(candidate).tobytes()
    elif marked is not None:
        # Redraw legible badges in the final pixel space. The payload still
        # belongs to the unannotated native image and its inverse mapping.
        projected = render_marks(png, visual, coordinates=coordinates, source=registered_source)
        if projected is not None:
            return memoryview(projected).tobytes()
    with Image.open(BytesIO(png if marked is None else marked)) as source:
        buffer = BytesIO()
        if source.size == size:
            # Preserve the source grid where an opaque overlay's extra
            # alpha channel is the only reason it no longer fits.
            if source.mode == "RGBA" and source.getextrema()[3] == (255, 255):
                with source.convert("RGB") as opaque:
                    opaque.save(buffer, format="PNG")
            else:
                source.save(buffer, format="PNG")
        else:
            with closing(source.convert("RGBA")) as rgba:
                # File context exit alone leaves the full source raster live.
                source.close()
                image = rgba.resize(size, Image.Resampling.LANCZOS)
            # A large embedded profile cannot crowd out the displayed pixels.
            image.info.clear()
            image.save(buffer, format="PNG")
        return buffer.getvalue()


def prepare_image(
    png: bytes | bytearray | memoryview, *, max_dimension: int = _MAX_DIMENSION, max_pixels: int = _MAX_PIXELS,
    marked=None, visual=None,
) -> ImageDelivery:
    """Fit a display copy before publication and record the actual encoded dimensions."""
    valid_dimension = type(max_dimension) is int and max_dimension > 0
    if not valid_dimension or type(max_pixels) is not int or max_pixels <= 0:
        raise ValueError("Image delivery limits must be positive integers.")
    # One immutable snapshot for validation and encoding. Do not register a
    # public bytes() alias or perform another wire-base64 round trip.
    pixels = png if isinstance(png, bytes) else memoryview(png).tobytes()
    width, height = validate_png(pixels)
    scale, coordinates = _grid(width, height, max_dimension, max_pixels)
    encoded = _encoded(pixels, coordinates, marked, visual, png)
    if len(encoded) > _MAX_PNG_BYTES:
        # Even incompressible RGBA must fit. Leave room for PNG row filters,
        # framing and zlib overhead; always resample the original, never a fit.
        scale = min(scale * 0.99, math.sqrt(_MAX_PNG_BYTES * 0.99 / (4 * width * height)))
        fitted = max(1, math.floor(width * scale)), max(1, math.floor(height * scale))
        encoded = _encoded(pixels, ImageCoordinates((width, height), fitted), marked, visual, png)
    actual = png_size(encoded)
    annotations = None
    if visual is not None and (marked is not None or not visual.elements):
        annotations = tuple(item.label for item in visual.elements)
    return ImageDelivery(
        png, encoded, ImageCoordinates((width, height), (actual["width"], actual["height"])),
        annotations=annotations,
    )
