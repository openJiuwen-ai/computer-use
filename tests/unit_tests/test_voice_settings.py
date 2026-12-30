# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Exercise the local dictation settings through the panel's command loop."""

import asyncio
import json
import subprocess
import threading
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from computer_use_agent.cli import config, live
from computer_use_agent.cli.model_store import ModelStore
from computer_use_agent.cli.models import ModelCatalog
from computer_use_agent.voice import model


@pytest.fixture
def weights(tmp_path, monkeypatch, isolated_realtime, sensevoice_probe):
    source = tmp_path / "听写 模型"
    source.mkdir()
    for name in ("model.int8.onnx", "tokens.txt"):
        data = name.encode()
        (source / name).write_bytes(data)
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(model, "voice_dir", lambda: cache)
    monkeypatch.setattr(model, "ensure_file", Mock(side_effect=AssertionError("unexpected download")))
    return SimpleNamespace(source=source, cache=cache / model.SENSEVOICE_NAME)


def _command(op, source=None, directory=None, **kwargs):
    event = dict(action="voice_settings", request=f"test-{op}", op=op, **kwargs)
    if source:
        event["source"] = source
    if directory is not None:
        event["directory"] = str(directory)
    return json.dumps(event).encode() + b"\n"


def _serve(store, *commands):
    frames = []
    sessions = []

    @asynccontextmanager
    async def normal(send, **kwargs):
        sessions.append(send)
        yield SimpleNamespace(busy=False, agent=SimpleNamespace(toolkit=SimpleNamespace(config=None)))

    async def incoming():
        for command in commands:
            yield command

    asyncio.run(live.serve(incoming(), lambda line: frames.append(json.loads(line)), store=store, normal=normal))
    assert len(sessions) <= 1
    return [frame for frame in frames if frame["type"] == "voice_settings"]


def test_status_and_check_work_before_first_agent_without_writes_or_downloads(weights, monkeypatch):
    path = config.config_path()
    store = ModelStore(path, None)
    original = model._probe_sensevoice

    def probe(*args):
        assert threading.current_thread() is not threading.main_thread()
        return original(*args)

    monkeypatch.setattr(model, "_probe_sensevoice", probe)
    status, check = _serve(
        store,
        _command("status", generation="stale"),
        _command("status"),
        _command("check", "local", weights.source),
    )
    assert status["request"] == "test-status" and status["op"] == "status" and status["success"]
    assert status["state"] == "missing" and status["source"] == "default"
    assert status["directory"] == str(weights.cache)
    assert check["success"] and check["state"] == "ready" and check["directory"] == str(weights.source)
    assert not path.exists() and not weights.cache.exists() and store.asr_model_dir is None


@pytest.mark.parametrize(
    "document",
    [
        {},
        {"asr": {"model_dir": "existing", "other": 3}},
        {"model": "flat", "api_key": "hidden-credential", "allow_global_input": False},
        {"models": {"main": {"model": "vision"}}, "async_agent": {"start_by_default": True}},
    ],
)
def test_save_only_edits_the_selected_asr_setting_and_retains_catalog(weights, tmp_path, document):
    path = tmp_path / "custom.yaml"
    if document:
        path.write_text(config.serialize_document(path, document), encoding="utf-8")
    store = ModelStore(path, ModelCatalog.parse(config.read(path)) if document else None)
    original = store.catalog
    saved, status = _serve(store, _command("save", "local", weights.source), _command("status"))
    assert saved["success"] and saved["state"] == "ready" and saved["source"] == "local"
    assert status["directory"] == store.asr_model_dir == str(weights.source)
    assert "hidden-credential" not in str(saved)
    expected = dict(document, asr=dict(document.get("asr", {}), model_dir=str(weights.source)))
    assert config.parse_document(path, path.read_text(encoding="utf-8")) == expected
    assert store.catalog is original
    if store.catalog:
        store.set_default(store.catalog.default)
        assert config.asr_model_dir(path) == str(weights.source)
    (reset,) = _serve(store, _command("save", "default"))
    assert reset["success"] and reset["state"] == "missing" and reset["source"] == "default"
    assert store.asr_model_dir is None and config.asr_model_dir(path) is None
    if "asr" in document:
        assert config.parse_document(path, path.read_text(encoding="utf-8"))["asr"] == {"other": 3}


