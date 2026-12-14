# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An input-transparent X11 decoration on a connection owned by the display thread."""

import math
import time
from contextlib import AbstractContextManager
from itertools import pairwise
from xml.etree import ElementTree

from PIL import Image, ImageDraw
from Xlib import X, display
from Xlib.ext import shape

from .agent_pointer_assets import MOTION, SVG

_SIZE = math.ceil(float(ElementTree.fromstring(SVG).attrib["width"]))
_SAMPLES = 4
_TIP = tuple(round(v * _SAMPLES) for v in MOTION["hotspot"])


def artwork():
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    # Oversample the SVG once. Keep viewBox coordinates, including the tip, in logical pixels.
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(_SIZE * _SAMPLES, _SIZE * _SAMPLES)
    loader.write(SVG.encode())
    loader.close()
    pixbuf = loader.get_pixbuf()
    return Image.frombytes(
        "RGBA", (pixbuf.get_width(), pixbuf.get_height()), pixbuf.get_pixels(), "raw", "RGBA", pixbuf.get_rowstride()
    )


def press_scale(elapsed, count):
    press = MOTION["press"]
    duration, times, scales = (
        (press["doubleDurationMs"], press["doubleTimes"], press["doubleScales"])
        if count == 2
        else (press["durationMs"], press["times"], press["scales"])
    )
    t = elapsed / duration
    for (start, end), (a, b) in zip(pairwise(times), pairwise(scales)):
        if start <= t < end:
            return a + (b - a) * (t - start) / (end - start)
    return 1


def frame(image, sample, elapsed):
    """Milliseconds since the last gesture. Scale about the tip, not the halo's center."""
    feedback, ripple = MOTION["feedback"], MOTION["ripple"]
    kind = sample.kind
    color = feedback["secondaryColor"] if sample.button == "right" else ripple["color"]
    scale = 1
    if kind == "click":
        scale = press_scale(elapsed, sample.count)
    elif kind in ("press", "drag"):
        scale = MOTION["drag"]["scale"] if kind == "drag" else MOTION["press"]["scales"][1]
    x, y = _TIP
    canvas = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(canvas)

    def ring(radius, opacity):
        r = radius * _SAMPLES
        draw.ellipse(
            (x - r, y - r, x + r, y + r),
            outline=color + f"{round(255 * opacity):02x}",
            width=round(ripple["width"] * _SAMPLES),
        )

    if kind in ("click", "release"):
        delay = MOTION["press"]["doubleDurationMs"] / 2
        for i in range(sample.count):
            progress = (elapsed - i * delay) / ripple["durationMs"]
            if 0 <= progress < 1:
                ring(
                    ripple["fromRadius"] + (ripple["toRadius"] - ripple["fromRadius"]) * progress,
                    ripple["fromOpacity"] * (1 - progress),
                )
    if kind in ("press", "drag"):
        ring(feedback["ringRadius"], 1)
        if kind == "press" and elapsed >= feedback["holdMs"]:
            ring(feedback["ringRadius"] + 2, 0.65)
    if scale != 1:
        image = image.resize(tuple(round(v * scale) for v in image.size), Image.Resampling.LANCZOS)
    canvas.alpha_composite(image, (round(x * (1 - scale)), round(y * (1 - scale))))
    if kind == "drag":
        for dx, dy in ((9, 15), (12, 12), (15, 9)):
            px, py = x + dx * _SAMPLES, y + dy * _SAMPLES
            draw.line((px, py, px + 9, py + 9), fill="#176475", width=7)
            draw.line((px, py, px + 9, py + 9), fill="#A8FCFA", width=4)
    cue = 0 <= elapsed < feedback["scrollMs"]
    if kind == "click" and sample.button == "middle" and cue:
        wheel = (x + 40, y + 44, x + 52, y + 68)
        draw.rounded_rectangle(wheel, radius=6, fill="#FFFFFF", outline="#176475", width=4)
    if kind == "scroll" and cue:
        dx, dy = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}[sample.direction]
        for step in (-5, 7):
            px, py = x + 56 + step * dx, y + 56 + step * dy
            points = [(px - dy * 9, py + dx * 9), (px + dx * 9, py + dy * 9), (px + dy * 9, py - dx * 9)]
            draw.line(points, fill="#FFFFFF", width=10)
            draw.line(points, fill="#114F69", width=5)
    idle = MOTION["idle"]
    if elapsed >= idle["delayMs"] and kind not in ("press", "drag"):
        fade = min(1, (elapsed - idle["delayMs"]) / idle["fadeMs"])
        opacity = 1 - (1 - idle["opacity"]) * fade
        canvas.putalpha(canvas.getchannel("A").point(lambda value: value * opacity))
    return canvas.resize((_SIZE, _SIZE), Image.Resampling.LANCZOS)


def bounding_runs(alpha):
    """On non-composited screens use the glyph silhouette instead of an opaque rectangle."""
    for y in range(alpha.height):
        start = None
        for x in range(alpha.width + 1):
            if x < alpha.width and alpha.getpixel((x, y)) >= 112:
                if start is None:
                    start = x
            elif start is not None:
                yield (start, y, x - start, 1)
                start = None


