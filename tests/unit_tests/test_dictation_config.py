# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""The selected SenseVoice directory must reach the actual dictation workers."""

import asyncio
import json
import sys
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from computer_use_agent.cli import config, dictation, live, mac_voice, windows_voice
from computer_use_agent.voice import console, model

pytestmark = pytest.mark.usefixtures("isolated_realtime")


@pytest.fixture
def local_model(tmp_path, monkeypatch, sensevoice_probe):
    root = tmp_path / "本地 听写"
    root.mkdir()
    (root / "model.int8.onnx").write_bytes(b"custom model")
    (root / "tokens.txt").write_bytes(b"custom tokens")
    monkeypatch.setattr(model, "voice_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr("urllib.request.urlopen", Mock(side_effect=AssertionError("unexpected download")))
    monkeypatch.setitem(sys.modules, "sherpa_onnx", Mock())
    monkeypatch.setattr(dictation, "send_event", Mock())
    return root


@pytest.mark.parametrize("document", [{}, {"asr": {}}])
def test_omitting_the_directory_keeps_default_download_behavior(document):
    assert config.asr_model_dir(document=document) is None


@pytest.mark.parametrize("entry", ["desktop", "custom", "realtime-switch"])
@pytest.mark.parametrize("filename", ["model.int8.onnx", "model.onnx"])
def test_panel_loads_selected_model_in_place(entry, filename, local_model, monkeypatch):
    if filename == "model.onnx":
        (local_model / "model.int8.onnx").rename(local_model / filename)
    path = local_model.parent / "custom.yaml" if entry == "custom" else config.config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if entry == "custom":
        args = ["--config", str(path)]
        directory = local_model.name
    elif entry == "desktop":
        monkeypatch.setenv("HOME", str(local_model.parent))
        monkeypatch.setenv("USERPROFILE", str(local_model.parent))
        args = ["--async-agent"]
        directory = "~/" + local_model.name
    else:
        args = ["--realtime", "--realtime-config", str(path.with_name("realtime.json"))]
        directory = str(local_model)
    document = {"asr": {"model_dir": directory}}
    path.write_text(config.serialize_document(path, document), encoding="utf-8")
    process = Mock(pid=1, returncode=0, wait=AsyncMock())
    process.stdout.readline = AsyncMock(return_value=b"identity\n")
    spawn = AsyncMock(return_value=process)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    monkeypatch.setattr(live, "desktop_command", lambda **kw: ["electron"])
    monkeypatch.setattr(live, "_panel_identity", lambda *args: nullcontext())
    monkeypatch.setattr(live, "_preload_ordinary_agent", Mock())
    monkeypatch.setattr(live, "serve", AsyncMock())
    assert live.main(args) == 0
    monkeypatch.setenv(config.ASR_MODEL_DIR_ENV, spawn.await_args.kwargs["env"][config.ASR_MODEL_DIR_ENV])
    # Realtime starts the local decoder only when the user switches to ordinary dictation.
    dictation.load_recognizer()
    create = sys.modules["sherpa_onnx"].OfflineRecognizer.from_sense_voice
    assert create.call_args.kwargs["model"] == str(local_model / filename)
    assert create.call_args.kwargs["tokens"] == str(local_model / "tokens.txt")
    assert not (local_model.parent / "cache").exists()
    assert not any(call.args[0]["downloading"] for call in dictation.send_event.call_args_list)


@pytest.mark.parametrize("broken", ["missing", "mismatch", "empty"])
def test_invalid_directory_never_uses_cached_weights_or_downloads(broken, local_model, monkeypatch):
    cache = model.voice_dir() / model.SENSEVOICE_NAME
    cache.mkdir(parents=True)
    for item in local_model.iterdir():
        (cache / item.name).write_bytes(item.read_bytes())
    tokens = local_model / "tokens.txt"
    if broken == "missing":
        tokens.unlink()
    elif broken == "mismatch":
        tokens.write_bytes(b"tokens.txt")
    directory = "" if broken == "empty" else str(local_model)
    model_dir = config.asr_model_dir(document={"asr": {"model_dir": directory}})
    monkeypatch.setenv(config.ASR_MODEL_DIR_ENV, model_dir)
    monkeypatch.setattr(mac_voice, "send_event", Mock())
    monkeypatch.setattr(mac_voice, "_messages", lambda decoder: [])
    mac_voice.main()
    error = mac_voice.send_event.call_args.args[0]["error"]
    assert "asr.model_dir" in error and "--import-voice" not in error
    assert windows_voice.Worker(Mock()).warm() == error
    assert dictation.send_event.call_args.args[0] == {"type": "voice_model", "downloading": False, "error": error}
    sys.modules["sherpa_onnx"].OfflineRecognizer.from_sense_voice.assert_not_called()


@pytest.mark.parametrize("realtime", [False, True])
def test_console_skips_default_dictation_download(realtime, local_model, monkeypatch):
    path = local_model.parent / "config.json"
    path.write_text(json.dumps({"asr": {"model_dir": str(local_model)}}), encoding="utf-8")
    monkeypatch.setattr(console, "prepare_voice_models", Mock())
    monkeypatch.setattr(console, "load_speech", Mock())
    monkeypatch.setattr(console, "_lines", Mock(return_value=AsyncMock()))
    asyncio.run(console.run(AsyncMock(), SimpleNamespace(config=path, realtime=realtime), {}))
    assert console.prepare_voice_models.call_args.kwargs["dictation"] is False
    create = sys.modules["sherpa_onnx"].OfflineRecognizer.from_sense_voice
    if realtime:
        create.assert_not_called()
    else:
        assert create.call_args.kwargs["model"] == str(local_model / "model.int8.onnx")
