# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline Windows panel helper. Only text and capture events cross the private pipe."""

import json
import sys
import time
from collections import deque
from importlib import import_module
from queue import Empty, Full, Queue
from threading import Event, Thread

from computer_use_agent.voice.model import LocalModelError
from computer_use_agent.voice.pcm import source_to_samples

from .dictation import MODEL_ERROR, SELECTION_ERROR, Decoder, load_recognizer, send_event
from .quiet_input import FRAME_MS, QUIET_FRAMES, MicrophoneMeter, QuietInput, detector

FOLLOW_UP = 5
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
        self.source_samples = 0
        self.quiet = 0
        self.onset = None
        self.voiced = 0

    @property
    def check_level(self) -> bool:
        # Two strong frames reject a single spike. The third VAD frame can already be softer.
        return not self.frames and self.voiced < 2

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
            self.emit({"type": "activity", "utterance": str(self.phrase)})
            audio = b"".join(self.recent)
            self.recent.clear()
        self.frames += 1
        # The first block includes pre-roll. Only the device clock measures a pause;
        # inference may still be working on an earlier sample of the same phrase.
        self.source_samples += len(audio) // 2
        previous = self.quiet
        self.quiet = 0 if speech else previous + 1
        pause = self.quiet * FRAME_MS in (200, 400)
        if pause or (previous * FRAME_MS >= 200 and speech):
            self.emit(
                {
                    "type": "pause",
                    "utterance": str(self.phrase),
                    "quietMs": self.quiet * FRAME_MS,
                    "endSample": source_to_samples(self.source_samples, self.decoder.rate),
                }
            )
        if self.quiet >= QUIET_FRAMES or self.frames >= MAX_FRAMES:
            self.finish(audio)
            return
        self.preview(audio, pause=pause)

    def preview(self, audio=b"", *, pause=False):
        text = self.decoder.feed(audio, pause=pause)
        self._turn()
        if text is not None:
            self._transcript(text, final=False)
        elif self.decoder.progress_sample is not None:
            self._progress(self.decoder.progress_sample)

    def _turn(self):
        if self.decoder.turn_end:
            end, text = self.decoder.turn_end
            self.emit(
                {"type": "transcript", "utterance": str(self.phrase), "text": text, "final": True, "endSample": end}
            )
            self.phrase += 1
            self.emit({"type": "activity", "utterance": str(self.phrase)})

    def _transcript(self, text: str, *, final: bool):
        self.emit(
            {
                "type": "transcript",
                "utterance": str(self.phrase),
                "text": text,
                "final": final,
                "endSample": self.decoder.end_sample,
                **({"resetHypothesis": True} if self.decoder.reset_hypothesis else {}),
            }
        )

    def _progress(self, end_sample: int):
        self.emit({"type": "progress", "utterance": str(self.phrase), "endSample": end_sample})

    def finish(self, audio: bytes = b""):
        if not self.frames:
            return
        text = self.decoder.feed(audio, final=True)
        self._turn()
        self.frames = self.quiet = self.voiced = self.source_samples = 0
        self.onset = None
        if text:
            self._transcript(text, final=True)
        else:
            error = SELECTION_ERROR if self.decoder.failed else "没有听清，请再说一次。"
            self.emit(
                {
                    "type": "skipped",
                    "utterance": str(self.phrase),
                    "error": error,
                    "selectionFailed": self.decoder.failed,
                }
            )


