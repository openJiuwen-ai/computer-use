# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An input-transparent X11 decoration on a connection owned by the UI process."""

import io
import math
import os
import re
from contextlib import AbstractContextManager
from functools import lru_cache
from itertools import pairwise
from xml.etree import ElementTree

from PIL import Image, ImageDraw
from Xlib import X, display
from Xlib.ext import shape
from Xlib.protocol import rq

from .assets import MOTION, RULES, SVG, glyph

_ART_SIZE = float(ElementTree.fromstring(SVG).attrib["width"])
_SIZE = round(_ART_SIZE * MOTION["display"]["scale"])
_HOTSPOT = tuple(v * _SIZE / _ART_SIZE for v in MOTION["hotspot"])
_SAMPLES = 4
_TIP = tuple(round(v * _SAMPLES) for v in MOTION["hotspot"])


class _CursorName(rq.ReplyRequest):
    # XFixes 2 GetCursorImageAndName, xfixesproto.h. python-xlib exposes only
    # GetCursorImage. The name atom gives us the theme's role without pixel guessing.
    _request = rq.Struct(rq.Card8("opcode"), rq.Opcode(25), rq.RequestLength())
    _reply = rq.Struct(
        rq.ReplyCode(),
        rq.Pad(1),
        rq.Card16("sequence_number"),
        rq.ReplyLength(),
        rq.Int16("x"),
        rq.Int16("y"),
        rq.Pad(12),
        rq.Card32("name"),
        rq.Pad(4),
        rq.Binary("payload"),
    )


@lru_cache(maxsize=30)
def role_image(role):
    try:
        with Image.open(io.BytesIO(glyph(role))) as icon:
            return icon.convert("RGBA").resize((_SIZE, _SIZE), Image.Resampling.LANCZOS)
    except (OSError, ValueError):
        return None


def role_for(sample, elapsed, native=None):
    if sample.kind == "drop" and elapsed < 380:
        return "drop"
    if sample.kind == "press" or elapsed < 0:
        return None
    if sample.kind in ("click", "release") and elapsed < (
        MOTION["ripple"]["durationMs"] + (sample.count - 1) * MOTION["press"]["doubleDurationMs"] / 2
    ):
        return None
    if sample.kind == "scroll" and elapsed < MOTION["feedback"]["scrollMs"]:
        return None
    if sample.kind == "drag":
        if native == "not-allowed":
            return "no-drop"
        return native if native in ("no-drop", "copy", "alias", "grabbing", "move") else None
    if sample.active and elapsed >= 650:
        return "wait" if elapsed >= 1800 else "progress"
    if sample.role == "text" and native != "vertical-text":
        return "text"
    if sample.role in ("copy", "zoom-in", "zoom-out", "help", "context-menu"):
        return sample.role
    return native or sample.role


def artwork():
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    # Oversample the SVG once. Keep viewBox coordinates, including the tip, in logical pixels.
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    side = round(_ART_SIZE * _SAMPLES)
    loader.set_size(side, side)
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


_OPAQUE = re.compile(rb"[\x70-\xff]+")


def bounding_runs(alpha):
    """On non-composited screens use the glyph silhouette instead of an opaque rectangle."""
    raw = alpha.tobytes()
    for y in range(alpha.height):
        start = y * alpha.width
        for run in _OPAQUE.finditer(raw, start, start + alpha.width):
            yield (run.start() - start, y, run.end() - run.start(), 1)


def alpha_visual(depths):
    """Find a 32-bit visual compatible with the overlay's pixel layout."""
    for depth in depths:
        if depth.depth != 32:
            continue
        for visual in depth.visuals:
            if visual.visual_class == X.TrueColor and visual.red_mask == 0xFF0000:
                return visual
    return None


