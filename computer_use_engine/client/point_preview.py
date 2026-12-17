# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Retained screenshot pixels and delivery of an explicitly previewed point."""

from contextlib import contextmanager
from contextvars import ContextVar

from computer_use.protocol.png import PNG, png_size
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.images import retained_point_pixels
from computer_use.types import Point
from computer_use.visual.point_preview import render_point_preview

from .images import register_image

_output = ContextVar("computer_use_point_preview_output", default=None)


@contextmanager
def point_preview_output(publish):
    token = _output.set(publish)
    try:
        yield
    finally:
        _output.reset(token)


class PointPreview:
    def __init__(self, png: PNG, point: Point, coordinates: ImageCoordinates | None):
        self.pixels = retained_point_pixels(png)
        self.point = point
        self.delivered_size = coordinates.delivered_size if coordinates is not None else None

    def draw(self) -> PNG:
        publish = _output.get()
        png = render_point_preview(self.pixels, self.point, self.delivered_size)
        if publish is None:
            return png

        size = self.delivered_size
        if size is None:
            source_size = png_size(self.pixels)
            size = source_size["width"], source_size["height"]
        register_image(png, {"kind": "point_preview", "point": self.point, "screenshotSize": size})
        return publish(png)
