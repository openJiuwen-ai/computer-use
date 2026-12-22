# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Bind visible controls from the delivered Jiuwen AX snapshot to its own image."""

import json
import re
from dataclasses import dataclass
from time import monotonic

_CONTROL = re.compile(
    r"(?:^|\| )\s*(\d+) (?:\[([ x])\] )?(?:toggle button|button|开关按钮|按钮) "
    r"(?:\((?:collapsed(?:, reports focus)?|reports focus)\) )?([^,\n|]+)"
)
_BOUNDS = re.compile(r'"geometry.bounds": (\{.*?\})')
_WINDOW = re.compile(r"^Window (\d+)[,:]", re.MULTILINE)
_ROOT = re.compile(r"^(\d+) standard window ", re.MULTILINE)


@dataclass(frozen=True)
class Control:
    name: str
    ref: int
    box: tuple[int, int, int, int]
    selected: bool
    feedback: tuple[int, int, int, int] | None = None

    @property
    def center(self):
        x, y, right, bottom = self.box
        return (x + right) / 2, (y + bottom) / 2


def bounds(observation, ref):
    match = _BOUNDS.search(observation.read_details(element=ref, length=16000).text)
    if not match:
        raise ValueError("当前控件没有位置")
    rect = json.loads(match[1])
    if not rect.get("valid") or rect["space"] != "macos:screen":
        raise ValueError("控件坐标与 macOS 窗口不匹配")
    return tuple(round(rect[k]) for k in ("x", "y", "width", "height"))


def catalogue(obs, viewport):
    primary = obs.text.partition("\nInterface source ")[0]
    root = _ROOT.search(primary)
    if not root or len(_ROOT.findall(primary)) != 1:
        raise ValueError("需要唯一的标准窗口")
    left, top, width, height = bounds(obs, int(root[1]))
    w, h = viewport
    if width != w or not 0 <= height - h <= 100:
        raise ValueError("可见区域与截图比例不匹配")
    choices = {}
    ambiguous = set()
    for line in primary.splitlines():
        for ref, checked, name in _CONTROL.findall(line):
            name = name.strip()
            if not name or name.startswith("("):
                continue
            if name in choices:
                ambiguous.add(name)
                continue
            x, y, bw, bh = bounds(obs, int(ref))
            x, y = x - left, y - top - (height - h)
            if 0 <= x < x + bw <= w and 0 <= y < y + bh <= h:
                choices[name] = Control(name, int(ref), (x, y, x + bw, y + bh), checked == "x")
    return {n: c for n, c in choices.items() if n not in ambiguous}, height - h


class Window:
    def __init__(self, app, frames):
        self.app = app
        self.frames = frames
        self.ref = None
        self.offset = None
        self.origin = None
        self.controls = {}
        self.text = ""

    def refresh(self):
        # A previous writer can have returned before its pixels arrive. Repeat only
        # the read, and never publish a catalogue for an intermediate image.
        for _ in range(2):
            sample = self._read_stable()
            if sample is not None:
                return sample
        raise RuntimeError("画面在定位期间持续变化")

    def _read_stable(self):
        before = self.frames.current()
        obs = self.app.read(view="both", full=True, window=self.ref)
        match = _WINDOW.search(obs.text)
        if not match or not obs.screenshot:
            raise RuntimeError("缺少有效的窗口观察")
        ref = int(match[1])
        if self.ref is not None and self.ref != ref:
            raise RuntimeError("目标窗口发生变化")
        self.ref = ref
        controls, offset = catalogue(obs, before.pixels.size)
        after = self.frames.current(after=monotonic())
        if before.digest != after.digest:
            return None
        self.origin = after
        self.offset = offset
        self.controls = controls
        self.text = obs.text
        return after

    def click(self, control):
        x, y = control.center
        target = self.app.point((x, y + self.offset), window=self.ref)
        return self.app.click(at=target, force_pointer=True, observe=False)
