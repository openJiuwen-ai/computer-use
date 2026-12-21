# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Regression coverage for the unified JiuwenSwarm plugin archive."""

import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from types import ModuleType, SimpleNamespace
from zipfile import ZipFile

import pytest
from packaging.tags import parse_tag

from interface_adapter.plugins.jiuwenswarm import backend, build_plugin, sdk
from interface_adapter.plugins.jiuwenswarm.build_plugin import PLATFORMS, SOURCE

_ENGINE = "computer_use/interaction/read/accessibility/_ax_read."


def _wheel(directory: Path, platform: str, *, abi: str = "abi3", sdk: str = "shared SDK", older=False) -> Path:
    distribution = "openjiuwen_computeruse-0.0.1"
    tag = f"cp311-{abi}-{platform}"
    path = directory / f"{distribution}-{tag}.whl"
    target = PLATFORMS[platform]
    driver = "os_adapter/linux/.build/driver.whl" if target.startswith("linux-") else "driver"
    native = _ENGINE + ("pyd" if target.startswith("windows-") else "abi3.so")
    data = target.encode()
    files = {driver: {"mode": 0o755, "sha256": hashlib.sha256(data).hexdigest()}}
    with ZipFile(path, "w") as runtime:
        runtime.writestr(f"{distribution}.dist-info/WHEEL", f"Tag: {tag}\n")
        runtime.writestr(f"{distribution}.dist-info/METADATA", "Name: openjiuwen-computeruse\nVersion: 0.0.1\n")
        for name in ("session.py", "windows_worker.py", "preview/targets.py", "preview/stream.py"):
            runtime.write(SOURCE / "interface_adapter/mcp" / name, "computer_use_mcp/" + name)
        for name in ("paths.py", "native/macos_app.py", "native/connection.py"):
            if not older or name != "paths.py":
                runtime.write(SOURCE / "computer_use_engine" / name, "computer_use/" + name)
        runtime.writestr("computer_use/__init__.py", sdk)
        runtime.writestr("computer_use/__pycache__/old.pyc", "cache")
        metadata = {"target": target, "files": files}
        runtime.writestr("computer_use/_resources/backend.json", json.dumps(metadata))
        runtime.writestr(f"computer_use/_resources/{driver}", data)
        runtime.writestr(native, tag)
    return path


@pytest.fixture
def universal(tmp_path, monkeypatch):
    backend._compatible_tags.cache_clear()
    monkeypatch.setattr(backend, "_cache_root", lambda: tmp_path / "plugin/.runtimes")

    def stage_linux(destination, target, abi):
        destination.mkdir()
        (destination / "__main__.py").write_text(abi, encoding="utf-8")
        (destination / "computer_use_linux.py").write_text("Linux driver", encoding="utf-8")
        (destination / "shared.so").write_text(target, encoding="utf-8")

    monkeypatch.setattr(build_plugin, "_stage_linux", stage_linux)
    wheels = [_wheel(tmp_path, platform) for platform in PLATFORMS]
    output = tmp_path / "computer-use.zip"
    build_plugin.build_plugin(wheels, output)
    with ZipFile(output) as archive:
        root = tmp_path / "plugin"
        archive.extractall(root)
    yield root
    backend._compatible_tags.cache_clear()


def test_one_archive_shares_the_sdk_and_linux_files(universal):
    manifest = json.loads((universal / "manifest.json").read_text(encoding="utf-8"))
    assert (universal / manifest["extensions"][0]["module"]).is_file()
    assert any(item["slot"] == "conversation.panel.right" for item in manifest["ui"]["items"])
    index = json.loads((universal / "runtimes.json").read_text(encoding="utf-8"))
    assert set(index["backends"]) == {f"cp311-abi3-{platform}" for platform in PLATFORMS}
    assert len(index["linux"]) == 2 * len(build_plugin.LINUX_PYTHONS)
    layers = [index["sdk"], *index["backends"].values(), *(part for refs in index["linux"].values() for part in refs)]
    membership = {}
    for layer in {part["archive"] for part in layers}:
        with ZipFile(universal / layer) as archive:
            membership[layer] = set(archive.namelist())
    assert "worker.py" in membership["sdk.zip"]
    assert sum("computer_use_mcp/session.py" in names for names in membership.values()) == 1
    assert sum("computer_use_linux.py" in names for names in membership.values()) == 1
    assert sum("shared.so" in names for names in membership.values()) == 2
    assert not any(name.endswith(".pyc") for names in membership.values() for name in names)


