# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Bind one panel conversation to one AsyncAgent, without importing the legacy Agent."""

import asyncio
import os
import re
import sys
import tempfile
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from computer_use_agent.async_agent.common import PROVIDERS, ModelTimeout, resolve_provider

from . import config
from .model_store import ModelStore
from .models import SelectionError
from .panel_input import SpeechInput
from .panel_session import _STOPPED, _UNCONFIRMED


def _double_escape(initial):
    down, last = initial, None

    def sample(pressed, now):
        nonlocal down, last
        if down == pressed:
            return False
        down = pressed
        if not pressed:
            return False
        double = last is not None and now - last <= 0.5
        last = None if double else now
        return double

    return sample


async def _watch_escape(stop):
    # Read only the physical Esc state, never consume the key or react to the SDK's private source.
    import ctypes

    key = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics").CGEventSourceKeyState
    key.argtypes = (ctypes.c_int32, ctypes.c_uint16)
    key.restype = ctypes.c_bool
    sample = _double_escape(key(1, 53))  # kCGEventSourceStateHIDSystemState, kVK_Escape
    loop = asyncio.get_running_loop()
    while True:
        await asyncio.sleep(0.01)
        if sample(key(1, 53), loop.time()):
            stop()
            return


def _diagnostic_root():
    return Path.home() / ".computer-use" / "diagnostics" / "async-agent"


def _export_conversation(folder):
    # Each finalized turn is already compressed. Never sweep in other conversations or partial writes.
    turns = [
        p
        for p in folder.glob("*/session.json.gz")
        if p.parent.name.isdecimal() and not p.parent.is_symlink() and not p.is_symlink() and p.is_file()
    ]
    if not turns:
        return None
    target = folder.parent / f"async-{folder.name}.zip"
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        pending = Path(tmp.name)
    try:
        with zipfile.ZipFile(pending, "w") as bundle:
            for turn in sorted(turns, key=lambda p: int(p.parent.name)):
                bundle.write(turn, turn.relative_to(folder))
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)
    return target


class AsyncModels(ModelStore):
    """Bind the desktop model editor to AsyncAgent's Chat Completions providers."""

    def __init__(self):
        super().__init__(config.config_path(), None, desktop=True)

    @staticmethod
    def connection(value):
        client = value.get("model_client_config") or {}
        if not isinstance(client, dict):
            raise SelectionError("请检查模型客户端配置。")
        base = value.get("api_base", client.get("api_base"))
        try:
            spec = resolve_provider("custom", base_url=base, model=value.get("model"))
        except ValueError as error:
            raise SelectionError(str(error)) from None
        key = "" if client.get("auth_mode") == "none" else value.get("api_key", client.get("api_key", ""))
        printable_ascii = isinstance(key, str) and key.isascii() and key.isprintable()
        if not printable_ascii or " " in key:
            raise SelectionError("请检查 API Key。")
        # A preset can read its own environment variable. Keep explicitly keyless connections anonymous.
        for preset in PROVIDERS.values():
            if key and spec.endpoint == preset.endpoint and spec.model == preset.model:
                return preset, key
        return spec, key

    @asynccontextmanager
    async def open(self, send, *, value, diagnostics=False):
        spec, key = self.connection(value)
        options = {"base_url": spec.endpoint, "model": spec.model} if spec.name == "custom" else {}
        session = AsyncSession(send, spec.name, key, diagnostics=diagnostics, **options)
        try:
            yield session
        finally:
            await session.close()


