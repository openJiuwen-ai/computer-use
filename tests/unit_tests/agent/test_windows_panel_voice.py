# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Windows panel voice frames stay on the same contract as the macOS helper."""

import asyncio
import base64
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from computer_use_agent.cli import desktop_build
from computer_use_agent.voice import native
from computer_use_agent.voice.native import PanelVoice


def test_windows_panel_launch_uses_the_local_voice_helper(monkeypatch):
    monkeypatch.setattr(desktop_build.sys, "platform", "win32")
    monkeypatch.setattr(desktop_build.sys, "executable", "python-voice")
    monkeypatch.setattr(desktop_build, "_prepare", lambda: (Path("app"), Path("electron")))
    assert desktop_build.desktop_command()[-2:] == ["--native", "python-voice"]


def test_realtime_worker_does_not_open_the_mic_for_ordinary_dictation():
    voice = PanelVoice(lambda frame: None)
    asyncio.run(voice.receive({"action": "listen", "capture": "ordinary", "realtime": False}))
    assert voice._listen_task is None


def test_panel_listen_shows_download_progress_before_capture():
    sent = []
    gate = asyncio.Event()

    started = asyncio.Event()

    async def prepare(progress):
        progress("人声检测模型", 1, 2)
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
            prepare=prepare,
        )
        task = asyncio.create_task(voice.listen("one", False))
        await started.wait()
        assert {"type": "prepare", "capture": "one", "text": "正在下载人声检测模型 50%"} in sent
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
            prepare=prepare,
        )
        task = asyncio.create_task(voice.listen("one", False))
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
            prepare=prepare,
        )
        await voice.receive({"action": "listen", "capture": "one", "realtime": True, "activeTask": False})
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
            prepare=prepare,
        )
        await voice.listen("one", False)
        await voice.stop()
        assert all(frame["type"] != "failure" for frame in sent)

    asyncio.run(scenario())


def test_panel_voice_helper_answers_while_stdin_stays_open():
    if sys.platform != "win32":
        return
    # Keep the helper on the real stdin pipe, but do not download models or open the microphone.
    script = (
        "from computer_use_agent.voice import native\n"
        "native.prepare_voice_models = lambda report, *, dictation=True: None\n"
        "native.main()\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-u", "-X", "utf8", "-c", script],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
    )
    lines = []

    def reader():
        for raw in proc.stdout:
            lines.append(raw.decode("utf-8", "replace"))

    threading.Thread(target=reader, daemon=True).start()
    try:
        proc.stdin.write(json.dumps({"action": "permissions"}).encode() + b"\n")
        proc.stdin.flush()
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if any('"type": "permissions"' in line or '"type":"permissions"' in line for line in lines):
                break
            if proc.poll() is not None:
                break
            time.sleep(0.1)
        frames = [json.loads(line) for line in lines if line.strip()]
        assert any(frame.get("type") == "permissions" for frame in frames), "".join(lines)
        assert proc.poll() is None
    finally:
        proc.kill()
        proc.wait(timeout=5)


def test_preload_native_speech_survives_native_library_load_errors(monkeypatch):
    if sys.platform != "win32":
        return
    import builtins

    real_import = builtins.__import__

    def fail_sounddevice(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "sounddevice":
            raise OSError("PortAudio library not found")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fail_sounddevice)
    native.preload_native_speech()


def test_permissions_treat_native_library_load_errors_as_unavailable(monkeypatch):
    import builtins

    sent = []
    real_import = builtins.__import__

    def fail_native(name, globals=None, locals=None, fromlist=(), level=0):
        if name in {"sounddevice", "sherpa_onnx"}:
            raise OSError("DLL load failed")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fail_native)
    PanelVoice(sent.append).permissions()
    assert sent == [{"type": "permissions", "microphone": False, "speech": False}]


def test_voice_helper_preloads_speech_modules_without_dunder_import():
    source = Path(native.__file__).read_text(encoding="utf-8")
    assert "__import__" not in source
    if sys.platform != "win32":
        return
    native.preload_native_speech()
    assert "numpy" in sys.modules
    assert "sherpa_onnx" in sys.modules
    assert "sounddevice" in sys.modules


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


def test_windows_realtime_prepares_only_speech_detection(monkeypatch):
    requested = []
    monkeypatch.setattr(native, "prepare_voice_models", lambda report, *, dictation=True: requested.append(dictation))
    asyncio.run(PanelVoice(lambda frame: None)._prepare())
    assert requested == [False]
