# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Windows console host. It speaks the same events as the macOS panel."""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
from uuid import uuid4

from computer_use_native_tools.console import report

from computer_use_agent.cli.config import asr_model_dir
from computer_use_agent.cli.panel_session import _RECOVERY

from .asr import LocalDictation
from .capture import MicrophoneError, microphone
from .detect import load_speech
from .endpoint import Endpoint
from .model import LocalModelError, prepare_voice_models, progress_text

_FOLLOW_UP = 5.0
_EOF = object()
_PROGRESS = {
    "正在处理…",
    "正在操作…",
    "画面已更新，正在核对…",
    "正在核对操作结果…",
    "请输入或听写指令",
    *_RECOVERY.values(),
}


class Console:
    def __init__(self, send, *, mode: str, dictation: LocalDictation | None = None):
        self.send = send
        self.mode = mode
        self.dictation = dictation
        self.generation = None
        self.task_id = ""
        self.busy = False
        self.token = ""
        self.listening = False
        self.follow_until = 0.0
        self._early: asyncio.Task | None = None
        self._early_text = ""
        self._early_valid = False
        self._phrase = bytearray()
        self._shown = ""
        self._draft = ""
        self._follow = False
        self._utterance = ""

    def emit(self, event: dict) -> None:
        if self.generation:
            event = dict(event, generation=self.generation)
        self.send(event)

    def receive(self, event: dict) -> None:
        if event.get("generation"):
            self.generation = event["generation"]
        kind = event.get("type")
        text = event.get("text")
        if kind == "status" and isinstance(text, str) and text:
            self._receive_status(text, bool(event.get("busy")))
        elif isinstance(text, str) and text and kind in {"text", "error", "result", "done", "config", "mode", "speech"}:
            self._draft = ""
            self._show(text)
        if kind == "status":
            self.task_id = str(event.get("id") or self.task_id)
            self.busy = bool(event.get("busy"))
            if not self.busy and self.listening:
                self.follow_until = time.monotonic() + _FOLLOW_UP
        elif kind == "result":
            # The realtime job is still open for the follow-up window.
            if self.listening:
                self.follow_until = time.monotonic() + _FOLLOW_UP
        elif kind in {"done", "error", "cancelled"}:
            self.busy = False
            self.token = ""
            self._follow = False
            self._utterance = ""
            if self.listening:
                self.follow_until = time.monotonic() + _FOLLOW_UP

    def _show(self, text: str) -> None:
        if text != self._shown:
            report(text)
            self._shown = text

    def _receive_status(self, text: str, busy: bool) -> None:
        # The panel replaces its status line. The console must not reprint every streamed prefix.
        if busy and text not in _PROGRESS:
            self._draft = text
            return
        self._draft = ""
        self._show(text)

    def submit_text(self, text: str) -> None:
        text = text.strip()
        if not text:
            return
        if self.mode == "normal":
            if self.busy and self.task_id:
                # A console supplement arrives as one complete phrase, without intermediate revisions.
                self.emit(
                    {
                        "type": "speech",
                        "event": "final",
                        "id": self.task_id,
                        "capture": uuid4().hex,
                        "utterance": uuid4().hex,
                        "seq": 1,
                        "version": 1,
                        "text": text,
                    }
                )
            else:
                self.emit({"type": "text", "text": text})
            return
        if self.busy:
            report("当前任务还在进行，请说完后的补充等任务告一段落。")
            return
        self.token = uuid4().hex
        self.emit(
            {
                "action": "start",
                "id": self.token,
                "kind": "text",
                "text": text,
                "continuous": False,
                "execute": True,
                "globalInput": False,
                "app": "",
                "window": "",
                "autoWindow": True,
            }
        )
        self.busy = True

    async def phrase(self, events: list[tuple[str, bytes]]) -> None:
        for kind, pcm in events:
            if kind == "timeout":
                self.listening = False
                report("没有听到讲话，已停止收音。")
            elif kind == "start":
                self._phrase = bytearray()
                self._early_valid = False
                self.follow_until = 0.0
                if self.mode == "realtime":
                    self._realtime_start()
            elif kind == "audio":
                self._phrase.extend(pcm)
                if self.mode == "realtime":
                    self._realtime_audio(pcm)
            elif kind == "quiet" and self.mode == "normal":
                self._begin_early(pcm)
            elif kind == "resume":
                self._early_valid = False
            elif kind == "end":
                await self._finish(pcm)

    def _realtime_start(self) -> None:
        if not self.token or not self.busy:
            self.token = uuid4().hex
            self.busy = True
            self.emit(
                {
                    "action": "start",
                    "id": self.token,
                    "kind": "voice",
                    "text": "",
                    "continuous": True,
                    "execute": True,
                    "globalInput": False,
                    "app": "",
                    "window": "",
                    "autoWindow": True,
                }
            )
            self._follow = False
            return
        self._follow = True
        self._utterance = uuid4().hex
        self.emit({"action": "speech_start", "id": self.token, "utterance": self._utterance})

    def _realtime_audio(self, pcm: bytes) -> None:
        if not self.token:
            return
        encoded = base64.b64encode(pcm).decode("ascii")
        if self._follow:
            self.emit({"action": "speech_audio", "id": self.token, "utterance": self._utterance, "pcm": encoded})
        else:
            self.emit({"action": "audio", "id": self.token, "pcm": encoded})

    def _begin_early(self, pcm: bytes) -> None:
        if self.dictation is None:
            return
        self._early_valid = True
        self._early = asyncio.create_task(self._transcribe(pcm))

    async def _transcribe(self, pcm: bytes) -> str:
        return await asyncio.to_thread(self.dictation.transcribe, pcm)

    async def _finish(self, pcm: bytes) -> None:
        if self.mode == "realtime":
            if not self.token:
                self._follow = False
                return
            if self._follow:
                self.emit({"action": "speech_finish", "id": self.token, "utterance": self._utterance})
            else:
                self.emit({"action": "finish", "id": self.token})
            return
        text = ""
        if self._early_valid and self._early is not None:
            try:
                text = await self._early
            except Exception:  # noqa: BLE001 - fall back to a full transcription
                text = ""
        if not text and self.dictation is not None:
            text = await self._transcribe(pcm)
        self._early = None
        if not text:
            report("未识别到完整指令，本句未发送。")
            return
        report(text)
        self.submit_text(text)

    def _follow_up_expired(self) -> bool:
        if not self.listening or not self.follow_until or self.busy:
            return False
        return time.monotonic() >= self.follow_until

    def expire_follow_up(self) -> None:
        if self._follow_up_expired():
            self.listening = False
            self.follow_until = 0.0
            if self.mode == "realtime" and self.token:
                self.emit({"action": "end_listening", "id": self.token})
            report("追问时间已过，已停止收音。按回车可再次开始。")


