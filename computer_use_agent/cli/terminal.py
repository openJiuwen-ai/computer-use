# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Normal operation titles, streamed replies and optional execution details."""

import json
import re
import time

from rich.console import Console

from ..outcome import effect_of

_CONTROL = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def plain(text):
    return _CONTROL.sub("", str(text))


def content_blocks(result):
    """Normalize a tool result's ``content`` to a list of blocks.

    MCP tools return ``[{type: text, text: ...}]``, but in-process tools such as
    ``route_task`` return a bare string.  Reading ``.get`` on that string raised
    inside the event emitter and every result line lost its text.
    """
    content = result.get("content", [])
    if isinstance(content, str):
        return [{"type": "text", "text": content}] if content else []
    if isinstance(content, list):
        return [block for block in content if isinstance(block, dict)]
    return []


def content_text(result):
    return "\n".join(block.get("text", "") for block in content_blocks(result) if block.get("type") == "text")


class Terminal:
    def __init__(self, *, debug=False, console=None):
        self.debug = debug
        self.console = console or Console(highlight=False, markup=False)
        self.started = 0
        self.streaming = False

    def _flush(self):
        """Push one line out now: a killed run must still leave a readable tail."""
        try:
            self.console.file.flush()
        except Exception:  # noqa: BLE001 - a closed sink must not end the task
            pass

    def line(self, text="", *, style=None):
        self.finish()
        self.console.print(plain(text), style=style)
        self._flush()

    def finish(self):
        if self.streaming:
            self.console.print()
            self.streaming = False
        self._flush()

    def event(self, kind, data):
        if kind == "tool_call":
            self.started = time.monotonic()
            arguments = data["arguments"]
            title = arguments.get("title") or data["name"]
            if data["name"] == "browser_action":
                title = f"浏览器 · {arguments.get('kind', '')}"
            self.line(f"● {title}", style="cyan")
            if self.debug:
                self.line(json.dumps(arguments, ensure_ascii=False, indent=2), style="dim")
        elif kind == "tool_result":
            result = data["result"]
            failed = result.get("isError", False) or result.get("success") is False
            text = content_text(result)
            uncertain = failed and effect_of(text) == "unconfirmed"
            label = "执行返回未确认" if uncertain else ("执行返回错误" if failed else "执行返回")
            if data.get("name") == "browser_action":
                label = result.get("status", label)
            self.line(
                f"  {label} · {time.monotonic() - self.started:.1f}s",
                style="yellow" if uncertain else ("red" if failed else "dim"),
            )
            if self.debug or failed:
                if "route" in result:
                    self.line(json.dumps(result["route"], ensure_ascii=False, indent=2), style="dim")
                else:
                    for block in content_blocks(result):
                        if block.get("type") == "text":
                            self.line(block["text"], style="dim")
                        elif block.get("type") == "image":
                            self.line("[截图已交付模型并保存到运行记录]", style="dim")
        elif kind in ("tool_error", "tool_cancelled"):
            self.line(data.get("error", "操作已取消；之前的输入可能已发送。"), style="yellow")
        elif kind == "desktop_check":
            self.line("正在检查桌面后端…", style="dim")
        elif kind == "desktop_check_failed":
            self.line(f"应用目录诊断失败，Agent 继续运行。{data['error']}", style="yellow")
        elif kind == "desktop_paused":
            self.line("检测到桌面正在使用，暂停派发。", style="yellow")
        elif kind == "desktop_resumed":
            self.line("桌面已空闲，Agent 可以重新观察后继续。", style="dim")
        elif kind == "desktop_pause_unavailable":
            self.line("当前会话无法读取桌面活动，用户输入暂停未生效。", style="yellow")

    def chunk(self, chunk, *, already_streamed=False):
        kind = getattr(chunk, "type", "")
        payload = getattr(chunk, "payload", "")
        if isinstance(payload, dict):
            text = payload.get("content") or payload.get("output") or ""
        else:
            text = payload if isinstance(payload, str) else ""
        if kind == "llm_output" or kind == "answer" and not already_streamed:
            if text:
                self.console.print(plain(text), end="", soft_wrap=True)
                self.streaming = True
                self._flush()
            return bool(text)
        if kind == "llm_reasoning" and self.debug and text:
            self.console.print(plain(text), end="", style="dim", soft_wrap=True)
            self.streaming = True
            self._flush()
        return False