class MicrophoneTest:
    """One five-second sample. PCM stays in this process until the user leaves the test."""

    def __init__(self, stream):
        import sounddevice as sd

        self.device = sd.query_devices(stream.device, "input")["name"]
        self.rate = int(stream.samplerate)
        self.audio = bytearray()
        self.meter = MicrophoneMeter(self.device)
        self.playing = False

    def accept(self, audio, signal):
        self.audio.extend(audio)
        return self.meter.accept(signal)

    def replay(self):
        import numpy as np
        import sounddevice as sd

        sd.play(np.frombuffer(self.audio, dtype=np.int16), self.rate)
        self.playing = True

    def close(self):
        if self.playing:
            import sounddevice as sd

            sd.stop()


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
        # Allow four seconds of capture while a long phrase is being decoded.
        self.queue = Queue(maxsize=4000 // FRAME_MS)
        self.requested = self.capture = ""
        self.draining = set()
        self.stream = self.recognizer = self.voice = None
        self.detect = self.test = self.input = None
        self.device = None
        self.history = deque(maxlen=8)
        self.stopped = Event()
        self.overflow = Event()
        self.ready = False
        self.last_input = 0.0

    def warm(self):
        if self.recognizer is None:
            try:
                self.recognizer = load_recognizer()
            except (ImportError, OSError):
                self.send({"type": "voice_model", "downloading": False, "error": _COMPONENT_ERROR})
                return _COMPONENT_ERROR
            except LocalModelError as error:
                return str(error)
            except (ValueError, RuntimeError):
                return MODEL_ERROR
        return None

    def emit(self, event):
        if self.capture and (self.requested == self.capture or self.capture in self.draining):
            if event["type"] == "transcript" and event["final"]:
                self.input.learn()
            elif event["type"] == "skipped":
                self.input.levels.clear()
            self.send({**event, "capture": self.capture})

    def command(self, msg):
        action, capture = msg.get("action"), msg.get("capture")
        if not capture:
            return
        if action == "listen" and not msg.get("realtime"):
            self.requested = capture
        elif action == "drain" and capture == self.requested:
            self.draining.add(capture)
            self.requested = ""
        elif action == "mute":
            self.draining.discard(capture)
            if capture == self.requested:
                self.requested = ""
        self.queue.put((capture, time.monotonic(), msg))

    def capture_block(self, capture, audio, at):
        try:
            self.queue.put_nowait((capture, at, audio))
        except Full:
            self.overflow.set()

    def listen(self, capture, *, test=False):
        self.close()
        self.capture = capture
        error = None if test else self.warm()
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
        if test:
            self.test = MicrophoneTest(self.stream)
        else:
            device = (getattr(self.stream, "device", None), rate, self.stream.channels)
            if self.device != device:
                self.history.clear()
                self.device = device
            self.voice = Dictation(Decoder(self.recognizer, rate), self.emit)
            self.input = QuietInput(self.history, self.voice.decoder, self.emit)
        if self.requested == capture:
            self.last_input = time.monotonic()
        else:
            self.close()

    def drain(self, capture):
        # PCM queued before the command belongs to this utterance. Close its device
        # before flushing the decoder, even when another listen is already queued.
        if capture == self.capture and self.voice:
            stream, self.stream = self.stream, None
            stream.close()
            if self._can_review():
                self.input.finish()
            self.voice.finish()
            self.close()
        if capture in self.draining:
            self.draining.discard(capture)
            self.send({"type": "drained", "capture": capture})

    def fail(self, message):
        self.emit({"type": "failure", "error": message})
        self.draining.discard(self.capture)
        self.close()

    def close(self):
        self.capture = ""
        self.ready = False
        self.voice = self.input = self.detect = None
        if self.test:
            test, self.test = self.test, None
            test.close()
        if self.stream is not None:
            stream, self.stream = self.stream, None
            stream.close()

    def _can_review(self):
        voice = self.voice
        return not (voice.frames or voice.phrase or voice.deadline is not None or voice.expired)

    def step(self):
        waiting = self.voice.decoder.timeout if self.voice and self.capture == self.requested else None
        try:
            capture, at, msg = self.queue.get(timeout=min(0.2, waiting) if waiting is not None else 0.2)
        except Empty:
            if waiting is not None and self.voice.decoder.timeout == 0 and self.requested == self.capture:
                try:
                    self.voice.preview()
                except (ValueError, RuntimeError, OSError):
                    self.fail("本机听写中断，请检查麦克风和语音组件后重新开麦。")
                return
            if self.stream is not None and time.monotonic() - self.last_input > 2:
                self.fail("麦克风已断开，请检查设备后重新开麦。")
            return
        if capture != self.requested and capture not in self.draining:
            if self.capture == capture:
                self.close()
            return
        try:
            if isinstance(msg, dict) and msg["action"] == "listen":
                if capture == self.requested:
                    self.listen(capture, test=msg.get("testMic") is True)
                return
            if isinstance(msg, dict) and msg["action"] == "drain":
                self.drain(capture)
                return
            if capture != self.capture:
                return
            if self.test and self.stream is None:
                if isinstance(msg, dict) and msg["action"] == "replay":
                    self.test.replay()
                return
            if self.voice is None and self.test is None:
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
                check = self.test is not None or self.voice.check_level
                signal = self.detect(msg, check_level=check)
                if self.test:
                    sample = self.test.accept(msg, signal)
                    if sample:
                        if sample["done"]:
                            stream, self.stream = self.stream, None
                            stream.close()
                        self.emit(sample)
                    return
                speech = signal.speech and (not check or signal.level >= signal.gate)
                self.voice.accept(msg, speech, at)
                if self.voice.frames:
                    self.input.record(signal)
                elif self._can_review():
                    self.input.observe(signal, msg)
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

    def run(self, *, test_only=False):
        try:
            if not test_only:
                self.warm()
            while not self.stopped.is_set():
                self.step()
        finally:
            if not self.stopped.is_set() and self.requested:
                self.send({"type": "failure", "capture": self.requested, "error": "本机听写中断，请重新开麦。"})
            self.close()


def main():
    worker = Worker(send_event)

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
        send_event({"type": "voice_model", "downloading": False, "error": _COMPONENT_ERROR})
        for line in sys.stdin:
            msg = json.loads(line)
            if msg.get("action") == "listen":
                send_event({"type": "failure", "capture": msg["capture"], "error": _COMPONENT_ERROR})
                return
        return
    Thread(target=commands, daemon=True).start()
    worker.run(test_only="--mic-test" in sys.argv[1:])


if __name__ == "__main__":
    main()
