# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Windows panel voice frames stay on the same contract as the macOS helper."""

import asyncio
import base64
from pathlib import Path

from computer_use_agent.cli import desktop_build
from computer_use_agent.voice.native import PanelVoice, usable


class Dictation:
    def __init__(self, text):
        self.text = text

    def transcribe(self, _pcm):
        return self.text


def test_windows_panel_launch_uses_the_local_voice_helper(monkeypatch):
    monkeypatch.setattr(desktop_build.sys, "platform", "win32")
    monkeypatch.setattr(desktop_build.sys, "executable", "python-voice")
    monkeypatch.setattr(desktop_build, "_prepare", lambda: (Path("app"), Path("electron")))
    assert desktop_build.desktop_command()[-2:] == ["--voice-host", "python-voice"]


def test_ordinary_panel_voice_sends_only_a_final_transcript():
    sent = []
    voice = PanelVoice(sent.append, dictation=Dictation("打开计算器"))
    voice.capture = "one"
    asyncio.run(voice._finish_phrase(b"\x00\x00"))
    assert sent == [{"type": "transcript", "capture": "one", "text": "打开计算器", "final": True}]


def test_punctuation_only_transcript_is_not_submitted():
    sent = []
    voice = PanelVoice(sent.append, dictation=Dictation("。"))
    voice.capture = "one"
    asyncio.run(voice._finish_phrase(b"\x00\x00"))
    assert sent[0]["type"] == "skipped"
    assert not usable("。")


def test_panel_listen_shows_download_progress_before_capture():
    sent = []
    gate = asyncio.Event()

    started = asyncio.Event()

    async def prepare(progress):
        progress("听写模型", 1, 2)
        started.set()
        await gate.wait()

    async def mic():
        yield b"\x00\x00"
        await asyncio.sleep(3600)

    async def scenario():
        voice = PanelVoice(
            sent.append,
            mic=mic,
            speech=lambda _pcm, waiting: False,
            dictation=Dictation("打开"),
            prepare=prepare,
        )
        task = asyncio.create_task(voice.listen("one", False, False))
        await started.wait()
        assert {"type": "prepare", "capture": "one", "text": "正在下载听写模型 50%"} in sent
        assert all(frame["type"] != "ready" for frame in sent)
        gate.set()
        await task
        assert any(frame["type"] == "ready" for frame in sent)
        await voice.stop()

    asyncio.run(scenario())


def test_closing_the_mic_during_download_does_not_start_capture():
    sent = []
    gate = asyncio.Event()
    opened = []

    async def prepare(_progress):
        await gate.wait()

    async def mic():
        opened.append(True)
        yield b"\x00\x00"

    async def scenario():
        voice = PanelVoice(
            sent.append,
            mic=mic,
            speech=lambda _pcm, waiting: False,
            dictation=Dictation("打开"),
            prepare=prepare,
        )
        task = asyncio.create_task(voice.listen("one", False, False))
        await asyncio.sleep(0)
        await voice.stop()
        gate.set()
        await task
        assert opened == []
        assert all(frame["type"] != "ready" for frame in sent)

    asyncio.run(scenario())


def test_realtime_panel_voice_sends_audio_only_after_speech_starts():
    sent = []
    voice = PanelVoice(sent.append)
    voice.capture = "live"
    voice.realtime = True
    pcm = b"\x01\x00" * 8
    asyncio.run(voice._events([("start", b""), ("audio", pcm), ("end", pcm)]))
    assert [frame["type"] for frame in sent] == ["start", "pcm", "finish"]
    assert base64.b64decode(sent[1]["pcm"]) == pcm
