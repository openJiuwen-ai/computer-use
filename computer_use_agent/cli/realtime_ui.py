# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Launch the macOS panel. Only this process connects to the model or runs desktop tools."""

import asyncio
import base64
import json
import os
from collections import Counter
from contextlib import suppress

from ..realtime.control import VoiceControl
from ..realtime.metrics import RealtimeMetrics
from . import realtime


def catalogue(app):
    from computer_use import Computer
    from computer_use.session.results import display_read_results

    with display_read_results(lambda _: None), Computer(allow_global_input=False) as computer:
        if not app:
            return sorted({a.display_name for a in computer.list_apps() if a.is_running and a.display_name})
        result = computer.list_windows(app_name=app)
        if result.stop_reasons:
            raise RuntimeError("Incomplete window catalogue")
        counts = Counter(w.title for w in result.windows)
        return [name for name, n in counts.items() if name and name.strip() and n == 1]


def options(request):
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
    return realtime.parse_args(argv)


def failure(error):
    # Neither raw SDK exceptions nor provider diagnostics belong in the panel.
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
    if any(s in str(error).lower() for s in ("window", "screen recording", "accessibility")):
        return "无法继续读取窗口，请检查权限、标题和窗口大小，并重新选择。"
    if isinstance(error, ValueError) and "DASHSCOPE_" in str(error):
        return "请检查百炼 API Key 和业务空间 ID。"
    return "会话未完成，请检查百炼配置、网络和本机权限。"


class Panel:
    """One active turn. Wait for cancellation and cleanup before accepting the next request."""

    def __init__(self, send):
        self.send = send
        self.job = None
        self.token = None
        self.queue = None
        self.metrics = None
        self.control = None

    def _finish(self, kind, **fields):
        self.queue = None
        self.send(dict(type=kind, id=self.token, calls=len(self.metrics.actions), frames=self.metrics.frames, **fields))

    @staticmethod
    async def _audio(queue):
        while True:
            pcm = await queue.get()
            if pcm is None:
                return
            yield pcm

    async def _run(self, request, queue):
        def report(kind, **values):
            if kind not in ("speech", "text"):
                self.control.stage = kind
            self.send(dict(type=kind, id=self.token, **values))

        try:
            args = options(request)

            def connect(**kwargs):
                return realtime.open_session(args, **kwargs)

            self.control = args.voice_control = VoiceControl(connect, self.metrics, report)
            try:
                final = await realtime.run_turn(
                    args,
                    self.metrics,
                    audio_chunks=self._audio(queue) if queue is not None else None,
                    on_text=lambda text: report("text", text=text),
                    on_status=report,
                )
            finally:
                await args.voice_control.close()
                self.control = None
        except asyncio.CancelledError:
            if not args.voice_control.stopping:
                raise
            self._finish("cancelled", text="已按语音要求停止。")
        except realtime.UserStopped:
            self._finish("cancelled")
        except Exception as error:  # noqa: BLE001 - sanitize the failure at the UI boundary
            self._finish("error", text=failure(error))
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
        busy = self.job is not None and not self.job.done()
        if action == "start":
            if busy:
                self.send({"type": "error", "id": event["id"], "text": "请等待上一项任务结束。"})
                return
            self.token = event["id"]
            self.metrics = RealtimeMetrics()
            self.queue = asyncio.Queue(60) if event["kind"] == "voice" else None
            self.job = asyncio.create_task(self._run(event, self.queue))
        elif action == "list" and not busy:
            app = event.get("app", "")
            try:
                items = await asyncio.to_thread(catalogue, app)
            except Exception:  # noqa: BLE001 - avoid exposing local window names in errors
                self.send({"type": "list", "app": app, "items": [], "text": "读取失败，请检查桌面驱动和辅助功能权限。"})
            else:
                self.send({"type": "list", "app": app, "items": items})
        elif busy and event.get("id") == self.token:
            if action == "cancel":
                await self._cancel()
            elif action.startswith("speech_") and self.control is not None:
                self.control.receive(event)
            elif self.queue is not None:
                if self.queue.full():
                    await self._cancel("音频传输积压，录音已停止。")
                elif action == "audio":
                    self.queue.put_nowait(base64.b64decode(event["pcm"], validate=True))
                elif action == "finish":
                    self.queue.put_nowait(None)
                    self.queue = None

    async def close(self):
        if self.job is not None and not self.job.done():
            await self._cancel()


async def serve(reader, write):
    """Use the same private panel pipes and Launch Services bundle as local dictation."""

    def send(event):
        write(json.dumps(event, ensure_ascii=False).encode() + b"\n")

    bridge = Panel(send)
    configured = all(os.environ.get(k, "").strip() for k in ("DASHSCOPE_WORKSPACE_ID", "DASHSCOPE_API_KEY"))
    send({"type": "config", "configured": configured})
    try:
        async for line in reader:
            if not line.endswith(b"\n"):
                break
            event = json.loads(line)
            if configured and isinstance(event, dict) and "action" in event:
                await bridge.receive(event)
    finally:
        await bridge.close()
