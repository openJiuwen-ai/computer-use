# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An immutable transform from delivered image pixels to retained capture pixels."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from computer_use.diagnostics import local_failure

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Any

    from computer_use.types import Point


@dataclass(frozen=True)
class ImageCoordinates:
    """Bind actual encoded output dimensions to one original PNG's dimensions.

    Both spaces use a top-left origin and continuous image-pixel coordinates.
    Each axis uses its actual integer size after resizing, including rounding.
    """

    source_size: tuple[int, int]
    delivered_size: tuple[int, int]
    margins: tuple[int, int] = (0, 0)
    _content_extent: tuple[float, float] | None = field(default=None, kw_only=True, repr=False)

    @property
    def content_size(self) -> tuple[int, int]:
        """Number of integer pixel positions covered by the screenshot on each axis."""
        return self.delivered_size[0] - self.margins[0], self.delivered_size[1] - self.margins[1]

    @property
    def content_extent(self) -> tuple[float, float]:
        """Continuous content bounds. Resizing a framed image can leave fractional edges."""
        return self.content_size if self._content_extent is None else self._content_extent

    def followed_by(self, output: ImageCoordinates) -> ImageCoordinates:
        """Compose a further delivery of the entire framed image, including its rulers."""
        if self.delivered_size != output.source_size:
            raise ValueError("The delivered coordinate map does not belong to this presentation PNG.")
        if output.source_size == output.delivered_size == output.content_extent:
            return self
        extent = output.delivered_point(self.content_extent)
        margins = tuple(size - math.ceil(edge) for size, edge in zip(output.delivered_size, extent))
        return ImageCoordinates(self.source_size, output.delivered_size, margins, _content_extent=extent)

    def __post_init__(self) -> None:
        if any(len(size) != 2 for size in (self.source_size, self.delivered_size)) or any(
            # Dimensions use exact protocol integers, excluding booleans and integer subclasses.
            # pylint: disable-next=unidiomatic-typecheck
            type(value) is not int or value <= 0 for size in (self.source_size, self.delivered_size) for value in size
        ):
            raise ValueError("Image dimensions must be positive integers.")
        if len(self.margins) != 2 or any(
            not isinstance(margin, int) or isinstance(margin, bool) or not 0 <= margin < size
            for margin, size in zip(self.margins, self.delivered_size)
        ):
            raise ValueError("Image margins must leave room for screenshot content.")

    def source_point(self, point: Point) -> Point:
        """Validate a delivered-image point and return retained PNG pixels."""
        if any(not math.isfinite(value) or not 0 <= value < bound for value, bound in zip(point, self.content_extent)):
            if all(0 <= value < bound for value, bound in zip(point, self.delivered_size)):
                raise local_failure("coordinates are in the screenshot ruler margin")
            raise local_failure("coordinates are outside the delivered image")
        width, height = self.content_extent
        x, y = point
        return x * self.source_size[0] / width, y * self.source_size[1] / height

    def delivered_point(self, point: Point) -> Point:
        """Express a retained source-image point in the delivered image's pixels."""
        if any(not math.isfinite(value) or not 0 <= value <= bound for value, bound in zip(point, self.source_size)):
            raise local_failure("coordinates are outside the captured image")

        def project(value: float, source: int, delivered: float) -> float:
            position = value * delivered / source
            # A round trip can move a visual center across a pixel edge
            # and hit the transparent side of an overlaid window. Adjust
            # only this projection, never a caller's raw image coordinates.
            restored = position * source / delivered
            if math.floor(restored) != math.floor(value):
                return math.nextafter(position, math.inf if restored < value else -math.inf)
            return position

        return (
            project(point[0], self.source_size[0], self.content_extent[0]),
            project(point[1], self.source_size[1], self.content_extent[1]),
        )

    def source_parameters(self, operation: str, parameters: Mapping[str, Any]) -> dict[str, Any]:
        """Convert pointer positions once; retain every non-coordinate parameter."""
        result = dict(parameters)
        pairs = (("fromX", "fromY"), ("toX", "toY")) if operation == "drag" else (("x", "y"),)
        for x, y in pairs:
            result[x], result[y] = self.source_point((result[x], result[y]))
        return result

    def delivered_rect(self, rect: Mapping[str, float]) -> dict[str, float]:
        """Express a source-image annotation rectangle in delivered pixels."""
        x_scale, y_scale = (delivered / source for source, delivered in zip(self.source_size, self.content_extent))
        return {
            "x": rect["x"] * x_scale,
            "y": rect["y"] * y_scale,
            "width": rect["width"] * x_scale,
            "height": rect["height"] * y_scale,
        }
