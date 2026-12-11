# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Frame displayed screenshots with absolute pixel rulers below and to the right."""

from functools import cache
from io import BytesIO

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


def frame_screenshot(content: Image.Image, margins: tuple[int, int] = MARGINS) -> Image.Image:
    width, height = content.size
    frame = Image.new("RGBA", (width + margins[0], height + margins[1]), "#f2f5f6")
    last_x, last_y = frame.width - 1, frame.height - 1
    draw = ImageDraw.Draw(frame)
    font = _font()
    draw.line((0, height, last_x, height), fill="#97a4ae")
    draw.line((width, 0, width, last_y), fill="#97a4ae")
    for x in range(0, frame.width, 20):
        major = x % 100 == 0
        draw.line((x, height, x, height + (9 if major else 4)), fill=_INK if major else "#516272")
        if major:
            draw.text((x or 2, height + 12), str(x), font=font, fill=_INK, anchor="mt" if x else "lt")
    for y in range(0, frame.height, 20):
        major = y % 100 == 0
        draw.line((width, y, width + (9 if major else 4), y), fill=_INK if major else "#516272")
        if major:
            draw.text((width + 13, y or 2), str(y), font=font, fill=_INK, anchor="lm" if y else "lt")
    draw.line((last_x, height - 2, last_x, height + 9), fill=_INK)
    draw.text((last_x - 2, height - 4), f"x{last_x}", font=font, fill=_INK, anchor="rb")
    draw.line((width - 2, last_y, width + 9, last_y), fill=_INK)
    draw.text((width - 6, last_y - 1), f"y{last_y}", font=font, fill=_INK, anchor="rb")
    frame.paste(content, (0, 0))
    return frame


def render_screenshot(png, coordinates):
    """Render the source using the same content size and margins that map its points."""
    if coordinates.source_size == coordinates.delivered_size and coordinates.margins == (0, 0):
        return memoryview(png).tobytes()
    with Image.open(BytesIO(png)) as opened:
        image = opened.convert("RGBA")
    if image.size != coordinates.content_size:
        image = image.resize(coordinates.content_size, Image.Resampling.LANCZOS)
    if coordinates.margins != (0, 0):
        image = frame_screenshot(image, coordinates.margins)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
