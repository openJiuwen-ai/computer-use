# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Decode the signed macOS helper's 16 kHz mono PCM. Swift owns capture and endpointing."""

import base64
import json
import logging
import sys
from collections import deque
from queue import Empty, Queue
from threading import Thread

from computer_use_agent.voice.model import LocalModelError
from computer_use_agent.voice.pcm import FRAME_SAMPLES, RATE, PCMFrames

from .dictation import MODEL_ERROR, SELECTION_ERROR, Decoder, load_recognizer, send_event
from .quiet_input import MicrophoneMeter, QuietInput, Signal, detector


class _Review:
    """Swift serializes captures and cancels review before opening a normal decoder phrase."""

    def __init__(self, decoder):
        self.decoder = decoder
        self.history = deque(maxlen=8)
        self.device = self.key = None
        self.frames = PCMFrames(RATE)
        self.detect = self.input = None
        self.events = []

    def begin(self, device):
        if self.device != device:
            self.history.clear()
            self.device = device
        self.frames.reset()
        self.input = QuietInput(self.history, self.decoder, self.events.append)
        try:
            self.detect = detector(RATE)
        except (ImportError, OSError, ValueError, RuntimeError):
            # An older installation may lack WebRTC. Normal dictation still uses the native gate.
            self.detect = None

    def _measure(self, frame, *, waiting):
        if not self.detect:
            return None
        try:
            return self.detect(frame, check_level=waiting)
        except Exception:
            # The native VAD extension can raise its own exception type. Do not lose a normal phrase.
            logging.getLogger(__name__).exception("本次人声检测不可用")
            self.detect = None
            return None

    def accept(self, message):
        key = message["review"]
        if message.get("cancel"):
            if key == self.key:
                self.complete(False)
            return
        final = message.get("final", False)
        if not final and self.key != key:
            self.key = key
            self.begin(message["inputKey"])
        if key == self.key and self.detect and not self.input.reviewed:
            pcm = base64.b64decode(message.get("pcm", ""), validate=True)
            tail = b""
            for frame in self.frames.feed(pcm, final=final):
                if len(frame) < FRAME_SAMPLES * 2:
                    tail = frame
                    break
                signal = self._measure(frame, waiting=True)
                if signal is None:
                    break
                # Swift gates 100 ms RMS blocks. A shorter peak cannot override that decision.
                self.input.observe(Signal(signal.speech, message["level"], signal.floor, message["gate"]), frame)
            if final:
                self.input.finish(tail)
            for event in self.events:
                yield {"review": key, "event": event}
            self.events.clear()
        if final:
            if key == self.key:
                self.complete(False)
            yield {"review": key, "done": True}

    def record(self, audio, final):
        if self.detect:
            for frame in self.frames.feed(audio, final=final):
                if len(frame) == FRAME_SAMPLES * 2:
                    signal = self._measure(frame, waiting=False)
                    if signal is not None:
                        self.input.record(signal)

    def complete(self, success):
        if success and self.input:
            self.input.learn()
        self.key = self.input = self.detect = None
        self.frames.reset()


def _test_microphone():
    """The native helper owns capture and replay. This process only measures the signal."""
    detect = detector(RATE)
    frame_bytes = FRAME_SAMPLES * 2
    meter = None
    for line in sys.stdin:
        message = json.loads(line)
        if meter is None:
            meter = MicrophoneMeter(message["device"])
        block = base64.b64decode(message["pcm"], validate=True)
        for start in range(0, len(block), frame_bytes):
            end = start + frame_bytes
            signal = detect(block[start:end], check_level=True)
            sample = meter.accept(Signal(signal.speech, message["level"], signal.floor, message["gate"]))
            if sample:
                send_event({**sample, "capture": message["capture"], "done": message["done"]})


def recognize(messages, decoder):
    phrase = None
    review = _Review(decoder)
    for message in messages:
        # An idle control pipe must not postpone a pending decision indefinitely.
        if message is None:
            if phrase is None or decoder.timeout is None:
                continue
            message = {"phrase": phrase}
        if "review" in message:
            if phrase is None:
                yield from review.accept(message)
            continue
        key = message["phrase"]
        if message.get("cancel"):
            if key == phrase:
                decoder.reset()
                review.complete(False)
                phrase = None
            continue
        final = message.get("final", False)
        if final and key != phrase:
            continue
        if key != phrase:
            if phrase is not None:
                decoder.reset()
                review.complete(False)
            phrase = key
            if "inputKey" in message:
                review.begin(message["inputKey"])
        audio = base64.b64decode(message.get("pcm", ""), validate=True)
        review.record(audio, final)
        text = decoder.feed(audio, final=final, pause=message.get("pause", False))
        if decoder.turn_end:
            position, words = decoder.turn_end
            yield {"phrase": key, "turnEnd": words, "endSample": position}
        fields = {"phrase": key}
        if decoder.reset_hypothesis:
            fields["resetHypothesis"] = True
        if final and decoder.failed:
            yield {"phrase": key, "skipped": SELECTION_ERROR, "selectionFailed": True}
        elif text is not None:
            yield {**fields, "text": text, "final": final, "endSample": decoder.end_sample}
        elif decoder.progress_sample is not None:
            yield {**fields, "progress": True, "endSample": decoder.progress_sample}
        if final:
            review.complete(bool(text) and not decoder.failed)
            phrase = None


def _messages(decoder):
    queue = Queue(maxsize=300)

    def read():
        try:
            for line in sys.stdin:
                queue.put(line)
        finally:
            queue.put(None)

    Thread(target=read, daemon=True).start()
    while True:
        try:
            line = queue.get(timeout=decoder.timeout)
        except Empty:
            yield None
            continue
        if line is None:
            return
        yield json.loads(line)


def main():
    if "--mic-test" in sys.argv[1:]:
        _test_microphone()
        return
    try:
        model = load_recognizer()
        decoder = Decoder(model, 16000)
    except (ImportError, OSError):
        send_event({"error": "请安装 macOS 面板的 live 依赖并检查模型目录权限。"})
        return
    except LocalModelError as error:
        send_event({"error": str(error)})
        return
    except (ValueError, RuntimeError):
        send_event({"error": MODEL_ERROR})
        return
    send_event({"ready": True})
    for result in recognize(_messages(decoder), decoder):
        send_event(result)


if __name__ == "__main__":
    main()
