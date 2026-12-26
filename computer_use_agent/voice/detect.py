# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Prefer Silero speech detection. Fall back to the room-relative energy gate."""

from __future__ import annotations

from array import array
from pathlib import Path

from .endpoint import EnergySpeech
from .model import VAD_SHA256, ensure_file, voice_dir

_VAD_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"


class SileroSpeech:
    def __init__(self, model: Path):
        import numpy
        import sherpa_onnx

        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = str(model)
        config.silero_vad.threshold = 0.5
        config.silero_vad.min_silence_duration = 0.25
        config.silero_vad.min_speech_duration = 0.2
        config.sample_rate = 16_000
        self._numpy = numpy
        self._vad = sherpa_onnx.VadModel.create(config)
        self._window = self._vad.window_size()
        self._pending = array("h")
        self._speech = False

    def voiced(self, pcm: bytes, *, waiting: bool) -> bool:
        samples = array("h")
        samples.frombytes(pcm)
        self._pending.extend(samples)
        while len(self._pending) >= self._window:
            window = self._numpy.asarray(self._pending[: self._window], dtype=self._numpy.float32) / 32768.0
            del self._pending[: self._window]
            self._speech = bool(self._vad.is_speech(window))
        return self._speech


def load_speech():
    """Return a voiced(pcm, waiting) callable. Energy detection is used if Silero cannot start."""
    try:
        model = ensure_file(voice_dir() / "silero_vad.onnx", _VAD_URL, VAD_SHA256)
        detector = SileroSpeech(model)
    except Exception:  # noqa: BLE001 - a missing model or runtime must not block the energy fallback
        energy = EnergySpeech()
        return lambda pcm, waiting: energy.voiced(pcm, waiting=waiting)
    return detector.voiced