@pytest.mark.parametrize("platform", PLATFORMS)
def test_assembles_only_the_compatible_backend(universal, platform, monkeypatch):
    tag = f"cp311-abi3-{platform}"
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag(f"cp314-cp314-{platform}") | parse_tag(tag)))
    runtime = backend._runtime_path(universal)
    suffix = "pyd" if platform == "win_amd64" else "abi3.so"
    assert (runtime / (_ENGINE + suffix)).read_text(encoding="utf-8") == tag
    assert (runtime / "computer_use/__init__.py").read_text(encoding="utf-8") == "shared SDK"
    assert [item for item in (universal / ".runtimes").iterdir() if item.is_dir()] == [runtime.parent]
    assert (runtime.parent / "manifest.json").is_file()
    assert backend._runtime_path(universal) == runtime


def test_unsupported_interpreter_does_not_extract_a_runtime(universal, monkeypatch):
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag("cp310-abi3-win_amd64")))
    with pytest.raises(backend.UnsupportedRuntime):
        backend._runtime_path(universal)
    assert not (universal / ".runtimes").exists()


def test_corrupt_backend_does_not_publish_partial_sdk(universal, monkeypatch):
    tag = "cp311-abi3-win_amd64"
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag(tag)))
    (universal / f"backends/{tag}.zip").write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="checksum mismatch"):
        backend._runtime_path(universal)
    assert not any(item.is_dir() for item in (universal / ".runtimes").iterdir())


@pytest.mark.parametrize("platform", PLATFORMS)
def test_cache_hit_repairs_missing_worker_and_damaged_driver(universal, monkeypatch, platform):
    tag = f"cp311-abi3-{platform}"
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag(tag)))
    runtime = backend._runtime_path(universal)
    target = PLATFORMS[platform]
    driver = "os_adapter/linux/.build/driver.whl" if target.startswith("linux-") else "driver"
    payload = runtime / "computer_use/_resources" / driver
    payload.write_bytes(b"_" * len(target))
    (runtime / "worker.py").unlink()
    with ThreadPoolExecutor(max_workers=4) as pool:
        roots = list(pool.map(backend._runtime_path, [universal] * 6))
    assert roots == [runtime] * 6
    assert payload.read_text() == target
    assert (runtime / "worker.py").read_bytes() == (build_plugin.ROOT / "worker.py").read_bytes()


def test_cache_repair_never_follows_symlink_or_accepts_damaged_source(universal, monkeypatch, tmp_path):
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag("cp311-abi3-win_amd64")))
    runtime = backend._runtime_path(universal)
    worker = runtime / "worker.py"
    outside = tmp_path / "external"
    outside.write_text("unrelated", encoding="utf-8")
    worker.unlink()
    try:
        worker.symlink_to(outside)
    except OSError:
        pytest.skip("Cannot create a symlink on this host")
    assert not (backend._runtime_path(universal) / "worker.py").is_symlink()
    assert outside.read_text() == "unrelated"
    worker.unlink()
    (universal / "sdk.zip").write_bytes(b"invalid")
    with pytest.raises(ValueError, match="checksum"):
        backend._runtime_path(universal)


def test_bad_manifest_cannot_silently_use_the_host_sdk(universal, monkeypatch):
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag("cp311-abi3-win_amd64")))
    backend._runtime_path(universal)
    (universal / "runtimes.json").unlink()
    (universal / "sdk.zip").unlink()
    with pytest.raises(ValueError, match="missing"):
        backend._runtime_path(universal)


def test_windows_cache_inherits_user_profile_permissions_even_for_an_elevated_install(universal, monkeypatch):
    from interface_adapter.plugins.jiuwenswarm import layers

    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag("cp311-abi3-win_amd64")))
    created = {}
    original = Path.mkdir

    def mkdir(path, mode=0o777, *args, **kwargs):
        if not path.exists():
            created[path] = mode
        return original(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", mkdir)
    monkeypatch.setattr(layers, "_WINDOWS", True, raising=False)
    backend._runtime_path(universal)
    assert created[backend._cache_root()] == 0o777
    assert [mode for path, mode in created.items() if path.name.endswith(".pending")] == [0o777]


def test_cache_checks_directories_as_well_as_file_digests(universal, tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag("cp311-abi3-win_amd64")))
    runtime = backend._runtime_path(universal)
    package = runtime / "computer_use"
    moved = tmp_path / "external"
    package.rename(moved)
    try:
        package.symlink_to(moved, target_is_directory=True)
    except OSError:
        pytest.skip("Creating directory links is unavailable")
    assert not (backend._runtime_path(universal) / "computer_use").is_symlink()
    assert (moved / "__init__.py").is_file()
    (runtime / "computer_use.py").write_text("unexpected", encoding="utf-8")
    assert not (backend._runtime_path(universal) / "computer_use.py").exists()


def test_package_rejects_sdk_from_before_driver_binding(tmp_path):
    wheels = [_wheel(tmp_path, tag, older=True) for tag in PLATFORMS]
    with pytest.raises(ValueError, match="same plugin revision"):
        build_plugin._read_wheels(wheels, single_platform=False)


