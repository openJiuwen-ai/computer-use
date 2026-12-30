# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Replay utterances through the Windows voice endpoint without a microphone."""

import asyncio
import hashlib
import io
import math
import subprocess
import sys
import tarfile
from array import array

from computer_use_agent.cli.panel_input import SpeechInput
from computer_use_agent.voice.capture import MicrophoneError, _Resampler, microphone, to_mono
from computer_use_agent.voice.console import Console
from computer_use_agent.voice.endpoint import FRAME, RATE, Endpoint
from computer_use_agent.voice.model import (
    VAD_SHA256,
    _extract_archive,
    _installed,
    ensure_file,
    progress_text,
)
from computer_use_agent.voice.model import main as prepare_models


def pcm(seconds, amplitude=0, freq=220):
    samples = array("h")
    count = int(RATE * seconds)
    for index in range(count):
        value = 0 if amplitude == 0 else int(amplitude * math.sin(2 * math.pi * freq * index / RATE))
        samples.append(value)
    return samples.tobytes()


def kinds(events):
    return [kind for kind, _ in events]


def test_speech_detector_receives_waiting_as_keyword():
    seen = []

    def speech(_pcm, *, waiting):
        seen.append(waiting)
        return False

    endpoint = Endpoint(speech, auto=False)
    endpoint.feed(pcm(0.1))
    assert seen and seen[0] is True


def test_silence_does_not_start_an_utterance():
    endpoint = Endpoint(auto=False)
    assert endpoint.feed(pcm(1.0)) == []


def test_short_click_does_not_start_an_utterance():
    endpoint = Endpoint(auto=False)
    click = pcm(0.04, amplitude=20000)
    assert "start" not in kinds(endpoint.feed(pcm(0.4) + click + pcm(0.4)))


def test_speech_then_pause_emits_preroll_and_end():
    endpoint = Endpoint(auto=False)
    events = endpoint.feed(pcm(0.4) + pcm(0.5, amplitude=9000) + pcm(1.3))
    assert kinds(events)[0] == "start"
    assert "end" in kinds(events)
    audio = b"".join(chunk for kind, chunk in events if kind == "audio")
    ended = next(chunk for kind, chunk in events if kind == "end")
    assert ended == audio
    # Pre-roll keeps audio from before the onset, so the first syllable is not clipped.
    assert len(ended) > int(0.5 * RATE) * 2


def test_steady_noise_after_speech_ends_the_phrase():
    endpoint = Endpoint(auto=False)
    events = endpoint.feed(pcm(0.3) + pcm(0.5, amplitude=12000) + pcm(1.0, amplitude=1800))
    assert "end" in kinds(events)
    assert "start" not in kinds(endpoint.feed(pcm(0.6, amplitude=1800)))


def test_short_silence_waits_for_the_full_pause():
    endpoint = Endpoint(auto=False)
    events = endpoint.feed(pcm(0.3) + pcm(0.5, amplitude=9000) + pcm(0.9))
    assert "quiet" in kinds(events)
    assert "end" not in kinds(events)


def test_quiet_event_arrives_before_the_final_pause():
    endpoint = Endpoint(auto=False)
    events = endpoint.feed(pcm(0.2) + pcm(0.4, amplitude=9000) + pcm(0.3))
    assert "quiet" in kinds(events)
    assert "end" not in kinds(events)


def test_speech_after_a_short_pause_resumes_the_phrase():
    endpoint = Endpoint(auto=False)
    events = endpoint.feed(pcm(0.2) + pcm(0.4, amplitude=9000) + pcm(0.3) + pcm(0.3, amplitude=9000))
    assert "quiet" in kinds(events)
    assert "resume" in kinds(events)
    assert "end" not in kinds(events)


def test_wasapi_frames_become_16k_mono():
    stereo = array("h", [3000, 1000, -3000, -1000, 6000, 2000])
    mono = to_mono(stereo.tobytes(), 2)
    assert list(mono) == [2000, -2000, 4000]
    resampled = _Resampler(48_000).push(array("h", [300, 600, 900, 0, 0, 0]))
    samples = array("h")
    samples.frombytes(resampled)
    assert list(samples) == [600, 0]


