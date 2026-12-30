# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""An interrupted or superseded SenseVoice download must not damage the active cache."""

import hashlib
import io
import subprocess
import tarfile
from http.client import IncompleteRead
from unittest.mock import Mock

import pytest

from computer_use_agent.voice import model


@pytest.fixture
def stalled_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "voice_dir", lambda: tmp_path)
    monkeypatch.setattr(model, "BUNDLED_SENSEVOICE", tmp_path / "bundle")
    cache = tmp_path / model.SENSEVOICE_NAME
    cache.mkdir()
    (cache / "model.int8.onnx").write_bytes(b"stalled")
    (cache / "tokens.txt").write_bytes(b"token 0")

    def probe(command, **options):
        if command[-2].read_bytes() == b"stalled":
            raise subprocess.TimeoutExpired(command, options["timeout"])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", probe)
    return cache


def test_probe_timeout_uses_bundle_before_downloading(stalled_cache):
    bundle = model.BUNDLED_SENSEVOICE
    bundle.mkdir()
    (bundle / "model.onnx").write_bytes(b"bundled")
    (bundle / "tokens.txt").write_bytes(b"token 0")
    weights, _ = model.ensure_sensevoice(on_missing=lambda: pytest.fail("unexpected download"))
    assert weights.parent == bundle and (stalled_cache / "model.int8.onnx").read_bytes() == b"stalled"


def test_probe_timeout_repairs_only_the_default_cache(stalled_cache, monkeypatch):
    def download(stage, progress):
        (stage / "model.int8.onnx").write_bytes(b"replacement")
        (stage / "tokens.txt").write_bytes(b"token 0")

    monkeypatch.setattr(model, "download_sensevoice", download)
    missing = Mock()
    with pytest.raises(model.LocalModelError, match="超时"):
        model.ensure_sensevoice(model_dir=stalled_cache, on_missing=missing)
    missing.assert_not_called()
    weights, _ = model.ensure_sensevoice(on_missing=missing)
    missing.assert_called_once_with()
    assert weights.parent == stalled_cache and weights.read_bytes() == b"replacement"
    assert model.ensure_sensevoice(on_missing=missing)[0] == weights
    missing.assert_called_once_with()


def test_missing_decoder_does_not_replace_cached_files(stalled_cache, monkeypatch):
    monkeypatch.setattr(subprocess, "run", Mock(return_value=subprocess.CompletedProcess([], 2)))
    with pytest.raises(model.LocalModelError, match="sherpa-onnx"):
        model.ensure_sensevoice(on_missing=lambda: pytest.fail("unexpected download"))
    assert (stalled_cache / "model.int8.onnx").read_bytes() == b"stalled"


