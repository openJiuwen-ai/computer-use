# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Local SenseVoice snapshots for the macOS and Windows panel workers."""

import json
import logging
import os
import sys
import time
from dataclasses import dataclass, field
from http.client import HTTPException
from typing import TYPE_CHECKING

from computer_use_native_tools.console import write_result

from computer_use_agent.cli.config import ASR_MODEL_DIR_ENV
from computer_use_agent.voice.asr import LocalDictation
from computer_use_agent.voice.model import LocalModelError
from computer_use_agent.voice.overlap import OverlapDetector
from computer_use_agent.voice.pcm import RATE, PCMFrames, source_to_samples

if TYPE_CHECKING:
    from computer_use_agent.voice.speaker import Selection, SpeakerSelector

MODEL_ERROR = "听写模型准备失败，请检查网络或用 openjiuwen-cua --import-voice 目录 离线导入。"
SELECTION_ERROR = "多人语音分离失败，请重说未听清的部分。"
PREVIEW_SECONDS = 0.320


def send_event(event):
    """ASCII JSON also survives Windows pipe encodings without -X utf8."""
    write_result(sys.stdout, json.dumps(event))
    sys.stdout.flush()


def load_recognizer():
    def downloading():
        send_event({"type": "voice_model", "downloading": True})

    try:
        recognizer = LocalDictation(model_dir=os.getenv(ASR_MODEL_DIR_ENV), on_missing=downloading)
    except LocalModelError as error:
        send_event({"type": "voice_model", "downloading": False, "error": str(error)})
        raise
    except (OSError, ValueError, RuntimeError, EOFError, HTTPException) as error:
        send_event({"type": "voice_model", "downloading": False, "error": MODEL_ERROR})
        raise ValueError(MODEL_ERROR) from error
    selector = _load_selector()
    notice = "" if selector else "多人选声不可用，仍可使用普通听写。请运行 openjiuwen-cua --prepare-speakers 后重启。"
    send_event({"type": "voice_model", "downloading": False, "notice": notice})
    return PanelModels(recognizer, selector)


def _load_selector():
    try:
        from computer_use_agent.voice.model import speaker_models

        path, cam = speaker_models()
        if path is None:
            return None
        from computer_use_agent.voice.speaker import SpeakerSelector

        return SpeakerSelector(path, cam)
    except Exception:
        logging.getLogger(__name__).exception("本机选声组件未能加载")
        # A missing CPU runtime or incompatible optional model must not take
        # the base recognizer out of service.
        return None


@dataclass(frozen=True)
class PanelModels:
    recognizer: LocalDictation
    selector: "SpeakerSelector | None" = None


@dataclass
class _Phrase:
    next_decode: int
    audio: bytearray = field(default_factory=bytearray)
    source_count: int = 0
    origin: int = 0
    boundary: tuple[int, str] | None = None
    pause_at: int = 0
    pause_ready: int = 0
    last_text: str = ""
    repeated: bool = False


# This is a wall-clock limit on the entire choice, not the ASR preview cadence.
CHOICE_SECONDS = 0.320
_STEP = round(RATE * PREVIEW_SECONDS)
_CONTEXT = RATE // 10


@dataclass
class _Choice:
    end: int
    deadline: float
    candidate: "Selection"


def _pcm_slice(pcm, start: int, end: int | None = None):
    """Index a mono Int16 buffer with sample positions on its own clock."""
    first = 2 * start
    stop = None if end is None else 2 * end
    return pcm[first:stop]


