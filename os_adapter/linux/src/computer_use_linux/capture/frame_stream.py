# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""X11 frame ring. Wayland has no pixel route, so this stream is not offered there."""

from __future__ import annotations

import logging
import threading

from computer_use.frames.ring import FrameRing

from computer_use_linux.contracts.protocol import Failure
from computer_use_linux.system.x11 import X11


class FrameStreamHost:
    def __init__(self, backend):
        self.backend = backend
        self.ring = None
        self.desktop = None
        self.thread = None
        self.stop = threading.Event()
        self.started = None

    def run(self, params):
        action = params.get("action")
        if action == "stop":
            previous = self.started
            self.close()
            if previous is None:
                raise Failure("no frame stream is running", "invalid_request")
            previous = dict(previous)
            previous["stopped"] = True
            return previous
        if action != "start":
            raise Failure("frame stream action must be start or stop", "invalid_request")
        if not getattr(self.backend.desktop, "can_capture", False):
            raise Failure("this desktop has no native pixel capture route", "unsupported_operation")
        self.close()
        kind = params["kind"]
        fps = int(params["fps"])
        region = params.get("region")
        selector = params.get("selector") or ""
        title = params.get("title") or ""
        self.desktop = X11(lambda xid: None)
        try:
            image, origin, window_id, pid = self._grab(kind, selector, title, region)
        except Exception:
            self.close()
            raise
        pixels = image.convert("RGBA").tobytes("raw", "BGRA")
        self.ring = FrameRing.create(
            params["name"],
            width=image.width,
            height=image.height,
            kind="region" if region else kind,
            window_id=window_id,
            pid=pid,
            origin=origin,
        )
        self.ring.publish(pixels)
        self.stop.clear()
        self.thread = threading.Thread(
            target=self._loop, args=(kind, selector, title, region, fps, image.size), daemon=True
        )
        self.thread.start()
        self.started = {
            "name": params["name"],
            "kind": kind,
            "width": image.width,
            "height": image.height,
            "fps": fps,
        }
        return dict(self.started)

    def close(self):
        self.stop.set()
        if self.thread is not None:
            self.thread.join(timeout=1)
            self.thread = None
        if self.ring is not None:
            self.ring.mark_ended()
            self.ring.unlink()
            self.ring = None
        if self.desktop is not None:
            try:
                self.desktop.d.close()
            except Exception:
                logging.getLogger(__name__).debug("frame stream display close failed", exc_info=True)
            self.desktop = None
        self.started = None

    def _loop(self, kind, selector, title, region, fps, size):
        previous = None
        interval = 1 / fps
        while not self.stop.wait(interval):
            try:
                image, _, _, _ = self._grab(kind, selector, title, region)
            except Exception:
                logging.getLogger(__name__).debug("frame stream capture stopped", exc_info=True)
                if self.ring is not None:
                    self.ring.mark_ended(geometry=True)
                return
            if image.size != size:
                if self.ring is not None:
                    self.ring.mark_ended(geometry=True)
                return
            pixels = image.convert("RGBA").tobytes("raw", "BGRA")
            if self.ring is not None:
                self.ring.publish(pixels, previous=previous)
            previous = pixels

    def _grab(self, kind, selector, title, region):
        desktop = self.desktop
        if kind in ("window", "app") or (kind == "region" and (selector or title)):
            window = self._window(desktop, selector, title)
            image = desktop.read_pixels(window["drawable"], window["width"], window["height"])
            origin = (window["x"], window["y"])
            window_id, pid = window["id"], window["pid"]
        else:
            geom = desktop.root.get_geometry()
            image = desktop.read_pixels(desktop.root, geom.width, geom.height)
            origin = (0, 0)
            window_id, pid = 0, 0
        if region:
            x, y, width, height = region["x"], region["y"], region["width"], region["height"]
            image = image.crop((x, y, x + width, y + height))
            origin = (origin[0] + x, origin[1] + y)
        return image, origin, window_id, pid

    def _window(self, desktop, selector, title):
        best = None
        for window in desktop.windows():
            name = window.title or ""
            labels = " ".join((window.app or "",) + tuple(window.wm_class or ()))
            if title and title.casefold() not in name.casefold():
                continue
            if selector and selector.casefold() not in name.casefold() and selector.casefold() not in labels.casefold():
                continue
            if not window.mapped or not window.rect:
                continue
            area = window.rect[2] * window.rect[3]
            if best is None or area > best["width"] * best["height"]:
                best = {
                    "drawable": desktop.native(window.key),
                    "width": window.rect[2],
                    "height": window.rect[3],
                    "x": window.rect[0],
                    "y": window.rect[1],
                    "id": int(window.key),
                    "pid": int(window.pid or 0),
                }
        if best is None:
            raise Failure("no visible window matched this frame stream", "stale_target")
        return best
