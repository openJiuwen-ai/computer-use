"""Python and reset tools scoped to the desktop child. Preserve the SDK result and images."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from openjiuwen.core.foundation.tool import Tool, ToolCard
from openjiuwen.core.foundation.tool.mcp.base import McpToolResult, extract_mcp_tool_result_content
from openjiuwen.core.foundation.tool.schema import ToolOutput
from openjiuwen.harness.tools.cua.user_activity import build_default_user_activity_probe

from .preferences import require_enabled
from .runtime import desktop_lane
from .sdk import sdk_module

EXECUTE = "cua_repl"
RESET = "computer_use_reset"

# This host embeds the SDK directly and has no MCP resource browser.
_COMPILE_HINT = """Use published methods on computer.app(stable_app_id) with the user's inputs.
Find published methods by app name or stable ID.
    from computer_use.compile import ExperienceLibrary
    print(ExperienceLibrary().mentioned(app_name))
To save or revise a procedure on request, call computer.document("compile") and follow the guide in cua_repl.
"""


def convert_result(result, name=EXECUTE) -> ToolOutput:
    extracted = extract_mcp_tool_result_content(result, include_image_content=True, tool_name=name)
    data = dict(extracted.data) if isinstance(extracted, McpToolResult) else {"content": extracted}
    data["mcp_meta"] = result.meta or {}
    if result.structuredContent is not None:
        data["structured_content"] = result.structuredContent
    # Preserve SDK error/effect text, without replaying or replacing its output.
    error = "\n".join(part.text for part in result.content if part.type == "text") if result.isError else None
    return ToolOutput(success=not bool(result.isError), data=data, error=error)


def _valid_title(title):
    return isinstance(title, str) and 0 < len(title) <= 200 and bool(title.strip())


def _card(owner, name, *, compile_enabled=True):
    guide = sdk_module("computer_use_mcp.instructions")
    if name == RESET:
        return ToolCard(
            id=f"{owner}.{name}",
            name=name,
            description=guide.RESET_DESCRIPTION,
            input_params={"type": "object", "properties": {}, "additionalProperties": False},
            parallel_safe=False,
            stateless=False,
            idempotent=True,
        )
    return ToolCard(
        id=f"{owner}.{name}",
        name=name,
        description=guide.DESCRIPTION.replace(guide.EXPERIENCE_HINT, _COMPILE_HINT if compile_enabled else ""),
        input_params={
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 1, "maxLength": 200, "description": guide.TITLE_DESCRIPTION},
                "code": {"type": "string", "minLength": 1, "maxLength": 65536, "description": guide.CODE_DESCRIPTION},
            },
            "required": ["code"],
            "additionalProperties": False,
        },
        parallel_safe=False,
        stateless=False,
        idempotent=False,
    )


class ResetTool(Tool):
    def __init__(self, runtime, owner):
        super().__init__(_card(owner, RESET))
        self.runtime = runtime

    async def invoke(self, inputs, **kwargs):
        if inputs != {}:
            return ToolOutput(success=False, data={}, error="computer_use_reset accepts no parameters.")
        async with desktop_lane().acquire():
            return convert_result(await self.runtime.reset(), RESET)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)


class CuaReplTool(Tool):
    def __init__(self, runtime, owner: str, *, pause_on_user_input=False):
        super().__init__(_card(owner, EXECUTE, compile_enabled=runtime.compile_enabled))
        self.runtime = runtime
        self.probe = build_default_user_activity_probe() if pause_on_user_input else None
        self.last_input = (0, 0)

    async def invoke(self, inputs: Any, **kwargs):
        if not isinstance(inputs, dict) or set(inputs).difference({"code", "title"}):
            return self._error("cua_repl expects code and an optional title. No code was executed.")
        code, title = inputs.get("code"), inputs.get("title", "")
        if not isinstance(code, str) or not code.strip() or len(code) > 65536:
            return self._error("Invalid code or title. No code was executed.")
        if "title" in inputs and not _valid_title(title):
            return self._error("Invalid code or title. No code was executed.")
        dispatched = False
        try:
            async with desktop_lane().acquire():
                await self.wait_for_idle()
                require_enabled()
                started = time.monotonic()
                try:
                    dispatched = True
                    result = convert_result(await self.runtime.execute(code, title))
                finally:
                    self.last_input = (started - 1.5, time.monotonic() + 1.5)
        except asyncio.CancelledError:
            await asyncio.shield(self.runtime.close())
            raise
        except Exception as error:  # noqa: BLE001 - propagate SDK dispatch uncertainty at the host boundary.
            if not dispatched:
                return self._error(str(error))
            result = self._error(
                str(error) + " Earlier actions may have executed; observe before continuing. No automatic retry."
            )
        return result

    async def wait_for_idle(self):
        if self.probe is None:
            return
        deadline, threshold = time.monotonic() + 60, 3
        while True:
            idle = self.probe.seconds_since_last_input()
            if idle is None or idle >= threshold or self.last_input[0] <= time.monotonic() - idle <= self.last_input[1]:
                return
            if time.monotonic() >= deadline:
                raise RuntimeError("User is still using the desktop. No REPL code was dispatched.")
            threshold = 5
            await asyncio.sleep(0.5)

    @staticmethod
    def _error(detail):
        return ToolOutput(success=False, data={"content": detail}, error=detail)

    async def stream(self, inputs, **kwargs):
        yield await self.invoke(inputs, **kwargs)