@pytest.mark.parametrize("broken", ["missing", "invalid"])
def test_check_save_and_import_require_both_source_files_even_with_cached_weights(weights, broken):
    store = ModelStore(config.config_path(), None)
    weights.cache.mkdir()
    token = weights.source / "tokens.txt"
    (weights.cache / token.name).write_bytes(token.read_bytes())
    if broken == "missing":
        token.unlink()
    else:
        token.write_bytes(b"corrupt")
    results = _serve(store, *(_command(op, "local", weights.source) for op in ("check", "save", "import")))
    assert len(results) == 3
    for reply in results:
        assert not reply["success"] and reply["state"] == broken and "tokens.txt" in reply["text"]
    assert not store.path.exists() and not (weights.cache / "model.int8.onnx").exists()


def test_import_validated_files_returns_to_default_cache(weights):
    store = ModelStore(config.config_path(), None)
    saved, imported, status = _serve(
        store,
        _command("save", "local", weights.source),
        _command("import", "local", weights.source),
        _command("status"),
    )
    assert saved["success"] and imported["success"] and status["success"]
    assert imported["source"] == status["source"] == "default"
    assert imported["directory"] == status["directory"] == str(model.imported_sensevoice_dir())
    assert imported["state"] == status["state"] == "ready"
    assert model._installed(model.imported_sensevoice_dir())
    assert store.asr_model_dir is None and config.asr_model_dir() is None


@pytest.mark.parametrize("name", ["model.int8.onnx", "model.onnx"])
def test_custom_pair_can_be_checked_saved_imported_and_reloaded(weights, monkeypatch, name):
    store = ModelStore(config.config_path(), None)
    model.import_sensevoice(weights.source)
    weights.source.joinpath("model.int8.onnx").rename(weights.source / name)
    (weights.source / name).write_bytes(b"custom model")
    (weights.source / "tokens.txt").write_bytes(b"custom tokens")
    monkeypatch.setattr(model, "_digest", Mock(side_effect=AssertionError("local models must not be hashed")))
    checked, saved = _serve(store, *(_command(op, "local", weights.source) for op in ("check", "save")))
    assert checked["success"] and saved["success"]
    assert model.ensure_sensevoice(model_dir=store.asr_model_dir)[0] == weights.source / name
    imported, status = _serve(store, _command("import", "local", weights.source), _command("status"))
    assert imported["success"] and status["state"] == "ready"
    assert [path.read_bytes() for path in model.ensure_sensevoice()] == [b"custom model", b"custom tokens"]


@pytest.mark.parametrize("bad_cache", [False, True])
def test_installer_uses_verified_bundle_for_settings_and_dictation(weights, monkeypatch, bad_cache):
    monkeypatch.setattr(model, "BUNDLED_SENSEVOICE", weights.source)
    if bad_cache:
        weights.cache.mkdir()
        for path in weights.source.iterdir():
            (weights.cache / path.name).write_bytes(b"corrupt")
    store = ModelStore(config.config_path(), None)
    status, check, reset = _serve(store, _command("status"), _command("check", "default"), _command("save", "default"))
    for result in (status, check, reset):
        assert result["state"] == "ready" and result["success"] and result["bundled"]
        assert result["directory"] == str(weights.source) and result["source"] == "default"
    paths = model.ensure_sensevoice(on_missing=lambda: pytest.fail("unexpected download"))
    assert {path.parent for path in paths} == {weights.source}
    assert weights.cache.exists() == bad_cache
    if bad_cache:
        assert (weights.cache / "tokens.txt").read_bytes() == b"corrupt"


def test_bundle_preserves_local_directory_failures_and_explicit_imports(weights, monkeypatch):
    monkeypatch.setattr(model, "BUNDLED_SENSEVOICE", weights.source)
    with pytest.raises(model.LocalModelError):
        model.ensure_sensevoice(model_dir=weights.source / "missing")
    store = ModelStore(config.config_path(), None)
    imported, status = _serve(store, _command("import", "local", weights.source), _command("status"))
    for result in (imported, status):
        assert (
            result["success"]
            and result["directory"] == str(model.imported_sensevoice_dir())
            and not result.get("bundled")
        )
    assert model.ensure_sensevoice()[0].parent == model.imported_sensevoice_dir()


def test_external_config_edit_prevents_save_and_keeps_previous_selection(weights):
    path = config.config_path()
    path.parent.mkdir(parents=True)
    path.write_text('{"asr":{"model_dir":"old"}}')
    store = ModelStore(path, None)
    original = store.asr_model_dir
    external = '{"api_key":"hidden-credential"}'
    path.write_text(external)
    (failure,) = _serve(store, _command("save", "local", weights.source))
    assert not failure["success"] and "其他程序" in failure["text"] and "hidden-credential" not in str(failure)
    assert store.asr_model_dir == original and path.read_text() == external


def test_legacy_panel_without_store_uses_the_default_config(weights):
    (saved,) = _serve(None, _command("save", "local", weights.source))
    assert saved["success"] and config.asr_model_dir() == str(weights.source)


