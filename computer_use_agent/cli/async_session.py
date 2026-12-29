# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Bind one panel conversation to one AsyncAgent, without importing the legacy Agent."""

import asyncio
import os
import re
import sys
import tempfile
import warnings
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import httpx

from computer_use_agent.async_agent.common import PROVIDERS, ModelTimeout, resolve_provider
from computer_use_agent.async_agent.history import DEFAULT_COMPACT_WAIT_TOKENS, valid_wait_tokens

from . import config
from .desktop_activity import Activity, DesktopInput, activity_root
from .models import ModelCatalog, SelectionError
from .panel_input import SpeechInput
from .panel_session import _STOPPED, _UNCONFIRMED


def _failure_message(exc, stage):
    """Only controlled descriptions and numeric HTTP codes reach the panel or default log."""
    if isinstance(exc, ModelTimeout):
        reason = {
            "headers": "连接模型服务超时。",
            "first_output": "模型服务已连接，等待首次输出超时。",
            "stream": "模型输出中断，等待后续内容超时。",
        }.get(str(exc), "模型请求超时。")
        return "timeout", reason + "本次请求未执行操作，可稍后继续。"
    http = re.match(r"HTTP ([1-5]\d{2})\b", str(exc))
    if http:
        if http[1] in ("401", "403"):
            return "provider", f"模型服务拒绝访问（HTTP {http[1]}），请检查密钥和模型权限。"
        if http[1] == "429":
            return "provider", "模型服务请求受限（HTTP 429），请稍后重试。"
        return "provider", f"模型服务返回 HTTP {http[1]}。"
    if isinstance(exc, httpx.TransportError):
        return "network", "模型网络请求中断，请检查连接后重试。"
    if stage == "model" and (isinstance(exc, ValueError) or str(exc).startswith("Incomplete response")):
        return "provider", "模型回复不完整或格式异常，请稍后重试。"
    code = getattr(exc, "code", None) or getattr(exc.__cause__, "code", None)
    if code == "permission_required":
        return "permission", "桌面访问权限不足，请检查系统授权。"
    if code in {"desktop_unavailable", "input_unavailable"}:
        return "device", "桌面不可用，请确认桌面会话已解锁且可操作。"
    if stage == "observe" and isinstance(exc, RuntimeError):
        return "device", "读取桌面失败，请检查窗口状态和运行日志。"
    return "internal", "桌面助手发生内部错误，请查看运行日志。"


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


def _export_conversation(folder, *, activity=False):
    # Each finalized turn is already compressed. Never sweep in other conversations or partial writes.
    turns = []
    for path in folder.glob("*.json" if activity else "*/session.json.gz"):
        number = path.stem if activity else path.parent.name
        if not number.isdecimal() or path.is_symlink() or path.parent.is_symlink():
            continue
        if path.is_file():
            turns.append(path)
    if not turns:
        return None
    target = folder.parent / f"async-{folder.name}.zip"
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        pending = Path(tmp.name)
    try:
        with zipfile.ZipFile(pending, "w") as bundle:
            for turn in sorted(turns, key=lambda p: int(p.stem if activity else p.parent.name)):
                bundle.write(turn, turn.relative_to(folder))
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)
    return target


