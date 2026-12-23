# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Annotate a request copy only. Source frames and coordinate authority stay with the host."""

from dataclasses import dataclass
from io import BytesIO

from .types import Frame, Pointer


@dataclass(frozen=True)
class RenderedReference:
    png: bytes
    has_detail: bool


class ReferenceMarker:
    """Reuse one marked reference for one consumer. Release the renderer at the end of a turn."""

    def __init__(self):
        self._last = (None, None)

    def render(self, frame: Frame, point: Pointer, limit: int) -> bytes | None:
        rendered = self.annotate(frame, point, limit)
        return rendered.png if rendered else None

    def annotate(self, frame: Frame, point: Pointer, limit: int) -> RenderedReference | None:
        """Keep image bytes and their caption metadata together across cache hits."""
        key = (frame.scope, frame.digest, point.x, point.y)
        previous, rendered = self._last
        if previous != key:
            rendered = _annotate(frame.data, point, limit)
            if rendered is not None:
                self._last = (key, rendered)
        return rendered if rendered is not None and len(rendered.png) <= limit else None


def _with_detail(canvas, point):
    """Keep the whole reference below a magnified strip centered on the user's pointer."""
    from PIL import Image

    w, h = canvas.size
    if min(w, h) < 320 or w * h > 8_388_608:
        return canvas, False
    width, height = w // 2, min(w, h) // 6
    left = max(0, min(w - width, point.x - width // 2))
    top = max(0, min(h - height, point.y - height // 2))
    detail = canvas.crop((left, top, left + width, top + height))
    result = Image.new("RGBA", (w, h + height * 2 + 6), "#25384b")
    result.paste(detail.resize((w, height * 2), Image.Resampling.BILINEAR))
    result.paste(canvas, (0, height * 2 + 6))
    return result, True


def mark_reference(data, point, limit):
    """Return an annotated PNG if it fits. Keep the center and nearby labels legible."""
    rendered = _annotate(data, point, limit)
    return rendered.png if rendered else None


def _annotate(data: bytes, point: Pointer, limit: int) -> RenderedReference | None:
    from PIL import Image, ImageDraw

    try:
        with Image.open(BytesIO(data)) as src:
            if src.width * src.height > 16_777_216 or min(src.size) < 48:
                return None
            if not (0 <= point.x < src.width and 0 <= point.y < src.height):
                return None
            canvas = src.convert("RGBA")
    except (Image.DecompressionBombError, OSError, ValueError):
        return None
    draw = ImageDraw.Draw(canvas)
    radius = max(10, min(22, round(min(canvas.size) * 0.022)))
    for margin, color, width in ((1, "white", 5), (0, "#dc125a", 3)):
        r = radius + margin
        draw.ellipse((point.x - r, point.y - r, point.x + r, point.y + r), outline=color, width=width)
    buf = BytesIO()
    image, has_detail = _with_detail(canvas, point)
    image.save(buf, format="PNG", compress_level=2)
    return RenderedReference(buf.getvalue(), has_detail) if buf.tell() <= limit else None
