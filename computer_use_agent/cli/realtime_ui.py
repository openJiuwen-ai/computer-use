# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Launch the macOS panel. Only this process connects to the model or runs desktop tools."""

import asyncio
import base64
from collections import Counter
from contextlib import suppress
from uuid import uuid4

from ..realtime.control import MAX_UTTERANCE_BYTES, PendingSpeech
from ..realtime.diagnostics import ServiceError, transport_status
from ..realtime.metrics import RealtimeMetrics
from . import realtime
from .realtime_config import ProfileError, load_profile, profile_from_settings


def catalogue(app, identities, keep=None):
    from computer_use import Computer
    from computer_use.session.results import display_read_results
    from computer_use.session.window_catalogue import native_window_identity

    # Bound the table to the new list and the user's previous selection.
    # Browsing and dismissing another list must never retarget that selection.
    previous = identities.get(keep) if isinstance(keep, str) else None
    identities.clear()
    if previous:
        identities[keep] = previous

    with display_read_results(lambda _: None), Computer(allow_global_input=False) as computer:
        if not app:
            apps = {a.display_name for a in computer.list_apps() if a.is_running and a.display_name}
            return sorted(apps), {}
        result = computer.list_windows(app_name=app)
        if result.stop_reasons:
            raise RuntimeError("Incomplete window catalogue")
        counts = Counter(w.title for w in result.windows)
        keys = {}
        for window in result.windows:
            title = window.title
            if not title or not title.strip() or counts[title] != 1:
                continue
            identity = native_window_identity(window)
            if identity:
                key = uuid4().hex
                keys[title] = key
                identities[key] = app, title, identity
        return list(keys), keys


def selection(event, identities):
    """Resolve only a choice issued to this panel, independent of later titles."""
    key = event.get("windowKey")
    target = identities.get(key) if isinstance(key, str) else None
    if target and target[:2] == (event.get("app"), event.get("window")):
        return target[2]
    return None


def options(request, *, profile=None):
    argv = []
    kind = request["kind"]
    if kind == "text" and request["text"].strip():
        argv.append("--task=" + request["text"])
    elif kind == "voice":
        argv.extend(["--audio", "-"])
    else:
        raise ValueError("Missing task")
    app, window = request.get("app"), request.get("window")
    if bool(app) != bool(window):
        raise ValueError("Missing target")
    if app:
        argv.extend(["--app=" + app, "--window=" + window])
    if request.get("execute") is True:
        argv.extend(["--mode", "execute"])
        if request.get("globalInput") is True:
            argv.append("--allow-global-input")
    args = realtime.parse_args(argv, profile=profile)
    args.panel = True
    args.auto_window = request.get("autoWindow") is True and not app and args.mode == "execute"
    if args.auto_window:
        args.front_app = request.get("frontApp") or ""
        args.front_title = request.get("frontTitle") or ""
        args.front_pid = request.get("frontPid")
        args.front_window = request.get("frontWindow")
        if "frontPid" in request or "frontWindow" in request:
            for value in (args.front_pid, args.front_window):
                if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                    raise ValueError("Invalid foreground window identity")
        args.front_failure = request.get("frontFailure") or ""
    return args


def failure(error):
    # Neither raw SDK exceptions nor provider diagnostics belong in the panel.
    if isinstance(error, ProfileError):
        return str(error)
    if isinstance(error, ServiceError):
        return error.message
    status = transport_status(error)
    if status:
        return f"实时服务连接失败（{status}）。"
    if isinstance(error, ImportError):
        if error.name == "python_socks" or "python-socks" in str(error):
            return "当前连接使用 SOCKS 代理，缺少 python-socks。请更新 realtime 组件后重启悬浮窗。"
        if error.name == "websockets":
            return "缺少 websockets，请安装 realtime 组件后重启悬浮窗。"
        if error.name in {"openjiuwen", "mcp"}:
            return "缺少桌面工具依赖，请安装 agent 组件后重启悬浮窗。"
        return "组件加载失败，请检查当前 Python 环境中的依赖和版本。"
    if isinstance(error, (OSError, TimeoutError)):
        return "连接中断或超时，请检查网络及服务。"
    if isinstance(error, ValueError) and str(error) == "No audio received":
        return "没有收到音频，请检查麦克风。"
    if isinstance(error, RuntimeError) and str(error) == "The selected window did not provide a screenshot":
        return "未能采集共享窗口画面，请确认窗口仍可见并检查屏幕录制权限。"
    if any(s in str(error).lower() for s in ("window", "screen recording", "accessibility")):
        return "无法继续读取窗口，请检查权限、标题和窗口大小，并重新选择。"
    return "实时会话异常结束。"


class _VoiceInput:
    """Single panel utterance. EOF and cancellation must never wait for a free audio slot."""

    def __init__(self):
        self._reader = asyncio.StreamReader()
        self._size = 0
        self.uploading = False

    def append(self, encoded):
        try:
            pcm = base64.b64decode(encoded, validate=True)
        except (TypeError, ValueError):
            pcm = b""
        if not pcm or len(pcm) % 2:
            return "语音数据无效，录音已停止。"
        # Limit the entire utterance by PCM duration regardless of pre-roll and FIFO fragmentation.
        if self._size + len(pcm) > MAX_UTTERANCE_BYTES:
            return "单句语音过长，录音已停止。请分句重试。"
        self._size += len(pcm)
        self._reader.feed_data(pcm)
        return None

    def finish(self):
        self._reader.feed_eof()

    async def chunks(self):
        # Keep the same 100 ms write size as the CLI while draining any buffered pre-roll.
        while True:
            pcm = await self._reader.read(3200)
            if not pcm:
                return
            self.uploading = True
            yield pcm
            self.uploading = False
            # WebSocket sends may complete synchronously. Let the panel reader process stop.
            await asyncio.sleep(0)


