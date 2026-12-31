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

from computer_use_agent.async_agent.common import PROVIDERS, ModelTimeout, ModelTruncated, resolve_provider
from computer_use_agent.async_agent.history import DEFAULT_COMPACT_WAIT_TOKENS, valid_wait_tokens
from computer_use_agent.turn_updates import turn_updates

from . import config
from .desktop_activity import Activity, DesktopInput, activity_root, clean_logs, export_activity, log_stats
from .model_store import ModelStore
from .models import SelectionError
from .panel_input import SpeechInput
from .panel_session import _STOPPED, _UNCONFIRMED

_SLOW_SECONDS = 3.0
_DEFAULT_REASONING = {"high": True, "fast": False}


async def manage_logs(send, op, folder=None):
    result = {"type": "log_result", "op": op, "success": True}
    try:
        if op in ("stats", "clean"):
            result["stats"] = await asyncio.to_thread(clean_logs if op == "clean" else log_stats)
        elif op == "open":
            root = activity_root()
            await asyncio.to_thread(root.mkdir, mode=0o700, parents=True, exist_ok=True)
            send({"type": "diagnostics", "folder": str(root)})
        elif op in ("export", "details"):
            path = folder and await asyncio.to_thread(export_activity, folder, detailed=op == "details")
            if path:
                send({"type": "diagnostics", "file": str(path)})
            else:
                result.update(success=False, text="暂无已保存的诊断日志。")
    except (OSError, ValueError, zipfile.BadZipFile):
        result.update(success=False, text="无法处理日志，请检查目录权限和可用空间。")
    send(result)


def _failure_message(exc, stage):
    """Only controlled descriptions and numeric HTTP codes reach the panel or default log."""
    if isinstance(exc, ModelTruncated):
        return "provider", "模型回复达到输出上限，本批操作未执行。可继续任务。"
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


def _export_conversation(folder):
    # Each finalized turn is already compressed. Never sweep in other conversations or partial writes.
    turns = []
    for path in folder.glob("*/session.json.gz"):
        number = path.parent.name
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
            for turn in sorted(turns, key=lambda p: int(p.parent.name)):
                bundle.write(turn, turn.relative_to(folder))
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)
    return target


