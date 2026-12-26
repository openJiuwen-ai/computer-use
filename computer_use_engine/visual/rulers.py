# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Frame displayed screenshots with absolute pixel rulers below and to the right."""

from contextlib import closing
from functools import cache, lru_cache
from io import BytesIO

from computer_use.protocol.png import rgba_png
from PIL import Image, ImageDraw, ImageFont

MARGINS = (64, 38)
_INK = "#253044"


@cache
def _font():
    for name in ("Menlo.ttc", "DejaVuSansMono.ttf", "consola.ttf"):
        try:
            return ImageFont.truetype(name, 17)
        except OSError:
            continue
    return ImageFont.load_default(size=17)


def _ticks(start: int, stop: int, step: int, scale: int):
    for value in range(start + (-start % step), stop, step):
        yield value, (value - start) * scale


def frame_screenshot(
    content: Image.Image, margins: tuple[int, int] = MARGINS, *, crop_box: tuple[int, int, int, int] | None = None
) -> Image.Image:
    """Draw full-canvas coordinates or the original coordinates of a magnified crop."""
    width, height = content.size
    frame = Image.new("RGBA", (width + margins[0], height + margins[1]), "#f2f5f6")
    if crop_box is None:
        left, top, right, bottom = 0, 0, frame.width, frame.height
        scale, minor, major = 1, 20, 100
    else:
        left, top, right, bottom = crop_box
        scale, minor, major = width // (right - left), 5, 20
    draw = ImageDraw.Draw(frame)
    font = _font()
    draw.line((0, height, (right - left) * scale - 1, height), fill="#97a4ae")
    draw.line((width, 0, width, (bottom - top) * scale - 1), fill="#97a4ae")
    for value, x in _ticks(left, right, minor, scale):
        labelled = value % major == 0
        draw.line((x, height, x, height + (9 if labelled else 4)), fill=_INK if labelled else "#516272")
        if labelled:
            label = str(value)
            at_edge = x < font.getlength(label) / 2 + 2
            draw.text((2 if at_edge else x, height + 12), label, font=font, fill=_INK, anchor="lt" if at_edge else "mt")
    for value, y in _ticks(top, bottom, minor, scale):
        labelled = value % major == 0
        draw.line((width, y, width + (9 if labelled else 4), y), fill=_INK if labelled else "#516272")
        if labelled:
            at_edge = y < font.size / 2 + 2
            draw.text(
                (width + 13, 2 if at_edge else y), str(value), font=font, fill=_INK, anchor="lt" if at_edge else "lm"
            )
    if crop_box is None:
        # These markers identify the dimensions of the delivered screenshot, including its rulers.
        last_x, last_y = frame.width - 1, frame.height - 1
        draw.line((last_x, height - 2, last_x, height + 9), fill=_INK)
        draw.text((last_x - 2, height - 4), f"x{last_x}", font=font, fill=_INK, anchor="rb")
        draw.line((width - 2, last_y, width + 9, last_y), fill=_INK)
        draw.text((width - 6, last_y - 1), f"y{last_y}", font=font, fill=_INK, anchor="rb")
    frame.paste(content, (0, 0))
    return frame


@lru_cache(maxsize=2)
def _empty_frame(size, margins):
    # Cache only the drawing. Never retain a window's pixels or paste onto
    # the shared image. An opaque paste replaces even fully transparent RGB.
    with Image.new("RGBA", size) as blank:
        return frame_screenshot(blank, margins)


def render_screenshot(png, coordinates):
    """Render the source using the same content size and margins that map its points."""
    if coordinates.source_size == coordinates.delivered_size and coordinates.margins == (0, 0):
        return memoryview(png).tobytes()
    with closing(Image.open(BytesIO(png))) as opened:
        image = opened.convert("RGBA")
    if image.size != coordinates.content_size:
        image = image.resize(coordinates.content_size, Image.Resampling.LANCZOS)
        image.info.clear()
    if getattr(png, "_window_frame", False) and max(coordinates.delivered_size) <= 4096:
        if coordinates.margins != (0, 0):
            frame = _empty_frame(image.size, coordinates.margins).copy()
            frame.paste(image, (0, 0))
            image = frame
        return bytes(rgba_png(*image.size, image.tobytes()))
    if coordinates.margins != (0, 0):
        image = frame_screenshot(image, coordinates.margins)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