def test_windows_speech_runtime_loads_beside_the_system_onnxruntime():
    if sys.platform != "win32":
        return
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sherpa_onnx; from computer_use_agent.voice.detect import load_speech; load_speech()",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_published_silero_digest_is_pinned():
    assert VAD_SHA256 == "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"


def test_download_progress_is_reported_for_a_missing_model(tmp_path, monkeypatch):
    path = tmp_path / "silero_vad.onnx"
    payload = b"fresh-vad"
    digest = hashlib.sha256(payload).hexdigest()
    seen = []

    class Response:
        def __init__(self):
            self.headers = {"Content-Length": str(len(payload))}

        def __enter__(self):
            self._data = payload
            return self

        def __exit__(self, *_args):
            return False

        def read(self, _size):
            data, self._data = self._data, b""
            return data

    monkeypatch.setattr("urllib.request.urlopen", lambda *_args, **_kwargs: Response())
    assert (
        ensure_file(
            path,
            "https://example.invalid/silero_vad.onnx",
            digest,
            lambda done, total: seen.append((done, total)),
        )
        == path
    )
    assert seen[0] == (0, len(payload))
    assert seen[-1] == (len(payload), len(payload))
    assert path.read_bytes() == payload


def test_progress_text_uses_percent_when_the_size_is_known():
    assert progress_text("听写模型", 114, 228) == "正在下载听写模型 50%"


def test_matching_cached_model_is_not_downloaded_again(tmp_path, monkeypatch):
    path = tmp_path / "silero_vad.onnx"
    path.write_bytes(b"cached-vad")
    digest = hashlib.sha256(b"cached-vad").hexdigest()

    def unexpected_download(*_args, **_kwargs):
        raise AssertionError("cached model should not be downloaded again")

    monkeypatch.setattr("urllib.request.urlopen", unexpected_download)
    assert ensure_file(path, "https://example.invalid/silero_vad.onnx", digest) == path


def test_truncated_model_is_not_treated_as_installed(tmp_path):
    (tmp_path / "model.int8.onnx").write_bytes(b"truncated")
    (tmp_path / "tokens.txt").write_text("<unk> 0\n", encoding="utf-8")
    assert not _installed(tmp_path)


def test_console_prints_streamed_answer_once(monkeypatch):
    lines = []
    monkeypatch.setattr("computer_use_agent.voice.console.report", lines.append)
    ordinary = Console(lambda _event: None, mode="normal")
    ordinary.receive({"type": "status", "busy": True, "text": "正在处理…"})
    ordinary.receive({"type": "status", "busy": True, "text": "画面已更新，正在核对…"})
    ordinary.receive({"type": "status", "busy": True, "text": "画面已更新，正在核对…"})
    ordinary.receive({"type": "status", "busy": True, "text": "文件已保存到桌面，格式为 Plain Text、UTF-"})
    ordinary.receive({"type": "status", "busy": True, "text": "文件已保存到桌面，格式为 Plain Text、UTF-8"})
    ordinary.receive({"type": "status", "busy": False, "text": "文件已保存到桌面，格式为 Plain Text、UTF-8。"})
    ordinary.receive({"type": "status", "busy": False, "text": "文件已保存到桌面，格式为 Plain Text、UTF-8。"})
    assert lines == [
        "正在处理…",
        "画面已更新，正在核对…",
        "文件已保存到桌面，格式为 Plain Text、UTF-8。",
    ]


def test_model_command_reports_download_progress(monkeypatch, capsys):
    def prepare(progress=None, **_kwargs):
        progress("听写模型", 1, 2)

    monkeypatch.setattr("computer_use_agent.voice.model.prepare_voice_models", prepare)
    monkeypatch.setattr("computer_use_agent.voice.model.voice_dir", lambda: "voice-cache")
    prepare_models()
    assert capsys.readouterr().out.splitlines() == [
        "正在准备 Windows 本机语音模型。",
        "正在下载听写模型 50%",
        "模型已就绪：voice-cache",
    ]


