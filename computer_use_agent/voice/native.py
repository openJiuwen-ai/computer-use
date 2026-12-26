# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Windows voice helper for the Electron panel. It speaks the macOS helper frames."""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
from collections.abc import AsyncIterator, Callable

from .capture import MicrophoneError, microphone
from .detect import load_speech
from .endpoint import Endpoint

_FOLLOW_UP = 5.0
_PCM_CHUNK = 40000


def usable(text: str) -> bool:
    return any(char.isalnum() for char in text)


class PanelVoice:
    def __init__(
        self,
        send: Callable[[dict], None],
        *,
        mic: Callable[[], AsyncIterator[bytes]] = microphone,
        speech: Callable | None = None,
        dictation=None,
    ):
        self.send = send
        self.mic = mic
        self.speech = speech
        self.dictation = dictation
        self.capture = ""
        self.realtime = False
        self.endpoint: Endpoint | None = None
        self.speaking = False
        self.deadline = 0.0
        self.onset = 0.0
        self._task: asyncio.Task | None = None
        self._phrase = bytearray()

    def permissions(self) -> None:
        microphone_ok = True
        speech_ok = True
        try:
            import sounddevice  # noqa: F401
        except ImportError:
            microphone_ok = False
        try:
            import sherpa_onnx  # noqa: F401
        except ImportError:
            speech_ok = False
        self.send({"type": "permissions", "microphone": microphone_ok, "speech": speech_ok})

    async def receive(self, frame: dict) -> None:
        action = frame.get("action")
        if action == "permissions":
            self.permissions()
        elif action == "listen" and isinstance(frame.get("capture"), str):
            await self.listen(frame["capture"], frame.get("realtime") is True, frame.get("activeTask") is True)
        elif action == "deadline":
            self.deadline = time.monotonic() + _FOLLOW_UP
        elif action == "resume":
            self.deadline = 0.0
        elif action == "mute":
            await self.stop()
        elif action == "finish":
            await self.finish()

    async def listen(self, capture: str, realtime: bool, active_task: bool) -> None:
        await self.stop()
        self.capture = capture
        self.realtime = realtime
        self.speaking = False
        self.deadline = 0.0
        self.onset = 0.0
        self._phrase = bytearray()
        speech = self.speech if self.speech is not None else await asyncio.to_thread(load_speech)
        self.endpoint = Endpoint(speech, auto=realtime and not active_task)
        if not realtime and self.dictation is None:
            try:
                from .asr import LocalDictation

                self.dictation = await asyncio.to_thread(LocalDictation)
            except Exception:  # noqa: BLE001 - the panel needs a local failure, not a helper crash
                self._emit("failure", {"error": "本机听写暂不可用。"})
                await self.stop()
                return
        self._emit("ready")
        self._task = asyncio.create_task(self._capture(capture))

    async def finish(self) -> None:
        if self.endpoint is not None:
            await self._events(self.endpoint.flush())

    async def stop(self) -> None:
        self.capture = ""
        self.speaking = False
        self.deadline = 0.0
        self.onset = 0.0
        task, self._task = self._task, None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.endpoint = None

    def _emit(self, kind: str, fields: dict | None = None) -> None:
        if self.capture:
            self.send({"type": kind, "capture": self.capture, **(fields or {})})

    async def _capture(self, capture: str) -> None:
        mic = self.mic()
        try:
            async for chunk in mic:
                if self.capture != capture or self.endpoint is None:
                    return
                if self._expired():
                    self._emit("expired")
                    await self.stop()
                    return
                await self._events(self.endpoint.feed(chunk))
                if self.capture != capture:
                    return
        except MicrophoneError as error:
            if self.capture == capture:
                self._emit("failure", {"error": str(error)})
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - keep the panel alive when capture fails
            if self.capture == capture:
                self._emit("failure", {"error": "无法打开麦克风，请检查系统麦克风权限和默认输入设备。"})
        finally:
            close = getattr(mic, "aclose", None)
            if close is not None:
                await close()

    def _expired(self) -> bool:
        if not self.deadline or self.speaking:
            return False
        if self.onset and self.onset < self.deadline:
            return False
        return time.monotonic() >= self.deadline

    async def _events(self, events: list[tuple[str, bytes]]) -> None:
        for kind, pcm in events:
            if kind == "timeout":
                self._emit("failure", {"error": "未检测到人声，未上传音频。请重新开麦。"})
                await self.stop()
                return
            if kind == "start":
                self.speaking = True
                self.onset = time.monotonic()
                self.deadline = 0.0
                self._phrase = bytearray()
                if self.realtime:
                    self._emit("start", {"capturedAt": self.onset})
                else:
                    self._emit("activity")
            elif kind == "audio":
                self._phrase.extend(pcm)
                if self.realtime and self.speaking:
                    self._pcm(pcm)
            elif kind == "end":
                await self._finish_phrase(pcm)

    def _pcm(self, pcm: bytes) -> None:
        for start in range(0, len(pcm), _PCM_CHUNK):
            chunk = pcm[start : start + _PCM_CHUNK]
            self._emit("pcm", {"pcm": base64.b64encode(chunk).decode("ascii")})

    async def _finish_phrase(self, pcm: bytes) -> None:
        self.speaking = False
        if self.realtime:
            self._emit("finish")
            return
        text = ""
        if self.dictation is not None:
            try:
                text = await asyncio.to_thread(self.dictation.transcribe, pcm)
            except Exception:  # noqa: BLE001 - a failed phrase should not close the helper
                text = ""
        text = (text or "").strip()
        if not usable(text):
            self._emit("skipped", {"error": "未识别到完整指令，本句未发送。"})
            return
        self._emit("transcript", {"text": text, "final": True})


async def _serve() -> None:
    def send(frame: dict) -> None:
        sys.stdout.write(json.dumps(frame, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    voice = PanelVoice(send)
    while True:
        line = await asyncio.to_thread(sys.stdin.readline)
        if not line:
            await voice.stop()
            return
        try:
            frame = json.loads(line)
        except ValueError:
            continue
        if isinstance(frame, dict):
            await voice.receive(frame)


def main() -> None:
    asyncio.run(_serve())


if __name__ == "__main__":
    main()
