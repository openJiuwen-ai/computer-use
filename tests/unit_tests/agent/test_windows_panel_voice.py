# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Windows panel voice frames stay on the same contract as the macOS helper."""

import asyncio
import base64
import json
import os
import subprocess
import sys
from pathlib import Path

from computer_use_agent.cli import desktop_build
from computer_use_agent.voice import native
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


def test_mute_during_download_is_handled_before_listen_finishes():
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
        await voice.receive({"action": "listen", "capture": "one", "realtime": False, "activeTask": False})
        await asyncio.sleep(0)
        await voice.receive({"action": "mute", "capture": "one"})
        gate.set()
        if voice._listen_task is not None:
            await asyncio.gather(voice._listen_task, return_exceptions=True)
        assert opened == []
        assert all(frame["type"] != "ready" for frame in sent)

    asyncio.run(scenario())


def test_follow_up_deadline_expires_after_a_finished_phrase():
    voice = PanelVoice(lambda _frame: None)
    voice.onset = 1.0
    voice.deadline = 2.0
    voice.speaking = False
    assert voice._expired() is True


def test_realtime_panel_voice_sends_audio_only_after_speech_starts():
    sent = []
    voice = PanelVoice(sent.append)
    voice.capture = "live"
    voice.realtime = True
    pcm = b"\x01\x00" * 8
    asyncio.run(voice._events([("start", b""), ("audio", pcm), ("end", pcm)]))
    assert [frame["type"] for frame in sent] == ["start", "pcm", "finish"]
    assert base64.b64decode(sent[1]["pcm"]) == pcm


def test_stopping_the_mic_does_not_report_capture_failure():
    sent = []

    async def prepare(_progress):
        return None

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
        await voice.listen("one", False, False)
        await voice.stop()
        assert all(frame["type"] != "failure" for frame in sent)

    asyncio.run(scenario())


def test_voice_helper_frame_is_one_json_line(capsys):
    native.emit_frame({"type": "transcript", "text": "新建一个文件夹", "final": True})
    line = capsys.readouterr().out
    assert line.endswith("\n")
    assert json.loads(line) == {"type": "transcript", "text": "新建一个文件夹", "final": True}


def test_voice_helper_main_switches_stdio_to_utf8(monkeypatch):
    seen = []
    monkeypatch.setattr(native, "use_utf8_stdio", lambda: seen.append("utf8"))
    monkeypatch.setattr(native.asyncio, "run", lambda coro: coro.close())
    native.main()
    assert seen == ["utf8"]


def test_panel_voice_helper_writes_utf8_chinese_under_the_windows_panel_environment():
    env = {
        key: os.environ[key]
        for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA")
        if key in os.environ
    }
    script = (
        "import json, sys\n"
        "from computer_use_agent.voice.native import use_utf8_stdio\n"
        "use_utf8_stdio()\n"
        "sys.stdout.write(json.dumps({'text': '新建一个文件夹'}, ensure_ascii=False) + '\\n')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        check=True,
        capture_output=True,
        env=env,
        timeout=20,
    )
    assert "新建一个文件夹".encode() in result.stdout
    assert json.loads(result.stdout.decode("utf-8"))["text"] == "新建一个文件夹"


def test_windows_voice_port_starts_the_helper_with_utf8():
    source = Path(__file__).resolve().parents[3] / "computer_use_agent" / "cli" / "desktop" / "native.ts"
    text = source.read_text(encoding="utf-8")
    assert 'PYTHONUTF8: "1"' in text
    assert 'PYTHONIOENCODING: "utf-8"' in text
