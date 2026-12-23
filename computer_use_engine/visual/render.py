# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Present visual references as a text legend and a display-only marked image."""

from __future__ import annotations

from contextlib import closing
from hashlib import sha256
from io import BytesIO
from typing import TYPE_CHECKING, NamedTuple
from weakref import ref

from computer_use.interaction.read.presentation.formatting import json_string
from computer_use.protocol.captures import capture_metadata
from computer_use.protocol.png import PNG, png_size
from PIL import Image, ImageDraw, ImageFont

from .model import VisualIndex
from .rulers import frame_screenshot

if TYPE_CHECKING:
    from computer_use.session.image_coordinates import ImageCoordinates

MARK_COLOR = "#ff2fb3"


def visual_reference_hint(window) -> str:
    """Keep the directly usable selector in the observation's own scope."""
    owner = f", window={window}" if window is not None else ""
    return f"from computer_use import VisualRef\napp.element(VisualRef(n){owner})  # n is the number after v"


def render_legend(index: VisualIndex, *, window=None, marked=True) -> str:
    """Keep one provider and window declaration beside the frame's badges."""
    scope = f"window={window}, " if window is not None else ""
    heading = f"Visual elements ({scope}source={index.source}"
    if not index.elements:
        coverage = " Coverage: partial." if index.truncated else ""
        return heading + "): " + (index.detail or "No OCR text was captured.") + coverage
    owner = f", window={window}" if window is not None else ""
    lines = [
        heading + (", marked on the image):" if marked else ", text only):"),
        visual_reference_hint(window),
        (
            f'app.element("label"{owner}) tries AX first. '
            "A new read on this App invalidates old visual elements and reassigns numbers."
        ),
    ]
    for element in index.elements:
        # Each capture label is bounded to 256 units at the wire. Quote it
        # reversibly so app.element(<label>) receives the actual OCR name.
        label = json_string(" ".join(element.label.split()))
        lines.append(f"v{element.ref} {label}")
    if index.truncated:
        lines.append("Visual element coverage: partial.")
    return "\n".join(lines)


class _MarkedRecipe(NamedTuple):
    kind: str
    scope: object
    digest: bytes
    coordinates: ImageCoordinates
    badges: tuple
    unmarked: tuple


class MarkedCopy:
    """Copy identical drawn pixels from a still-live view, never its capture or mapping."""

    @staticmethod
    def recipe(png, index, coordinates):
        meta = capture_metadata(png)
        if not meta or meta["id"] != index.frame_id:
            return None
        # The badge only prints the number. Labels, confidence and frame
        # references always come from the new table, even on a bitmap hit.
        try:
            return _MarkedRecipe(
                meta["kind"], meta["scope"], sha256(png).digest(), coordinates,
                tuple((item.ref, item.rect) for item in index.elements),
                tuple(_unmarked_regions(png, index, coordinates)),
            )
        except (ValueError, MemoryError):
            # Planning a copy has the same display-only contract as rendering.
            return None

    def __init__(self, recipe, marked, observation):
        self._recipe = recipe
        self._observation = ref(observation)
        try:
            self._digest = sha256(marked).digest()
        except MemoryError:
            self._digest = None

    def copy(self, recipe):
        held = self._observation()
        if held is None or self._digest is None or self._recipe != recipe:
            return None
        if not isinstance(held.screenshot, PNG):
            return None
        # The host may have refitted the image, or a caller edited it.
        # Verify the private copy itself before returning a fresh object.
        try:
            pixels = PNG(held.screenshot)
            return pixels if sha256(pixels).digest() == self._digest else None
        except MemoryError:
            return None


def render_marks(
    png,
    index: VisualIndex,
    *,
    coordinates: ImageCoordinates | None = None,
    source=None,
) -> PNG | None:
    """Draw numbered outlines on a display-only copy of the delivered image.

    The returned image keeps the source dimensions unless ``coordinates`` supplies
    a delivered-size mapping for the same source PNG. It is never the coordinate
    authority for input. When rendering an immutable copy, pass the original
    source to preserve the geometry of text already named by accessibility.
    A display-only failure returns None without losing the observation.
    """
    try:
        return _render_marked(png, index, coordinates, png if source is None else source)
    except (OSError, ValueError, MemoryError, Image.DecompressionBombError):
        return None


