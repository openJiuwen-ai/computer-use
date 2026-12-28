# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Windows realtime voice helper for the Electron panel. It speaks the macOS helper frames."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import sys
import time
from collections.abc import AsyncIterator, Callable

from .capture import MicrophoneError, microphone
from .detect import load_speech
from .endpoint import Endpoint
from .model import prepare_voice_models, progress_text

_LOG = logging.getLogger(__name__)
_FOLLOW_UP = 5.0
_PCM_CHUNK = 40000


def use_utf8_stdio() -> None:
    """Electron reads the helper pipe as UTF-8. A Windows panel starts without a console code page."""
    for stream in (sys.stdin, sys.stdout):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")


def _native_load_failed(error: BaseException) -> bool:
    # sounddevice raises OSError when PortAudio is missing, and PortAudioError if initialization fails.
    return isinstance(error, (ImportError, OSError)) or type(error).__name__ == "PortAudioError"


class PanelVoice:
    def __init__(
        self,
        send: Callable[[dict], None],
        *,
        mic: Callable[[], AsyncIterator[bytes]] = microphone,
        speech: Callable | None = None,
        prepare=None,
    ):
        self.send = send
        self.mic = mic
        self.speech = speech
        self.prepare = prepare
        self.preparing = ""
        self._prepare_task: asyncio.Task | None = None
        self.capture = ""
        self.endpoint: Endpoint | None = None
        self.speaking = False
        self.deadline = 0.0
        self.onset = 0.0
        self._task: asyncio.Task | None = None
        self._listen_task: asyncio.Task | None = None

    def permissions(self) -> None:
        microphone_ok = True
        speech_ok = True
        try:
            import sounddevice  # noqa: F401
        except Exception as error:
            if not _native_load_failed(error):
                raise
            microphone_ok = False
        try:
            import sherpa_onnx  # noqa: F401
        except Exception as error:
            if not _native_load_failed(error):
                raise
            speech_ok = False
        self.send({"type": "permissions", "microphone": microphone_ok, "speech": speech_ok})

    async def receive(self, frame: dict) -> None:
        action = frame.get("action")
        if action == "permissions":
            self.permissions()
        elif action == "listen" and frame.get("realtime") is True and isinstance(frame.get("capture"), str):
            await self.stop()
            capture = frame["capture"]
            self._listen_task = asyncio.create_task(
                self.listen(capture, frame.get("activeTask") is True)
            )
            self._listen_task.add_done_callback(_listen_finished)
        elif action == "deadline":
            self.deadline = time.monotonic() + _FOLLOW_UP
        elif action == "resume":
            self.deadline = 0.0
        elif action == "mute":
            await self.stop()
        elif action == "finish":
            await self.finish()

    def start_prepare(self) -> None:
        if self.prepare is None and self.speech is not None:
            return
        if _prepare_failed(self._prepare_task):
            self._prepare_task = None
        if self._prepare_task is None:
            self._prepare_task = asyncio.create_task(self._prepare())

    async def _prepare(self) -> None:
        if self.prepare is not None:
            await self.prepare(self._progress)
            return
        loop = asyncio.get_running_loop()

        def report(label: str, done: int, total: int) -> None:
            loop.call_soon_threadsafe(self._progress, label, done, total)

        await asyncio.to_thread(prepare_voice_models, report, dictation=False)

    def _progress(self, label: str, done: int, total: int) -> None:
        text = progress_text(label, done, total)
        if text == self.preparing:
            return
        self.preparing = text
        if self.capture:
            self._emit("prepare", {"text": self.preparing})

    async def _await_prepare(self, capture: str) -> bool:
        self.start_prepare()
        task = self._prepare_task
        if task is None:
            return True
        if not task.done():
            self._emit("prepare", {"text": self.preparing or "正在准备本机语音模型。"})
        try:
            await asyncio.shield(task)
        except Exception:  # noqa: BLE001 - load_speech can still use the energy gate
            self.preparing = ""
        return self.capture == capture

    async def listen(self, capture: str, active_task: bool) -> None:
        await self.stop()
        self.capture = capture
        self.speaking = False
        self.deadline = 0.0
        self.onset = 0.0
        if not await self._await_prepare(capture):
            return
        speech = self.speech if self.speech is not None else await asyncio.to_thread(load_speech)
        if self.capture != capture:
            return
        self.endpoint = Endpoint(speech, auto=not active_task)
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
        listen = self._listen_task
        if listen is not None and listen is not asyncio.current_task():
            self._listen_task = None
            listen.cancel()
            await asyncio.gather(listen, return_exceptions=True)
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
                self._emit("start", {"capturedAt": self.onset})
            elif kind == "audio" and self.speaking:
                self._pcm(pcm)
            elif kind == "end":
                self.speaking = False
                self._emit("finish")

    def _pcm(self, pcm: bytes) -> None:
        for start in range(0, len(pcm), _PCM_CHUNK):
            end = start + _PCM_CHUNK
            chunk = pcm[start:end]
            self._emit("pcm", {"pcm": base64.b64encode(chunk).decode("ascii")})


def _listen_finished(task: asyncio.Task) -> None:
    if not task.cancelled():
        task.exception()


def _prepare_failed(task: asyncio.Task | None) -> bool:
    if task is None or not task.done():
        return False
    if task.cancelled():
        return True
    return task.exception() is not None


def preload_native_speech() -> None:
    """Import Windows speech extensions before the stdin reader starts.

    A blocking read on the helper stdin pipe deadlocks the first load of these
    extension modules. The panel keeps that pipe open for the life of the helper.
    """
    if sys.platform != "win32":
        return
    try:
        import numpy  # noqa: F401
    except Exception as error:
        if not _native_load_failed(error):
            raise
    try:
        import sherpa_onnx  # noqa: F401
    except Exception as error:
        if not _native_load_failed(error):
            raise
    try:
        import sounddevice  # noqa: F401
    except Exception as error:
        if not _native_load_failed(error):
            raise


def emit_frame(frame: dict) -> None:
    """Write one helper frame. The panel reads stdout as JSON lines."""
    handler = next((item for item in _LOG.handlers if isinstance(item, logging.StreamHandler)), None)
    if handler is None:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        _LOG.addHandler(handler)
        _LOG.setLevel(logging.INFO)
        _LOG.propagate = False
    handler.setStream(sys.stdout)
    _LOG.info("%s", json.dumps(frame, ensure_ascii=False))


async def _serve() -> None:
    preload_native_speech()
    voice = PanelVoice(emit_frame)
    voice.start_prepare()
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
    use_utf8_stdio()
    asyncio.run(_serve())


if __name__ == "__main__":
    main()
