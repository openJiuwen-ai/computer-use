# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Regression coverage for the unified JiuwenSwarm plugin archive."""

import hashlib
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from zipfile import ZipFile

import pytest
from packaging.tags import parse_tag

from interface_adapter.plugins.jiuwenswarm import backend, build_plugin
from interface_adapter.plugins.jiuwenswarm.build_plugin import PLATFORMS, SOURCE

_ENGINE = "computer_use/interaction/read/accessibility/_ax_read."


def _wheel(directory: Path, platform: str, *, abi: str = "abi3", sdk: str = "shared SDK") -> Path:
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
        runtime.write(SOURCE / "interface_adapter/mcp/session.py", "computer_use_mcp/session.py")
        runtime.writestr("computer_use/__init__.py", sdk)
        runtime.writestr("computer_use/__pycache__/old.pyc", "cache")
        runtime.writestr("computer_use/_resources/backend.json", json.dumps({"target": target, "files": files}))
        runtime.writestr(f"computer_use/_resources/{driver}", data)
        runtime.writestr(native, tag)
    return path


@pytest.fixture
def universal(tmp_path, monkeypatch):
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
    return root


def test_one_archive_shares_the_sdk_and_linux_files(universal):
    manifest = json.loads((universal / "manifest.json").read_text(encoding="utf-8"))
    assert (universal / manifest["extensions"][0]["module"]).is_file()
    index = json.loads((universal / "runtimes.json").read_text(encoding="utf-8"))
    assert set(index["backends"]) == {f"cp311-abi3-{platform}" for platform in PLATFORMS}
    assert len(index["linux"]) == 2 * len(build_plugin.LINUX_PYTHONS)
    layers = [index["sdk"], *index["backends"].values(), *(part for refs in index["linux"].values() for part in refs)]
    membership = {}
    for layer in {part["archive"] for part in layers}:
        with ZipFile(universal / layer) as archive:
            membership[layer] = set(archive.namelist())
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
    assert len(list((universal / ".runtimes").iterdir())) == 1
    assert (runtime.parent / "manifest.json").is_file()
    backend._runtime_path.cache_clear()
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
    assert not list((universal / ".runtimes").iterdir())


def test_loaded_sdk_without_module_file_requires_restart(tmp_path, monkeypatch):
    monkeypatch.setattr(backend, "_runtime_path", lambda root: tmp_path)
    monkeypatch.setitem(sys.modules, "computer_use", ModuleType("computer_use"))
    assert backend._runtime_status() == (None, "runtime_restart_required")


def test_runtime_finder_only_exposes_bundled_sdk_packages(tmp_path, monkeypatch):
    for name in ("computer_use", "packaging"):
        package = tmp_path / name
        package.mkdir()
        (package / "__init__.py").touch()
    original_path = list(sys.path)
    monkeypatch.setattr(sys, "meta_path", sys.meta_path.copy())
    backend._expose_runtime(tmp_path)
    finder = sys.meta_path[0]
    backend._expose_runtime(tmp_path)
    assert sys.meta_path.count(finder) == 1
    assert finder.find_spec("computer_use").origin == str(tmp_path / "computer_use/__init__.py")
    assert finder.find_spec("packaging") is None
    assert sys.path == original_path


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
