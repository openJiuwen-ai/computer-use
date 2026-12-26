# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Run explicitly with pytest in a graphical session. Opens two windows without using voice or an external model."""

import asyncio
import json
import runpy
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from computer_use_agent.cli import live


@pytest.mark.parametrize("dev", [False, True])
def test_electron_panel(dev, tmp_path, monkeypatch):
    """Drive the installed window through the normal Agent, tool, cancellation and session paths."""
    fixture = runpy.run_path(str(Path(__file__).parents[1] / "unit_tests/agent/conftest.py"))
    server = fixture["ModelServer"](
        [fixture["tool_call"]("print(42)"), fixture["answer"]("四十二"), fixture["answer"]("延迟回执")]
    )
    report = tmp_path / "window.json"
    command, build = live.desktop_command, live.build

    def window(**options):
        executable, root, *flags = command(**options)
        return [executable, str(Path(__file__).with_suffix(".cjs").resolve()), root, str(report), *flags]

    def delay(delta):
        if delta.get("content") == "延迟回执":
            time.sleep(2)

    server.on_delta = delay
    monkeypatch.setattr(live, "desktop_command", window)
    monkeypatch.setattr(live, "build", lambda settings, *, workspace: build(settings, workspace=tmp_path))
    monkeypatch.setattr(
        live, "_driver_permissions", lambda guide: {"input": True, "screenCapture": True, "accessibility": True}
    )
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
        assert result.get("stop") and result.get("newSession"), result
        assert len(server.requests) == 3
    finally:
        server.close()