class AsyncModels(ModelCatalog):
    """Keep credentials on the Python side of the panel connection."""

    def __init__(self):
        labels = {"deepseek": "DeepSeek", "bailian": "百炼"}
        entries = {
            name: {"model": spec.model, "label": f"{labels.get(name, name)} · {spec.model}"}
            for name, spec in PROVIDERS.items()
        }
        entries["custom"] = {"model": "", "label": "自定义 · OpenAI 兼容"}
        self._custom = {}
        self._keys = {name: os.getenv(spec.key_env, "").strip() for name, spec in PROVIDERS.items()}
        try:
            saved = config.desktop_settings()
        except (OSError, ValueError, TypeError, ImportError):
            saved = {}
        saved = saved if isinstance(saved, dict) else {}
        limit = saved.get("compact_wait_tokens", DEFAULT_COMPACT_WAIT_TOKENS)
        if not valid_wait_tokens(limit):
            warnings.warn(
                "Ignoring invalid async_agent.compact_wait_tokens, expected a positive integer.", stacklevel=2
            )
            limit = DEFAULT_COMPACT_WAIT_TOKENS
        self.compact_wait_tokens = limit
        connections = saved.get("models")
        if isinstance(connections, dict):
            for name, item in connections.items():
                if name not in entries or not isinstance(item, dict):
                    continue
                try:
                    self._configure(entries, name, item.get("api_key", ""), item.get("api_base"), item.get("model"))
                except SelectionError:
                    continue
        selected = saved.get("default_model")
        if not isinstance(selected, str) or selected not in entries or not self._ready(selected):
            selected = next((name for name in entries if self._ready(name)), "deepseek")
        super().__init__(entries, selected, {})

    def _ready(self, name):
        return bool(self._custom if name == "custom" else self._keys[name])

    def panel(self, selected):
        fields = super().panel(selected)
        for item in fields["models"]:
            item["ready"] = self._ready(item["id"])
        return dict(fields, asyncAgent=True, configured=self._ready(selected), globalInput=True)

    def configure(self, event):
        provider, key = event.get("modelId"), event.get("apiKey")
        return self._configure(self.entries, provider, key, event.get("baseUrl"), event.get("model"))

    def _configure(self, entries, provider, key, base_url, model):
        if not isinstance(provider, str) or provider not in entries:
            raise SelectionError("请选择已有的桌面模型。")
        missing = provider != "custom" and not key
        if not isinstance(key, str) or missing or len(key) > 4096:
            raise SelectionError("请输入有效的 API Key。")
        if not key.isascii() or not key.isprintable() or " " in key:
            raise SelectionError("请输入有效的 API Key。")
        if provider == "custom":
            try:
                spec = resolve_provider(provider, base_url=base_url, model=model)
            except ValueError as exc:
                raise SelectionError(str(exc)) from exc
            self._custom.update(base_url=spec.endpoint, model=spec.model)
            entries[provider].update(model=spec.model, label=f"自定义 · {spec.model}")
        self._keys[provider] = key
        return provider

    def remember(self, name, *, configured):
        # A switch must not copy a credential supplied by the environment.
        connection = None
        if configured:
            connection = {"api_key": self._keys[name]}
            if name == "custom":
                connection.update(api_base=self._custom["base_url"], model=self._custom["model"])
        try:
            config.save_desktop_model(name, connection)
        except (OSError, ValueError, TypeError, ImportError) as error:
            raise SelectionError("当前连接仅本次有效。无法保存模型，请检查本机配置文件及写入权限。") from error

    @asynccontextmanager
    async def open(self, send, key, *, diagnostics=False):
        connection = self._custom if key == "custom" else {}
        session = AsyncSession(
            send, key, self._keys.get(key), diagnostics=diagnostics,
            compact_wait_tokens=self.compact_wait_tokens, **connection,
        )
        try:
            yield session
        finally:
            await session.close()


