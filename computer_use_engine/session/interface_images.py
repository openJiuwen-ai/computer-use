# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Captured window composition and coordinate mapping for each UI view."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from io import BytesIO
from typing import TYPE_CHECKING, Protocol, TypeAlias

from computer_use.diagnostics import local_failure
from computer_use.protocol.captures import capture_metadata
from computer_use.session.image_coordinates import ImageCoordinates
from PIL import Image

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Any

    from computer_use.native.contracts import Binding
    from computer_use.protocol.png import PNG
    from computer_use.session.interfaces import WindowIdentity
    from computer_use.types import Point

ImageBox: TypeAlias = tuple[float, float, float, float]
Membership: TypeAlias = tuple[tuple[str, str, str | None, str, bool | None], ...]


class CapturedWindow(Protocol):
    """Window identity, pixels, and transform used by image composition."""

    @property
    def target(self) -> Binding:
        pass

    @property
    def image(self) -> PNG:
        pass

    @property
    def coordinates(self) -> Mapping[str, Any]:
        pass


@dataclass(frozen=True)
class ImagePiece:
    """One original capture placed into a composed view.

    Attributes:
        window: Exact member-window identity.
        image: Original capture and its retained native coordinate map.
        box: Placement rectangle in composed-image pixels.
        scope_confirmed: Whether this capture can contribute current coordinate authority.
    """

    window: str
    image: CapturedWindow
    box: ImageBox
    scope_confirmed: bool = True

    def contains(self, point: Point) -> bool:
        x, y, width, height = self.box
        return x <= point[0] < x + width and y <= point[1] < y + height

    def native_point(self, point: Point) -> Point:
        x, y, width, height = self.box
        metadata = capture_metadata(self.image.image)
        return (point[0] - x) * metadata["width"] / width, (point[1] - y) * metadata["height"] / height

    def draws_at(self, point: Point) -> bool:
        """Sample the alpha drawn by the compositor in this canvas pixel."""
        x, y, width, height = self.box
        col, row = math.floor(point[0] - x), math.floor(point[1] - y)
        with Image.open(BytesIO(self.image.image)) as original:
            pixels = original if original.mode == "RGBA" else original.convert("RGBA")
            if pixels.size == (width, height):
                return pixels.getpixel((col, row))[3] != 0
            # A one-pixel floating crop can round transparent edges differently
            # from the full layer. Use the compositor's actual sampling grid.
            left, right = _lanczos_span(col, pixels.width, width)
            top, bottom = _lanczos_span(row, pixels.height, height)
            with pixels.crop((left, top, right, bottom)) as support:
                low, high = support.getextrema()[3]
            if low == high:
                return bool(low)
            with pixels.getchannel("A") as alpha, alpha.resize((width, height), Image.Resampling.LANCZOS) as fitted:
                return fitted.getpixel((col, row)) != 0


def _lanczos_span(pixel, source, size):
    """Include the three-lobe filter support on both sides of the entire pixel."""
    scale = source / size
    radius = 3 * max(1, scale)
    return max(0, math.floor(pixel * scale - radius)), min(source, math.ceil((pixel + 1) * scale + radius))


