# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local SenseVoice dictation. Audio stays on this computer."""

from __future__ import annotations

from array import array

from .model import ensure_sensevoice


class LocalDictation:
    def __init__(self):
        import sherpa_onnx

        model, tokens = ensure_sensevoice()
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(model),
            tokens=str(tokens),
            num_threads=2,
            use_itn=True,
            language="zh",
            provider="cpu",
        )

    def transcribe(self, pcm: bytes) -> str:
        samples = array("h")
        samples.frombytes(pcm[: len(pcm) - len(pcm) % 2])
        waveform = [sample / 32768.0 for sample in samples]
        stream = self._recognizer.create_stream()
        stream.accept_waveform(16_000, waveform)
        self._recognizer.decode_stream(stream)
        return (stream.result.text or "").strip()