class AsyncModels(ModelStore):
    """Bind the desktop model editor to AsyncAgent's provider adapters."""

    def __init__(self):
        super().__init__(config.config_path(), None, desktop=True)
        saved = self._preferences.get("reasoning", {})
        self.reasoning = _DEFAULT_REASONING.copy()
        if isinstance(saved, dict):
            for stage in self.reasoning:
                if isinstance(saved.get(stage), bool):
                    self.reasoning[stage] = saved[stage]
        limit = self._preferences.get("compact_wait_tokens", DEFAULT_COMPACT_WAIT_TOKENS)
        if not valid_wait_tokens(limit):
            warnings.warn(
                "Ignoring invalid async_agent.compact_wait_tokens, expected a positive integer.", stacklevel=2
            )
            limit = DEFAULT_COMPACT_WAIT_TOKENS
        self.compact_wait_tokens = limit

    def panel(self, selected):
        return dict(super().panel(selected), reasoning=self.reasoning.copy())

    def set_reasoning(self, stage, enabled):
        if not isinstance(stage, str) or stage not in self.reasoning or not isinstance(enabled, bool):
            raise SelectionError("请选择有效的推理设置。")
        values = {**self.reasoning, stage: enabled}
        document = self._snapshot_document()
        document.setdefault("async_agent", {})["reasoning"] = values
        self._replace(document)
        self._preferences["reasoning"] = self.reasoning = values

    @staticmethod
    def connection(value):
        client = value.get("model_client_config") or {}
        if not isinstance(client, dict):
            raise SelectionError("请检查模型客户端配置。")
        base = value.get("api_base", client.get("api_base"))
        try:
            spec = resolve_provider(
                "custom",
                base_url=base,
                model=value.get("model"),
                protocol=value.get("protocol", client.get("api_mode")),
            )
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
        session = AsyncSession(
            send, spec.name, key, diagnostics=diagnostics, compact_wait_tokens=self.compact_wait_tokens, **options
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
        self.activity = Activity(self.conversation, provider, secret=key)
        self.turn = self.event_cursor = 0
        self.timer = None
        self.upload_slow = False
        self.phase = ""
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
                archive_factory=self.activity.archive,
                **({"runtime_factory": self.input_owner.runtime} if self.input_owner else {}),
            )

    def set_reasoning(self, values):
        if self.agent:
            self.agent.set_reasoning(high=values["high"], fast=values["fast"])

    async def activity_logs(self, op):
        await self.activity.flush()
        await manage_logs(self.publish, op, self.activity.folder)

    def frontend_event(self, event):
        self.activity.frontend(event["kind"], **event["data"])

    def _cancel_timer(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None

    def _check_latency(self):
        # One timer per in-flight foreground call. No polling in the request/stream path.
        self.timer = None
        if self.stopping or self.closed or not self.answer_for:
            return
        trace = getattr(getattr(self.agent, "journal", None), "trace", None)
        calls = trace.log.get("calls", []) if isinstance(getattr(trace, "log", None), dict) else []
        index = self.answer_for[1]
        if not isinstance(index, int) or not 0 <= index < len(calls):
            return
        call = calls[index]
        if "end" in call:
            return
        if "last_delta" in call:
            if trace.now() - call["last_delta"] > 1000 * _SLOW_SECONDS and self.phase != "slowStream":
                self.status("输出较慢", phase="slowStream")
        else:
            phase = "slowModel" if "body_sent" in call or "headers" in call else "slowLink"
            if phase != self.phase:
                self.status("模型响应较慢" if phase == "slowModel" else "连接较慢", phase=phase)
        self.timer = asyncio.get_running_loop().call_later(_SLOW_SECONDS, self._check_latency)

    def _check_upload(self):
        log = self.activity.trace
        if not isinstance(log, dict):
            return
        events = log.get("events", ())
        for event in events[self.event_cursor:]:
            if event.get("kind") == "screen_upload":
                self.upload_slow = bool(event.get("error")) or event.get("ms", 0) > 1000 * _SLOW_SECONDS
        self.event_cursor = len(events)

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
                    target = await asyncio.to_thread(export_activity, self.activity.folder)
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
            self._check_upload()
            self.phase = phase
            self.activity.frontend("status", revision=self.revision, phase=phase, outcome=outcome)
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
                    "uploadSlow": self.upload_slow,
                }
            )

    def event(self, kind, **data):
        if kind == "diagnostic_error":
            self.publish(
                {"type": "diagnostics", "incomplete": True, "text": "本轮日志未完整保存，请检查磁盘空间和目录权限。"}
            )
            return
        self.activity.observe(self.agent, kind, data)
        if self.stopping or self.closed or data.get("actor") in {"supervisor", "summary"}:
            return
        if kind in ("request", "submitted", "receipt", "answer_delta"):
            self._cancel_timer()
        if kind == "observation_error" and data.get("code") == "missing_ax":
            self.missing_ax = True
            self.status("观察中", phase="observing")
        elif kind == "request":
            self.answer_for = (self.revision, data.get("call"))
            if self.input_owner:
                self.input_owner.offer()
            self.status("等待响应", phase="waiting")
            if self.busy:
                self.timer = asyncio.get_running_loop().call_later(_SLOW_SECONDS, self._check_latency)
        elif kind == "model_progress" and data["phase"] == "reasoning":
            self.status("思考中", phase="thinking")
        elif kind == "model_progress" and self.phase.startswith("slow"):
            self.status("生成回复中", phase="answering")
        elif kind == "answer_delta" and self.answer_for == (self.revision, data.get("call")):
            if self.inputs.blocked or self.inputs.unfinished:
                # Once the prefix was withheld, only the complete answer is usable.
                self.answer_for = None
                return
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
        self.inputs.release()
        self.inputs = SpeechInput()
        self._cancel_timer()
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
        if not self.busy:
            self.inputs = SpeechInput()
        elif self.inputs.unfinished or self.inputs.changed:
            self.inputs.append(text)
            self.answer_for = None
            self.status("已收到补充", phase="updated")
            return
        self._append(text)

    async def receive(self, event):
        if event.get("type") == "desktop_input" and self.input_owner:
            self.input_owner.receive(event)
            return
        if self.closed:
            return
        if event.get("type") == "speech_gate":
            if not self.busy or event.get("id") != str(self.revision):
                return
            capture = event.get("capture")
            if isinstance(capture, str) and capture:
                self.inputs.gate(capture, event.get("waiting") is True)
            return
        if event.get("type") != "speech":
            return
        start = event.get("start") is True
        if event.get("id") != str(self.revision + int(start)):
            return
        if start:
            inputs = SpeechInput.start(event)
            if inputs is None:
                return
            self.inputs = inputs
            self.revision += 1
        elif not self.revision or not self.inputs.receive(event):
            return
        # A correction replaces a phrase in the active snapshot. Sending its text as a
        # separate user message would leave both the old and new instructions active.
        if self.inputs.changed or self.inputs.held:
            self.answer_for = None
        if self.agent is None:
            self.inputs = SpeechInput()
            self.status("请先配置模型密钥。", "blocked")
        elif not self.busy and self.inputs.changed:
            self.worker = asyncio.create_task(self._consume())
        elif self.busy and self.inputs.changed:
            self.status("已收到补充", phase="updated")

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
        if self.stopping and not self.pending and not self.inputs.changed:
            self.status(_STOPPED, "stopped")
        while (self.pending or self.inputs.changed) and not self.closed:
            self.stopping = False
            await self.inputs.wait_ready()
            if self.stopping and (self.pending or self.inputs.changed):
                # A new task arrived before the stopped capture's wait unwound.
                continue
            if self.closed or self.stopping:
                self.status(_STOPPED, "stopped")
                return
            self.missing_ax = False
            self.turn += 1
            self.event_cursor = 0
            self.upload_slow = False
            self.activity.start(self.turn)
            goal = "\n".join(filter(None, [*self.pending, self.inputs.take()]))
            self.pending.clear()
            self.status("观察中", phase="observing")
            shortcut = None
            if sys.platform == "darwin" and os.getenv("COMPUTER_USE_MACOS_PASSIVE_WINDOW"):
                shortcut = asyncio.create_task(_watch_escape(self._stop))
            updates = turn_updates.set(self.inputs)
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
                turn_updates.reset(updates)
                if shortcut:
                    shortcut.cancel()
                    await asyncio.gather(shortcut, return_exceptions=True)
            self._cancel_timer()
            self.activity.finish(self.turn, outcome, self.event)
            if not self.pending and not self.inputs.changed:
                self.status(answer or _UNCONFIRMED, outcome if answer else "unverified")

    async def close(self):
        self._cancel_timer()
        self.closed = True
        self.pending.clear()
        self.inputs.release()
        if self.agent:
            self.agent.stop()
            if self.worker:
                await self.worker
            await self.agent.aclose()
        await self.activity.flush()
