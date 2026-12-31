# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The window cannot override host input policy or choose a stale target."""

import asyncio
import json
import shutil
import sys

import pytest

from computer_use_agent.cli import live, realtime_ui


@pytest.mark.usefixtures("isolated_realtime")
def test_panel_policy_ignores_old_control_fields():
    event = {
        "kind": "text",
        "text": "检查",
        "execute": False,
        "autoWindow": False,
        "globalInput": True,
        "app": "old",
        "window": "old",
    }
    args = realtime_ui.options(event, allow_global_input=False)
    assert args.mode == "execute" and args.auto_window and not args.app and not args.allow_global_input
    assert realtime_ui.options(event, allow_global_input=True).allow_global_input


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_platform_grants_not_inferred_from_ready(platform, monkeypatch):
    from computer_use_native_tools import native

    monkeypatch.setattr(sys, "platform", platform)
    status = {"ready": True, "desktopState": "interactive", "input": False, "screenCapture": False, "other": "secret"}
    monkeypatch.setattr(native, "read_permissions", lambda **kw: status)
    fields = live._driver_permissions(False)
    assert fields["ready"] and "other" not in fields and not fields.get("input")


def test_closed_window_finishes_private_stdio_and_does_not_leak_keys(monkeypatch):
    captured = {}
    original = asyncio.create_subprocess_exec

    async def launch(*args, **kwargs):
        captured.update(kwargs["env"])
        return await original(sys.executable, "-c", "import sys; print(sys.stdin.readline().strip())", **kwargs)

    monkeypatch.setenv("API_KEY", "never forwarded")
    monkeypatch.setattr(live, "desktop_command", lambda **kw: ["electron", "."])
    monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)

    async def exercise():
        async with live._panel_channel(dev=True) as (reader, write):
            write(b'{"type":"hello"}\n')
            assert json.loads(await reader.readline()) == {"type": "hello"}
            assert await reader.read() == b""

    asyncio.run(asyncio.wait_for(exercise(), 5))
    assert "API_KEY" not in captured


def test_trace_pairs_calls_across_rounds_without_extra_model_input():
    from computer_use_agent.cli.panel_trace import Trace
    from computer_use_agent.realtime.session import FunctionCall

    frames = []
    trace = Trace(frames.append)
    trace.response(1, "原文", [FunctionCall(key, "read", {"key": key}) for key in ("first", "second")])
    trace.response(2, "回复", [])
    trace.receipt("second", "原始回执")
    trace.receipt("first", {"content": [{"type": "image", "data": "large"}, {"type": "text", "text": "1"}]})
    assert [f["round"] for f in frames] == [1, 1, 1, 2, 1, 1]
    assert [f["callId"] for f in frames[-2:]] == ["second", "first"]
    assert frames[-2]["text"] == "原始回执"
    assert "large" not in frames[-1]["text"]


def test_large_tool_receipt_uses_bounded_frames():
    frames = []
    content = "大回执\n😀" * 30000
    live._send(frames.append, "generation", {"id": "1", "type": "trace", "kind": "result", "text": content})
    assert max(map(len, frames)) <= 65536
    chunks = [json.loads(frame) for frame in frames]
    assert all(part["generation"] == "generation" and part["id"] == "1" for part in chunks)
    assert "".join(part["text"] for part in chunks) == content
    assert all(part.get("more") for part in chunks[:-1]) and not chunks[-1].get("more")


def test_x11_frontmost_only_and_wayland_no_fallback(monkeypatch, tmp_path):
    from computer_use_agent.cli import desktop_focus

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    active = "_NET_ACTIVE_WINDOW(WINDOW): window id # 0x84"
    info = 'WM_CLASS(STRING) = "editor", "Editor"\n_NET_WM_NAME(UTF8_STRING) = "报告"'
    output = iter([active, info, active, active, info, active + "1"])
    xprop = tmp_path / "xprop"

    def read(command, **kwargs):
        assert command[0] == str(xprop)
        return next(output)

    monkeypatch.setattr(shutil, "which", lambda name: str(tmp_path / name))
    monkeypatch.setattr(desktop_focus.subprocess, "check_output", read)
    assert desktop_focus.foreground() == ("Editor", "报告")
    assert desktop_focus.foreground() is None
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    assert desktop_focus.foreground() is None
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert desktop_focus.foreground() is None
