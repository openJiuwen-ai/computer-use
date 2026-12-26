# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline Windows panel helper. Only text and capture events cross the private pipe."""

import json
import sys
import time
from collections import deque
from importlib import import_module
from queue import Empty, Full, Queue
from threading import Event, Thread

from .voice_model import installed_model

FRAME_MS = 20
FOLLOW_UP = 5
# WebRTC VAD retains roughly 0.1 s of speech at the end of a phrase.
QUIET_FRAMES = 1100 // FRAME_MS
MAX_FRAMES = 60_000 // FRAME_MS


class Dictation:
    """Segment 20 ms blocks by capture time, independently of recognition latency."""

    def __init__(self, decoder, emit):
        self.decoder = decoder
        self.emit = emit
        self.deadline = None
        self.expired = False
        self.recent = deque(maxlen=12)
        self.phrase = 0
        self.frames = 0
        self.quiet = 0
        self.text = ""
        self.onset = None
        self.voiced = 0

    def accept(self, audio: bytes, speech: bool, at: float):
        if self.expired:
            return
        if not self.frames:
            if speech and self.onset is None:
                self.onset = at
            if not speech:
                self.onset = None
                self.voiced = 0
            start = at if self.onset is None else self.onset
            if self.deadline is not None and start >= self.deadline:
                self.expired = True
                self.emit({"type": "expired"})
                return
            self.recent.append(audio)
            self.voiced += int(speech)
            if self.voiced < 3:
                return
            self.deadline = None
            self.phrase += 1
            self.emit({"type": "activity", "phrase": self.phrase})
            audio = b"".join(self.recent)
            self.recent.clear()
        self.frames += 1
        self.quiet = 0 if speech else self.quiet + 1
        if self.quiet >= QUIET_FRAMES or self.frames >= MAX_FRAMES:
            self.finish(audio)
            return
        text = self.decoder.feed(audio)
        if text and text != self.text:
            self.text = text
            self.emit({"type": "transcript", "phrase": self.phrase, "text": text, "final": False})

    def finish(self, audio: bytes = b""):
        if not self.frames:
            return
        text = self.decoder.feed(audio, final=True)
        self.frames = self.quiet = self.voiced = 0
        self.onset = None
        self.text = ""
        if text:
            self.emit({"type": "transcript", "phrase": self.phrase, "text": text, "final": True})
        else:
            self.emit({"type": "skipped", "phrase": self.phrase, "error": "没有听清，请再说一次。"})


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
            self.stream = self.recognizer.create_stream()
        return text


def detector(rate):
    import numpy as np
    import webrtcvad

    vad = webrtcvad.Vad(2)
    if rate in (8000, 16000, 32000, 48000):
        return lambda audio: vad.is_speech(audio, rate)
    # Only adapt the detector input. Zipformer resamples the original waveform itself.
    source = np.arange(round(rate * FRAME_MS / 1000))
    target = np.arange(320) * (rate / 16000)

    def detect(audio):
        samples = np.interp(target, source, np.frombuffer(audio, dtype=np.int16))
        return vad.is_speech(samples.astype(np.int16).tobytes(), 16000)

    return detect


def open_microphone(callback):
    import sounddevice as sd

    try:
        device = sd.query_devices(kind="input")
    except sd.PortAudioError as error:
        raise OSError("默认麦克风不可用") from error
    # Prefer 16 kHz mono. Shared devices may only accept their native mix format.
    rates = dict.fromkeys((16000, int(device["default_samplerate"]), 48000))
    for rate in rates:
        for channels in range(1, min(2, device["max_input_channels"]) + 1):
            try:
                device_stream = sd.RawInputStream(
                    channels=channels,
                    samplerate=rate,
                    dtype="int16",
                    blocksize=round(rate * FRAME_MS / 1000),
                    callback=callback,
                    latency="low",
                )
            except sd.PortAudioError:
                continue
            try:
                device_stream.start()
                return device_stream
            except sd.PortAudioError:
                device_stream.close()
    raise OSError("无法打开录音设备")


_DEVICE_ERROR = "请检查默认麦克风及 Windows 隐私设置中的桌面应用麦克风权限，然后重新开麦。"
_COMPONENT_ERROR = "请安装 Windows 面板的 live 依赖，然后重启面板。"


