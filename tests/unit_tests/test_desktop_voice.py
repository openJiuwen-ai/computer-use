# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Check desktop staging and relocation using the installed wheel's own decoder probe."""

import hashlib
import io
import runpy
import shutil
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from computer_use_agent.voice import model
from scripts.desktop_voice import bundle_sensevoice


@pytest.fixture
def wheel(tmp_path, monkeypatch):
    monkeypatch.delenv("CUA_SENSEVOICE_CACHE_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **kw: pytest.fail("unexpected network access"))
    package = tmp_path / "desktop" / "computer_use_agent"
    cli = package / "cli"
    cli.mkdir(parents=True)
    voice = package / "voice"
    voice.mkdir()
    shutil.copyfile(model.__file__, voice / "model.py")
    # Simulate the installed decoder without requiring a native inference runtime on this platform.
    (voice / "asr.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "weights, tokens = (Path(arg).read_bytes() for arg in sys.argv[1:])\n"
        "valid = [(b'custom model', b'custom tokens'), (b'release model', b'release tokens')]\n"
        "sys.exit(0 if (weights, tokens) in valid else 255)\n",
        encoding="utf-8",
    )
    source = tmp_path / "模型 目录"
    source.mkdir()
    (source / "model.onnx").write_bytes(b"custom model")
    (source / "tokens.txt").write_bytes(b"custom tokens")
    (source / "private.yaml").write_bytes(b"secret")
    return cli, source


@pytest.mark.parametrize("name", ["model.int8.onnx", "model.onnx"])
def test_relocated_desktop_uses_only_tested_files_offline(wheel, tmp_path, monkeypatch, name):
    cli, source = wheel
    (source / "model.onnx").rename(source / name)
    bundle_sensevoice(cli, source, Path(sys.executable))
    clean_home = tmp_path / "fresh"
    monkeypatch.setenv("HOME", str(clean_home))
    monkeypatch.setenv("USERPROFILE", str(clean_home))
    package = cli.parent.rename(tmp_path / "relocated")
    installed = runpy.run_path(str(package / "voice" / "model.py"))
    weights, tokens = installed["ensure_sensevoice"](on_missing=lambda: pytest.fail("missing bundle"))
    root = package / "voice" / model.BUNDLED_SENSEVOICE.name
    assert {weights, tokens} == {root / "model.onnx", root / "tokens.txt"}
    notice = root / "OPEN_SOURCE_SOFTWARE_NOTICE.md"
    assert set(root.iterdir()) == {weights, tokens, notice}
    assert "SenseVoiceSmall" in notice.read_text(encoding="utf-8")
    assert not clean_home.exists()


@pytest.fixture
def release(wheel, tmp_path, monkeypatch):
    cli, _ = wheel
    files = {"model.int8.onnx": b"release model", "tokens.txt": b"release tokens"}
    manifest = [(name, name, hashlib.sha256(data).hexdigest()) for name, data in files.items()]
    with (cli.parent / "voice/model.py").open("a", encoding="utf-8") as stream:
        stream.write(f"\nSENSEVOICE_FILES = {manifest!r}\n")

    def fetch(url, **kwargs):
        if url == model.SENSEVOICE_URL:
            raise OSError("release host unavailable")
        response = io.BytesIO(files[url])
        response.headers = {}
        return response

    network = Mock(side_effect=fetch)
    monkeypatch.setattr("urllib.request.urlopen", network)

    def build(name, source=None):
        package = tmp_path / name
        shutil.copytree(cli.parent, package)
        bundle_sensevoice(package / "cli", source, Path(sys.executable))
        root = package / "voice" / model.BUNDLED_SENSEVOICE.name
        return (root / "model.onnx").read_bytes(), (root / "tokens.txt").read_bytes()

    return build, network


def test_clean_build_downloads_once_then_reuses_without_network(release):
    build, network = release
    assert build("first") == (b"release model", b"release tokens")
    assert [call.args[0] for call in network.call_args_list] == [model.SENSEVOICE_URL, "model.int8.onnx", "tokens.txt"]
    network.side_effect = AssertionError("second build must work offline")
    assert build("second") == (b"release model", b"release tokens")


def test_missing_decoder_does_not_redownload_the_build_cache(wheel, release):
    cli, _ = wheel
    build, network = release
    build("cached")
    (cli.parent / "voice/asr.py").write_text("raise SystemExit(2)\n", encoding="utf-8")
    network.reset_mock()
    with pytest.raises(RuntimeError, match="sherpa-onnx"):
        build("missing-decoder")
    network.assert_not_called()


def test_explicit_and_personal_models_stay_out_of_release_cache(wheel, release):
    _, source = wheel
    build, network = release
    shutil.copytree(source, model.voice_dir() / model.SENSEVOICE_NAME)
    shutil.copytree(source, model.imported_sensevoice_dir())
    assert build("custom", source) == (b"custom model", b"custom tokens")
    network.assert_not_called()
    assert build("default") == (b"release model", b"release tokens")
    network.side_effect = AssertionError("unexpected download")
    assert build("override", source) == (b"custom model", b"custom tokens")
    assert build("default-again") == (b"release model", b"release tokens")


def test_failed_download_explains_offline_option_and_can_be_retried(release, tmp_path, monkeypatch):
    build, network = release
    cache = tmp_path / "CI cache"
    monkeypatch.setenv("CUA_SENSEVOICE_CACHE_DIR", str(cache))
    fetch = network.side_effect

    def interrupted(url, **kwargs):
        if url == "tokens.txt":
            raise OSError("offline")
        return fetch(url, **kwargs)

    network.side_effect = interrupted
    with pytest.raises(RuntimeError, match="--sensevoice-dir"):
        build("interrupted")
    assert not list(cache.rglob("*.onnx"))
    assert not list(cache.rglob("*.part"))
    network.side_effect = fetch
    assert build("retry") == (b"release model", b"release tokens")
    assert (cache / model.SENSEVOICE_NAME / "tokens.txt").read_bytes() == b"release tokens"


def test_invalid_cache_is_repaired_once_then_available_offline(release, tmp_path, monkeypatch):
    build, network = release
    cache = tmp_path / "ci"
    monkeypatch.setenv("CUA_SENSEVOICE_CACHE_DIR", str(cache))
    assert build("initial") == (b"release model", b"release tokens")
    (cache / model.SENSEVOICE_NAME / "tokens.txt").write_bytes(b"truncated")
    fetch = network.side_effect
    network.side_effect = OSError("offline")
    with pytest.raises(RuntimeError, match="--sensevoice-dir"):
        build("broken-offline")
    network.side_effect = fetch
    assert build("refreshed") == (b"release model", b"release tokens")
    network.side_effect = AssertionError("repaired cache must work offline")
    assert build("reused") == (b"release model", b"release tokens")


def test_non_cache_files_cannot_shadow_cached_weights(release, tmp_path, monkeypatch):
    build, network = release
    cache = tmp_path / "ci"
    monkeypatch.setenv("CUA_SENSEVOICE_CACHE_DIR", str(cache))
    build("initial")
    (cache / model.SENSEVOICE_NAME / "model.int8.onnx").write_bytes(b"other model")
    network.side_effect = AssertionError("unexpected download")
    assert build("offline") == (b"release model", b"release tokens")


def test_unwritable_cache_does_not_block_packaging(release, tmp_path, monkeypatch):
    build, _ = release
    blocked = tmp_path / "unwritable"
    blocked.touch()
    monkeypatch.setenv("CUA_SENSEVOICE_CACHE_DIR", str(blocked))
    assert build("no-cache") == (b"release model", b"release tokens")


def test_explicit_bad_source_stops_packaging_even_with_good_cache(wheel, release):
    _, source = wheel
    build, network = release
    build("warmup")
    network.side_effect = AssertionError("unexpected download")
    (source / "tokens.txt").write_bytes(b"bad")
    with pytest.raises(ValueError, match="tokens.txt"):
        build("explicit", source)


def test_corrupt_staged_file_stops_packaging(wheel, monkeypatch):
    cli, source = wheel
    copy = shutil.copyfile

    def truncated(path, target):
        copy(path, target)
        if target.name == "model.onnx":
            target.write_bytes(b"truncated")

    monkeypatch.setattr(shutil, "copyfile", truncated)
    with pytest.raises(ValueError, match="model.onnx"):
        bundle_sensevoice(cli, source, Path(sys.executable))
