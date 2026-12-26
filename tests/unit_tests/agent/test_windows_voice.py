# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Replay utterances through the Windows voice endpoint without a microphone."""

import hashlib
import math
from array import array

from computer_use_agent.voice.capture import _Resampler, to_mono
from computer_use_agent.voice.console import Console
from computer_use_agent.voice.endpoint import FRAME, RATE, Endpoint
from computer_use_agent.voice.model import VAD_SHA256, _installed, ensure_file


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


def test_wasapi_frames_become_16k_mono():
    stereo = array("h", [3000, 1000, -3000, -1000, 6000, 2000])
    mono = to_mono(stereo.tobytes(), 2)
    assert list(mono) == [2000, -2000, 4000]
    resampled = _Resampler(48_000).push(array("h", [300, 600, 900, 0, 0, 0]))
    samples = array("h")
    samples.frombytes(resampled)
    assert list(samples) == [600, 0]


def test_published_silero_digest_is_pinned():
    assert VAD_SHA256 == "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"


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


def test_console_routes_ordinary_and_realtime_phrases():
    sent = []
    ordinary = Console(sent.append, mode="normal")
    ordinary.receive({"type": "status", "id": "3", "busy": True, "text": "正在处理"})
    ordinary.submit_text("打开计算器")
    assert sent[-1]["type"] == "speech" and sent[-1]["id"] == "3"

    sent.clear()
    live = Console(sent.append, mode="realtime")
    live._realtime_start()
    live._realtime_audio(b"\x00\x01" * FRAME)
    assert sent[0]["action"] == "start" and sent[0]["kind"] == "voice" and sent[0]["continuous"] is True
    assert sent[1]["action"] == "audio"
    live.receive({"type": "result", "text": "已完成"})
    live._realtime_start()
    assert sent[-1]["action"] == "speech_start"