class Decoder:
    """One warm recognizer, one isolated audio/selection timeline per phrase."""

    turn_end: tuple[int, str] | None
    selected: "Selection | None"
    pending: _Choice | None
    end_sample: int
    progress_sample: int | None
    reset_hypothesis: bool
    failed: bool

    def __init__(self, recognizer: LocalDictation | PanelModels, rate: int):
        models = recognizer if isinstance(recognizer, PanelModels) else PanelModels(recognizer)
        self.recognizer = models.recognizer
        self.selector = models.selector
        self.rate = rate
        self.frames = PCMFrames(rate)
        self.detector = OverlapDetector() if self.selector is not None else None
        self.reset()

    def reset(self):
        self.frames.reset()
        if self.detector is not None:
            self.detector.reset()
        self.phrase = _Phrase(2 * _STEP)
        self.turn_end = None
        self.selected = None
        self.pending = None
        self.end_sample = 0
        self.progress_sample = None
        self.reset_hypothesis = False
        self.failed = False

    @property
    def timeout(self) -> float | None:
        if self.pending:
            if len(self.phrase.audio) // 2 >= self.pending.end + _CONTEXT:
                return 0.0
            return max(0, self.pending.deadline - time.monotonic())
        available = len(self.phrase.audio) // 2
        if available >= self.phrase.next_decode or 0 < self.phrase.pause_at <= available:
            return 0.0
        return None

    def feed(self, audio: bytes, *, final=False, pause=False) -> str | None:
        self.progress_sample = self.turn_end = None
        self.reset_hypothesis = self.failed = False
        phrase = self.phrase
        if not phrase.source_count:
            self.end_sample = 0
        phrase.source_count += len(audio) // 2
        for frame in self.frames.feed(audio, final=final):
            phrase.audio.extend(frame)
            if self.detector is not None:
                self.detector.feed(frame)
        size = len(phrase.audio) // 2
        if final:
            try:
                text = self._decode(size, final=True) if size else ""
            finally:
                failed, changed, turn_end = self.failed, self.reset_hypothesis, self.turn_end
                self.reset()
                self.failed, self.reset_hypothesis, self.turn_end = failed, changed, turn_end
                self.end_sample = size
            return text
        # The right edge of a resampling filter can arrive with the next packet.
        if pause:
            phrase.pause_at = source_to_samples(phrase.source_count, self.rate)
        # A later pause must not replace an earlier choice whose budget is
        # about to expire. On the next pump, cover that pause without new PCM.
        if self.pending:
            if self.timeout == 0 or size >= self.pending.end + _CONTEXT:
                return self._decode(self.pending.end)
            return None
        due = phrase.pause_at
        if due and size >= due:
            phrase.pause_at = 0
            if due >= phrase.pause_ready and due > self.end_sample:
                text = self._decode(due)
                resolved = self.pending is None and not self.failed
                if self.selector and resolved and phrase.last_text:
                    phrase.boundary = (due, phrase.last_text)
                return text
        if size >= phrase.next_decode:
            return self._decode(phrase.next_decode)
        return None

    def _check_turn(self, end):
        phrase = self.phrase
        if not phrase.boundary or self.pending:
            return
        boundary, text = phrase.boundary
        if end - boundary < RATE // 2:
            return
        # Compare only the two sides of an actual pause. A newly detected
        # overlap is not a turn change and must still go through selection.
        start = max(phrase.origin, boundary - 3 * RATE)
        if self.detector and self.detector.last_sample and self.detector.last_sample > boundary - phrase.origin:
            phrase.boundary = None
            return
        if self.selected:
            left = _pcm_slice(self.selected.pcm, start - phrase.origin, boundary - phrase.origin)
        else:
            left = _pcm_slice(phrase.audio, start, boundary)
        changed = self.selector.different_voice(left, _pcm_slice(phrase.audio, boundary, end))
        if changed is None:
            return
        phrase.boundary = None
        if changed:
            self.turn_end = (boundary, text)
            phrase.origin = boundary
            phrase.last_text, phrase.repeated = "", False
            self.selected = None
            if self.detector:
                self.detector.reset()
                self.detector.feed(bytes(_pcm_slice(phrase.audio, boundary)))

    def _focus(self, end, final):
        phrase, pending = self.phrase, self.pending
        self.pending = None
        deadline = pending.deadline if pending else time.monotonic() + CHOICE_SECONDS
        # The extra context may resolve a tie. Do not turn the new tail into a
        # second confirmation or move the original ASR snapshot forward.
        stop = min(len(phrase.audio) // 2, end + _CONTEXT) if pending else end
        detector = self.detector
        length = (end - phrase.origin) * 2
        result = None
        if time.monotonic() < deadline:
            result = self.selector.select(
                bytes(_pcm_slice(phrase.audio, phrase.origin, stop)),
                detector.start_sample,
                detector.last_sample,
                self.selected,
                deadline,
            )
            if time.monotonic() > deadline:
                result = None
        if result is None and pending:
            missing = length - len(pending.candidate.pcm)
            tail_start = 2 * end - missing
            tail_end = 2 * end
            if missing <= 0 or not any(phrase.audio[tail_start:tail_end]):
                self.selected = pending.candidate
                return pending.candidate.pcm[:length].ljust(length, b"\0")
        if result is None:
            self.failed = True
            return None
        first_preview = not final and pending is None and self.selected is None
        if first_preview and result.uncertain and time.monotonic() < deadline:
            self.pending = _Choice(end, deadline, result)
            return None
        self.reset_hypothesis = self.selected is None and self.end_sample > 0
        self.selected = result
        return result.pcm[:length]

    def _decode(self, end: int, final=False):
        phrase = self.phrase
        self._check_turn(end)
        if (
            self.detector is not None
            and self.detector.start_sample is not None
            and self.detector.start_sample < end - phrase.origin
        ):
            pcm = self._focus(end, final)
            if pcm is None:
                if self.failed:
                    phrase.next_decode = end + _STEP
                return "" if final else None
        else:
            pcm = bytes(_pcm_slice(memoryview(phrase.audio), phrase.origin, end))
        self.end_sample = end
        if final:
            return self.recognizer.transcribe(pcm, RATE)
        started = time.monotonic()
        text = self.recognizer.transcribe(pcm, RATE)
        cost = time.monotonic() - started
        consumed = round(RATE * cost)
        phrase.pause_ready = end + consumed
        phrase.next_decode = end + (_STEP if cost <= PREVIEW_SECONDS else 2 * consumed)
        # A duplicate still advances coverage for a pending pause, but it does
        # not count as fresh confirmation in the desktop clause detector.
        if text == phrase.last_text and phrase.repeated and not self.reset_hypothesis:
            self.progress_sample = end
            return None
        phrase.repeated = text == phrase.last_text and not self.reset_hypothesis
        phrase.last_text = text
        return text
