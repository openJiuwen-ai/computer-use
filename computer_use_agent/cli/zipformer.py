# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline streaming Mandarin decoder shared by the macOS and Windows panels."""

import json
import sys
from http.client import HTTPException

from .voice_model import prepare

MODEL_ERROR = "中文模型准备失败，请检查网络或用 openjiuwen-cua --import-voice 目录 离线导入。"


def send_event(event):
    """Write a single frame on the worker's private control pipe."""
    output = sys.stdout
    # ASCII JSON also survives legacy Windows pipe encodings when the worker runs without -X utf8.
    output.write(json.dumps(event) + "\n")
    output.flush()


def load_recognizer():
    import sherpa_onnx

    def downloading(name):
        send_event({"type": "voice_model", "downloading": True, "file": name})

    try:
        model = prepare(on_download=downloading)
    except (OSError, ValueError, EOFError, HTTPException) as error:
        send_event({"type": "voice_model", "downloading": False, "error": MODEL_ERROR})
        raise ValueError(MODEL_ERROR) from error
    send_event({"type": "voice_model", "downloading": False})

    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(model / "tokens.txt"),
        encoder=str(model / "encoder.int8.onnx"),
        decoder=str(model / "decoder.onnx"),
        joiner=str(model / "joiner.int8.onnx"),
        num_threads=2,
        provider="cpu",
    )


class Decoder:
    """Keep model weights warm, with a fresh acoustic context per phrase."""

    def __init__(self, recognizer, rate):
        import numpy as np

        self.np = np
        self.rate = rate
        self.recognizer = recognizer
        self.stream = recognizer.create_stream()
        self.tail = np.zeros(rate // 2, dtype=np.float32)

    def reset(self):
        self.stream = self.recognizer.create_stream()

    def feed(self, audio, *, final=False):
        stream = self.stream
        if audio:
            samples = self.np.frombuffer(audio, dtype=self.np.int16).astype(self.np.float32) / 32768
            stream.accept_waveform(self.rate, samples)
        if final:
            stream.accept_waveform(self.rate, self.tail)
            stream.input_finished()
        if not final and not self.recognizer.is_ready(stream):
            return ""
        while self.recognizer.is_ready(stream):
            self.recognizer.decode_stream(stream)
        text = self.recognizer.get_result(stream).strip()
        if final:
            self.reset()
        return text
