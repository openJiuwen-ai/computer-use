# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Retained screenshot pixels and delivery of an explicitly previewed point."""

from contextlib import contextmanager
from contextvars import copy_context
from dataclasses import dataclass, field

from computer_use.diagnostics import local_failure
from computer_use.protocol.png import PNG, png_size
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.images import register_image_delivery, retained_point_pixels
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


@dataclass
class PointPreview:
    point: Point
    pixels: bytes
    coordinates: ImageCoordinates | None
    displayed: bool
    _pending: object | None = field(init=False, default=None)

    @classmethod
    def from_image(cls, png: PNG, point: Point, coordinates: ImageCoordinates | None):
        pixels, displayed = retained_point_pixels(png)
        return cls(point, pixels, coordinates, displayed)

    def draw(self, publish=None) -> PNG:
        ticket = object()
        # A second preview needs its own acknowledgement, including after a failed publication.
        if publish is not None:
            self._pending = ticket
        pixels = self.pixels
        if not self.displayed and self.coordinates is not None:
            pixels = render_screenshot(pixels, self.coordinates)
        png = render_point_preview(pixels, self.point)
        if publish is None:
            return png

        def delivered():
            if self._pending is ticket:
                self._pending = None

        if self.coordinates is not None:
            size = self.coordinates.delivered_size
        else:
            source_size = png_size(self.pixels)
            size = source_size["width"], source_size["height"]
        register_image(png, {"kind": "point_preview", "point": self.point, "screenshotSize": size})
        register_image_delivery(png, delivered)
        return publish(png)

    def check_click(self):
        if self._pending is not None:
            raise local_failure(
                "Click not sent. Inspect this point's preview in the tool result, then click it in a later call. "
                "If the preview was omitted, call preview() again.",
                "input_unavailable",
                "Point preview",
            )
