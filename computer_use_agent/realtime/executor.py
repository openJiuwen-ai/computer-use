# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Dispatch completed realtime calls through the existing desktop toolkit."""

import asyncio
import base64
import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from computer_use.protocol.primitives import nonempty, trim
from computer_use.protocol.schema import obj, string

from ..compact import compact_observation
from ..diagnosis import diagnose
from ..outcome import execution_facts, user_stopped
from .context import delivered_readback, excerpt
from .observation import ObservationBudget
from .report import DesktopReport
from .script_policy import RealtimeScriptPolicy
from .session import FunctionCall, ToolSpec

if TYPE_CHECKING:
    from ..toolkit import ComputerUseToolkit

# Match the MCP endpoint's strict fields, UTF-16 limits and title normalization.
_INPUTS = {
    "computer_use": obj({"code": string(nonblank=True, max=65536), "title": string(min=1, max=200).optional()}),
    "computer_use_reset": obj({}),
}


def _tool_text(text: str, image_count: int) -> str:
    """Correct openJiuwen's attachment notice only for images omitted by this bridge."""
    notice = f"{image_count} image(s) attached as multimodal input."
    if image_count and text.endswith(notice):
        return text.removesuffix(notice) + f"{image_count} image(s) omitted from this tool result."
    return text


class UserStopped(RuntimeError):
    """The user stopped the active MCP execution through the desktop banner."""


def _follow_metadata(result):
    """Keep verified fallback bytes private to the synchronous window callback."""
    raw = result.data.get("mcp_result") or {}
    if not result.success or raw.get("isError"):
        return {}
    meta = dict(raw.get("_meta", {}).get("computer-use", {}))
    meta.pop("fallbackPixels", None)
    mark = meta.get("observedImage")
    if not meta.get("observedWindow") or not isinstance(mark, dict):
        return meta
    blocks = raw.get("content", ())
    index = mark.get("index")
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(blocks):
        return meta
    block = blocks[index]
    if block.get("type") != "image" or block.get("mimeType") not in ("image/png", "image/jpeg"):
        return meta
    image = block.get("_meta", {}).get("computer-use", {})
    if not image.get("imageId") or image["imageId"] != mark.get("imageId") or image.get("superseded"):
        return meta
    try:
        pixels = base64.b64decode(block.get("data"), validate=True)
    except (TypeError, ValueError):
        return meta
    if pixels and hashlib.sha256(pixels).hexdigest() == mark.get("sha256"):
        meta["fallbackPixels"] = pixels
    return meta


def _readback(data):
    """Only delivered SDK reads count. Keep the MCP envelope and range metadata local."""
    raw = data.get("mcp_result", {})
    blocks = raw.get("content", ())
    for index, start, end in raw.get("_meta", {}).get("computer-use", {}).get("readback", ()):
        original = blocks[index]["text"]
        text = original[start:end]
        # A compact tree represents the entire SDK block. Never widen a partial read to its neighbours.
        display = data.get("display_blocks")
        if display is not None and start == 0 and end == len(original):
            text = display[index]["text"]
            if text != original and text != compact_observation(original):
                continue
        if text and text in data["content"]:
            yield text


@dataclass(frozen=True)
class ToolReply:
    """Two deliveries for one call. Only the compact JSON string goes to the provider."""

    success: bool
    content: str
    local: dict

    @classmethod
    def skipped(cls, content, progress=None):
        local = {"script_dispatched": False}
        if progress:
            local["execution_progress"] = progress
        return cls(False, content, local)

    @classmethod
    def returned(cls, result, content):
        data = result.data
        local = {k: data[k] for k in ("execution_progress", "script_dispatched") if k in data}
        raw = data.get("mcp_result") or {}
        meta = (raw.get("_meta") or {}).get("computer-use") or {}
        if "execution_progress" not in local and meta.get("progress"):
            local["execution_progress"] = meta["progress"]
        retained = {key: meta[key] for key in ("receipts", "failure") if key in meta}
        if retained:
            local["mcp_result"] = {"_meta": {"computer-use": retained}}
        return cls(result.success, content, local)