def _mic_stopped(mic_task, audio) -> bool:
    return mic_task is not None and mic_task.done() and audio.empty()


async def _lines():
    while True:
        line = await asyncio.to_thread(sys.stdin.readline)
        if line == "":
            return
        yield line.rstrip("\r\n")


async def run(serve, args, settings) -> None:
    catalog = getattr(args, "catalog", None)
    selected = getattr(args, "model_id", None)
    mode = "realtime" if catalog and catalog.mode(selected) == "realtime" else "normal"
    if getattr(args, "realtime", False) and catalog is None:
        mode = "realtime"
    dictation = None
    shown = ""

    def download(label: str, done: int, total: int) -> None:
        nonlocal shown
        text = progress_text(label, done, total)
        if text != shown:
            report(text)
            shown = text

    model_dir = asr_model_dir(getattr(args, "config", None)) if mode == "normal" else None
    report("正在准备本机语音模型。")
    try:
        await asyncio.to_thread(prepare_voice_models, download, dictation=mode == "normal" and model_dir is None)
    except Exception:  # noqa: BLE001 - typed commands stay available when the local model cannot start
        if mode == "normal":
            report("本机听写暂不可用，仍可直接输入文字。")
    if mode == "normal":
        try:
            dictation = await asyncio.to_thread(LocalDictation, model_dir=model_dir)
        except LocalModelError as error:
            report(f"{error}仍可直接输入文字。")
        except Exception:  # noqa: BLE001 - typed commands stay available when the local model cannot start
            report("本机听写暂不可用，仍可直接输入文字。")
    speech = await asyncio.to_thread(load_speech)
    endpoint = Endpoint(speech)
    incoming: asyncio.Queue[dict] = asyncio.Queue()
    lines: asyncio.Queue[str | object] = asyncio.Queue()
    audio: asyncio.Queue[bytes | BaseException] = asyncio.Queue()

    def write(data: bytes) -> None:
        incoming.put_nowait(json.loads(data))

    reader = asyncio.StreamReader()

    def send(event: dict) -> None:
        reader.feed_data(json.dumps(event, ensure_ascii=False).encode() + b"\n")

    console = Console(send, mode=mode, dictation=dictation)
    realtime = mode == "realtime"

    def normal(send_status, key=None):
        from computer_use_agent.cli.live import _from_realtime, _ordinary

        if not catalog:
            return _ordinary(settings, send_status, command_only=False)
        value = catalog.ordinary(key)
        value.setdefault("continuous_observation", True)
        return _ordinary(_from_realtime(value) if realtime else value, send_status, command_only=False)

    server = asyncio.create_task(
        serve(
            reader,
            write,
            normal=None if mode == "realtime" and not catalog else normal,
            realtime_config=getattr(args, "realtime_config", None),
            catalog=catalog,
            selected=selected,
        )
    )
    report("Windows 语音已就绪。直接输入文字并回车发送；单独回车开始或停止收音；输入 q 退出。")

    async def read_lines():
        async for line in _lines():
            await lines.put(line)
        await lines.put(_EOF)

    async def read_mic():
        mic = microphone()
        try:
            async for chunk in mic:
                await audio.put(chunk)
        except MicrophoneError as error:
            await audio.put(error)
        except Exception:  # noqa: BLE001 - a dead microphone task must not leave listening stuck
            await audio.put(MicrophoneError("无法打开麦克风，请检查系统麦克风权限和默认输入设备。"))
        finally:
            await mic.aclose()

    stdin = asyncio.create_task(read_lines())
    mic_task = None
    try:
        while not server.done():
            while not incoming.empty():
                console.receive(incoming.get_nowait())
            console.expire_follow_up()
            if console.listening and mic_task is None:
                mic_task = asyncio.create_task(read_mic())
            if console.listening and _mic_stopped(mic_task, audio):
                if mic_task is not None and not mic_task.cancelled():
                    mic_task.exception()
                mic_task = None
                console.listening = False
                report("无法打开麦克风，请检查系统麦克风权限和默认输入设备。")
            if not console.listening and mic_task is not None:
                mic_task.cancel()
                await asyncio.gather(mic_task, return_exceptions=True)
                mic_task = None
                while not audio.empty():
                    audio.get_nowait()
            try:
                line = lines.get_nowait()
            except asyncio.QueueEmpty:
                line = None
            if line is not None:
                if line is _EOF or line.strip().lower() == "q":
                    return
                if line.strip() == "":
                    stopping = console.listening
                    console.listening = not console.listening
                    if stopping:
                        await console.phrase(endpoint.flush())
                    endpoint.reset_wait()
                    report("正在听。再按一次回车停止收音。" if console.listening else "已停止收音。")
                else:
                    console.submit_text(line)
                continue
            if console.listening:
                try:
                    chunk = await asyncio.wait_for(audio.get(), 0.2)
                except TimeoutError:
                    continue
                if isinstance(chunk, BaseException):
                    console.listening = False
                    report(str(chunk))
                    continue
                await console.phrase(endpoint.feed(chunk))
            else:
                await asyncio.sleep(0.05)
    finally:
        stdin.cancel()
        if mic_task is not None:
            mic_task.cancel()
            await asyncio.gather(mic_task, return_exceptions=True)
        reader.feed_eof()
        server.cancel()
        await asyncio.gather(server, stdin, return_exceptions=True)
