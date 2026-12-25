# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Prepare screenshot pixels and project observation geometry into that exact frame."""

from contextlib import closing
from dataclasses import replace
from io import BytesIO
from math import prod, sqrt

from computer_use.identity import freeze
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.protocol.png import png_size
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.images import is_coordinate_screenshot, screenshot_presentation
from computer_use.session.observation import (
    LazyObservation,
    bind_observation_presentation,
    observation_document,
    observation_screenshot,
)
from computer_use.visual.render import render_marks
from computer_use.visual.rulers import MARGINS, render_screenshot
from PIL import Image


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
                return DisplayText(
                    "literal",
                    ("Screenshots: separate window images. Use each image's own pixels and caption window reference.",),
                )
            if value.kind == "desktop":
                desktop, *references = value.values
                canvas = desktop["canvas"]
                if (canvas["width"], canvas["height"]) != coordinates.source_size:
                    raise ValueError("Desktop presentation does not belong to the delivered source image.")
                projected = dict(
                    desktop,
                    canvas={"width": coordinates.delivered_size[0], "height": coordinates.delivered_size[1]},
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


def _fit(size, margins, budget):
    """Fit the content uniformly under both limits, including the ruler margins."""
    width, height = size
    right, bottom = margins
    max_edge, max_pixels = budget
    # (width * scale + right) * (height * scale + bottom) must fit the pixel budget.
    # Each content axis also needs room for at least one pixel after rounding.
    max_width = min(max_edge - right, max_pixels // (bottom + 1) - right)
    max_height = min(max_edge - bottom, max_pixels // (right + 1) - bottom)
    offset = (right / width + bottom / height) / 2
    area_scale = sqrt(offset**2 + (max_pixels - right * bottom) / (width * height)) - offset
    scale = min(1, max_width / width, max_height / height, area_scale)
    return max(1, int(width * scale)), max(1, int(height * scale))


def screenshot_coordinates(png, *, budget=None):
    """Fit the content and its margins before drawing any visual references."""
    size = png_size(png)
    source = size["width"], size["height"]
    margins = MARGINS if is_coordinate_screenshot(png) else (0, 0)
    if budget is not None:
        max_edge, max_pixels = budget
        if max_edge < max(margins) + 1 or max_pixels < (margins[0] + 1) * (margins[1] + 1):
            margins = (0, 0)
        fitted = _fit(source, margins, budget)
    else:
        fitted = source
    canvas = fitted[0] + margins[0], fitted[1] + margins[1]
    return ImageCoordinates(source, canvas, margins)


def prepare_pixels(png, *, budget=None):
    """Fit content once, then draw rulers in the final pixel space of known screenshots."""
    coordinates = screenshot_coordinates(png, budget=budget)
    return render_screenshot(png, coordinates), coordinates


def present_sdk_screenshot(state):
    """Bind the full-resolution public view when Python itself receives the observation."""
    if not isinstance(state, LazyObservation):
        return
    source = observation_screenshot(state)
    if source is None or not is_coordinate_screenshot(source):
        return
    pixels, coordinates = prepare_pixels(source)
    document = project_document(observation_document(state), coordinates)
    png = screenshot_presentation(source, pixels, coordinates)
    bind_observation_presentation(state, document, png, coordinates=coordinates)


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


def fit_screenshot(source, png, original, max_bytes, *, source_intact=True, visual=None):
    """Fit a displayed PNG without losing the mapping to the original screenshot."""
    if max_bytes > 0:
        repacked = _repack(png)
        if len(repacked) <= max_bytes:
            return repacked, original
        source = source if source_intact else png
        max_edge = max(original.delivered_size)
        area = prod(original.delivered_size)
        # Measure a proportional reduction, then leave headroom for noisy RGBA
        # scanlines. Each attempt renders from the same pixels, never the last resize.
        proportional = area * max_bytes // len(png)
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
                    coordinates = original.followed_by(coordinates)
                return encoded, coordinates
    return None