def test_idle_follow_up_stops_listening_after_the_window(monkeypatch):
    lines = []
    monkeypatch.setattr("computer_use_agent.voice.console.report", lines.append)
    monkeypatch.setattr("computer_use_agent.voice.console.time.monotonic", lambda: 10)
    console = Console(lambda _event: None, mode="normal")
    console.listening = True
    console.follow_until = 9
    console.expire_follow_up()
    assert console.listening is False
    assert lines == ["追问时间已过，已停止收音。按回车可再次开始。"]

    console.listening = True
    console.follow_until = 9
    console.busy = True
    console.expire_follow_up()
    assert console.listening is True


def test_console_routes_ordinary_and_realtime_phrases():
    sent = []
    ordinary = Console(sent.append, mode="normal")
    ordinary.receive({"type": "status", "id": "3", "busy": True, "text": "正在处理"})
    ordinary.submit_text("打开计算器")
    assert sent[-1]["type"] == "speech" and sent[-1]["id"] == "3"
    assert SpeechInput().receive(sent[-1]) is True

    sent.clear()
    live = Console(sent.append, mode="realtime")
    live._realtime_start()
    live._realtime_audio(b"\x00\x01" * FRAME)
    assert sent[0]["action"] == "start" and sent[0]["kind"] == "voice" and sent[0]["continuous"] is True
    assert sent[1]["action"] == "audio"
    live.receive({"type": "result", "text": "已完成"})
    live._realtime_start()
    assert sent[-1]["action"] == "speech_start"


def test_finished_task_does_not_keep_a_follow_up_utterance(monkeypatch):
    sent = []
    live = Console(sent.append, mode="realtime")
    live._realtime_start()
    live.receive({"type": "status", "id": live.token, "busy": True, "text": "正在处理"})
    live._realtime_start()
    assert live._follow is True
    live.receive({"type": "done", "id": live.token})
    sent.clear()
    live._realtime_audio(b"\x00\x01" * FRAME)
    asyncio.run(live._finish(b"\x00\x01" * FRAME))
    assert sent == []
    assert live._follow is False


def test_missing_input_device_raises_microphone_error(monkeypatch):
    class BrokenDevice:
        def query_hostapis(self):
            raise ValueError("no input device")

    monkeypatch.setitem(sys.modules, "sounddevice", BrokenDevice())

    async def first_chunk():
        await microphone().__anext__()

    try:
        asyncio.run(first_chunk())
    except MicrophoneError as error:
        assert "无法打开麦克风" in str(error)
    else:
        raise AssertionError("device query failure must become MicrophoneError")


def test_missing_portaudio_becomes_a_recoverable_microphone_error(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fail_sounddevice(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "sounddevice":
            raise OSError("PortAudio library not found")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fail_sounddevice)

    async def read():
        await microphone().__anext__()

    try:
        asyncio.run(read())
    except MicrophoneError as error:
        assert "麦克风" in str(error)
    else:
        raise AssertionError("PortAudio load failure must become MicrophoneError")


def test_archive_link_outside_the_voice_directory_is_rejected(tmp_path, voice_archive):
    archive = tmp_path / "model.tar.bz2"
    with voice_archive(archive) as bundle:
        payload = b"model"
        member = tarfile.TarInfo("model.int8.onnx")
        member.size = len(payload)
        bundle.addfile(member, io.BytesIO(payload))
        link = tarfile.TarInfo("escape")
        link.type = tarfile.SYMTYPE
        link.linkname = "../outside"
        bundle.addfile(link)
    try:
        _extract_archive(archive, tmp_path / "voice")
    except RuntimeError as error:
        assert "不安全路径" in str(error)
    else:
        raise AssertionError("archive link outside the voice directory must be rejected")
    assert not (tmp_path / "outside").exists()
