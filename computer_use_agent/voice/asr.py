# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local SenseVoice dictation. Audio stays on this computer."""

from __future__ import annotations

import sys
from pathlib import Path


def _check_token_ids(tokens: Path) -> None:
    # Silence probes only a few IDs. A gap elsewhere can crash a later utterance.
    ids = set()
    with tokens.open("rb") as stream:
        for line in stream:
            if not line.strip():
                continue
            token_id = int(line.rsplit(None, 1)[-1])
            if token_id in ids:
                raise ValueError("Duplicate token ID")
            ids.add(token_id)
    if not ids or min(ids) != 0 or max(ids) != len(ids) - 1:
        raise ValueError("Missing token ID")


def _recognizer(model, tokens):
    import sherpa_onnx

    return sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=str(model),
        tokens=str(tokens),
        num_threads=2,
        use_itn=True,
        language="zh",
        provider="cpu",
    )


def _decode(recognizer, pcm, rate):
    import numpy as np

    waveform = np.frombuffer(pcm, dtype="<i2", count=len(pcm) // 2).astype(np.float32) / 32768
    stream = recognizer.create_stream()
    stream.accept_waveform(rate, waveform)
    recognizer.decode_stream(stream)
    return (stream.result.text or "").strip()


class LocalDictation:
    def __init__(self, *, model_dir=None, on_missing=None):
        from .model import ensure_sensevoice

        self._recognizer = _recognizer(*ensure_sensevoice(model_dir=model_dir, on_missing=on_missing))

    def transcribe(self, pcm: bytes, rate: int = 16000) -> str:
        return _decode(self._recognizer, pcm, rate) if len(pcm) >= 2 else ""


if __name__ == "__main__":
    # Some invalid token tables fail only on decode. Never capture audio for this check.
    try:
        _check_token_ids(Path(sys.argv[2]))
        _decode(_recognizer(sys.argv[1], sys.argv[2]), bytes(16000 * 2), 16000)
    except ImportError:
        sys.exit(2)
