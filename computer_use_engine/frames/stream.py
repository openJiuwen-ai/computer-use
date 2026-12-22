# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Public latest-frame view over one running capture ring."""

from __future__ import annotations

import time
from dataclasses import dataclass

from computer_use.diagnostics import local_failure


@dataclass(frozen=True)
class Frame:
    """One captured image and the facts needed to use its pixels."""

    frame_id: str
    captured_at: float
    confirmed_at: float
    changed: bool
    kind: str
    window_id: int
    pid: int
    width: int
    height: int
    origin: tuple[float, float]
    scale: tuple[float, float]
    dirty: tuple[tuple[int, int, int, int], ...]
    pixels: bytes

    def screen_point(self, x, y):
        """Map a frame pixel to the screen point used by desktop clicks."""
        return (self.origin[0] + x / self.scale[0], self.origin[1] + y / self.scale[1])


class FrameStream:
    def __init__(self, ring, stop):
        self._ring = ring
        self._stop = stop
        self._closed = False
        self._seen = 0

    def latest(self, timeout=1.0):
        """Return the newest frame. A slow caller skips frames it did not read."""
        if self._closed:
            raise local_failure("frame stream is closed")
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            try:
                slot = self._ring.latest()
            except RuntimeError as error:
                raise local_failure(str(error), "observation_unavailable") from error
            if slot is not None:
                header = slot["header"]
                changed = slot["seq"] != self._seen
                self._seen = slot["seq"]
                return Frame(
                    frame_id=f"{self._ring.name}:{slot['seq']}",
                    captured_at=slot["captured_ns"] / 1_000_000_000,
                    confirmed_at=slot["confirmed_ns"] / 1_000_000_000,
                    changed=changed and slot["changed"],
                    kind=header["kind"],
                    window_id=header["window_id"],
                    pid=header["pid"],
                    width=header["width"],
                    height=header["height"],
                    origin=header["origin"],
                    scale=header["scale"],
                    dirty=slot["dirty"] if changed else (),
                    pixels=slot["pixels"],
                )
            if time.monotonic() >= deadline:
                raise local_failure("no frame arrived", "observation_unavailable")
            time.sleep(0.005)

    def mark_closed(self):
        """Stop serving frames. Native capture is stopped by the session."""
        self._closed = True

    def close_ring(self):
        """Release the local mapping after native capture has stopped."""
        if self._ring is None:
            return
        self._ring.close()
        self._ring = None

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self._stop()
        finally:
            self.close_ring()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