@dataclass
class InterfaceImage:
    """Per-view pixels and input authority retained by the image owner.

    Attributes:
        png: Composed or original PNG bytes.
        pieces: Original capture mappings, ordered for hit testing.
        membership: Member/modal layout observed with this canvas.
        origin: Native-space canvas origin used by composition.
        scale: Native-to-canvas scale.
        delivered: Epoch when these pixels were returned to the model, or None.
        digest: SHA-256 digest of the retained PNG.
        expired: Whether the existing mapping has been invalidated.
        unavailable_mapping: Whether partial pixels lack an overall coordinate map.
        delivered_coordinates: Actual model-image pixels mapped to this retained canvas.
        generation: Acquisition order within the owning application.
        source_canvas: Shared original canvas kept alive by its fixed-window views.
        identities: Captured generations for host/source aliases, never rebound at delivery.
    """

    png: PNG
    pieces: tuple[ImagePiece, ...]
    membership: Membership
    origin: Point = (0, 0)
    scale: float = 1.0
    delivered: int | None = None
    digest: bytes = b""
    expired: bool = False
    unavailable_mapping: bool = False
    delivered_coordinates: ImageCoordinates | None = None
    generation: int = 0
    source_canvas: InterfaceImage | None = field(default=None, repr=False)
    content_hosts: tuple[tuple[str, str], ...] = ()
    shared_pixels: tuple[tuple[str, str], ...] = ()
    identities: tuple[WindowIdentity, ...] = ()
    independent_images: tuple[InterfaceImage, ...] = field(default=(), repr=False)

    def for_window(self, window: str) -> InterfaceImage | None:
        """Keep this displayed canvas, restricted to one fixed window's scope.

        Pixel coordinates stay in the original displayed PNG, including any
        composition offsets and delivery scaling. Other members' pixels do not
        acquire input authority merely because they occur in that same PNG.
        """
        members = {item[0]: item for item in self.membership}
        hosts = dict(self.content_hosts)
        scope = dict(self.shared_pixels).get(window, window)

        def within(key: str) -> bool:
            pending, seen = [key], set()
            while pending:
                key = pending.pop()
                if key == scope:
                    return True
                if key in seen:
                    continue
                seen.add(key)
                item = members.get(key)
                if item is not None and item[3] == "known" and item[2] is not None:
                    pending.append(item[2])
                if key in hosts and hosts[key] in members:
                    pending.append(hosts[key])
            return False

        pieces = tuple(piece for piece in self.pieces if within(piece.window))
        if window not in members or not pieces or not any(piece.scope_confirmed for piece in pieces):
            return None
        membership = tuple(item for item in self.membership if item[0] == window or within(item[0]))
        if pieces == self.pieces and membership == self.membership:
            return self
        return replace(self, pieces=pieces, membership=membership, source_canvas=self.source_canvas or self)

    def _outside_frame(self, delivered: Point, source: Point) -> str:
        """Place the refused point against the region this window owns in the delivered frame."""
        if not self.pieces:
            x, y = math.floor(delivered[0]), math.floor(delivered[1])
            return f"({x}, {y}) is not on this frame"
        left = min(piece.box[0] for piece in self.pieces)
        top = min(piece.box[1] for piece in self.pieces)
        right = max(piece.box[0] + piece.box[2] for piece in self.pieces)
        bottom = max(piece.box[1] + piece.box[3] for piece in self.pieces)
        # Agent clicks are in delivered pixels; map the owned box the same way so
        # the numbers match the screenshot the caller actually holds.
        if self.delivered_coordinates is not None:
            x, y = (round(value, 1) for value in delivered)
            corner_a = self.delivered_coordinates.delivered_point((left, top))
            corner_b = self.delivered_coordinates.delivered_point((right, bottom))
            left_d, top_d = (round(value, 1) for value in corner_a)
            right_d, bottom_d = (round(value, 1) for value in corner_b)
            return (
                f"({x}, {y}) lies outside the ({left_d}, {top_d})-({right_d}, {bottom_d}) region "
                "this window owns in the delivered image, so the pixel belongs to another window "
                "composed into it"
            )
        x, y = math.floor(source[0]), math.floor(source[1])
        return (
            f"({x}, {y}) lies outside the ({left}, {top})-({right}, {bottom}) region this window "
            "owns in that frame, so the pixel belongs to another window composed into it"
        )

    def point_mappings(self, point: Point) -> tuple[Point, tuple[ImagePiece, ...]]:
        """Locate a delivered point geometrically, retaining each in-scope mapping at that point."""
        delivered = point
        if self.delivered_coordinates is not None:
            point = self.delivered_coordinates.source_point(point)
        pieces = tuple(piece for piece in reversed(self.pieces) if piece.contains(point))
        if pieces:
            return point, pieces
        if self.source_canvas is not None and len(self.pieces) < len(self.source_canvas.pieces):
            # A fixed view retains the original RGBA composite. Visible
            # pixels outside its retained pieces still have no input authority.
            x, y = point
            with Image.open(BytesIO(self.png)) as pixels:
                if (
                    0 <= x < pixels.width and 0 <= y < pixels.height
                    and pixels.getpixel((math.floor(x), math.floor(y)))[3] != 0
                ):
                    # The frame is older than the window.  Say what to do about
                    # it: this raises inside the model's own python, so the text
                    # is the only chance to keep it from abandoning the window
                    # for desktop coordinates (GIMP export and Calc's conditional
                    # formatting both fell into 100+ global clicks from here).
                    # Name the region the window does own: a frame that composes
                    # several windows has pixels that belong to a neighbour, and
                    # a point outside this box is the model addressing the wrong
                    # member of the composite, which "read it again" cannot fix.
                    raise local_failure(
                        "the point is outside the selected window's captured scope — "
                        f"{self._outside_frame(delivered, point)}. Read the window again "
                        "and take the point from the new frame; the same point against the same "
                        "frame cannot land.")
        raise local_failure(
            "the point is in a gap outside the captured windows — no captured window covers "
            "it, so no window can receive it. Capture the window that owns the point and click "
            "on that frame.",
        )

    def hit(
        self, point: Point, *, scope_required: bool = True, drag_source: ImagePiece | None = None,
    ) -> tuple[ImagePiece, Point]:
        """Resolve an object input from the ordered pixels that produced the delivered view."""
        if scope_required and self.unavailable_mapping:
            raise local_failure("the partial image has no confirmed overall window mapping", "snapshot_expired")
        point, local = self.point_mappings(point)
        if not scope_required:
            return local[0], local[0].native_point(point)

        # A fixed view may show contributions from outside its input scope.
        covering = local if self.source_canvas is None else tuple(
            piece for piece in reversed(self.source_canvas.pieces) if piece.contains(point)
        )
        release = drag_source if drag_source is not None and drag_source.contains(point) else None
        if release is not None and len(covering) == 1:
            return release, release.native_point(point)
        visible = next((piece for piece in covering if piece.draws_at(point)), None)
        if visible is None:
            if release is not None:
                return release, release.native_point(point)
            raise local_failure(
                "this point is outside confirmed visible window pixels — another window "
                "covers it, or this frame predates the window coming to the front. Read the "
                "window that is in front now and take the point from that frame.")
        if not visible.scope_confirmed:
            raise local_failure(
                "the captured window's current scope is unconfirmed — the frame no longer "
                "matches the window's size or position. Read the window again before clicking "
                "in it.", "observation_incomplete")
        if release is not None and visible is not release and visible is not covering[0]:
            raise local_failure("the release is outside confirmed visible window pixels of the pressed window")
        if not any(visible is piece for piece in local):
            raise local_failure(
                "the point is outside the selected window's captured scope — the pixel belongs "
                "to a window this frame was not scoped to. Read the window that owns it and "
                "take the point from that frame.")
        return visible, visible.native_point(point)


def signature(members: Mapping[str, Mapping[str, Any]]) -> Membership:
    return tuple(
        sorted(
            (item["window"], item["surface"], item["parent"], item["parentState"], item["modal"])
            for item in members.values()
        )
    )


def content_signature(members: Mapping[str, Mapping[str, Any]]) -> tuple[tuple[str, str], ...]:
    """Freeze logical host evidence with the exact captured canvas."""
    return tuple(sorted(
        (key, item["content"]["host"])
        for key, item in members.items()
        if item.get("content", {}).get("host") in members
    ))


def shared_pixel_signature(members):
    return tuple((key, host) for key, host in content_signature(members)
                 if members[key]["content"]["evidence"] == "nativeWindowID")


def frame(image: CapturedWindow) -> ImageBox:
    a, b, c, d, x, y = image.coordinates["toNative"]
    invalid_b = True if b != 0 or c != 0 or a <= 0 or d <= 0 else False
    if invalid_b:
        raise ValueError("The driver did not provide a rectangular, positive window mapping.")
    metadata = capture_metadata(image.image)
    return x, y, a * metadata["width"], d * metadata["height"]


def overlaps(a: ImageBox, b: ImageBox) -> bool:
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
