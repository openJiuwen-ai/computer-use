# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local SenseVoice dictation. Audio stays on this computer."""

from __future__ import annotations

from .model import ensure_sensevoice


class LocalDictation:
    def __init__(self, *, on_missing=None):
        import sherpa_onnx

        model, tokens = ensure_sensevoice(on_missing=on_missing)
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(model),
            tokens=str(tokens),
            num_threads=2,
            use_itn=True,
            language="zh",
            provider="cpu",
        )

    def transcribe(self, pcm: bytes, rate: int = 16000) -> str:
        import numpy as np

        if len(pcm) < 2:
            return ""
        waveform = np.frombuffer(pcm, dtype="<i2", count=len(pcm) // 2).astype(np.float32) / 32768
        stream = self._recognizer.create_stream()
        stream.accept_waveform(rate, waveform)
        self._recognizer.decode_stream(stream)
        return (stream.result.text or "").strip()
