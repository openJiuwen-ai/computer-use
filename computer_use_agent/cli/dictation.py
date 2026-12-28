# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local SenseVoice snapshots for the macOS and Windows panel workers."""

import json
import sys
import time
from dataclasses import dataclass, field
from http.client import HTTPException

from computer_use_native_tools.console import write_result

from computer_use_agent.voice.asr import LocalDictation

MODEL_ERROR = "听写模型准备失败，请检查网络或用 openjiuwen-cua --import-voice 目录 离线导入。"
PREVIEW_SECONDS = 0.320


def send_event(event):
    """ASCII JSON also survives Windows pipe encodings without -X utf8."""
    write_result(sys.stdout, json.dumps(event))
    sys.stdout.flush()


def load_recognizer():
    def downloading():
        send_event({"type": "voice_model", "downloading": True})

    try:
        recognizer = LocalDictation(on_missing=downloading)
    except (OSError, ValueError, RuntimeError, EOFError, HTTPException) as error:
        send_event({"type": "voice_model", "downloading": False, "error": MODEL_ERROR})
        raise ValueError(MODEL_ERROR) from error
    send_event({"type": "voice_model", "downloading": False})
    return recognizer


@dataclass
class _Phrase:
    next_decode: int
    audio: bytearray = field(default_factory=bytearray)
    pause_ready: int = 0
    last_text: str = ""
    repeated: bool = False


class Decoder:
    """Keep one model warm. Each hypothesis sees the whole current phrase."""

    def __init__(self, recognizer: LocalDictation, rate: int):
        self.recognizer = recognizer
        self.rate = rate
        self.step_bytes = round(rate * PREVIEW_SECONDS) * 2
        self.phrase = _Phrase(2 * self.step_bytes)

    def reset(self):
        self.phrase = _Phrase(2 * self.step_bytes)

    def feed(self, audio: bytes, *, final=False, pause=False) -> str | None:
        phrase = self.phrase
        phrase.audio.extend(audio)
        if final:
            pcm = bytes(phrase.audio)
            self.reset()
            return self.recognizer.transcribe(pcm, self.rate) if pcm else ""
        # A 100 ms macOS buffer and five 20 ms Windows blocks must expose the
        # same audio to the model, including the samples left for the next step.
        if not audio:
            return None
        if pause and len(phrase.audio) >= phrase.pause_ready:
            end = len(phrase.audio)
        elif len(phrase.audio) >= phrase.next_decode:
            end = phrase.next_decode
        else:
            return None
        started = time.monotonic()
        text = self.recognizer.transcribe(bytes(memoryview(phrase.audio)[:end]), self.rate)
        # Long utterances cost more to re-decode. Leave time to drain captured PCM
        # instead of queuing obsolete previews ahead of the final frame.
        cost = time.monotonic() - started
        consumed_bytes = round(self.rate * cost) * 2
        phrase.pause_ready = end + consumed_bytes
        # Keep snapshots on the same sample grid while decoding keeps up.
        phrase.next_decode = end + (self.step_bytes if cost <= PREVIEW_SECONDS else 2 * consumed_bytes)
        # Preserve one equal observation for confirmation. An empty result
        # breaks stability too, whereas an undecoded block changes nothing.
        if text == phrase.last_text and phrase.repeated:
            return None
        phrase.repeated = text == phrase.last_text
        phrase.last_text = text
        return text