class AsyncSession:
    """A running turn accepts supplements. A message after its final decision starts the next turn."""

    scope_hint = "桌面助手 · 全局键鼠开启"

    def __init__(self, publish, provider, key, *, base_url=None, model=None, diagnostics=False):
        self.publish = publish
        self.conversation = uuid4().hex
        self.revision = 0
        self.inputs = SpeechInput()
        self.pending = []
        self.worker = None
        self.closed = self.stopping = False
        self.missing_ax = False
        self.diagnostics = diagnostics
        self.agent = None
        if key or base_url:
            from computer_use_agent.async_agent import AsyncAgent

            self.agent = AsyncAgent(
                scope="desktop",
                observation="hybrid",
                provider=provider,
                api_key=key,
                base_url=base_url,
                model=model,
                log_dir=_diagnostic_root() if diagnostics else None,
                on_event=self.event,
            )

    async def diagnostic_action(self, action):
        if self.busy:
            return self.publish({"type": "diagnostics", "text": "请在任务结束后查看日志。"})
        try:
            if action == "open_diagnostics":
                root = _diagnostic_root()
                if root.is_dir():
                    return self.publish({"type": "diagnostics", "folder": str(root)})
            elif self.diagnostics and self.agent:
                path = await asyncio.to_thread(_export_conversation, self.agent.log_path)
                if path:
                    return self.publish({"type": "diagnostics", "file": str(path)})
            self.publish({"type": "diagnostics", "text": "暂无已保存的诊断日志。"})
        except OSError:
            self.publish({"type": "diagnostics", "text": "无法访问诊断日志，请检查磁盘空间和目录权限。"})

    @property
    def busy(self):
        return bool(self.worker and not self.worker.done())

    def status(self, text, outcome=""):
        if not self.closed:
            self.publish(
                {
                    "type": "status",
                    "id": str(self.revision),
                    "busy": not outcome,
                    "step": not outcome,
                    "text": text,
                    "outcome": outcome,
                    "missingAX": self.missing_ax,
                }
            )

    def event(self, kind, **data):
        if kind == "diagnostic_error":
            self.publish(
                {"type": "diagnostics", "incomplete": True, "text": "本轮日志未完整保存，请检查磁盘空间和目录权限。"}
            )
            return
        if self.stopping or data.get("actor") in {"supervisor", "summary"}:
            return
        if kind == "observation_error" and data.get("code") == "missing_ax":
            self.missing_ax = True
            self.status("本次观察仅有截图…")
        elif kind == "request":
            self.status("等待模型响应…")
        elif kind == "model_progress":
            self.status("深入思考…" if data["phase"] == "reasoning" else "正在生成回复…")
        elif kind == "fact":
            self.status(str(data.get("text", ""))[:160])
        elif kind == "submitted":
            # Never repeat the contents of a paste or typed text in the always-on-top step indicator.
            verb = str(data.get("request", "")).partition(" ")[0][:32]
            self.status("正在执行 " + verb)
        elif kind == "receipt" and data.get("status") == "error":
            self.status("操作未确认，正在核对…")

    def _stop(self):
        self.pending.clear()
        self.inputs = SpeechInput()
        self.stopping = True
        if self.agent:
            self.agent.stop()
        if not self.busy:
            self.status(_STOPPED, "stopped")

    def submit(self, text):
        self.revision += 1
        if text is None:
            self._stop()
            return
        self._append(text)

    async def receive(self, event):
        # Dictation drafts can change before the final utterance.
        if event.get("type") != "speech" or event.get("event") != "final":
            return
        start = event.get("start") is True
        if event.get("id") != str(self.revision + int(start)) or not self.inputs.receive(event):
            return
        if start:
            self.revision += 1
        self._append(event["text"].strip())

    def _append(self, text):
        if self.agent is None:
            self.status("请先配置模型密钥。", "blocked")
            return
        if self.busy and self.agent.accepting and not self.stopping:
            self.agent.send(text)
            self.status("已收到补充，继续执行…")
            return
        self.pending.append(text)
        if not self.busy:
            self.worker = asyncio.create_task(self._consume())

    async def _consume(self):
        if self.stopping and not self.pending:
            self.status(_STOPPED, "stopped")
        while self.pending and not self.closed:
            self.stopping = False
            self.missing_ax = False
            goal = "\n".join(self.pending)
            self.pending.clear()
            self.status("正在查看桌面…")
            shortcut = None
            if sys.platform == "darwin" and os.getenv("COMPUTER_USE_MACOS_PASSIVE_WINDOW"):
                shortcut = asyncio.create_task(_watch_escape(self._stop))
            try:
                result = await self.agent.run(goal)
                answer, outcome = result.get("answer"), "answered"
                if result.get("status") == "stopped":
                    answer, outcome = _STOPPED, "stopped"
            except ModelTimeout as exc:
                reason = {
                    "headers": "连接模型服务超时。",
                    "first_output": "模型服务已连接，等待首次输出超时。",
                    "stream": "模型输出中断，等待后续内容超时。",
                }[str(exc)]
                answer, outcome = reason + "本次请求未执行操作，可稍后继续。", "error"
            except Exception as exc:  # noqa: BLE001 - only a numeric status may cross the UI boundary
                http = re.match(r"HTTP ([1-5]\d{2})\b", str(exc))
                summary = f"模型服务返回 HTTP {http[1]}。" if http else "请检查网络和桌面权限。"
                if http and http[1] in {"401", "403"}:
                    summary += "请在「更多操作 → 模型」中检查 API Key。"
                answer, outcome = summary + _UNCONFIRMED, "error"
            finally:
                if shortcut:
                    shortcut.cancel()
                    await asyncio.gather(shortcut, return_exceptions=True)
            if not self.pending:
                self.status(answer or _UNCONFIRMED, outcome if answer else "unverified")

    async def close(self):
        self.closed = True
        self.pending.clear()
        if self.agent:
            self.agent.stop()
            if self.worker:
                await self.worker
            await self.agent.aclose()