class Worker:
    """Serialize PCM and commands on one decoder thread, away from PortAudio and the UI."""

    def __init__(self, send):
        self.send = send
        self.queue = Queue(maxsize=100)
        self.requested = self.capture = ""
        self.stream = self.recognizer = self.voice = None
        self.stopped = Event()
        self.overflow = Event()
        self.ready = False
        self.last_input = 0.0

    def warm(self):
        if self.recognizer is None:
            try:
                self.recognizer = load_recognizer()
            except (ImportError, OSError):
                return _COMPONENT_ERROR
            except (ValueError, RuntimeError):
                return "请运行 jiuwen-cua-voice 准备或修复中文模型。"
        return None

    def emit(self, event):
        if self.capture and self.requested == self.capture:
            self.send({**event, "capture": self.capture})

    def command(self, msg):
        action, capture = msg.get("action"), msg.get("capture")
        if not capture:
            return
        if action == "listen" and not msg.get("realtime"):
            self.requested = capture
        elif action == "mute" and capture == self.requested:
            self.requested = ""
        self.queue.put((capture, time.monotonic(), msg))

    def capture_block(self, capture, audio, at):
        try:
            self.queue.put_nowait((capture, at, audio))
        except Full:
            self.overflow.set()

    def listen(self, capture):
        self.close()
        self.capture = capture
        error = self.warm()
        if error:
            self.fail(error)
            return
        if self.requested != capture:
            return

        def callback(data, frames, timing, status):
            if status.input_overflow:
                self.overflow.set()
                return
            # WASAPI supplies a device clock. Some host APIs leave both timestamps at zero.
            lag = timing.currentTime - timing.inputBufferAdcTime
            at = time.monotonic() - (lag if 0 < lag < 2 else FRAME_MS / 1000)
            self.capture_block(capture, bytes(data), at)

        self.overflow.clear()
        self.stream = open_microphone(callback)
        rate = int(self.stream.samplerate)
        self.detect = detector(rate)
        self.voice = Dictation(Decoder(self.recognizer, rate), self.emit)
        if self.requested == capture:
            self.last_input = time.monotonic()
        else:
            self.close()

    def fail(self, message):
        self.emit({"type": "failure", "error": message})
        self.close()

    def close(self):
        self.capture = ""
        self.ready = False
        self.voice = None
        if self.stream is not None:
            stream, self.stream = self.stream, None
            stream.close()

    def step(self):
        try:
            capture, at, msg = self.queue.get(timeout=0.2)
        except Empty:
            if self.stream is not None and time.monotonic() - self.last_input > 2:
                self.fail("麦克风已断开，请检查设备后重新开麦。")
            return
        if capture != self.requested:
            if self.capture == capture:
                self.close()
            return
        try:
            if isinstance(msg, dict) and msg["action"] == "listen":
                self.listen(capture)
                return
            if capture != self.capture or self.voice is None:
                return
            if isinstance(msg, bytes):
                if self.overflow.is_set():
                    self.fail("录音中断，请重新开麦并重说本句。")
                    return
                self.last_input = time.monotonic()
                if not self.ready:
                    self.ready = True
                    self.emit({"type": "ready"})
                if self.stream.channels == 2:
                    import numpy as np

                    samples = np.frombuffer(msg, dtype=np.int16).reshape(-1, 2)
                    msg = samples.mean(axis=1).astype(np.int16).tobytes()
                self.voice.accept(msg, self.detect(msg), at)
            elif msg["action"] == "finish":
                self.voice.finish()
            elif msg["action"] == "deadline" and not self.voice.frames:
                self.voice.deadline = at + FOLLOW_UP
            elif msg["action"] == "resume":
                self.voice.deadline = None
                self.voice.expired = False
        except ImportError:
            self.fail(_COMPONENT_ERROR)
        except OSError:
            self.fail(_DEVICE_ERROR)
        except (ValueError, RuntimeError):
            self.fail("本机听写中断，请检查麦克风和语音组件后重新开麦。")

    def run(self):
        try:
            self.warm()
            while not self.stopped.is_set():
                self.step()
        finally:
            if not self.stopped.is_set() and self.requested:
                self.send({"type": "failure", "capture": self.requested, "error": "本机听写中断，请重新开麦。"})
            self.close()


def main():
    def send(event):
        sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    worker = Worker(send)

    def commands():
        try:
            for line in sys.stdin:
                worker.command(json.loads(line))
        finally:
            worker.requested = ""
            worker.stopped.set()

    # On Windows, loading NumPy's native core can block until a concurrent stdin read returns.
    # Initialize it before the long-lived control pipe and before any microphone callbacks.
    try:
        import_module("numpy")
    except (ImportError, OSError):
        for line in sys.stdin:
            msg = json.loads(line)
            if msg.get("action") == "listen":
                send({"type": "failure", "capture": msg["capture"], "error": _COMPONENT_ERROR})
                return
        return
    Thread(target=commands, daemon=True).start()
    worker.run()


if __name__ == "__main__":
    main()
