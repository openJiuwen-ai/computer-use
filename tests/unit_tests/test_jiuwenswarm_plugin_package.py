# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Regression coverage for the unified JiuwenSwarm plugin archive."""

import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from zipfile import ZipFile

import pytest
from packaging.tags import parse_tag

from interface_adapter.plugins.jiuwenswarm import backend
from interface_adapter.plugins.jiuwenswarm.build_plugin import PLATFORMS, PYTHON_TAGS, SOURCE, build_plugin


def _wheel(directory: Path, abi: str, platform: str, *, staged: bool = True) -> Path:
    distribution = "openjiuwen_computeruse-0.0.1"
    tag = f"{abi}-{abi}-{platform}"
    path = directory / f"{distribution}-{tag}.whl"
    target = PLATFORMS[platform]
    files = {"driver": {"mode": 0o755}}
    if target.startswith("linux-") and staged:
        entries = ("__main__.py", "computer_use_linux/__main__.py")
        files.update({f"os_adapter/linux/.build/runtime/{entry}": {} for entry in entries})
    with ZipFile(path, "w") as runtime:
        runtime.writestr(f"{distribution}.dist-info/WHEEL", f"Tag: {tag}\n")
        runtime.writestr(f"{distribution}.dist-info/METADATA", "Name: openjiuwen-computeruse\nVersion: 0.0.1\n")
        runtime.write(SOURCE / "interface_adapter/mcp/session.py", "computer_use_mcp/session.py")
        runtime.writestr("computer_use/_resources/backend.json", json.dumps({"target": target, "files": files}))
        for entry in files:
            runtime.writestr(f"computer_use/_resources/{entry}", target)
        if target.startswith("linux-") and staged:
            runtime.writestr("computer_use/_resources/os_adapter/linux/.build/runtime/Pillow.dist-info/WHEEL", "")
        runtime.writestr("computer_use/interaction/read/accessibility/_ax_read.test.so", tag)
    return path


@pytest.fixture
def universal(tmp_path):
    wheels = [_wheel(tmp_path, abi, platform) for platform in PLATFORMS for abi in PYTHON_TAGS]
    output = tmp_path / "computer-use.zip"
    build_plugin(wheels, output)
    with ZipFile(output) as archive:
        root = tmp_path / "plugin"
        archive.extractall(root)
    return root


def test_one_archive_covers_each_platform_and_python(universal):
    manifest = json.loads((universal / "manifest.json").read_text())
    assert manifest["package"]["domain"] == "agentserver"
    assert (universal / manifest["extensions"][0]["module"]).is_file()
    index = json.loads((universal / "runtimes.json").read_text())
    assert set(index) == {f"{abi}-{abi}-{platform}" for platform in PLATFORMS for abi in PYTHON_TAGS}
    assert len(list((universal / "wheels").glob("*.whl"))) == len(index)


@pytest.mark.parametrize("platform", PLATFORMS)
def test_selects_only_the_matching_wheel_and_reuses_it(universal, platform, monkeypatch):
    tag = f"cp313-cp313-{platform}"
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag(tag)))
    runtime = backend._runtime_path(universal)
    assert (runtime / "computer_use/interaction/read/accessibility/_ax_read.test.so").read_text() == tag
    assert len(list((universal / ".runtimes").iterdir())) == 1
    assert (runtime.parent / "manifest.json").exists()
    backend._runtime_path.cache_clear()
    assert backend._runtime_path(universal) == runtime


def test_unsupported_interpreter_does_not_extract_a_wheel(universal, monkeypatch):
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag("cp315-cp315-win_amd64")))
    with pytest.raises(backend.UnsupportedRuntime):
        backend._runtime_path(universal)
    assert not (universal / ".runtimes").exists()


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

    host_tag = "cp313-cp313-manylinux_2_28_aarch64"
    monkeypatch.setattr(backend, "ROOT", universal)
    monkeypatch.setattr(backend, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(backend, "sys_tags", lambda: iter(parse_tag(host_tag)))
    monkeypatch.setattr(backend.platform, "machine", lambda: "aarch64")
    monkeypatch.setattr(paths, "linux_python", lambda: "/usr/bin/python3")
    monkeypatch.setattr(backend.subprocess, "check_output", lambda *args, **kwargs: "cpython-312\n")
    host = backend._runtime_path(universal)
    desktop = backend._linux_driver(universal, "/usr/bin/python3")
    assert not desktop.is_relative_to(host)
    assert (desktop / "__main__.py").read_text() == "linux-aarch64"
    environment = backend.worker_environment()
    assert environment["WORKSWARM_EXTENSION_RUNTIME_PATH"] == str(host)
    assert environment["COMPUTER_USE_PYTHON"] == "/usr/bin/python3"
    assert environment["COMPUTER_USE_LINUX_RUNTIME"] == str(desktop)
    assert len(list((universal / ".runtimes").iterdir())) == 2


def test_incomplete_matrix_cannot_be_published(tmp_path):
    output = tmp_path / "computer-use.zip"
    wheel = _wheel(tmp_path, "cp312", "macosx_14_0_arm64")
    with pytest.raises(ValueError, match="Missing plugin wheel tags"):
        build_plugin([wheel], output)
    assert not output.exists()


def test_linux_wheel_requires_an_offline_launchable_driver(tmp_path):
    wheel = _wheel(tmp_path, "cp312", "manylinux_2_28_x86_64", staged=False)
    with pytest.raises(ValueError, match="staged desktop Python runtime"):
        build_plugin([wheel], tmp_path / "computer-use.zip")
