# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline macOS dictation uses the panel interpreter without Windows audio dependencies."""

import base64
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
    for package in ("sherpa-onnx", "numpy", "onnxruntime"):
        assert any(item.startswith(package) and "darwin" in item for item in extras["desktop"])
    assert not any(item.startswith(("sounddevice", "webrtcvad")) and "darwin" in item for item in extras["desktop"])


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