def test_status_leaves_empty_default_cache_untouched(tmp_path, isolated_realtime, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    (status,) = _serve(ModelStore(config.config_path(), None), _command("status"))
    assert status["state"] == "missing" and not (tmp_path / ".computer-use").exists()


def test_bad_request_does_not_interrupt_following_status(weights):
    store = ModelStore(config.config_path(), None)
    invalid = b'{"action":"voice_settings","request":"invalid"}\n'
    failure, relative, status = _serve(store, invalid, _command("save", "local", "relative"), _command("status"))
    assert not failure["success"] and not relative["success"]
    assert status["success"] and status["source"] == "default" and not store.path.exists()


def test_write_failure_keeps_local_directory_and_config(weights, monkeypatch):
    store = ModelStore(config.config_path(), None)
    (saved,) = _serve(store, _command("save", "local", weights.source))
    assert saved["success"]
    previous = store.path.read_bytes()
    monkeypatch.setattr(type(store.path), "replace", Mock(side_effect=PermissionError("sensitive path")))
    failure, status = _serve(store, _command("save", "default"), _command("status"))
    assert not failure["success"] and "sensitive path" not in failure["text"]
    assert status["directory"] == str(weights.source) and store.path.read_bytes() == previous


def test_recheck_default_cache_identifies_invalid_file(weights):
    weights.cache.mkdir()
    for file in weights.source.iterdir():
        (weights.cache / file.name).write_bytes(file.read_bytes())
    (weights.cache / "tokens.txt").write_bytes(b"corrupted")
    (failure,) = _serve(ModelStore(config.config_path(), None), _command("check", "default"))
    assert not failure["success"] and failure["state"] == "invalid" and "tokens.txt" in failure["text"]


def test_unreadable_model_keeps_current_directory_visible_and_allows_reset(weights, monkeypatch):
    store = ModelStore(config.config_path(), None)
    (saved,) = _serve(store, _command("save", "local", weights.source))
    assert saved["success"]
    monkeypatch.setattr(model, "_probe_sensevoice", Mock(side_effect=PermissionError("private diagnostics")))
    status, check, reset = _serve(
        store, _command("status"), _command("check", "local", weights.source), _command("save", "default")
    )
    assert status["success"] and status["state"] == "invalid" and status["directory"] == str(weights.source)
    assert "权限" in status["text"] and "private diagnostics" not in str(status)
    assert not check["success"] and reset["success"] and store.asr_model_dir is None


@pytest.mark.parametrize("failure", ["timeout", "dependencies"])
def test_probe_failure_preserves_selected_directory_and_allows_reset(tmp_path, isolated_realtime, monkeypatch, failure):
    root = tmp_path / "听写"
    root.mkdir()
    (root / "model.onnx").write_bytes(b"model")
    (root / "tokens.txt").write_bytes(b"word 0")
    store = ModelStore(config.config_path(), None)
    store.set_asr_model_dir(str(root))
    monkeypatch.setattr(model, "voice_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(model, "BUNDLED_SENSEVOICE", tmp_path / "bundle")
    if failure == "timeout":
        probe = Mock(side_effect=subprocess.TimeoutExpired("private filename", 30))
        expected = "超时"
    else:
        probe = Mock(return_value=subprocess.CompletedProcess([], 2))
        expected = "sherpa-onnx"
    monkeypatch.setattr(subprocess, "run", probe)

    status, check, reset = _serve(
        store, _command("status"), _command("check", "local", root), _command("save", "default")
    )
    assert status["success"] and not check["success"]
    for result in (status, check):
        assert result["directory"] == str(root) and result["state"] == "invalid"
        assert expected in result["text"] and "private filename" not in result["text"]
    assert reset["success"] and store.asr_model_dir is None


@pytest.mark.parametrize("prefix", ["./", "~/"])
def test_reloading_the_current_directory_preserves_portable_paths_and_checks_snapshot(weights, monkeypatch, prefix):
    path = weights.source.parent / "settings.yaml"
    monkeypatch.setenv("HOME", str(path.parent))
    monkeypatch.setenv("USERPROFILE", str(path.parent))
    original = f"# portable\nasr:\n  model_dir: '{prefix}{weights.source.name}'\n".encode()
    path.write_bytes(original)
    store = ModelStore(path, None)
    (current,) = _serve(store, _command("status"))
    reload_request = _command("save", "local", current["directory"])
    (saved,) = _serve(store, reload_request)
    assert saved["success"] and path.read_bytes() == original
    path.write_bytes(original + b"# updated externally\n")
    (conflict,) = _serve(store, reload_request)
    assert not conflict["success"] and "其他程序" in conflict["text"]