@pytest.fixture
def source(tmp_path, monkeypatch, sensevoice_probe):
    folder = tmp_path / "source"
    folder.mkdir()
    files = []
    for name in ("model.int8.onnx", "tokens.txt"):
        data = name.encode()
        (folder / name).write_bytes(data)
        files.append((name, name, hashlib.sha256(data).hexdigest()))
    monkeypatch.setattr(model, "voice_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(model, "SENSEVOICE_FILES", files)
    monkeypatch.setattr(model, "SENSEVOICE_SHA256", "")
    monkeypatch.setattr(model.urllib.request, "urlopen", lambda url, **kwargs: _response(url.encode()))
    return folder


def _response(data):
    response = io.BytesIO(data)
    response.headers = {"Content-Length": str(len(data))}
    return response


def _archive(source, monkeypatch, voice_archive):
    data = io.BytesIO()
    with voice_archive(fileobj=data) as bundle:
        bundle.add(source, arcname=model.SENSEVOICE_NAME)
    payload = data.getvalue()
    monkeypatch.setattr(model, "SENSEVOICE_SHA256", hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr(model.urllib.request, "urlopen", lambda url, **kwargs: _response(payload))


def test_killed_archive_worker_cannot_truncate_newly_imported_model(source, monkeypatch, voice_archive):
    _archive(source, monkeypatch, voice_archive)
    root = model.imported_sensevoice_dir()

    def interrupted(archive, destination):
        model.import_sensevoice(source)
        target = destination / model.SENSEVOICE_NAME
        target.mkdir(exist_ok=True)
        (target / "model.int8.onnx").write_bytes(b"unfinished extraction")
        raise KeyboardInterrupt

    monkeypatch.setattr(model, "_extract_archive", interrupted)
    with pytest.raises(KeyboardInterrupt):
        model.ensure_sensevoice()
    assert model._installed(root)


def test_verified_archive_publishes_only_required_files_without_extra_copy(source, monkeypatch, voice_archive):
    (source / "notes.txt").write_bytes(b"unrelated")
    _archive(source, monkeypatch, voice_archive)
    monkeypatch.setattr(model.shutil, "copyfile", Mock(side_effect=AssertionError("unexpected extra copy")))
    weights, tokens = model.ensure_sensevoice()
    assert model._installed(weights.parent)
    assert set(weights.parent.iterdir()) == {weights, tokens}


def test_missing_bz2_downloads_the_model_and_tokens_individually(source, monkeypatch):
    payload = b"release archive"
    monkeypatch.setattr(model, "SENSEVOICE_SHA256", hashlib.sha256(payload).hexdigest())
    fetch = Mock(side_effect=[_response(payload), _response(b"model.int8.onnx"), _response(b"tokens.txt")])
    monkeypatch.setattr(model.urllib.request, "urlopen", fetch)
    open_archive = Mock(side_effect=tarfile.CompressionError("bz2 module is not available"))
    monkeypatch.setattr(tarfile, "open", open_archive)

    weights, tokens = model.ensure_sensevoice()

    open_archive.assert_called_once()
    assert [call.args[0] for call in fetch.call_args_list] == [model.SENSEVOICE_URL, "model.int8.onnx", "tokens.txt"]
    assert (weights.read_bytes(), tokens.read_bytes()) == (b"model.int8.onnx", b"tokens.txt")


def test_incomplete_fallback_cannot_publish_any_unverified_set(source, monkeypatch):
    root = model.voice_dir() / model.SENSEVOICE_NAME
    fetch = Mock(side_effect=[_response(b"model.int8.onnx"), IncompleteRead(b"tokens")])
    monkeypatch.setattr(model.urllib.request, "urlopen", fetch)
    with pytest.raises(IncompleteRead):
        model.ensure_sensevoice()
    assert not (root / "model.int8.onnx").exists()


def test_slow_fallback_keeps_files_from_a_concurrent_import(source):
    imported = {}
    (source / "model.int8.onnx").write_bytes(b"custom model")
    (source / "tokens.txt").write_bytes(b"custom tokens")

    def progress(done, total):
        if done and total == len(b"tokens.txt"):
            root = model.import_sensevoice(source)
            imported.update({path: path.stat().st_ino for path in root.iterdir()})

    weights, tokens = model.ensure_sensevoice(progress)
    assert imported == {path: path.stat().st_ino for path in (weights, tokens)}
    assert model._installed(weights.parent)


def test_overlapping_fallback_downloads_use_distinct_partial_files(source):
    def nested(done, total):
        if not done and total == len(b"model.int8.onnx"):
            model.ensure_sensevoice()

    weights, _ = model.ensure_sensevoice(nested)
    assert model._installed(weights.parent)
    assert not list(model.voice_dir().rglob("*.part"))


def test_corrupt_bundle_downloads_only_to_the_user_cache(source, monkeypatch):
    monkeypatch.setattr(model, "BUNDLED_SENSEVOICE", source)
    (source / "tokens.txt").write_bytes(b"broken")
    weights, tokens = model.ensure_sensevoice()
    assert weights.parent == tokens.parent == model.voice_dir() / model.SENSEVOICE_NAME
    assert model._installed(weights.parent)
    assert (source / "tokens.txt").read_bytes() == b"broken"


def test_download_never_replaces_an_unreadable_personal_model(source, monkeypatch, sensevoice_probe):
    (source / "model.int8.onnx").write_bytes(b"custom model")
    (source / "tokens.txt").write_bytes(b"custom tokens")
    imported = model.import_sensevoice(source)

    def unavailable(weights, tokens, python):
        if weights.parent == imported:
            raise PermissionError
        return sensevoice_probe(weights, tokens, python)

    monkeypatch.setattr(model, "_probe_sensevoice", unavailable)
    downloaded, _ = model.ensure_sensevoice()
    assert downloaded.parent != imported
    monkeypatch.setattr(model, "_probe_sensevoice", sensevoice_probe)
    assert [path.read_bytes() for path in model.ensure_sensevoice()] == [b"custom model", b"custom tokens"]


@pytest.mark.parametrize("rows", [b"a 0\nb 2\n", b"a 0\nb 0\n"])
def test_incomplete_token_ids_are_rejected_before_decode(tmp_path, rows):
    from computer_use_agent.voice.asr import _check_token_ids

    tokens = tmp_path / "tokens.txt"
    tokens.write_bytes(rows)
    with pytest.raises(ValueError):
        _check_token_ids(tokens)
    tokens.write_bytes(b"b 1\r\na 0\r\n")
    _check_token_ids(tokens)
