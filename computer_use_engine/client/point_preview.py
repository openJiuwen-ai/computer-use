# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Retained screenshot pixels and delivery of an explicitly previewed point."""

from contextlib import contextmanager
from contextvars import copy_context
from dataclasses import dataclass

from computer_use.protocol.png import PNG, png_size
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.images import retained_point_pixels
from computer_use.types import Point
from computer_use.visual.point_preview import render_point_preview
from computer_use.visual.rulers import render_screenshot

from .images import register_image


@contextmanager
def point_preview_output(executor, publish):
    """Keep the host's delivery context with the session, even in script-created threads."""
    context = copy_context()

    def publish_preview(png):
        return context.copy().run(publish, png)

    previous = executor.point_preview_output
    executor.point_preview_output = publish_preview
    try:
        yield
    finally:
        executor.point_preview_output = previous


@dataclass(frozen=True)
class PointPreview:
    point: Point
    pixels: bytes
    coordinates: ImageCoordinates | None
    displayed: bool

    @classmethod
    def from_image(cls, png: PNG, point: Point, coordinates: ImageCoordinates | None):
        pixels, displayed = retained_point_pixels(png)
        return cls(point, pixels, coordinates, displayed)

    def draw(self, publish=None) -> PNG:
        pixels = self.pixels
        if not self.displayed and self.coordinates is not None:
            pixels = render_screenshot(pixels, self.coordinates)
        png = render_point_preview(pixels, self.point)
        if publish is None:
            return png

        if self.coordinates is not None:
            size = self.coordinates.delivered_size
        else:
            source_size = png_size(self.pixels)
            size = source_size["width"], source_size["height"]
        register_image(png, {"kind": "point_preview", "point": self.point, "screenshotSize": size})
        return publish(png)
