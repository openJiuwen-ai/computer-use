# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Buffer complete follow-up utterances for the existing desktop connection."""

import asyncio
import base64
from collections import deque

MAX_UTTERANCE_BYTES = 61 * 32_000  # 16 kHz mono s16le, including the local speech detector's pre-roll.
_MAX_PENDING = 4


class PendingSpeech:
    """Only a complete phrase can supersede the next plan. It never cancels an in-flight tool."""

    def __init__(self, metrics, report, *, monitoring):
        self.metrics = metrics
        self.report = report
        self.updates = deque()
        self._monitoring = monitoring
        self._changed = asyncio.Event()
        self._seen = set()
        self._recording = None
        self._chunks = []
        self._size = 0

    def _reset(self):
        self._recording = None
        self._chunks = []
        self._size = 0

    def monitor(self, enabled):
        # Muting discards only the unfinished phrase. Already accepted audio stays queued.
        self._monitoring = enabled
        if not enabled:
            self._reset()
            self._changed.set()

    async def follow_up(self, message):
        """Keep the completed response and its call IDs until the panel's listening window closes."""
        if self._monitoring and not self.updates:
            self._changed.clear()
            fields = {"calls": len(self.metrics.actions), "frames": self.metrics.frames}
            if self.metrics.outcome:
                fields.update(outcome=self.metrics.outcome, text=message, corrections=self.metrics.corrections)
            self.report("result", **fields)
            await self._changed.wait()
        return bool(self.updates)

    def _reject(self, key, reason):
        self.report("speech", utterance=key, accepted=False, text=reason)

    def receive(self, event):
        key = event.get("utterance")
        if not self._monitoring or not isinstance(key, str) or not key:
            return
        action = event["action"]
        if action == "speech_start":
            if key in self._seen:
                return
            self._seen.add(key)
            if self._recording is not None:
                self._reject(key, "上一句仍在录制，本句未发送。")
                return
            self._recording = key
        elif self._recording == key:
            if action == "speech_abort":
                self._reset()
            elif action == "speech_audio":
                self._append(key, event.get("pcm"))
            elif action == "speech_finish":
                self._finish(key)

    def _append(self, key, pcm):
        try:
            chunk = base64.b64decode(pcm, validate=True)
        except (TypeError, ValueError):
            chunk = b""
        self._size += len(chunk)
        if not chunk or len(chunk) % 2 or self._size > MAX_UTTERANCE_BYTES:
            self._reset()
            self._reject(key, "语音无效或过长，本句未发送。")
            return
        self._chunks.append(chunk)

    def _finish(self, key):
        chunks = tuple(self._chunks)
        self._reset()
        if not chunks:
            self._reject(key, "没有收到音频，本句未发送。")
        elif len(self.updates) >= _MAX_PENDING:
            self._reject(key, "待发送语音过多，本句未发送。")
        else:
            self.updates.append(chunks)
            self.report("speech", utterance=key, accepted=True, text="语音已追加，等待当前步骤结束。")
            self._changed.set()

    def take(self):
        self.report("replanning")
        return self.updates.popleft()