class Overlay(AbstractContextManager):
    def __init__(self):
        self.art = artwork()
        self.connection = display.Display()
        self.visible = False
        self.sample = None
        self.start = self.point = None
        self.duration = 0
        self.names = {}
        try:
            self.cursor_names = self.connection.xfixes_query_version().major_version >= 2
        except Exception:  # noqa: BLE001 - older X servers still support the ordinary gesture cues
            self.cursor_names = False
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
        visual = alpha_visual(screen.allowed_depths)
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
        self.window.set_wm_class(f"computer-use-{os.getppid()}", "AgentPointer")
        self.window.shape_rectangles(shape.SO.Set, shape.SK.Input, X.Unsorted, 0, 0, [])
        if self.window.shape_get_rectangles(shape.SK.Input).rectangles:
            raise RuntimeError("The pointer decoration would receive input")
        self.gc = self.window.create_gc()

    def hide(self):
        if self.visible:
            self.window.unmap()
            self.connection.flush()
            self.visible = False

    def current_point(self):
        position = self.connection.screen().root.query_pointer()
        return position.root_x, position.root_y

    def system_role(self, point):
        if self.cursor_names:
            try:
                d = self.connection.display
                cursor = _CursorName(display=d, opcode=d.get_extension_major("XFIXES"))
                if cursor.name and point == (cursor.x, cursor.y):
                    if cursor.name not in self.names:
                        name = self.connection.get_atom_name(cursor.name).lower()
                        self.names[cursor.name] = RULES["cursors"].get(name)
                    return self.names[cursor.name]
            except Exception:  # noqa: BLE001 - a theme or extension failure has no bearing on other cues
                self.cursor_names = False
        return None

    def draw(self, sample, now):
        elapsed = max(0, (now - sample.at) * 1000)
        # A real hold can last 60 seconds. Also bound stale feedback if an end frame was dropped.
        lifetime = 65000 if sample.active or sample.kind in ("press", "drag") else 30000
        if elapsed >= lifetime:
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
        native = self.system_role(sample.point) if sample.physical and elapsed >= 0 else None
        role = role_for(sample, elapsed, native)
        image = role_image(role) if role in RULES["glyphs"] else None
        if image is None:
            image = frame(self.art, sample, elapsed)
            hotspot = _HOTSPOT
        else:
            hotspot = tuple(value * _SIZE / 56 for value in RULES["glyphs"][role])
            if role == "wait":
                image = image.rotate(-elapsed * 0.3, Image.Resampling.BICUBIC)
            idle = MOTION["idle"]
            if elapsed >= idle["delayMs"] and not sample.active and sample.kind != "drag":
                opacity = 1 - (1 - idle["opacity"]) * min(1, (elapsed - idle["delayMs"]) / idle["fadeMs"])
                image = image.copy()
                image.putalpha(image.getchannel("A").point(lambda value: value * opacity))
        if self.alpha:
            data = image.convert("RGBa").tobytes("raw", "BGRa" if self.little else "aRGB")
        else:
            runs = list(bounding_runs(image.getchannel("A")))
            self.window.shape_rectangles(shape.SO.Set, shape.SK.Bounding, X.Unsorted, 0, 0, runs)
            data = image.convert("RGB").tobytes("raw", "BGRX" if self.little else "XRGB")
        x, y = (round(a - b) for a, b in zip(self.point, hotspot))
        self.window.configure(x=x, y=y, stack_mode=X.Above)
        if not self.visible:
            self.window.map()
            self.visible = True
        self.window.put_image(self.gc, 0, 0, image.width, image.height, X.ZPixmap, self.depth, 0, data)
        self.connection.flush()
        if elapsed < 0:
            return 1 / 60
        if sample.kind == "drop" and elapsed < 380:
            return (380 - elapsed) / 1000
        if sample.active:
            if elapsed < 650:
                return (650 - elapsed) / 1000
            if elapsed < 1800:
                return (1800 - elapsed) / 1000
            return 1 / 24
        if sample.kind == "press":
            remaining = MOTION["feedback"]["holdMs"] - elapsed
            return remaining / 1000 if remaining > 0 else (lifetime - elapsed) / 1000
        if sample.kind == "drag":
            return min(0.1, (lifetime - elapsed) / 1000)
        if sample.kind == "scroll" and elapsed < MOTION["feedback"]["scrollMs"]:
            return (MOTION["feedback"]["scrollMs"] - elapsed) / 1000
        if sample.kind in ("click", "release"):
            duration = MOTION["ripple"]["durationMs"] + (sample.count - 1) * MOTION["press"]["doubleDurationMs"] / 2
            if elapsed < duration:
                return 1 / 60
        idle = MOTION["idle"]["delayMs"]
        if idle <= elapsed < idle + MOTION["idle"]["fadeMs"]:
            return 1 / 60
        wait = ((idle if elapsed < idle else lifetime) - elapsed) / 1000
        if role == "wait":
            return min(1 / 24, wait)
        return min(0.2, wait) if sample.physical else wait

    def __exit__(self, *args):
        self.connection.close()