class Overlay(AbstractContextManager):
    def __init__(self):
        self.art = artwork()
        self.connection = display.Display()
        self.visible = False
        self.sample = None
        self.duration = 0
        try:
            self._create()
        except Exception:
            self.connection.close()
            raise

    def _create(self):
        d = self.connection
        screen = d.screen()
        version = d.shape_query_version()
        if (version.major_version, version.minor_version) < (1, 1):
            raise RuntimeError("X Shape input regions unavailable")
        manager = d.get_selection_owner(d.intern_atom(f"_NET_WM_CM_S{d.get_default_screen()}"))
        visual = next(
            (
                v
                for depth in screen.allowed_depths
                if depth.depth == 32
                for v in depth.visuals
                if v.visual_class == X.TrueColor and v.red_mask == 0xFF0000
            ),
            None,
        )
        self.alpha = bool(manager and visual)
        self.depth = 32 if self.alpha else screen.root_depth
        visual_id = visual.visual_id if self.alpha else screen.root_visual
        if self.depth not in (24, 32) or not any(
            f.depth == self.depth and f.bits_per_pixel == 32 for f in d.display.info.pixmap_formats
        ):
            raise RuntimeError("No 32-bit X11 pixel format")
        self.little = d.display.info.image_byte_order == X.LSBFirst
        self.window = screen.root.create_window(
            0,
            0,
            _SIZE,
            _SIZE,
            0,
            self.depth,
            X.InputOutput,
            visual_id,
            override_redirect=True,
            border_pixel=0,
            background_pixel=0,
            colormap=screen.root.create_colormap(visual_id, X.AllocNone),
        )
        self.window.shape_rectangles(shape.SO.Set, shape.SK.Input, X.Unsorted, 0, 0, [])
        if self.window.shape_get_rectangles(shape.SK.Input).rectangles:
            raise RuntimeError("The pointer decoration would receive input")
        self.gc = self.window.create_gc()

    def hide(self, *, capture=False):
        if self.visible:
            # Unmap is synchronous with the server, but a compositor can still present
            # the old pixels until its next frame. Observe only the affected patch.
            wait = capture and self.alpha
            if wait:
                screen = self.connection.screen()
                x, y = self.position
                x = min(max(0, x + round(MOTION["hotspot"][0])), screen.width_in_pixels - 14)
                y = min(max(0, y + round(MOTION["hotspot"][1])), screen.height_in_pixels - 14)

                def patch():
                    return screen.root.get_image(x, y, 14, 14, X.ZPixmap, 0xFFFFFFFF).data

                before = patch()
            self.window.unmap()
            self.connection.sync()
            self.visible = False
            if wait:
                deadline = time.monotonic() + 0.05
                while time.monotonic() < deadline and patch() == before:
                    time.sleep(0.002)

    def draw(self, sample, now):
        elapsed = max(0, (now - sample.at) * 1000)
        if elapsed >= 30000 and sample.kind not in ("press", "drag"):
            self.hide()
            return None
        # Click and wheel cues follow the tip to their target. Held motion already has
        # a trajectory from the input owner and must stay on its latest actual point.
        if sample is not self.sample:
            self.sample = sample
            self.duration = 0
            if self.visible and sample.kind in ("click", "scroll") and self.point != sample.point:
                self.start = self.point
                move = MOTION["move"]
                travel = 1000 * math.dist(self.start, sample.point) / move["pointsPerSecond"]
                self.duration = min(move["maxMs"], max(move["minMs"], travel))
        self.point = sample.point
        if elapsed < self.duration:
            t = elapsed / self.duration
            fraction = t * t * (3 - 2 * t)
            self.point = tuple(a + (b - a) * fraction for a, b in zip(self.start, sample.point))
        elapsed -= self.duration
        image = frame(self.art, sample, elapsed)
        if self.alpha:
            data = image.convert("RGBa").tobytes("raw", "BGRa" if self.little else "aRGB")
        else:
            runs = list(bounding_runs(image.getchannel("A")))
            self.window.shape_rectangles(shape.SO.Set, shape.SK.Bounding, X.Unsorted, 0, 0, runs)
            data = image.convert("RGB").tobytes("raw", "BGRX" if self.little else "XRGB")
        x, y = (round(a - b) for a, b in zip(self.point, MOTION["hotspot"]))
        self.position = (x, y)
        self.window.configure(x=x, y=y, stack_mode=X.Above)
        if not self.visible:
            self.window.map()
            self.visible = True
        self.window.put_image(self.gc, 0, 0, image.width, image.height, X.ZPixmap, self.depth, 0, data)
        self.connection.flush()
        if elapsed < 0:
            return 1 / 60
        if sample.kind == "press":
            remaining = MOTION["feedback"]["holdMs"] - elapsed
            return remaining / 1000 if remaining > 0 else None
        if sample.kind == "drag":
            return None
        if sample.kind == "scroll" and elapsed < MOTION["feedback"]["scrollMs"]:
            return (MOTION["feedback"]["scrollMs"] - elapsed) / 1000
        if sample.kind in ("click", "release"):
            duration = MOTION["ripple"]["durationMs"] + (sample.count - 1) * MOTION["press"]["doubleDurationMs"] / 2
            if elapsed < duration:
                return 1 / 60
        idle = MOTION["idle"]["delayMs"]
        if idle <= elapsed < idle + MOTION["idle"]["fadeMs"]:
            return 1 / 60
        return ((idle if elapsed < idle else 30000) - elapsed) / 1000

    def __exit__(self, *args):
        self.connection.close()
