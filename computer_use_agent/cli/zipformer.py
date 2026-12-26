# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline streaming Mandarin decoder shared by the macOS and Windows panels."""

from .voice_model import installed_model


def load_recognizer():
    model = installed_model()
    import sherpa_onnx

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
