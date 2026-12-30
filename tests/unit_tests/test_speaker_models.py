# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Optional speaker models are only installed by explicit CLI commands."""

import hashlib
import io
from unittest.mock import Mock

import pytest

from computer_use_agent.cli import live
from computer_use_agent.voice import model


def _spec(name):
    return name, "https://example.invalid/" + name, hashlib.sha256(name.encode()).hexdigest()


@pytest.fixture
def weights(monkeypatch, tmp_path):
    cache, source = tmp_path / "cache", tmp_path / "离线模型"
    cache.mkdir()
    source.mkdir()
    monkeypatch.setattr(model, "voice_dir", lambda: cache)
    monkeypatch.setattr(model, "SPEAKER_FILES", (_spec("conv.onnx"), _spec("cam.onnx")))
    monkeypatch.setattr(live, "_select_model", Mock(side_effect=AssertionError("must not start agent")))
    monkeypatch.setattr(model.urllib.request, "urlopen", Mock(side_effect=AssertionError("unexpected network")))
    return cache, source


def test_speaker_cache_is_local_only_and_validates_each_file_independently(weights):
    cache, source = weights
    assert model.speaker_models() == (None, None)
    (source / "conv.onnx").write_bytes(b"conv.onnx")
    assert live.main(["--import-voice", str(source)]) == 0
    assert model.speaker_models() == (cache / "conv.onnx", None)
    (source / "cam.onnx").write_bytes(b"cam.onnx")
    assert live.main(["--import-voice", str(source)]) == 0
    assert model.speaker_models() == (cache / "conv.onnx", cache / "cam.onnx")
    (cache / "conv.onnx").write_bytes(b"broken")
    assert model.speaker_models() == (None, cache / "cam.onnx")
    assert not (cache / model.SENSEVOICE_NAME).exists()


def test_combined_offline_import_rejects_corruption_even_if_cache_is_valid(weights, sensevoice_probe):
    cache, source = weights
    for name, _, _ in model.SPEAKER_FILES:
        (source / name).write_bytes(name.encode())
    (source / "model.int8.onnx").write_bytes(b"custom model")
    (source / "tokens.txt").write_bytes(b"custom tokens")
    (source / "cam.onnx").write_bytes(b"partial")
    assert live.main(["--import-voice", str(source)]) == 1
    assert not list(cache.iterdir())
    (source / "cam.onnx").write_bytes(b"cam.onnx")
    assert live.main(["--import-voice", str(source)]) == 0
    assert model.speaker_models() == (cache / "conv.onnx", cache / "cam.onnx")
    root = model.imported_sensevoice_dir()
    assert model.ensure_sensevoice() == (root / "model.int8.onnx", root / "tokens.txt")
    for name in ("model.int8.onnx", "conv.onnx"):
        original = (source / name).read_bytes()
        (source / name).write_bytes(b"invalid")
        assert live.main(["--import-voice", str(source)]) == 1
        (source / name).write_bytes(original)
    assert model.speaker_models() == (cache / "conv.onnx", cache / "cam.onnx")
    assert (root / "model.int8.onnx").read_bytes() == b"custom model"
    assert (root / "tokens.txt").read_bytes() == b"custom tokens"


def test_explicit_preparation_checks_downloads_and_reuses_valid_files(weights, monkeypatch):
    cache, _ = weights

    def response(data):
        result = io.BytesIO(data)
        result.headers = {}
        return result

    (cache / "conv.onnx").write_bytes(b"conv.onnx")
    fetch = Mock(side_effect=[response(b"invalid"), response(b"cam.onnx")])
    monkeypatch.setattr(model.urllib.request, "urlopen", fetch)
    assert live.main(["--prepare-speakers"]) == 1
    assert model.speaker_models() == (cache / "conv.onnx", None)
    assert live.main(["--prepare-speakers"]) == 0
    monkeypatch.setattr(model, "TemporaryDirectory", Mock(side_effect=PermissionError("read-only cache")))
    assert live.main(["--prepare-speakers"]) == 0
    assert fetch.call_count == 2
    assert model.speaker_models() == (cache / "conv.onnx", cache / "cam.onnx")
