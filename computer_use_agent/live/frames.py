# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Continuous, bounded observation. Only changed pictures incur an image decode."""

import hashlib
import io
import threading
import time
from dataclasses import dataclass

from PIL import Image, ImageChops


@dataclass(frozen=True)
class Sample:
    number: int
    at: float
    digest: str
    png: bytes
    pixels: Image.Image

    def matches(self, other, box):
        return self.pixels.crop(box).tobytes() == other.pixels.crop(box).tobytes()


class Frames:
    def __init__(self, receive, record=None):
        self.receive = receive
        self.record = record
        self.condition = threading.Condition()
        self.latest = None
        self.number = 0
        self.error = None
        self.thread = threading.Thread(target=self._read, daemon=True)

    def _read(self):
        try:
            while True:
                at, data = self.receive()
                digest = hashlib.blake2s(data, digest_size=16).hexdigest()
                previous = self.latest
                pixels = previous.pixels if previous and digest == previous.digest else self._decode(data)
                changed = None
                if previous and pixels is not previous.pixels:
                    changed = ImageChops.difference(previous.pixels, pixels).getbbox()
                with self.condition:
                    self.number += 1
                    sample = Sample(self.number, at, digest, data, pixels)
                    self.latest = sample
                    self.condition.notify_all()
                if self.record:
                    self.record(sample, changed)
        except (RuntimeError, OSError, EOFError, ValueError) as exc:
            with self.condition:
                self.error = exc
                self.condition.notify_all()

    @staticmethod
    def _decode(data):
        with Image.open(io.BytesIO(data)) as image:
            return image.convert("RGB")

    def current(self, *, after=0, changed=None, timeout=2, cancel=None):
        deadline = time.monotonic() + timeout
        with self.condition:
            while True:
                if self.error:
                    raise RuntimeError("画面来源已断开") from self.error
                if cancel and cancel.is_set():
                    raise InterruptedError
                item = self.latest
                fresh = item is not None and item.at >= after and time.monotonic() - item.at < 0.35
                if fresh and item.digest != changed:
                    return item
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("未观察到新的有效画面")
                self.condition.wait(min(remaining, 0.05))
