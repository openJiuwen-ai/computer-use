# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Draw a magnified point preview with rulers in the delivered screenshot's pixels."""

from io import BytesIO
from math import floor

from computer_use.protocol.png import PNG
from computer_use.types import Point
from computer_use.visual.rulers import MARGINS, frame_screenshot
from PIL import Image, ImageDraw, ImageFont


def _crosshair(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    arms = (
        (x - 14, y, x - 4, y),
        (x + 4, y, x + 14, y),
        (x, y - 14, x, y - 4),
        (x, y + 4, x, y + 14),
    )
    for color, width in (("white", 5), ("#c42146", 2)):
        for segment in arms:
            draw.line(segment, fill=color, width=width)


def _detail(image: Image.Image, point: Point) -> Image.Image:
    width, height = image.size
    x, y = point
    zoom, header = 3, 25
    crop_w = min(192, width)
    crop_h = min(96, height)
    left = max(0, min(floor(x) - crop_w // 2, width - crop_w))
    top = max(0, min(floor(y) - crop_h // 2, height - crop_h))
    crop_box = (left, top, left + crop_w, top + crop_h)
    crop = image.crop(crop_box)
    detail = crop.resize((crop_w * zoom, crop_h * zoom), Image.Resampling.NEAREST)

    # Leave room for the coordinate heading even on a very narrow screenshot.
    right_margin = max(MARGINS[0], 190 - detail.width)
    framed = frame_screenshot(detail, (right_margin, MARGINS[1]), crop_box=crop_box)
    panel = Image.new("RGB", (framed.width, header + framed.height), "white")
    panel.paste(framed, (0, header), framed)
    draw = ImageDraw.Draw(panel)
    draw.text((8, 4), f"3x detail  ({x:g}, {y:g})", font=ImageFont.load_default(size=14), fill="#253044")
    _crosshair(draw, floor((x - left) * zoom), header + floor((y - top) * zoom))
    return panel


def render_point_preview(pixels: bytes, point: Point) -> PNG:
    """Return a 3x crop around the point selected on the delivered screenshot."""
    with Image.open(BytesIO(pixels)) as source:
        image = source.convert("RGBA")
    buffer = BytesIO()
    _detail(image, point).save(buffer, format="PNG")
    return PNG(buffer.getvalue())
