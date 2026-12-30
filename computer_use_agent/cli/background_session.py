# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Run the ordinary Agent in the desktop panel, retaining its own conversation and MCP session."""

import asyncio
import os
import sys

from .models import SelectionError
from .panel_input import SpeechInput
from .panel_session import _STOPPED, _UNCONFIRMED, Session


_EFFORT_KEYS = {"reasoning", "reasoning_effort", "thinking", "enable_thinking", "thinking_budget"}


def _request_options(value, spec, enabled):
    from computer_use_agent.async_agent.providers import desktop_reasoning

    # Keep sampling and other model settings, but never send conflicting thinking controls.
    options = dict(value.get("model_request_config") or {})
    extra = dict(options.get("extra_body") or {})
    for key in _EFFORT_KEYS:
        options.pop(key, None)
        extra.pop(key, None)
    for target in (options, extra):
        if isinstance(target.get("chat_template_kwargs"), dict):
            template = dict(target.pop("chat_template_kwargs"))
            template.pop("enable_thinking", None)
            if template:
                target["chat_template_kwargs"] = template
    # Explicit None suppresses the ordinary CLI's default disable flags.
    return dict(options, reasoning=None, extra_body={**extra, **desktop_reasoning(spec, enabled)})


def background_settings(value):
    from .async_session import AsyncModels

    spec, key = AsyncModels.connection(value)
    if spec.protocol not in ("chat_completions", "responses"):
        raise SelectionError("后台操作仅支持 Chat Completions 和 Responses 协议，请切换模型。")
    suffix = "/responses" if spec.protocol == "responses" else "/chat/completions"
    return dict(
        value,
        protocol=spec.protocol,
        api_base=spec.endpoint.removesuffix(suffix),
        api_key=key,
        provider="OpenAI",
        model=spec.model,
        model_request_config=_request_options(value, spec, True),
        model_client_config={} if key else {"auth_mode": "none"},
        allow_global_input=False,
        input_mode="default",
        browser=False,
        mcp=None,
        continuous_observation=True,
    )


class _FinalInputs(SpeechInput):
    """The desktop panel only sends confirmed speech. Consume each update once, in arrival order."""

    def append(self, text):
        self.typed = "\n".join(filter(None, (self.typed, text)))
        self.changed = True

    def receive(self, event):
        if event.get("event") != "final":
            return None
        accepted = super().receive(event)
        if accepted:
            phrase = self.phrases[event["capture"], event["utterance"]]
            self.append(phrase.describe(len(self.phrases)))
        return accepted

    def take(self):
        text, self.typed = self.typed, ""
        self.changed = self.confirmed = False
        return text


class BackgroundSession(Session):
    scope_hint = "后台操作 · 禁止全局键鼠"
    execution_mode = "background"
    input_type = _FinalInputs

    def __init__(self, agent, send, settings, trace, *, model=None):
        from .desktop_activity import BackgroundActivity, sdk_log_root

        super().__init__(agent, self.status, report=send, trace=trace, stream_text=False)
        self.activity = BackgroundActivity(
            self.conversation,
            settings.get("provider", "OpenAI"),
            secret=settings.get("api_key", ""),
            model=settings.get("model"),
            protocol=settings.get("protocol"),
        )
        self.model = model
        self.settings = settings
        self.turn = 0
        self.phase = "waiting"
        # Only this MCP subprocess receives the directory. No process-wide environment changes.
        agent.toolkit.connection.config.env["COMPUTER_USE_LOG_DIR"] = str(sdk_log_root() / self.conversation)

    def set_reasoning(self, values):
        from .async_session import AsyncModels

        spec, _ = AsyncModels.connection(self.settings)
        options = _request_options(self.settings, spec, values["high"])
        self.model.model_config.extra_body = options["extra_body"]

    def status(self, text, busy, step=False, *, phase=None):
        event = {"type": "status", "id": str(self.revision), "busy": busy, "text": text}
        if busy:
            event.update(step=True, phase=phase or self.phase)
        elif text == _STOPPED:
            event["outcome"] = "stopped"
        else:
            event["outcome"] = "unverified" if self.unconfirmed else "answered"
        self.report(event)

    def event(self, kind, data):
        self.phase = {"tool_call": "acting", "tool_result": "checking"}.get(kind, "observing")
        super().event(kind, data)

    def frontend_event(self, event):
        self.activity.frontend(event["kind"], **event["data"])

    def submit(self, text, *, inputs=None):
        if self.closed:
            return
        if text and self.busy and not (self.pending and self.pending[1] is None):
            # The original Agent consumes turn_updates at model boundaries. Preserve ordering
            # and the running tool producer, including when two submissions arrive in one read.
            self.revision += 1
            self.inputs.append(text)
            self._start_worker()
            self.status("已收到补充", True, phase="updated")
            return
        super().submit(text, inputs=inputs)

    def _stop_key(self):
        # The physical shortcut has no corresponding Bridge revision.
        if self.current and not self.current.done() and not self.current.cancelling():
            self.inputs.release()
            self.inputs = self.input_type()
            self.signal.set()
            self.current.cancel()

    def log_error(self, kind):
        if kind == "diagnostic_error" and not self.closed:
            self.report({"type": "diagnostics", "incomplete": True, "text": "本轮日志未完整保存。"})

    async def run(self, text, revision=None):
        from .async_session import _watch_escape

        self.turn += 1
        self.activity.start(self.turn, goal=text)
        shortcut = None
        if sys.platform == "darwin" and os.getenv("COMPUTER_USE_MACOS_PASSIVE_WINDOW"):
            shortcut = asyncio.create_task(_watch_escape(self._stop_key))
        outcome = "error"
        try:
            answer = await super().run(text, revision)
            if self.signal.is_set():
                return _STOPPED
            outcome = "unverified" if self.unconfirmed else "answered"
            return answer
        except Exception as error:
            self.activity.failed(error, "internal", _UNCONFIRMED)
            raise
        finally:
            self.phase = "waiting"
            if shortcut:
                shortcut.cancel()
                await asyncio.gather(shortcut, return_exceptions=True)
            self.activity.finish(self.turn, "stopped" if self.signal.is_set() else outcome, self.log_error)

    async def activity_logs(self, op):
        from .async_session import manage_logs

        await self.activity.flush()
        await manage_logs(self.report, op, self.activity.folder)

    async def diagnostic_action(self, action):
        await self.activity_logs("open" if action == "open_diagnostics" else "export")

    async def close(self):
        await super().close()
        await self.activity.flush()