class DesktopExecutor:
    """One per realtime session. The caller owns the toolkit and its activity scope."""

    def __init__(
        self,
        toolkit: "ComputerUseToolkit",
        *,
        task: str | None = None,
        goal_hint: str | None = None,
        visual: bool = False,
        shared_app: str | None = None,
        follow_window=None,
        window_title: str | None = None,
        metrics=None,
        on_dispatch: Callable[[], None] | None = None,
        check_target: Callable[[], Awaitable[bool | None]] | None = None,
    ):
        self.tools: tuple[ToolSpec, ...] = tuple(
            ToolSpec(name=tool.card.name, description=tool.card.description, parameters=tool.card.input_params)
            for tool in toolkit.tools
            if tool.card.name in _INPUTS
        )
        self._toolkit = toolkit
        self._task = task
        self._goal_hint = goal_hint or task or ""
        self._budget = ObservationBudget(visual, shared_app, window_title)
        self._follow_window = follow_window
        self._window_title = window_title
        self._metrics = metrics
        self.report = DesktopReport(metrics)
        self._calls = 0
        self._check_target = check_target
        self._on_dispatch = on_dispatch
        self._seen: set[str] = set()
        self._lock = asyncio.Lock()
        self.readback = ()
        self.uncertain = False
        self.can_check_frame = False
        self._pending_effects = set()
        self._early_effects = set()
        self.recovery = RealtimeScriptPolicy()

    @property
    def dispatched(self):
        return self._calls > 0

    def start_follow_up(self):
        # A conversational follow-up can be answered even if the previous goal
        # needed tools. Keep dispatch IDs and possible effects for replay checks.
        self._calls = 0
        self._early_effects.clear()
        self.recovery = RealtimeScriptPolicy()
        self.report.clear()

    def new_goal(self, *, extend=False):
        # The next completion must be backed by an observation for the updated task.
        self._task = None
        if not extend:
            self._goal_hint = ""
        self.readback = ()
        self.can_check_frame = False
        self.recovery = RealtimeScriptPolicy()
        self.report.clear()

    def would_replay(self, call):
        code = call.arguments.get("code")
        return (
            call.name == "computer_use"
            and isinstance(code, str)
            and (code.strip() in self._pending_effects or code.strip() in self._early_effects)
        )

    def _record(self, name, inputs, result, facts, *, early, content):
        self.readback = ()
        self.can_check_frame = False
        self.uncertain = False
        if name != "computer_use":
            return
        self.uncertain = facts.uncertain
        if self.uncertain or facts.has_input:
            self._pending_effects.add(inputs["code"].strip())
            # A write followed by a read in one script is still a write. A later
            # sentence boundary must not turn the same script into a fresh action.
            if early:
                self._early_effects.add(inputs["code"].strip())
        if result.success and not self.uncertain and not facts.progress.get("isError"):
            self.can_check_frame = True
            self.readback = tuple(_readback(result.data))
            if content != result.data["content"]:
                self.readback = tuple(delivered_readback(self.readback, content))
            if self.readback:
                self._pending_effects.clear()

    async def execute(self, call: FunctionCall, *, before_dispatch=None, early=False, focus="") -> ToolReply:
        nonempty(call.call_id, "call_id")
        if call.call_id in self._seen:
            raise ValueError("duplicate desktop tool call ID")
        if not any(tool.name == call.name for tool in self.tools):
            raise ValueError("Unknown realtime desktop tool")
        arguments = call.arguments
        if isinstance(arguments, dict) and isinstance(arguments.get("title"), str):
            arguments = {**arguments, "title": trim(arguments["title"])}
        inputs = _INPUTS[call.name].parse(arguments)

        # Reserve before any await. Cancellation or a lost reply cannot rule out dispatch.
        self._seen.add(call.call_id)
        async with self._lock:
            # Until the MCP boundary confirms dispatch, a cancelled or failed
            # target check has no new desktop effect to report.
            self.report.skipped()
            # Validate every script here, including mixed batches, before any
            # target check, budget charge, status notification or MCP call.
            refusal = self.recovery.refusal(call)
            if refusal:
                self.report.rejected(self.recovery.refusal_kind(call), 0)
                return ToolReply.skipped(json.dumps({"success": False, "dispatched": False, "error": refusal}))
            if self._check_target is not None and await self._check_target() is False:
                raise RuntimeError("Realtime desktop target changed")

            def record_dispatch():
                if before_dispatch is not None and not before_dispatch():
                    return False
                if self._on_dispatch is not None:
                    self._on_dispatch()
                self._calls += 1
                self.report.dispatched()
                return True

            result = await self._toolkit.call(call.name, inputs, before_dispatch=record_dispatch)
            facts = execution_facts(result.data)
            if user_stopped(result.data):
                self.report.stopped(facts)
                raise UserStopped
            if facts.not_sent:
                self.report.skipped()
                refusal = {"success": False, "dispatched": False, "error": result.data["content"]}
                return ToolReply.skipped(json.dumps(refusal), facts.progress)
            call_number = self._calls
            image_count = len(result.data.get("multimodal", ()))
            source = _tool_text(result.data["content"], image_count)
            covered = None
            if self._follow_window:
                covered = self._follow_window(_follow_metadata(result), reset=call.name == "computer_use_reset")
            hint = " ".join((inputs.get("title", "")[:80], focus[-88:], self._goal_hint[:86]))
            budget = self._budget.limit(
                source,
                self._metrics.last_input_tokens if self._metrics else None,
                reset=call.name == "computer_use_reset",
                failed=not result.success,
                covered=covered,
            )
            content = excerpt(source, hint, budget=budget, window_title=self._window_title)
            self._record(call.name, inputs, result, facts, early=early, content=content)
            code = inputs.get("code", "")
            diagnosis = diagnose(code, facts, result.data.get("mcp_result") or {})
            self.report.returned(facts, result.success, diagnosis.kind, self.readback)
            advice = self.recovery.observe(code, diagnosis)

        # Images and the raw MCP envelope stay local. Preserve partial effects and diagnostics.
        payload = {"success": result.success, "content": content}
        if advice:
            payload["recovery"] = advice
        if "execution_progress" in result.data:
            payload["execution_progress"] = result.data["execution_progress"]
        if result.error:
            error = _tool_text(result.error, image_count)
            payload["error"] = "See content" if error == source and content != source else excerpt(error, hint)
        if self._task is not None:
            # A visual continuation adds a new input turn. Keep the original goal with the
            # receipt. The ordinal counts tool dispatches, not successful task steps.
            payload = {"tool_call_number": call_number, "result": payload, "task": self._task}
        output = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        if self._metrics is not None:
            self._metrics.tool_context(source, content, output)
        return ToolReply.returned(result, output)
