# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline macOS dictation uses shared VAD and native microphone capture."""

import base64
import io
import json
import math
import struct
import sys
import tomllib
from pathlib import Path
from unittest.mock import Mock

from computer_use_agent.cli import desktop_build


def test_mac_panel_uses_installed_python_for_sensevoice(monkeypatch):
    monkeypatch.setattr(desktop_build, "_prepare", lambda: ("desktop", "electron"))
    monkeypatch.setattr(desktop_build, "panel_executable", lambda: Path("CUA.app/Contents/MacOS/CUA"))
    monkeypatch.setattr(sys, "platform", "darwin")
    assert desktop_build.desktop_command()[-4:] == ["--native", "CUA.app", "--voice-python", sys.executable]
    project = tomllib.loads((Path(__file__).parents[2] / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = project["optional-dependencies"]
    assert "openjiuwen-computeruse[agent,desktop]" in extras["live"]
    for package in ("sherpa-onnx", "numpy", "onnxruntime", "webrtcvad-wheels"):
        assert any(item.startswith(package) and "darwin" in item for item in extras["desktop"])
    assert not any(item.startswith("sounddevice") and "darwin" in item for item in extras["desktop"])


def test_mac_stream_uses_fresh_context_after_cancel_and_submits_final_once():
    from computer_use_agent.cli.mac_voice import recognize

    class FakeDecoder:
        turn_end = None
        reset_hypothesis = failed = False

        def __init__(self):
            self.audio = b""

        def reset(self):
            self.audio = b""

        def feed(self, audio, *, final=False, pause=False):
            self.audio += audio
            self.end_sample = len(self.audio) // 2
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
        {"phrase": "a", "text": "打开", "final": False, "endSample": 3},
        {"phrase": "b", "text": "打开", "final": False, "endSample": 3},
        {"phrase": "b", "text": "打开", "final": False, "endSample": 6},
        {"phrase": "b", "text": "打开日历", "final": True, "endSample": 6},
    ]


def test_ordinary_decoder_downloads_once_and_replaces_a_broken_pair(monkeypatch, tmp_path, sensevoice_probe):
    import hashlib
    import io

    from computer_use_agent.cli import dictation
    from computer_use_agent.voice import model

    monkeypatch.setattr(model, "voice_dir", lambda: tmp_path)
    monkeypatch.setattr(model, "SENSEVOICE_SHA256", "")
    names = ("model.int8.onnx", "tokens.txt")
    files = [(name, "https://example.invalid/" + name, hashlib.sha256(b"valid").hexdigest()) for name in names]
    monkeypatch.setattr(model, "SENSEVOICE_FILES", files)

    def download(*args, **kwargs):
        response = io.BytesIO(b"valid")
        response.headers = {"Content-Length": "5"}
        return response

    fetch = Mock(side_effect=download)
    monkeypatch.setattr("urllib.request.urlopen", fetch)
    sherpa = Mock()
    monkeypatch.setitem(sys.modules, "sherpa_onnx", sherpa)
    events = []
    monkeypatch.setattr(dictation, "send_event", events.append)
    dictation.load_recognizer()
    dictation.load_recognizer()
    root = tmp_path / model.SENSEVOICE_NAME
    create = sherpa.OfflineRecognizer.from_sense_voice
    assert create.call_count == 2
    create.assert_called_with(
        model=str(root / names[0]),
        tokens=str(root / names[1]),
        num_threads=2,
        language="zh",
        use_itn=True,
        provider="cpu",
    )
    assert fetch.call_count == 2
    assert [e["downloading"] for e in events] == [True, False, False]
    (root / names[0]).write_bytes(b"bad")
    dictation.load_recognizer()
    assert [call.args[0] for call in fetch.call_args_list] == [url for _, url, _ in files] * 2
    assert [e["downloading"] for e in events] == [True, False, False, True, False]
    assert all((root / name).read_bytes() == b"valid" for name in names)


def test_import_voice_without_agent_setup_or_network(monkeypatch, tmp_path, sensevoice_probe):
    from computer_use_agent.cli import live
    from computer_use_agent.voice import model

    (tmp_path / "model.onnx").write_bytes(b"custom model")
    (tmp_path / "tokens.txt").write_bytes(b"custom tokens")
    monkeypatch.setattr(model, "voice_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr("urllib.request.urlopen", Mock(side_effect=AssertionError("unexpected network")))
    monkeypatch.setattr(live, "_select_model", Mock(side_effect=AssertionError("Unexpected Agent startup")))

    assert live.main(["--import-voice", str(tmp_path)]) == 0
    cache = model.imported_sensevoice_dir()
    assert model.ensure_sensevoice() == (cache / "model.onnx", cache / "tokens.txt")
    assert (cache / "model.onnx").read_bytes() == b"custom model"
    assert (cache / "tokens.txt").read_bytes() == b"custom tokens"


def test_interrupted_download_can_be_retried_offline(monkeypatch, tmp_path, sensevoice_probe):
    from http.client import IncompleteRead

    import pytest

    from computer_use_agent.cli import dictation
    from computer_use_agent.voice import model

    events = []
    monkeypatch.setattr(model, "voice_dir", lambda: tmp_path)
    monkeypatch.setattr("urllib.request.urlopen", Mock(side_effect=IncompleteRead(b"o")))
    monkeypatch.setattr(dictation, "send_event", events.append)
    monkeypatch.setitem(sys.modules, "sherpa_onnx", Mock())
    with pytest.raises(ValueError, match="--import-voice"):
        dictation.load_recognizer()
    assert [event["downloading"] for event in events] == [True, False]
    root = tmp_path / model.SENSEVOICE_NAME
    assert not root.exists()
    (tmp_path / "model.int8.onnx").write_bytes(b"custom model")
    (tmp_path / "tokens.txt").write_bytes(b"custom tokens")
    assert model.import_sensevoice(tmp_path) == model.imported_sensevoice_dir()
    dictation.load_recognizer()
    assert [event["downloading"] for event in events] == [True, False, False]


def _mac_pcm(level, samples=1600):
    return struct.pack("<hh", level, -level) * (samples // 2)


def _review(key, pcm, device="internal"):
    power = sum(v * v for (v,) in struct.iter_unpack("<h", pcm))
    return {
        "review": key,
        "inputKey": device,
        "gate": 10 ** (-37 / 20),
        "level": math.sqrt(power / (len(pcm) // 2)) / 32768,
        "pcm": base64.b64encode(pcm).decode(),
    }


def _vad(monkeypatch):
    from types import SimpleNamespace

    import pytest

    pytest.importorskip("numpy")
    vad = Mock()
    vad.is_speech.side_effect = lambda audio, rate: any(audio)
    monkeypatch.setitem(sys.modules, "webrtcvad", SimpleNamespace(Vad=lambda mode: vad))
    return vad


def test_mac_quiet_first_word_retained_and_drain_is_only_a_draft(monkeypatch):
    from computer_use_agent.cli.dictation import Decoder
    from computer_use_agent.cli.mac_voice import recognize

    vad = _vad(monkeypatch)
    model = Mock()
    model.transcribe.return_value = "打开系统设置。"
    blocks = [_mac_pcm(40)] * 8 + [_mac_pcm(180)] * 2 + [_mac_pcm(180, 128)]
    stream = b"".join(blocks)
    messages = [_review("a", block) for block in blocks]
    messages.append({"review": "a", "final": True})
    results = list(recognize(messages, Decoder(model, 16000)))
    assert [r["event"]["type"] for r in results[:-1]] == ["low_input", "quiet_draft"]
    assert results[0]["event"]["gate"] == -37
    assert results[1] == {"review": "a", "event": {"type": "quiet_draft", "text": "打开系统设置。"}}
    assert results[2] == {"review": "a", "done": True}
    assert all(len(c.args[0]) == 640 for c in vad.is_speech.call_args_list)
    model.transcribe.assert_called_once_with(stream, 16000)


def test_mac_review_cancel_normal_onset_history_and_device_change(monkeypatch):
    from computer_use_agent.cli.dictation import Decoder
    from computer_use_agent.cli.mac_voice import recognize

    _vad(monkeypatch)
    model = Mock()
    model.transcribe.return_value = "正式听写"
    weak = _mac_pcm(180)
    normal = _mac_pcm(1800) * 5
    messages = [
        *[_review("a", weak) for _ in range(3)],
        {"review": "a", "cancel": True},
        {"phrase": "normal", "inputKey": "internal", "pcm": base64.b64encode(normal).decode()},
        {"phrase": "normal", "final": True},
        *[_review("b", weak) for _ in range(5)],
        {"review": "b", "final": True},
        *[_review("c", weak, "usb") for _ in range(5)],
        *[_review("c", bytes(3200), "usb") for _ in range(12)],
        {"review": "c", "final": True},
    ]
    results = list(recognize(messages, Decoder(model, 16000)))
    assert results[0] == {"phrase": "normal", "final": True, "text": "正式听写", "endSample": 8000}
    assert [r.get("review") for r in results if r.get("event", {}).get("type") == "quiet_draft"] == ["c"]
    assert [r.get("review") for r in results if r.get("done")] == ["b", "c"]
    assert model.transcribe.call_count == 2


def test_mac_meter_reports_device_and_voice_without_loading_asr(monkeypatch):
    from computer_use_agent.cli import mac_voice

    _vad(monkeypatch)
    monkeypatch.setattr(mac_voice, "load_recognizer", Mock(side_effect=AssertionError("no ASR in microphone test")))
    monkeypatch.setattr(sys, "argv", ["mac_voice", "--mic-test"])

    sample = {"capture": "test", "pcm": base64.b64encode(_mac_pcm(180)).decode(), "device": "USB", "done": True}
    sample.update(level=180 / 32768, gate=10 ** (-37 / 20))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(sample) + "\n"))
    events = []
    monkeypatch.setattr(mac_voice, "send_event", events.append)
    mac_voice.main()
    assert len(events) == 1
    event = events[0]
    assert event["type"] == "mic_sample" and event["capture"] == "test" and event["device"] == "USB"
    assert event["level"] == -45 and event["gate"] == -37 and event["vad"] and event["done"]
    assert "pcm" not in event


def test_mac_review_compares_the_native_block_level_even_with_short_peaks(monkeypatch):
    from computer_use_agent.cli.dictation import Decoder
    from computer_use_agent.cli.mac_voice import recognize

    vad = _vad(monkeypatch)
    vad.is_speech.side_effect = None
    vad.is_speech.return_value = True
    model = Mock()
    model.transcribe.return_value = "轻声"
    # Two short peaks exceed -37 dBFS individually, but the native 100 ms RMS is -38 dBFS.
    block = _mac_pcm(650, 640) + bytes(1920)
    message = _review("a", block)
    results = list(recognize([message] * 5 + [{"review": "a", "final": True}], Decoder(model, 16000)))
    assert [r["event"]["type"] for r in results[:-1]] == ["low_input", "quiet_draft"]
    assert results[0]["event"]["level"] == -38


def test_mac_vad_failure_cannot_block_normal_recognition_or_drain(monkeypatch):
    from computer_use_agent.cli.dictation import Decoder
    from computer_use_agent.cli.mac_voice import recognize

    vad = _vad(monkeypatch)
    vad.is_speech.side_effect = RuntimeError("detector failed")
    model = Mock()
    model.transcribe.return_value = "正常听写"
    messages = [
        _review("a", _mac_pcm(150)),
        {"review": "a", "final": True},
        _review("b", _mac_pcm(800)),
        {"review": "b", "cancel": True},
        {"phrase": "p", "pcm": base64.b64encode(_mac_pcm(800)).decode()},
        {"phrase": "p", "final": True},
    ]
    result = list(recognize(messages, Decoder(model, 16000)))
    assert result[0] == {"review": "a", "done": True}
    assert result[1]["final"] and result[1]["text"] == "正常听写"


def test_mac_normal_phrase_without_prior_review_cannot_pollute_another_device(monkeypatch):
    from computer_use_agent.cli.dictation import Decoder
    from computer_use_agent.cli.mac_voice import recognize

    _vad(monkeypatch)
    model = Mock()
    model.transcribe.return_value = "打开日历"
    messages = [
        _review("old", _mac_pcm(20)),
        {"review": "old", "cancel": True},
        {"phrase": "follow", "inputKey": "usb", "pcm": base64.b64encode(_mac_pcm(2000) * 4).decode()},
        {"phrase": "follow", "final": True},
        *[_review("new", _mac_pcm(180)) for _ in range(5)],
        {"review": "new", "final": True},
    ]
    result = list(recognize(messages, Decoder(model, 16000)))
    assert any(r.get("event", {}).get("type") == "quiet_draft" for r in result)
