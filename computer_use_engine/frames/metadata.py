# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Immutable screenshot facts, independent of image encoding and input authority."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from computer_use.protocol.captures import capture_metadata
from computer_use.protocol.png import png_size
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.images import image_provenance


@dataclass(frozen=True, kw_only=True)
class ImageMetadata:
    """Describe the original pixels and the geometry of this delivery.

    Times ending in _at are Unix seconds. started_at and completed_at bound
    the native collection, which may reuse older pixels. captured_at records
    the first sample of this version and confirmed_at its latest observation.
    Only *_monotonic_ns values on the same host can be compared to checkpoint().
    Drivers may report conservative sample bounds. Missing evidence stays None.

    dirty describes source-pixel (x, y, width, height) changes for this
    subscription. None means no change information, () means unchanged.
    source_rect is (left, top, right, bottom) in the uncropped source.
    Composite components use local coordinates. Their canvas_rect gives their
    placement in the original canvas, before presentation or further cropping.
    """

    source: Literal["stream", "native", "composite", "unknown"]
    source_size: tuple[int, int]
    source_rect: tuple[int, int, int, int]
    mapping: ImageCoordinates
    kind: str | None = None
    content_version: str | None = None
    frame_id: str | None = None
    pid: int | None = None
    window_id: int | None = None
    started_at: float | None = None
    completed_at: float | None = None
    captured_at: float | None = None
    confirmed_at: float | None = None
    captured_monotonic_ns: int | None = None
    confirmed_monotonic_ns: int | None = None
    read_started_monotonic_ns: int | None = None
    changed: bool | None = None
    dirty: tuple[tuple[int, int, int, int], ...] | None = None
    components: tuple[ImageMetadata, ...] = ()
    canvas_rect: tuple[int, int, int, int] | None = None

    @property
    def output_size(self) -> tuple[int, int]:
        return self.mapping.delivered_size

    def source_point(self, point: tuple[float, float]) -> tuple[float, float]:
        """Map delivered pixels to the original capture, excluding ruler margins."""
        x, y = self.mapping.source_point(point)
        return self.source_rect[0] + x, self.source_rect[1] + y


def capture_facts(png, mapping: ImageCoordinates) -> ImageMetadata:
    """Read only validated facts bound to this exact capture, never a matching PNG."""
    capture, version = image_provenance(png)
    return _from_source(capture, mapping, version=version)


def _from_source(capture, mapping, canvas_rect=None, *, version=None):
    size = mapping.source_size
    geometry = {"source_size": size, "source_rect": (0, 0, *size), "mapping": mapping}
    if capture is None:
        return ImageMetadata(source="unknown", **geometry)
    pixels = capture["pixelSource"]
    stream = pixels.get("kind") == "stream"
    return ImageMetadata(
        **geometry,
        canvas_rect=canvas_rect,
        components=tuple(
            _from_source(part, ImageCoordinates(part["size"], (w, h)), (x, y, x + w, y + h))
            for part, (x, y, w, h) in capture["components"] if part is not None
        ),
        source=pixels.get("kind", "unknown"),
        kind=capture["kind"],
        pid=pixels.get("pid"),
        window_id=pixels.get("windowId"),
        frame_id=pixels.get("frameId"),
        content_version=pixels.get("frameId", version),
        started_at=capture["startedAt"] / 1000,
        completed_at=capture["completedAt"] / 1000,
        captured_at=int(pixels["capturedNs"]) / 1_000_000_000 if stream else None,
        confirmed_at=int(pixels["confirmedNs"]) / 1_000_000_000 if stream else None,
        captured_monotonic_ns=int(pixels["capturedMonotonicNs"]) if stream else None,
        confirmed_monotonic_ns=int(pixels["confirmedMonotonicNs"]) if stream else None,
    )


def screenshot_metadata(source, delivered, coordinates: ImageCoordinates | None) -> ImageMetadata | None:
    if not source or not delivered:
        return None
    if coordinates is None:
        original = png_size(source)
        output = original if delivered is source else png_size(delivered)
        coordinates = ImageCoordinates((original["width"], original["height"]), (output["width"], output["height"]))
    # Registered presentations validate both the public PNG and its original.
    # Display-only annotations have no independent capture identity.
    bound = delivered if capture_metadata(delivered) is not None else source
    return capture_facts(bound, coordinates)
