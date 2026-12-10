# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from collections import Counter
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use import Computer, ComputerUseError, Element
from computer_use.native.contracts import Binding
from computer_use.protocol.png import PNG
from computer_use.session.image_coordinates import ImageCoordinates
from computer_use.session.interface_images import ImagePiece, InterfaceImage
from computer_use.visual.point_preview import render_point_preview
from PIL import Image, ImageDraw


def screenshot(point):
    image = Image.new("RGB", (640, 352), "#1d3f67")
    x, y = point
    ImageDraw.Draw(image).rectangle((2 * x - 4, 2 * y - 4, 2 * x + 4, 2 * y + 4), fill="#00df40")
    buf = BytesIO()
    image.save(buf, "PNG")
    return PNG(buf.getvalue())


def assert_aimed_at_green(png):
    # Locate the crossing of the four red arms independently in each panel.
    # The source pixels in the open center must still depict the intended control.
    with Image.open(BytesIO(png)) as image:
        rgb = image.convert("RGB")
        rows = {}
        for index, (red, green, blue) in enumerate(rgb.get_flattened_data()):
            if red > 130 and red > 2 * green and red > 1.5 * blue:
                y, x = divmod(index, rgb.width)
                rows.setdefault(y, []).append(x)
        bands = []
        for y in sorted(rows):
            if not bands or y - bands[-1][-1] > 15:
                bands.append([])
            bands[-1].append(y)
        assert len(bands) == 2
        for band in bands:
            x = Counter(x for row in band for x in rows[row]).most_common(1)[0][0]
            y = max(band, key=lambda row: len(rows[row]))
            red, green, blue = rgb.getpixel((x, y))
            assert green > 170 and red < 50 and blue < 110


@pytest.mark.parametrize("scope", ["window", "desktop"])
@pytest.mark.parametrize("at", [(103, 68), (318, 173)])
def test_preview_uses_the_retained_delivered_point_without_native_io(scope, at):
    png = screenshot(at)
    before = bytes(png)
    scale = ImageCoordinates((640, 352), (320, 176))
    with Computer() as computer:
        controller = computer._controller
        controller.run = AsyncMock(side_effect=AssertionError("preview sent a desktop request"))
        if scope == "window":
            app = computer.app("Editor")
            binding = Binding("s", "app", "w", "surface", capture="first")
            piece = ImagePiece("w", SimpleNamespace(target=binding, image=png), (0, 0, 640, 352))
            app._instance.delivered_image = InterfaceImage(png, (piece,), (), delivered_coordinates=scale)
            point = app.point(at)
            app._instance.delivered_image = None
        else:
            desktop = controller.desktop
            desktop.record(
                {
                    "desktopRef": "first",
                    "binding": {"session": "s"},
                    "screenshot": png,
                    "observation": {
                        "displays": [{"captured": True, "rect": {"x": 0, "y": 0, "width": 640, "height": 352}}]
                    },
                }
            )
            desktop.delivered(png, scale)
            point = computer.point(at)
            desktop.reset()
        preview = point.preview()
        assert bytes(png) == before
        assert_aimed_at_green(preview)
        assert bytes(point.preview()) == bytes(preview)
        controller.run.assert_not_called()


def test_element_target_has_no_screenshot_to_preview():
    with Computer() as computer:
        binding = Binding("s", "app", "window", "surface", "node")
        element = Element(computer._controller, computer.app("Editor"), {"binding": binding}, _internal=True)
        with pytest.raises(ComputerUseError, match="screenshot point"):
            element.target.preview()


def test_detail_rulers_locate_a_target_near_the_image_edge(monkeypatch):
    labels = {"mt": {}, "rm": {}}
    draw_text = ImageDraw.ImageDraw.text

    def record_text(draw, xy, text, **options):
        if text.isdecimal():
            labels[options["anchor"]][int(text)] = xy
        return draw_text(draw, xy, text, **options)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", record_text)
    at = (318, 173)
    png = render_point_preview(screenshot(at), at, (320, 176))
    x_ticks, y_ticks = labels["mt"], labels["rm"]
    assert set(x_ticks) == set(range(140, 320, 20))
    assert set(y_ticks) == set(range(80, 176, 20))
    x_scale = (x_ticks[300][0] - x_ticks[280][0]) / 20
    y_scale = (y_ticks[160][1] - y_ticks[140][1]) / 20
    assert x_scale == y_scale == 3
    x = int(x_ticks[300][0] + (at[0] - 300) * x_scale)
    y = 176 + int(y_ticks[160][1] + (at[1] - 160) * y_scale)
    with Image.open(BytesIO(png)) as preview:
        red, green, blue = preview.getpixel((x, y))[:3]
        assert green > 170 and red < 50 and blue < 110