class AsyncSession:
    """A running turn accepts supplements. A message after its final decision starts the next turn."""

    scope_hint = "桌面助手 · 全局键鼠开启"

    def __init__(
        self, publish, provider, key, *, base_url=None, model=None, diagnostics=False,
        compact_wait_tokens=DEFAULT_COMPACT_WAIT_TOKENS,
    ):
        self.publish = publish
        self.conversation = uuid4().hex
        self.revision = 0
        self.inputs = SpeechInput()
        self.pending = []
        self.worker = None
        self.closed = self.stopping = False
        self.missing_ax = False
        self.diagnostics = diagnostics
        self.activity = Activity(self.conversation, provider)
        self.input_owner = None
        if any(os.getenv(f"COMPUTER_USE_{platform}_PASSIVE_WINDOW") for platform in ("MACOS", "WINDOWS")):
            self.input_owner = DesktopInput(publish, self.activity)
        self.answer_for = None
        self.agent = None
        if key or base_url:
            from computer_use_agent.async_agent import AsyncAgent

            self.agent = AsyncAgent(
                scope="desktop",
                observation="hybrid",
                provider=provider,
                api_key=key,
                compact_wait_tokens=compact_wait_tokens,
                base_url=base_url,
                model=model,
                log_dir=_diagnostic_root() if diagnostics else None,
                on_event=self.event,
                **({"runtime_factory": self.input_owner.runtime} if self.input_owner else {}),
            )

    async def diagnostic_action(self, action):
        if self.busy:
            return self.publish({"type": "diagnostics", "text": "请在任务结束后查看日志。"})
        try:
            await self.activity.flush()
            if not self.diagnostics:
                if action == "open_diagnostics":
                    activity_root().mkdir(mode=0o700, parents=True, exist_ok=True)
                    return self.publish({"type": "diagnostics", "folder": str(activity_root())})
                if self.activity.folder.exists():
                    target = await asyncio.to_thread(_export_conversation, self.activity.folder, activity=True)
                    if target:
                        return self.publish({"type": "diagnostics", "file": str(target)})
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

    def status(self, text, outcome="", *, phase=""):
        if not self.closed:
            self.publish(
                {
                    "type": "status",
                    "id": str(self.revision),
                    "busy": not outcome,
                    "step": not outcome,
                    "text": text,
                    "phase": phase,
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
        if self.stopping or self.closed or data.get("actor") in {"supervisor", "summary"}:
            return
        self.activity.observe(self.agent, kind, data)
        if kind == "observation_error" and data.get("code") == "missing_ax":
            self.missing_ax = True
            self.status("观察中", phase="observing")
        elif kind == "request":
            self.answer_for = (self.revision, data.get("call"))
            if self.input_owner:
                self.input_owner.offer()
            self.status("等待响应", phase="waiting")
        elif kind == "model_progress" and data["phase"] == "reasoning":
            self.status("思考中", phase="thinking")
        elif kind == "answer_delta" and self.answer_for == (self.revision, data.get("call")):
            self.publish({"type": "answer_delta", "id": str(self.revision), "text": data["text"]})
        elif kind == "submitted":
            if (data.get("command") or {}).get("op") in ("list_apps", "list_windows"):
                self.status("观察中", phase="observing")
            else:
                if self.input_owner:
                    self.input_owner.acquire(data.get("call"))
                self.status("操作中", phase="acting")
        elif kind == "receipt":
            self.status("观察中", phase="observing")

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
        if event.get("type") == "desktop_input" and self.input_owner:
            self.input_owner.receive(event)
            return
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
            self.answer_for = None
            self.agent.send(text)
            self.status("已收到补充", phase="updated")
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
            self.activity.start()
            goal = "\n".join(self.pending)
            self.pending.clear()
            self.status("观察中", phase="observing")
            shortcut = None
            if sys.platform == "darwin" and os.getenv("COMPUTER_USE_MACOS_PASSIVE_WINDOW"):
                shortcut = asyncio.create_task(_watch_escape(self._stop))
            try:
                result = await self.agent.run(goal)
                answer, outcome = result.get("answer"), "answered"
                if result.get("status") == "stopped":
                    answer, outcome = _STOPPED, "stopped"
            except Exception as exc:  # noqa: BLE001 - keep private messages within the process
                category, answer = _failure_message(exc, self.activity.stage)
                self.activity.failed(exc, category, answer)
                if self.activity.current.get("op") or self.activity.inputs:
                    answer += "已派发的操作可能生效，请核对窗口。"
                outcome = "error"
            finally:
                if shortcut:
                    shortcut.cancel()
                    await asyncio.gather(shortcut, return_exceptions=True)
            self.activity.finish(self.revision, outcome, self.event)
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
        await self.activity.flush()
