# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import hashlib
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
import setuptools
from computer_use import paths
from computer_use_native_tools import native

MAC_DRIVER = "os_adapter/macos/.build/Jiuwen CUA.app/Contents/MacOS/computer-use-driver"
MAC_PARENT_DRIVER = "os_adapter/macos/.build/parent/computer-use-driver"
MAC_TAG = "macosx_14_0_arm64"

ROOT = Path(__file__).resolve().parents[3]


def test_macos_source_parent_build_publishes_the_executable_selected_by_the_sdk(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("COMPUTER_USE_MACOS_DRIVER", "parent")
    package = tmp_path / "os_adapter/macos/Package.swift"
    package.parent.mkdir(parents=True)
    package.touch()
    glyph = package.parent / "Resources/agent-pointer/glyphs/text.png"
    glyph.parent.mkdir(parents=True)
    glyph.write_bytes(b"pointer glyph")
    (tmp_path / "pyproject.toml").touch()
    binary = package.parent / ".build/arm64-apple-macosx/release/computer-use-driver"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"native driver")
    binary.chmod(0o755)
    commands = []

    def run(command, args, cwd=None, capture=False):
        commands.append((command, args, cwd))
        return str(binary.parent) if capture else None

    monkeypatch.setattr(native, "run", run)
    monkeypatch.setattr("computer_use_native_tools.pointer.generate_pointer_assets", lambda *, root, target: None)
    monkeypatch.setattr(native, "_bundle_macos_driver", lambda *_: pytest.fail("Parent mode must use the Swift executable"))

    output = native.build_native(tmp_path)
    assert output == tmp_path / MAC_PARENT_DRIVER
    assert (output.parent / "agent-pointer/glyphs/text.png").read_bytes() == glyph.read_bytes()
    assert output.read_bytes() == binary.read_bytes() and os.access(output, os.X_OK)
    assert paths.native_driver(root=tmp_path) == {"command": str(output), "args": []}
    assert commands == [
        ("swift", ["build", "-c", "release"], package.parent),
        ("swift", ["build", "-c", "release", "--show-bin-path"], package.parent),
    ]

    monkeypatch.delenv("COMPUTER_USE_MACOS_DRIVER")
    assert paths.native_driver(root=tmp_path)["command"] == str(tmp_path / MAC_DRIVER)


def test_macos_wheel_build_uses_the_release_bundle_with_parent_mode_set(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("COMPUTER_USE_MACOS_DRIVER", "parent")
    monkeypatch.setattr("computer_use_native_tools.backend_artifacts.host_target", lambda: "macos-arm64")
    executable = tmp_path / "source" / MAC_DRIVER
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"signed bundle driver")
    build = Mock(return_value=executable)
    monkeypatch.setattr(native, "build_mac_os", build)

    output = tmp_path / "wheel"
    native.bundle_wheel_backend(tmp_path / "source", output, MAC_TAG)

    build.assert_called_once_with(tmp_path / "source", configuration="release")
    assert (output / MAC_DRIVER).read_bytes() == executable.read_bytes()
    assert list(json.loads((output / "backend.json").read_text())["files"]) == [MAC_DRIVER]


def test_macos_parent_permissions_check_runs_the_executable_directly(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("COMPUTER_USE_MACOS_DRIVER", "parent")
    (tmp_path / "pyproject.toml").touch()
    package = tmp_path / "os_adapter/macos/Package.swift"
    package.parent.mkdir(parents=True)
    package.touch()
    executable = str(tmp_path / MAC_PARENT_DRIVER)
    status = {"accessibility": True, "screenCapture": True, "input": True, "executable": executable}
    run = Mock(return_value=subprocess.CompletedProcess([], 0, stdout=json.dumps(status)))
    monkeypatch.setattr(subprocess, "run", run)

    assert native.read_permissions(request=True, root=tmp_path) == status
    run.assert_called_once_with(
        [executable, "--check-permissions"], stdout=subprocess.PIPE, text=True, timeout=None,
    )


def test_macos_permission_ui_is_only_entered_from_explicit_app_startup():
    source = ROOT / "os_adapter/macos/Sources"
    guide_entries = {}
    for file in source.rglob("*.swift"):
        code = file.read_text(encoding="utf-8")
        guide_calls = code.count("PermissionGuide.") + code.count(".guideOnce()")
        if guide_calls:
            guide_entries[file.relative_to(source).as_posix()] = guide_calls
    assert guide_entries == {"Runtime/main.swift": 1}


@pytest.fixture
def source_builder(monkeypatch):
    monkeypatch.delenv("COMPUTER_USE_BACKEND_ARCHIVE", raising=False)
    monkeypatch.delenv("COMPUTER_USE_BACKEND_DIR", raising=False)
    monkeypatch.setattr(setuptools, "setup", lambda **_: None)
    return runpy.run_path(str(ROOT / "setup.py"))


def test_wheel_resources_keep_the_native_event_shim_and_sdist_keeps_the_declared_xctest_target(source_builder, tmp_path):
    import subprocess
    import tarfile

    output = tmp_path / "resources"
    manifest = source_builder["BuildWithResources"].copy_source_resources(output)
    shims = [
        Path("os_adapter/macos/Sources") / name / path
        for name in ("AppKitFocusEvent", "FrameRingBridge")
        for path in (f"{name}.m", f"include/{name}.h")
    ]
    for relative in shims:
        original = (ROOT / relative).read_bytes()
        assert manifest[relative.as_posix()] == hashlib.sha256(original).hexdigest()
        assert (output / relative).read_bytes() == original

    subprocess.run([sys.executable, "-m", "build", "--sdist", "--no-isolation", "--outdir", tmp_path], cwd=ROOT, check=True)
    archive, = tmp_path.glob("*.tar.gz")
    with tarfile.open(archive) as distribution:
        paths = {Path(member).parts[1:] for member in distribution.getnames()}
    test_sources = list((ROOT / "os_adapter/macos/Tests").rglob("*.swift"))
    assert test_sources
    assert all(test.relative_to(ROOT).parts in paths for test in test_sources)
    assert all(shim.parts in paths for shim in shims)


def test_local_release_wheel_preserves_selected_native_artifacts(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    release = runpy.run_path(str(ROOT / "scripts/distribution.py"))["build_wheels"]
    for name in ("artifact_name", "engine_artifact_name"):
        monkeypatch.setitem(release.__globals__, name, lambda *_args: "artifact")
    for name in ("inspect_archive", "check_archive"):
        monkeypatch.setitem(release.__globals__, name, lambda *_args, **_kwargs: None)
    source = tmp_path / "source"
    source.mkdir()

    def build(args, *, env, check):
        assert env["COMPUTER_USE_BACKEND_ARCHIVE"] and env["COMPUTER_USE_SDK_NATIVE_ARCHIVE"]
        wheel_dir = Path(args[args.index("--outdir") + 1])
        (wheel_dir / "native.whl").touch()

    monkeypatch.setattr(subprocess, "run", build)
    result = tmp_path / "result"
    release(source, ["linux-x86_64"], result, backend_directory=tmp_path)
    assert (result / "native.whl").is_file()
