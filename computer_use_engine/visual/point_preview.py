# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Draw a magnified point preview with rulers in the delivered screenshot's pixels."""

from io import BytesIO
from math import floor

from computer_use.protocol.png import PNG
from computer_use.types import Point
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
    zoom, margin, header, footer = 3, 46, 25, 24
    crop_w = min(192, width)
    crop_h = min(96, height)
    left = max(0, min(floor(x) - crop_w // 2, width - crop_w))
    top = max(0, min(floor(y) - crop_h // 2, height - crop_h))
    crop = image.crop((left, top, left + crop_w, top + crop_h))
    detail = crop.resize((crop_w * zoom, crop_h * zoom), Image.Resampling.NEAREST)

    panel = Image.new("RGB", (max(190, margin + detail.width + 12), header + detail.height + footer), "white")
    draw = ImageDraw.Draw(panel)
    ink = "#253044"
    draw.rectangle((0, 0, panel.width - 1, panel.height - 1), outline=ink)
    draw.text((8, 4), f"3x detail  ({x:g}, {y:g})", font=ImageFont.load_default(size=14), fill=ink)
    panel.paste(detail, (margin, header), detail)
    _crosshair(draw, margin + floor((x - left) * zoom), header + floor((y - top) * zoom))
    ruler = ImageFont.load_default(size=13)
    bottom = header + detail.height
    for tick in range(left + (-left % 5), left + crop_w, 5):
        pos = margin + (tick - left) * zoom
        major = tick % 20 == 0
        draw.line((pos, bottom, pos, bottom + (5 if major else 2)), fill=ink)
        if major:
            draw.text((pos, bottom + 7), str(tick), font=ruler, fill=ink, anchor="mt")
    for tick in range(top + (-top % 5), top + crop_h, 5):
        pos = header + (tick - top) * zoom
        major = tick % 20 == 0
        draw.line((margin - (5 if major else 2), pos, margin - 1, pos), fill=ink)
        if major:
            draw.text((margin - 7, pos), str(tick), font=ruler, fill=ink, anchor="rm")
    return panel


def render_point_preview(pixels: bytes, point: Point, delivered_size: tuple[int, int] | None) -> PNG:
    """Return a 3x crop around the point selected on the delivered screenshot."""
    with Image.open(BytesIO(pixels)) as source:
        image = source.convert("RGBA")
    if delivered_size is not None and image.size != delivered_size:
        image = image.resize(delivered_size, Image.Resampling.LANCZOS)
    buffer = BytesIO()
    _detail(image, point).save(buffer, format="PNG")
    return PNG(buffer.getvalue())
