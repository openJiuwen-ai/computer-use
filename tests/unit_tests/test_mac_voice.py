# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline macOS dictation uses the panel interpreter without Windows audio dependencies."""

import base64
import sys
import tomllib
from pathlib import Path

from computer_use_agent.cli import desktop_build


def test_mac_panel_uses_installed_python_for_zipformer(monkeypatch):
    monkeypatch.setattr(desktop_build, "_prepare", lambda: ("desktop", "electron"))
    monkeypatch.setattr(desktop_build, "panel_executable", lambda: Path("CUA.app/Contents/MacOS/CUA"))
    monkeypatch.setattr(sys, "platform", "darwin")
    assert desktop_build.desktop_command()[-4:] == ["--native", "CUA.app", "--voice-python", sys.executable]
    project = tomllib.loads((Path(__file__).parents[2] / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    live = project["optional-dependencies"]["live"]
    for package in ("sherpa-onnx", "numpy"):
        assert any(item.startswith(package) and "darwin" in item for item in live)
    assert not any(item.startswith(("sounddevice", "webrtcvad")) and "darwin" in item for item in live)


def test_mac_stream_uses_fresh_context_after_cancel_and_submits_final_once():
    from computer_use_agent.cli.mac_voice import recognize

    class FakeDecoder:
        def __init__(self):
            self.audio = b""

        def reset(self):
            self.audio = b""

        def feed(self, audio, *, final=False):
            self.audio += audio
            return self.audio.decode() if final else "打开"

    def chunk(key, text):
        return {"phrase": key, "pcm": base64.b64encode(text.encode()).decode()}

    messages = [
        chunk("a", "停止"),
        {"phrase": "a", "cancel": True},
        {"phrase": "a", "final": True},
        chunk("b", "打开"),
        chunk("b", "日历"),
        {"phrase": "b", "final": True},
        {"phrase": "b", "final": True},
    ]
    assert list(recognize(messages, FakeDecoder())) == [
        {"phrase": "a", "text": "打开", "final": False},
        {"phrase": "b", "text": "打开", "final": False},
        {"phrase": "b", "text": "打开", "final": False},
        {"phrase": "b", "text": "打开日历", "final": True},
    ]
