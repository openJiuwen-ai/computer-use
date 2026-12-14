# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Per-connection, display-only feedback. Never move or replace the X server's cursor."""

import logging
import os
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass

_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Sample:
    point: tuple
    kind: str
    at: float
    count: int = 1
    button: str = "left"
    direction: str | None = None


class AgentPointer:
    """The input owner publishes only the latest position, never waits for a frame."""

    def __init__(self):
        self.enabled = os.environ.get("COMPUTER_USE_POINTER") != "0"
        self.latest = None
        self._wake = threading.Event()
        self._display = threading.Lock()
        self._thread = None
        self._overlay = None

    @property
    def window_id(self):
        overlay = self._overlay
        return overlay.window.id if overlay else None

    def show(self, point, kind, *, count=1, button="left", direction=None):
        if not self.enabled:
            return
        try:
            self.latest = Sample(tuple(point), kind, time.monotonic(), count, button, direction)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True, name="Agent pointer display")
                self._thread.start()
            self._wake.set()
        except (OSError, RuntimeError):
            self.enabled = False
            _LOG.debug("Pointer display unavailable", exc_info=True)

    def held(self, state):
        position = state.get("position")
        if state.get("state") == "holding" and position:
            point = (position["x"], position["y"])
            previous = self.latest
            if previous and previous.kind in ("press", "drag"):
                if previous.point != point:
                    self.show(point, "drag")
            else:
                self.show(point, "press")
        else:
            self.release()

    def release(self):
        previous = self.latest
        if previous and previous.kind in ("press", "drag"):
            self.show(previous.point, "release")

    @contextmanager
    def hidden(self, *, capture=False):
        """Order unmap before desktop readback. No repaint until the caller has finished."""
        with self._display:
            if self._overlay:
                try:
                    self._overlay.hide(capture=capture)
                except Exception:  # noqa: BLE001 - X11 protocol errors must not veto the caller's capture or hit test.
                    self.enabled = False
                    _LOG.debug("Pointer display disconnected", exc_info=True)
            try:
                yield
            finally:
                self._wake.set()

    def _run(self):
        try:
            from .agent_pointer_x11 import Overlay

            with Overlay() as overlay:
                self._overlay = overlay
                while self.enabled:
                    self._wake.clear()
                    with self._display:
                        wait = overlay.draw(self.latest, time.monotonic())
                    if self.enabled:
                        self._wake.wait(wait)
        except Exception:  # noqa: BLE001 - contain optional SVG and X11 failures on the display thread.
            _LOG.debug("X11 pointer display unavailable", exc_info=True)
        finally:
            # Keep recording paired button changes if this desktop cannot render them.
            # Retaining the finished thread prevents retries on subsequent input.
            self._overlay = None

    def close(self):
        self.enabled = False
        self._wake.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=0.25)
