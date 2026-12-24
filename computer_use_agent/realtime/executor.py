# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Dispatch completed realtime calls through the existing desktop toolkit."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from computer_use.protocol.primitives import nonempty, trim
from computer_use.protocol.schema import obj, string

from ..compact import compact_observation
from ..outcome import has_input_receipt, user_stopped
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


def _readback(data, metadata):
    """Only delivered SDK reads count. Keep the MCP envelope and range metadata local."""
    raw = data.get("mcp_result", {})
    blocks = raw.get("content", ())
    for index, start, end in metadata.get("readback", ()):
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


class DesktopExecutor:
    """One per realtime session. The caller owns the toolkit and its activity scope."""

    def __init__(
        self,
        toolkit: "ComputerUseToolkit",
        *,
        task: str | None = None,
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
        self._calls = 0
        self._check_target = check_target
        self._on_dispatch = on_dispatch
        self._seen: set[str] = set()
        self._lock = asyncio.Lock()
        self.readback = ()
        self.uncertain = False
        self.can_check_frame = False
        self.made_progress = False
        self._pending_effects = set()

    @property
    def dispatched(self):
        return self._calls > 0

    def start_follow_up(self):
        # A conversational follow-up can be answered even if the previous goal
        # needed tools. Keep dispatch IDs and possible effects for replay checks.
        self._calls = 0

    def new_goal(self):
        # The next completion must be backed by an observation for the updated task.
        self._task = None
        self.readback = ()
        self.can_check_frame = False

    def would_replay(self, call):
        code = call.arguments.get("code")
        return call.name == "computer_use" and isinstance(code, str) and code.strip() in self._pending_effects

    def _record(self, name, inputs, result):
        progress = result.data.get("execution_progress") or {}
        if user_stopped(result.data):
            raise UserStopped()
        self.readback = ()
        self.can_check_frame = False
        self.uncertain = False
        self.made_progress = False
        if name != "computer_use":
            return
        self.uncertain = progress.get("completion") == "unknown" or (progress.get("failure") or {}).get("effect") in (
            "possible",
            "partial",
        )
        if self.uncertain or progress.get("receipts"):
            self._pending_effects.add(inputs["code"].strip())
        if result.success and not self.uncertain and not progress.get("isError"):
            self.can_check_frame = True
            metadata = result.data.get("mcp_result", {}).get("_meta", {}).get("computer-use", {})
            self.readback = tuple(_readback(result.data, metadata))
            self.made_progress = bool(self.readback) or has_input_receipt(progress, metadata)
            if self.readback:
                self._pending_effects.clear()

    async def execute(self, call: FunctionCall) -> str:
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
            if self._check_target is not None and await self._check_target() is False:
                raise RuntimeError("Realtime desktop target changed")
            if self._on_dispatch is not None:
                self._on_dispatch()
            self._calls += 1
            call_number = self._calls
            result = await self._toolkit.call(call.name, inputs)
            self._record(call.name, inputs, result)

        # Images and the raw MCP envelope stay local. Preserve partial effects and diagnostics.
        image_count = len(result.data.get("multimodal", ()))
        payload = {"success": result.success, "content": _tool_text(result.data["content"], image_count)}
        if "execution_progress" in result.data:
            payload["execution_progress"] = result.data["execution_progress"]
        if result.error:
            payload["error"] = _tool_text(result.error, image_count)
        if self._task is not None:
            # A visual continuation adds a new input turn. Keep the original goal with the
            # receipt. The ordinal counts tool dispatches, not successful task steps.
            payload = {"tool_call_number": call_number, "result": payload, "task": self._task}
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
