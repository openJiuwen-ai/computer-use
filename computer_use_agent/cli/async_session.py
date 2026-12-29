# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Bind one panel conversation to one AsyncAgent, without importing the legacy Agent."""

import asyncio
import os
import re
from contextlib import asynccontextmanager
from uuid import uuid4

from computer_use_agent.async_agent.common import PROVIDERS, resolve_provider

from .models import ModelCatalog, SelectionError
from .panel_input import SpeechInput
from .panel_session import _STOPPED, _UNCONFIRMED


class AsyncModels(ModelCatalog):
    """Keep connection details in the host process and publish only display names and readiness."""

    def __init__(self):
        labels = {"deepseek": "DeepSeek", "bailian": "百炼"}
        entries = {
            name: {"model": spec.model, "label": f"{labels.get(name, name)} · {spec.model}"}
            for name, spec in PROVIDERS.items()
        }
        entries["custom"] = {"model": "", "label": "自定义 · OpenAI 兼容"}
        self._custom = {}
        self._keys = {name: os.getenv(spec.key_env, "").strip() for name, spec in PROVIDERS.items()}
        super().__init__(entries, next((name for name, key in self._keys.items() if key), "deepseek"), {})

    def _ready(self, name):
        return bool(self._custom if name == "custom" else self._keys[name])

    def panel(self, selected):
        fields = super().panel(selected)
        for item in fields["models"]:
            item["ready"] = self._ready(item["id"])
        return dict(fields, asyncAgent=True, configured=self._ready(selected), globalInput=True)

    def configure(self, event):
        provider, key = event.get("modelId"), event.get("apiKey")
        if not isinstance(provider, str) or provider not in self.entries:
            raise SelectionError("请选择已有的桌面模型。")
        if (
            not isinstance(key, str)
            or (not key and provider != "custom")
            or len(key) > 4096
            or not key.isascii()
            or not key.isprintable()
            or " " in key
        ):
            raise SelectionError("请输入有效的 API Key。")
        if provider == "custom":
            try:
                spec = resolve_provider(provider, base_url=event.get("baseUrl"), model=event.get("model"))
            except ValueError as exc:
                raise SelectionError(str(exc)) from exc
            self._custom.update(base_url=spec.endpoint, model=spec.model)
            self.entries[provider].update(model=spec.model, label=f"自定义 · {spec.model}")
        self._keys[provider] = key
        return provider

    @asynccontextmanager
    async def open(self, send, key):
        connection = self._custom if key == "custom" else {}
        session = AsyncSession(send, key, self._keys.get(key), **connection)
        try:
            yield session
        finally:
            await session.close()


class AsyncSession:
    """A running turn accepts supplements. A message after its final decision starts the next turn."""

    scope_hint = "桌面助手 · 全局键鼠开启"

    def __init__(self, publish, provider, key, *, base_url=None, model=None):
        self.publish = publish
        self.conversation = uuid4().hex
        self.revision = 0
        self.inputs = SpeechInput()
        self.pending = []
        self.worker = None
        self.closed = self.stopping = False
        self.missing_ax = False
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
                on_event=self.event,
            )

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
        if self.stopping or data.get("actor") in {"supervisor", "summary"}:
            return
        if kind == "observation_error" and data.get("code") == "missing_ax":
            self.missing_ax = True
            self.status("本次观察仅有截图…")
        elif kind == "request":
            self.status("深入思考…" if data.get("actor") == "think" else "查看画面…")
        elif kind == "fact":
            self.status(str(data.get("text", ""))[:160])
        elif kind == "submitted":
            # Never repeat the contents of a paste or typed text in the always-on-top step indicator.
            verb = str(data.get("request", "")).partition(" ")[0][:32]
            self.status("正在执行 " + verb)
        elif kind == "receipt" and data.get("status") == "error":
            self.status("操作未确认，正在核对…")

    def submit(self, text):
        self.revision += 1
        if text is None:
            self.pending.clear()
            self.inputs = SpeechInput()
            self.stopping = True
            if self.agent:
                self.agent.stop()
            if not self.busy:
                self.status(_STOPPED, "stopped")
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
            try:
                result = await self.agent.run(goal)
                answer, outcome = result.get("answer"), "answered"
                if result.get("status") == "stopped":
                    answer, outcome = _STOPPED, "stopped"
            except Exception as exc:  # noqa: BLE001 - only a numeric status may cross the UI boundary
                http = re.match(r"HTTP ([1-5]\d{2})\b", str(exc))
                summary = f"模型服务返回 HTTP {http[1]}。" if http else "请检查网络和桌面权限。"
                if http and http[1] in {"401", "403"}:
                    summary += "请在「更多操作 → 模型」中检查 API Key。"
                answer, outcome = summary + _UNCONFIRMED, "error"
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
