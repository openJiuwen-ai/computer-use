# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Run explicitly with pytest in a graphical session, without using voice or an external model."""

import asyncio
import json
import runpy
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from computer_use_agent.cli import live


def test_panel_startup_and_host_disconnect():
    """A live host gets the renderer's first request. Closing its pipe then exits Electron cleanly."""

    async def exercise():
        async with live._panel_channel() as (reader, _):
            message = await asyncio.wait_for(anext(live._commands(reader), None), 10)
            assert message and message.get("action") == "check_permissions"

    asyncio.run(exercise())


@pytest.mark.parametrize("dev", [False, True])
def test_electron_panel(dev, tmp_path, monkeypatch):
    """Drive the installed window through the normal Agent, tool, cancellation and session paths."""
    fixture = runpy.run_path(str(Path(__file__).parents[1] / "unit_tests/agent/conftest.py"))
    server = fixture["ModelServer"](
        [
            fixture["tool_call"]("print(42)"),
            fixture["answer"]("四十二" if dev else "DONE"),
            fixture["answer"]("要打开哪个文件？" if dev else "ASK 要打开哪个文件？"),
            fixture["answer"]("延迟回执"),
        ]
    )
    report = tmp_path / "window.json"
    command, build = live.desktop_command, live.build

    def window(**options):
        executable, root, *flags = command(**options)
        # Replay voice events in the renderer. Native warmup can resize the
        # window or menu midway through a theme switch on a cold model cache.
        flags = [flag for flag in flags if flag in ("--dev", "--realtime")]
        return [executable, str(Path(__file__).with_suffix(".cjs").resolve()), root, str(report), *flags]

    def delay(delta):
        if delta.get("content") == "延迟回执":
            time.sleep(2)

    server.on_delta = delay
    monkeypatch.setattr(live, "desktop_command", window)
    monkeypatch.setattr(live, "build", lambda settings, *, workspace: build(settings, workspace=tmp_path))
    permissions = (
        {"ready": True, "desktopState": "available"}
        if sys.platform == "win32"
        else {"input": True, "screenCapture": True, "accessibility": True}
    )
    monkeypatch.setattr(live, "_driver_permissions", lambda guide: permissions)
    settings = {
        "api_key": "test-only",
        "api_base": server.api_base,
        "model": "test-model",
        "allow_global_input": False,
        "continuous_observation": False,
    }
    try:
        asyncio.run(asyncio.wait_for(live.launch(SimpleNamespace(text=None, dev=dev), settings), 60))
        result = json.loads(report.read_text(encoding="utf-8"))
        assert "error" not in result, result.get("error")
        assert result.get("stop") and result.get("newSession"), result
        assert len(server.requests) == 4
        if result["transparent"]:
            suffixes = [".png", "-folded.png"]
            if sys.platform in {"darwin", "win32"}:
                for theme in ("light", "dark"):
                    suffixes.extend([f"-{theme}.png", f"-{theme}-folded.png", f"-{theme}-dropdown.png"])
            for suffix in suffixes:
                with Image.open(str(report) + suffix) as snapshot:
                    alpha = snapshot.getchannel("A")
                    for x in (0, alpha.width - 1):
                        for y in (0, alpha.height - 1):
                            assert alpha.getpixel((x, y)) == 0, (suffix, x, y)
    finally:
        server.close()
