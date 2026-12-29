# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Frame ordinary dictation on one 16 kHz clock, independent of device callbacks."""

from functools import lru_cache
from math import ceil, gcd

RATE = 16_000
FRAME_SAMPLES = 320
_FRAME_BYTES = FRAME_SAMPLES * 2


def source_to_samples(count: int, rate: int) -> int:
    """Round a cumulative device position once, including the initial pre-roll."""
    return (count * RATE + rate // 2) // rate


@lru_cache(maxsize=8)
def _filter_bank(rate: int):
    """Windowed sinc phases, with a low-pass cutoff below the lower Nyquist limit."""
    import numpy as np

    radius = ceil(max(rate, RATE) / 1000)
    offsets = np.arange(1 - radius, radius + 1)
    # Standard device rates have few phases (160 at 44.1 kHz, one at 48 kHz).
    # Bound the table even for an unusual device clock coprime to RATE.
    phases = min(640, RATE // gcd(rate, RATE))
    distance = offsets - np.arange(phases)[:, None] / phases
    cutoff = 0.9 * min(1, RATE / rate)
    window = 0.5 + 0.5 * np.cos(np.pi * distance / radius)
    taps = np.sinc(cutoff * distance) * window
    return offsets, taps / taps.sum(axis=1, keepdims=True)


class PCMFrames:
    """Per-phrase mono S16LE stream. Only final may return a short, unpadded frame."""

    _tail: bytes
    _emitted: int

    def __init__(self, rate: int):
        if rate <= 0:
            raise ValueError("Invalid PCM rate")
        self.rate = rate
        self.reset()

    def reset(self):
        self._pending = bytearray()
        self._tail = b""
        self._received = 0
        self._emitted = 0

    def feed(self, pcm: bytes, *, final: bool = False) -> list[bytes]:
        if len(pcm) % 2:
            raise ValueError("Expected complete Int16 samples")
        self._pending.extend(pcm if self.rate == RATE else self._convert(pcm, final))
        end = len(self._pending)
        if not final:
            end -= end % _FRAME_BYTES
        frames = []
        for start in range(0, end, _FRAME_BYTES):
            frame_end = start + _FRAME_BYTES
            frames.append(bytes(self._pending[start:frame_end]))
        if final:
            self.reset()
        else:
            del self._pending[:end]
        return frames

    def _convert(self, pcm: bytes, final: bool) -> bytes:
        import numpy as np

        offsets, taps = _filter_bank(self.rate)
        origin = self._received - len(self._tail) // 2
        self._received += len(pcm) // 2
        self._tail += pcm
        if final:
            stop = source_to_samples(self._received, self.rate)
        else:
            # Wait for real right-hand context. Extend the last sample only at finish.
            available = self._received - int(offsets[-1])
            stop = (available * RATE + self.rate - 1) // self.rate
        if stop <= self._emitted:
            return b""
        samples = np.frombuffer(self._tail, dtype="<i2")
        output = bytearray()
        # Bound temporary arrays even during replay of an entire phrase.
        for start in range(self._emitted, stop, 1024):
            clock = np.arange(start, min(start + 1024, stop), dtype=np.int64) * self.rate
            centers, phases = np.divmod(clock, RATE)
            windows = np.take(samples, (centers - origin)[:, None] + offsets, mode="clip")
            weights = taps[phases * len(taps) // RATE]
            values = np.einsum("ij,ij->i", windows, weights)
            output.extend(np.clip(np.rint(values), -32768, 32767).astype("<i2").tobytes())
        self._emitted = stop
        first_needed = stop * self.rate // RATE + int(offsets[0])
        tail_offset = 2 * max(0, first_needed - origin)
        self._tail = self._tail[tail_offset:]
        return bytes(output)