class Stream:
    """One active turn. Wait for cancellation and cleanup before accepting the next request."""

    def __init__(self, send, *, profile=None):
        self.send = send
        self.profile = profile
        self.config_error = ""
        self.job = None
        self.token = None
        self.identities = {}
        self._voice = None
        self.metrics = None
        self.speech = None

    @classmethod
    def prepare(cls, send, path, *, entry=None):
        # Resolve once per mode entry. Never redirect a live task if the file changes.
        bridge = cls(send)
        try:
            from websockets.asyncio.client import connect  # noqa: F401

            bridge.profile = profile_from_settings(entry) if entry is not None else load_profile(path)
            bridge.profile.session()  # Constructor validation only. No microphone, desktop or socket.
        except (ImportError, ProfileError) as error:
            bridge.config_error = failure(error)
        return bridge

    @property
    def configuration(self):
        return {
            "profile": self.profile.label if self.profile else "",
            "configError": self.config_error,
            "canActEarly": bool(self.profile and self.profile.supports_incremental),
        }

    @property
    def busy(self):
        return self.job is not None and not self.job.done()

    def _finish(self, kind, **fields):
        self._voice = None
        self.speech = None
        self._report(kind, calls=len(self.metrics.actions), frames=self.metrics.frames, **fields)

    def _report(self, kind, **values):
        if kind in {"done", "result", "error", "cancelled"}:
            if self.metrics.failure_detail and values.get("outcome") not in {"completed", "answered"}:
                values["detail"] = self.metrics.failure_detail
            if self.metrics.vision_mode != "off":
                values["visionState"] = self.metrics.vision_state
                if self.metrics.vision_state == "unavailable":
                    values["visionError"] = self.metrics.last_vision_error
        self.send(dict(type=kind, id=self.token, **values))

    async def _run(self, request, voice):
        try:
            args = options(request, profile=self.profile)
            args.speech = self.speech
            if args.app:
                args.selected_identity = selection(request, self.identities)
                if not args.selected_identity:
                    raise ValueError("Select the original window again")
            final = await realtime.run_turn(
                args,
                self.metrics,
                audio_chunks=voice.chunks() if voice is not None else None,
                on_text=lambda text: self._report("text", text=text),
                on_status=self._report,
            )
        except realtime.UserStopped:
            self._finish("cancelled")
        except Exception as error:  # noqa: BLE001 - sanitize the failure at the UI boundary
            message = failure(error)
            if isinstance(error, TimeoutError) and voice is not None and voice.uploading:
                message = "语音输入传输超时，录音已停止。请检查网络及服务。"
            if self.metrics.diagnostic_id:
                message += f" 诊断号 {self.metrics.diagnostic_id}。"
            self._finish("error", text=message)
        else:
            if self.metrics.outcome:
                self._finish("done", outcome=self.metrics.outcome, text=final, corrections=self.metrics.corrections)
            else:
                self._finish("done")

    async def _cancel(self, message=None):
        if not self.job.cancelling():
            self.job.cancel()
        with suppress(asyncio.CancelledError):
            await self.job
        if self.job.cancelled():
            if message:
                self._finish("error", text=message)
            else:
                self._finish("cancelled")

    async def receive(self, event):
        action = event["action"]
        if action == "start":
            if self.busy:
                self.send({"type": "error", "id": event["id"], "text": "请等待上一项任务结束。"})
                return
            self.token = event["id"]
            self.metrics = RealtimeMetrics()
            self.metrics.on_vision = self._report
            self.speech = PendingSpeech(
                self.metrics,
                self._report,
                monitoring=event.get("continuous") is True,
            )
            self._voice = _VoiceInput() if event["kind"] == "voice" else None
            self.job = asyncio.create_task(self._run(event, self._voice))
        elif action == "list" and not self.busy:
            app = event.get("app", "")
            try:
                items, keys = await asyncio.to_thread(catalogue, app, self.identities, event.get("windowKey"))
            except Exception:  # noqa: BLE001 - avoid exposing local window names in errors
                self.send({"type": "list", "app": app, "items": [], "text": "读取失败，请检查桌面驱动和辅助功能权限。"})
            else:
                self.send({"type": "list", "app": app, "items": items, "windowKeys": keys})
        elif self.busy and event.get("id") == self.token:
            if action == "cancel":
                await self._cancel()
            elif action in ("monitor_on", "end_listening"):
                try:
                    self.speech.monitor(action == "monitor_on")
                except asyncio.QueueFull:
                    await self._cancel("音频发送积压，已停止任务。")
            elif action.startswith("speech_"):
                try:
                    self.speech.receive(event)
                except asyncio.QueueFull:
                    await self._cancel("音频发送积压，已停止任务。")
            elif self._voice is not None and action == "finish":
                self._voice.finish()
                self._voice = None
            elif self._voice is not None and action == "audio":
                error = self._voice.append(event.get("pcm"))
                if error:
                    await self._cancel(error)
                else:
                    # A burst of already buffered panel messages must not starve the uploader.
                    await asyncio.sleep(0)

    async def close(self):
        if self.busy:
            await self._cancel()
