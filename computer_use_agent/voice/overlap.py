# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""A streaming two-pitch cue for routing ordinary dictation to local separation."""

from collections import deque

from .pcm import FRAME_SAMPLES, RATE

_WINDOW = RATE // 20  # 50 ms gives several cycles of low-pitched voices.
_FFT = 2048
_HOP = FRAME_SAMPLES // 4  # 5 ms, to avoid missing a short voiced overlap between packet boundaries.
_HITS = 7
_HISTORY = 12 * FRAME_SAMPLES  # 240 ms
_RECENT = _HISTORY // FRAME_SAMPLES


def _two_pitches(spectrum):
    """Look for two harmonic series with independent support in the lower speech band."""
    import numpy as np

    strongest = spectrum.max()
    # Spectral flatness rejects random peaks, including broadband noise mixed
    # with one clear tone. A single strong peak alone cannot establish voicing.
    if strongest < 0.5 or np.exp(np.log(spectrum + 1e-8).mean()) > 0.6 * spectrum.mean():
        return False
    middle = spectrum[1:-1]
    local_max = (middle > spectrum[:-2]) & (middle > spectrum[2:])
    peaks = np.flatnonzero(local_max & (middle > max(0.1, 0.06 * strongest))) + 1
    if peaks.size < 4:
        return False
    # Bound the work even in noise. Interpolate each spectral peak so bin rounding
    # does not compound when testing the higher harmonics of a fundamental.
    peaks = peaks[np.argsort(-spectrum[peaks])[:14]]
    level = spectrum[peaks]
    left, right = spectrum[peaks - 1], spectrum[peaks + 1]
    offset = 0.5 * (left - right) / (left - 2 * level + right)
    hz = (peaks + offset) * (RATE / _FFT)
    pitch = hz[(hz > 70) & (hz < 365)]
    if pitch.size < 2:
        return False
    harmonics = np.maximum(1, np.rint(hz / pitch[:, None]))
    matches = np.abs(hz - pitch[:, None] * harmonics) <= 10 + 0.011 * hz
    scores = matches @ level
    first = scores.argmax()
    # A strong harmonic of the same speaker must not count twice.
    residual = matches & ~matches[first]
    other_scores = residual @ level
    second = other_scores.argmax()
    low, high = sorted((pitch[first], pitch[second]))
    if high - low <= 30 or abs(high - 2 * low) <= 0.1 * low:
        return False
    # Require at least two peaks on each pitch and most of the peak magnitude
    # explained jointly. These are routing heuristics, not speaker probabilities.
    total = level.sum()
    return bool(
        matches[first].sum() >= 2
        and residual[second].sum() >= 2
        and scores[first] >= 0.35 * total
        and other_scores[second] >= 0.15 * total
        and scores[first] + other_scores[second] >= 0.75 * total
    )


class OverlapDetector:
    """Latch overlap for one phrase. The sample range bounds the evidence, not speaker identity."""

    _tail: bytes
    _first_sound: int | None
    start_sample: int | None
    last_sample: int | None

    def __init__(self):
        import numpy as np

        self._window = np.hanning(_WINDOW).astype(np.float32) / 32768
        self.reset()

    def reset(self):
        self._tail = b""
        self._position = 0
        self._first_sound = None
        self._hits = deque(maxlen=_HITS)
        self._powers = deque(maxlen=RATE // FRAME_SAMPLES + _RECENT)
        self.start_sample = None
        self.last_sample = None

    def feed(self, pcm: bytes, *, final: bool = False) -> bool:
        """Consume new mono S16LE samples at 16 kHz. Inspect results through final, then reset."""
        import numpy as np

        if len(pcm) % 2:
            raise ValueError("Expected complete Int16 samples")
        data = self._tail + pcm
        samples = np.frombuffer(data, dtype="<i2")
        offset = 0
        while offset + _WINDOW <= samples.size:
            window_end = offset + _WINDOW
            frame = samples[offset:window_end] * self._window
            if self._first_sound is None and np.max(np.abs(frame)) >= 0.01:
                self._first_sound = self._position
            spectrum = np.abs(np.fft.rfft(frame, _FFT))[: _FFT // 8]  # below 2 kHz
            if _two_pitches(spectrum):
                self._note_overlap()
            if self.start_sample is None and (self._position + _WINDOW) % FRAME_SAMPLES == 0:
                frame_start = window_end - FRAME_SAMPLES
                self._check_interjection(samples[frame_start:window_end])
            offset += _HOP
            self._position += _HOP
        # Incomplete analysis windows do not provide a new vote. The decoder
        # owns the original PCM including every short final packet.
        tail_offset = 2 * offset
        self._tail = b"" if final else data[tail_offset:]
        return self.start_sample is not None

    def _note_overlap(self):
        self._hits.append(self._position)
        if len(self._hits) < _HITS or self._position - self._hits[0] >= _HISTORY:
            return
        self._mark(self._hits[0])

    def _check_interjection(self, frame):
        """A brief second vowel can be masked by a sudden, sustained increase in level."""
        import numpy as np

        signal = frame.astype(np.float32) / 32768
        self._powers.append(float(signal @ signal) / FRAME_SAMPLES)
        if len(self._hits) < 3 or self._position - self._hits[-3] >= _HISTORY:
            return
        # A pitch change can leave both vowels inside one analysis window.
        # Adjacent votes around a single transition are not independent.
        start = next(hit for hit in self._hits if self._position - hit < _HISTORY)
        if self._hits[-1] - start < FRAME_SAMPLES:
            return
        # Keep the two-pitch requirement even for a very loud syllable. Compare
        # the last 240 ms with up to one second of preceding active speech.
        powers = np.asarray(self._powers)
        prior, recent = powers[:-_RECENT], powers[-_RECENT:]
        prior = prior[prior > 0.01**2]
        recent = recent[recent > 0.01**2]
        # Require at least 280 ms of reference and a 4 dB rise over 80 ms of voice.
        if prior.size >= 14 and recent.size >= 4 and np.percentile(recent, 90) >= 2.51 * np.percentile(prior, 90):
            self._mark(start)

    def _mark(self, start):
        if self.start_sample is None:
            # A vowel can reveal two voices well after the initial consonants.
            # Do not use a short prefix or microphone pre-roll as a clean reference.
            if self._first_sound is None or start - self._first_sound < 32 * FRAME_SAMPLES:
                self.start_sample = 0
            else:
                self.start_sample = start - 10 * FRAME_SAMPLES
        self.last_sample = self._position + _WINDOW
