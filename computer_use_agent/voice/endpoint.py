# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Turn 16 kHz mono PCM into utterance boundaries without uploading silence."""

from __future__ import annotations

import math
from array import array
from collections import deque
from collections.abc import Callable

RATE = 16_000
FRAME = 320  # 20 ms
PAUSE = 19_200  # 1.2 s, same as the macOS panel
ONSET = 3_200  # 0.2 s
PREROLL = 4_800  # 0.3 s of energy pre-roll
EARLY = 4_000  # 250 ms, ordinary-mode early transcription
MAX_SAMPLES = 60 * RATE
WAIT_SAMPLES = 12 * RATE
_HISTORY = 150
_ESCAPE_SAMPLES = 12_000  # 750 ms
_ROOM = 0.008  # Below this the frame is silence, not a steady room tone.


def _rms(pcm: bytes) -> float:
    samples = array("h")
    samples.frombytes(pcm)
    if not samples:
        return 0.0
    return math.sqrt(sum(sample * sample for sample in samples) / len(samples)) / 32768.0


def _db(level: float) -> float:
    return 20 * math.log10(max(level, 1e-6))


class EnergySpeech:
    """Room-relative energy gate. A fan stays below the limit; a key click is capped."""

    def __init__(self):
        self._levels: deque[float] = deque(maxlen=_HISTORY)
        self.floor = 0.01
        self.limit = 0.02

    def voiced(self, pcm: bytes, *, waiting: bool) -> bool:
        level = _rms(pcm)
        self._levels.append(level)
        if len(self._levels) == _HISTORY:
            quiet = sorted(self._levels)[7]
            self.floor = quiet
            self.limit = max(0.012, min(quiet * 3.0, max(0.12, quiet * 1.7)))
        measured = level
        if waiting and self.limit > 0:
            # A single key click can exceed a whole vowel. Cap only the onset decision.
            measured = min(level, self.limit * 4)
        return measured >= self.limit

    def raise_floor(self, level: float) -> None:
        self.floor = max(self.floor, level)
        # voiced() treats a frame as speech when measured >= limit. The same steady
        # noise must stay below the new gate.
        self.limit = max(self.limit, level * 2)


class Endpoint:
    """One listening session. Silence stays local until speech is confirmed."""

    def __init__(self, speech: Callable[[bytes, bool], bool] | None = None, *, auto: bool = True):
        self._energy = EnergySpeech()
        self._speech = speech
        self.auto = auto
        self.reset_wait()

    def reset_wait(self) -> None:
        self._pending = b""
        self._preroll: deque[bytes] = deque()
        self._preroll_samples = 0
        self._voiced = 0
        self._quiet = 0
        self._heard = False
        self._active = False
        self._audio = bytearray()
        self._waited = 0
        self._early = False
        self._peak = -120.0
        self._steady = 0
        self._steady_lo = 0.0
        self._steady_hi = 0.0
        self._level = 0.0

    def feed(self, pcm: bytes) -> list[tuple[str, bytes]]:
        self._pending += pcm[: len(pcm) - len(pcm) % 2]
        events = []
        step = FRAME * 2
        while len(self._pending) >= step:
            frame, self._pending = self._pending[:step], self._pending[step:]
            events.extend(self._frame(frame))
        return events

    def flush(self) -> list[tuple[str, bytes]]:
        if self._active and self._audio:
            audio = bytes(self._audio)
            self.reset_wait()
            return [("end", audio)]
        self.reset_wait()
        return []

    def _voiced_frame(self, frame: bytes) -> bool:
        waiting = not self._active
        if self._speech is not None:
            return self._speech(frame, waiting=waiting)
        return self._energy.voiced(frame, waiting=waiting)

    def _frame(self, frame: bytes) -> list[tuple[str, bytes]]:
        voiced = self._voiced_frame(frame)
        level = _rms(frame)
        self._level = level
        if not self._active:
            return self._idle(frame, voiced)
        return self._open(frame, voiced, level)

    def _idle(self, frame: bytes, voiced: bool) -> list[tuple[str, bytes]]:
        self._preroll.append(frame)
        self._preroll_samples += FRAME
        while self._preroll_samples > PREROLL and self._preroll:
            self._preroll_samples -= FRAME
            self._preroll.popleft()
        self._voiced = self._voiced + FRAME if voiced else 0
        self._waited += FRAME
        if self.auto and self._waited >= WAIT_SAMPLES:
            self.reset_wait()
            return [("timeout", b"")]
        if self._voiced < ONSET:
            return []
        audio = b"".join(self._preroll)
        self._active = True
        self._heard = True
        self._quiet = 0
        self._early = False
        self._audio = bytearray(audio)
        self._peak = _db(self._level)
        self._steady = 0
        return [("start", b""), ("audio", audio)]

    def _open(self, frame: bytes, voiced: bool, level: float) -> list[tuple[str, bytes]]:
        self._audio.extend(frame)
        events = [("audio", frame)]
        db = _db(level)
        resumed = False
        if voiced:
            self._quiet = 0
            if self._early:
                self._early = False
                resumed = True
            self._peak = max(self._peak, db)
        else:
            self._quiet += FRAME
        # A fan can stay above the speech gate. End the phrase when the level is steady and well below the peak.
        # Room silence still waits for the full pause, so a short gap between words is kept.
        if self._heard and level >= _ROOM and db <= self._peak - 10:
            self._track_steady(db)
        else:
            self._steady = 0
        samples = len(self._audio) // 2
        escaped = self._steady >= _ESCAPE_SAMPLES
        if escaped and self._speech is None:
            self._energy.raise_floor(level)
        if self._quiet >= PAUSE or escaped or samples >= MAX_SAMPLES:
            audio = bytes(self._audio)
            self.reset_wait()
            events.append(("end", audio))
            return events
        if resumed:
            events.append(("resume", b""))
        elif not self._early and self._quiet >= EARLY:
            self._early = True
            events.append(("quiet", bytes(self._audio)))
        return events

    def _track_steady(self, db: float) -> None:
        # Silence is ended by the pause. A steady sound below the speech peak is the room.
        if db > self._peak - 10:
            self._steady = 0
            return
        lo, hi = min(self._steady_lo, db), max(self._steady_hi, db)
        if self._steady and hi - lo <= 6:
            self._steady_lo, self._steady_hi = lo, hi
            self._steady += FRAME
        else:
            self._steady_lo = self._steady_hi = db
            self._steady = FRAME
