# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local speech diagnostics and review-only dictation on the device audio clock."""

import math
from collections import deque
from dataclasses import dataclass
from statistics import median

FRAME_MS = 20
# WebRTC VAD retains roughly 0.1 s of speech at the end of a phrase.
QUIET_FRAMES = 1100 // FRAME_MS
MINIMUM = 10 ** (-36 / 20)
REVIEW_MINIMUM = 10 ** (-55 / 20)


def _db(level):
    return round(20 * math.log10(max(level, 1e-6)))


@dataclass(frozen=True)
class Signal:
    speech: bool
    level: float
    floor: float | None = None
    onset: float | None = None

    @property
    def gate(self):
        if self.onset is not None:
            return self.onset
        return max(MINIMUM, min(0.03, (self.floor or 0) * 2.5))

    def diagnostics(self):
        return {
            "level": _db(self.level),
            "floor": _db(self.floor) if self.floor is not None else None,
            "snr": _db(self.level / max(self.floor, 1e-6)) if self.floor is not None else None,
            "vad": self.speech,
            "gate": _db(self.gate),
        }


def detector(rate):
    """Require speech above the room floor to start a phrase. Keep soft continuations."""
    import numpy as np
    import webrtcvad

    vad = webrtcvad.Vad(2)
    vad_rate = rate if rate in (8000, 16000, 32000, 48000) else 16000
    if vad_rate != rate:
        # The shared decoder separately resamples the continuous phrase for ASR.
        source = np.arange(round(rate * FRAME_MS / 1000))
        target = np.arange(320) * (rate / vad_rate)

    background = deque(maxlen=1000 // FRAME_MS)

    def detect(audio, *, check_level):
        if vad_rate != rate:
            samples = np.interp(target, source, np.frombuffer(audio, dtype=np.int16))
            audio = samples.astype(np.int16).tobytes()
        speech = vad.is_speech(audio, vad_rate)
        level = float(np.std(np.frombuffer(audio, dtype=np.int16))) / 32768
        if check_level and not speech:
            background.append(level)
        floor = sorted(background)[len(background) // 5] if len(background) >= 200 // FRAME_MS else None
        return Signal(speech, level, floor)

    return detect


class QuietInput:
    """Keep weak first phrases local. Only the regular onset can start an Agent task."""

    def __init__(self, history, decoder, emit):
        self.decoder = decoder
        self.emit = emit
        self.history = history
        self.levels = []
        self.recent = deque(maxlen=1000 // FRAME_MS)
        self.audio = bytearray()
        self.weak = deque(maxlen=300 // FRAME_MS)
        self.quiet = self.low = 0
        self.warned = self.reviewed = False
        # 12 dB below the median of recent successful phrases. Only local drafts
        # use this reference, so a quiet device cannot lower automatic dispatch.
        typical = median(history) if history else 0
        self.reference = min(MINIMUM, max(REVIEW_MINIMUM, typical / 4))

    def learn(self):
        if len(self.levels) >= 200 // FRAME_MS:
            self.history.append(median(self.levels))
        self.levels.clear()

    def record(self, signal):
        if self.audio or self.recent:
            self.audio.clear()
            self.recent.clear()
        if signal.speech:
            self.levels.append(signal.level)

    def observe(self, signal, audio):
        if self.reviewed:
            return
        noise = (signal.floor or 0) * 2.5
        threshold = max(self.reference, noise)
        low = signal.speech and 0 < signal.level < signal.gate
        self.low = self.low + 1 if low else 0
        if self.low >= 400 // FRAME_MS and not self.warned:
            self.warned = True
            self.emit(
                {
                    "type": "low_input",
                    "reason": "noise" if signal.level < noise else "level",
                    "reviewGate": _db(threshold),
                    **signal.diagnostics(),
                }
            )
        if not self.audio:
            self.recent.append(audio)
            # Allow short energy dips within continuous VAD speech. Requiring
            # every syllable to clear the gate can push the first word out of pre-roll.
            if not signal.speech:
                self.weak.clear()
                return
            self.weak.append(low and signal.level >= threshold)
            if sum(self.weak) < 200 // FRAME_MS:
                return
            self.audio.extend(b"".join(self.recent))
            self.recent.clear()
        else:
            self.audio.extend(audio)
        self.quiet = 0 if signal.speech else self.quiet + 1
        if self.quiet >= QUIET_FRAMES or len(self.audio) >= 2 * self.decoder.rate * 15:
            self.finish()

    def finish(self, tail=b""):
        if not self.audio:
            return
        pcm = bytes(self.audio) + tail
        self.audio.clear()
        self.reviewed = True
        text = self.decoder.feed(pcm, final=True)
        if text:
            self.emit({"type": "quiet_draft", "text": text})


class MicrophoneMeter:
    """Report the strongest speech frame in each 100 ms interval."""

    def __init__(self, device):
        self.device = device
        self.count = 0
        self.peak = None

    def accept(self, signal):
        self.count += 1
        if self.peak is None or (signal.speech, signal.level) > (self.peak.speech, self.peak.level):
            self.peak = signal
        if self.count % (100 // FRAME_MS):
            return None
        signal, self.peak = self.peak, None
        return {
            "type": "mic_sample",
            "device": self.device,
            "done": self.count >= 5000 // FRAME_MS,
            **signal.diagnostics(),
        }