def _render_marked(png, index: VisualIndex, coordinates: ImageCoordinates | None, source) -> PNG:
    size = png_size(png)
    if coordinates is not None and tuple(coordinates.source_size) != (size["width"], size["height"]):
        # Never scale marks with a coordinate map from another frame or size.
        coordinates = None
    # Release the decoded source before allocating RGBA resampling buffers.
    with closing(Image.open(BytesIO(png))) as opened:
        image = opened.convert("RGBA")
    if coordinates is not None and coordinates.content_size != coordinates.source_size:
        image = image.resize(coordinates.content_size, Image.Resampling.LANCZOS)
        # As for a resized unmarked display copy, bound the payload by its
        # RGBA pixels. Large source profiles remain on the original PNG.
        image.info.clear()
    draw = ImageDraw.Draw(image)
    font = _font()
    regions = []
    for element in index.elements:
        regions.append(_delivered_bounds(element.rect, coordinates))
        draw.rectangle(regions[-1], outline=MARK_COLOR, width=2)
    obstacles = regions.copy()
    background = _unmarked_regions(source, index, coordinates)
    for element, region in zip(index.elements, regions, strict=True):
        badge = _badge_bounds(image.size, region, obstacles, background)
        obstacles.append(badge)
        draw.rectangle(badge, fill=MARK_COLOR)
        draw.text((badge[0] + 2, badge[1] + 2), f"v{element.ref}", fill="white", font=font, anchor="lt")
    if coordinates is not None and coordinates.margins != (0, 0):
        image = frame_screenshot(image, coordinates.margins)
    output = BytesIO()
    image.save(output, format="PNG")
    return PNG(output.getvalue())


def _unmarked_regions(source, index, coordinates):
    """An OCR row removed from the legend still occupies pixels on the screenshot."""
    evidence = capture_metadata(source)
    if evidence is None or evidence["id"] != index.frame_id:
        return ()
    marked = {element.rect for element in index.elements}
    background = []
    for line in evidence.get("visualText", {}).get("lines", ()):
        box = line["rect"]
        rect = box["x"], box["y"], box["width"], box["height"]
        if rect not in marked:
            background.append(_delivered_bounds(rect, coordinates))
    return background


def _overlap(left, top, right, bottom, boxes):
    return sum(
        (min(right, x2) - max(left, x1) + 1) * (min(bottom, y2) - max(top, y1) + 1)
        for x1, y1, x2, y2 in boxes
        if left <= x2 and x1 <= right and top <= y2 and y1 <= bottom
    )


def _badge_bounds(size, region, obstacles, background):
    """Prefer a clear adjacent position in the final pixel grid."""
    x, y, right, bottom = region
    # The 14px font needs at most 24 × 10 for v1 through v64. Keep two
    # pixels of padding on the inclusive rectangle, without shrinking text.
    width, height = 27, 13
    above, below = y - height - 2, bottom + 2
    middle = (y + bottom - height) // 2
    positions = (
        (x, above),
        (x, below),
        (right - width, above),
        (right - width, below),
        (x - width - 2, middle),
        (right + 2, middle),
    )
    # Pillow includes both ends of a rectangle. Keep the whole badge on
    # screen, even when a projected region is only a few pixels wide.
    least_overlap = (float("inf"), float("inf"))
    for left, top in positions:
        left = max(0, min(left, size[0] - width - 1))
        top = max(0, min(top, size[1] - height - 1))
        bounds = left, top, left + width, top + height
        # Break ties with the unmarked text. Keep numbered rows and
        # previously placed badges readable even on crowded displays.
        overlap = _overlap(*bounds, obstacles), _overlap(*bounds, background)
        if overlap < least_overlap:
            best, least_overlap = bounds, overlap
            if overlap == (0, 0):
                break
    return best


def _font():
    try:
        return ImageFont.load_default(size=14)
    except TypeError:
        return ImageFont.load_default()


def _delivered_bounds(rect, coordinates: ImageCoordinates | None):
    x, y, width, height = rect
    if coordinates is not None:
        delivered = coordinates.delivered_rect({"x": x, "y": y, "width": width, "height": height})
        x, y, width, height = delivered["x"], delivered["y"], delivered["width"], delivered["height"]
    # Pillow draws the pixel containing each endpoint. Fractional gaps
    # between boxes can still overlap in that same column or row.
    return int(x), int(y), int(x + width), int(y + height)