def test_concurrent_sdk_imports_register_only_one_finder(tmp_path, monkeypatch):
    start = Barrier(4)
    monkeypatch.setattr(sys, "meta_path", sys.meta_path.copy())
    monkeypatch.setattr(sdk._SdkFinder, "root", None)
    monkeypatch.setattr(sdk, "import_module", lambda name: None)

    def prepare(root):
        time.sleep(0.03)
        return tmp_path

    def load(index):
        start.wait(timeout=2)
        sdk.sdk_module("computer_use")

    monkeypatch.setattr(sdk, "_runtime_path", prepare)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(load, range(4)))
    assert sdk._SdkFinder.root == tmp_path
    assert sys.meta_path.count(sdk._SdkFinder) == 1


def test_upgrading_beside_a_loaded_host_sdk_keeps_imports_private(tmp_path, monkeypatch):
    old = ModuleType("computer_use")
    monkeypatch.setitem(sys.modules, "computer_use", old)
    monkeypatch.setattr(sys, "meta_path", sys.meta_path.copy())
    monkeypatch.setattr(sdk._SdkFinder, "root", None)
    monkeypatch.setattr(sdk, "_runtime_path", lambda root: tmp_path)
    for name, code in (
        ("computer_use", "version = 'bundled'"),
        ("computer_use_mcp", "from computer_use import version"),
    ):
        directory = tmp_path / name
        directory.mkdir()
        (directory / "__init__.py").write_text(code, encoding="utf-8")
    original_path = list(sys.path)
    try:
        assert sdk.sdk_module("computer_use_mcp").version == "bundled"
        assert sys.modules["computer_use"] is old
        assert sys.path == original_path
    finally:
        sdk.release_imports()
        assert sdk._SdkFinder not in sys.meta_path
        for name in list(sys.modules):
            if name == sdk._NAMESPACE or name.startswith(sdk._PREFIX):
                sys.modules.pop(name)


def test_linux_desktop_python_can_differ_from_the_host(universal, monkeypatch):
    from computer_use import paths

    monkeypatch.setattr(backend, "ROOT", universal)
    monkeypatch.setattr(backend, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag("cp311-abi3-manylinux_2_28_aarch64")))
    monkeypatch.setattr(backend.platform, "machine", lambda: "aarch64")
    monkeypatch.setattr(paths, "linux_python", lambda: "/usr/bin/python3")
    monkeypatch.setattr(backend.subprocess, "check_output", lambda *args, **kwargs: "cpython-312\n")
    host = backend._runtime_path(universal)
    desktop = backend._linux_driver(universal, "/usr/bin/python3")
    assert (desktop / "__main__.py").read_text(encoding="utf-8") == "cp312"
    assert (desktop / "computer_use_linux.py").read_text(encoding="utf-8") == "Linux driver"
    assert (desktop / "shared.so").read_text(encoding="utf-8") == "linux-aarch64"
    assert not (desktop / "computer_use").exists()
    environment = backend.worker_environment()
    assert environment["WORKSWARM_EXTENSION_RUNTIME_PATH"] == str(host)
    assert environment["COMPUTER_USE_PYTHON"] == "/usr/bin/python3"
    assert environment["COMPUTER_USE_LINUX_RUNTIME"] == str(desktop)


def test_incomplete_matrix_cannot_be_published(tmp_path):
    output = tmp_path / "computer-use.zip"
    wheel = _wheel(tmp_path, "macosx_14_0_arm64")
    with pytest.raises(ValueError, match="Missing plugin wheel tags"):
        build_plugin.build_plugin([wheel], output)
    assert not output.exists()


def test_rejects_wheels_with_different_sdk_sources(tmp_path):
    wheels = [_wheel(tmp_path, "macosx_14_0_arm64"), _wheel(tmp_path, "win_amd64", sdk="another SDK")]
    with pytest.raises(ValueError, match="Shared SDK contents do not match"):
        build_plugin.build_plugin(wheels, tmp_path / "computer-use.zip")


def test_rejects_interpreter_specific_sdk_wheel(tmp_path):
    wheel = _wheel(tmp_path, "macosx_14_0_arm64", abi="cp311")
    with pytest.raises(ValueError, match="cp311-abi3"):
        build_plugin.build_plugin([wheel], tmp_path / "computer-use.zip")


def test_selected_sdk_survives_a_damaged_cached_copy(universal, monkeypatch):
    tag = "cp311-abi3-win_amd64"
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag(tag)))
    runtime = backend._runtime_path(universal)
    (runtime / "computer_use/__init__.py").unlink()
    fresh = backend._runtime_path(universal)
    assert (fresh / "computer_use/__init__.py").read_text(encoding="utf-8") == "shared SDK"
    assert (fresh / "worker.py").is_file()
