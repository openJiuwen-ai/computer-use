# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Offline macOS dictation uses the panel interpreter without Windows audio dependencies."""

import base64
import sys
import tomllib
from pathlib import Path
from unittest.mock import Mock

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


def test_ordinary_decoder_downloads_once_and_verifies_cache(monkeypatch, tmp_path):
    import hashlib
    import io
    from types import SimpleNamespace

    from computer_use_agent.cli import voice_model, zipformer

    target = tmp_path / "cache" / "model"
    monkeypatch.setattr(voice_model, "MODEL_DIR", target)
    monkeypatch.setattr(voice_model, "HASHES", {"encoder.int8.onnx": hashlib.sha256(b"valid").hexdigest()})
    download = Mock(side_effect=lambda *a, **k: io.BytesIO(b"valid"))
    monkeypatch.setattr(voice_model, "urlopen", download)
    create = Mock(return_value="loaded")
    monkeypatch.setitem(
        sys.modules, "sherpa_onnx", SimpleNamespace(OnlineRecognizer=SimpleNamespace(from_transducer=create))
    )
    assert zipformer.load_recognizer() == zipformer.load_recognizer() == "loaded"
    download.assert_called_once()
    (target / "encoder.int8.onnx").write_bytes(b"bad")
    assert zipformer.load_recognizer() == "loaded"
    assert download.call_count == 2


def test_import_voice_without_agent_setup_or_network(monkeypatch, tmp_path):
    from computer_use_agent.cli import live, voice_model

    imported = []
    monkeypatch.setattr(voice_model, "prepare", lambda source: imported.append(source))
    monkeypatch.setattr(live, "_select_model", Mock(side_effect=AssertionError("Unexpected Agent startup")))

    assert live.main(["--import-voice", str(tmp_path)]) == 0
    assert imported == [tmp_path]


def test_interrupted_download_can_be_retried_offline(monkeypatch, tmp_path):
    import hashlib
    from http.client import IncompleteRead

    import pytest

    from computer_use_agent.cli import voice_model, zipformer

    target = tmp_path / "cache" / "model"
    events = []
    monkeypatch.setattr(voice_model, "MODEL_DIR", target)
    monkeypatch.setattr(voice_model, "HASHES", {"tokens.txt": hashlib.sha256(b"ok").hexdigest()})
    monkeypatch.setattr(voice_model, "urlopen", Mock(side_effect=IncompleteRead(b"o")))
    monkeypatch.setattr(zipformer, "send_event", events.append)
    monkeypatch.setitem(sys.modules, "sherpa_onnx", Mock())
    with pytest.raises(ValueError, match="--import-voice"):
        zipformer.load_recognizer()
    assert [event["downloading"] for event in events] == [True, False]
    assert not target.exists()
    (tmp_path / "tokens.txt").write_bytes(b"ok")
    assert voice_model.prepare(tmp_path) == target
