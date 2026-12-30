# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Panel rebuilds reuse a matching Electron runtime instead of downloading it again."""

import json
import plistlib
from pathlib import Path

from computer_use_agent.cli import desktop_build


def _runtime(root: Path, version: str, marker: bytes) -> None:
    module = root / "node_modules" / "electron"
    binary = module / "dist" / "electron"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(marker)
    (module / "path.txt").write_text("electron", encoding="utf-8")
    (module / "package.json").write_text(json.dumps({"version": version}), encoding="utf-8")
    (root / "dist").mkdir()
    (root / "dist" / "main.js").write_text("panel", encoding="utf-8")


def test_rebuild_reuses_matching_cached_electron(tmp_path):
    cache = tmp_path / "desktop"
    previous = cache / "old"
    stage = tmp_path / "stage"
    _runtime(previous, "44.7.0", b"cached-electron")
    target = stage / "node_modules" / "electron"
    target.mkdir(parents=True)
    (target / "package.json").write_text(json.dumps({"version": "44.7.0"}), encoding="utf-8")

    desktop_build._reuse_electron(stage, cache)

    assert (target / "path.txt").read_text(encoding="utf-8") == "electron"
    assert (target / "dist" / "electron").read_bytes() == b"cached-electron"


def test_rebuild_does_not_reuse_a_different_electron_version(tmp_path):
    cache = tmp_path / "desktop"
    previous = cache / "old"
    stage = tmp_path / "stage"
    _runtime(previous, "43.0.0", b"old-electron")
    target = stage / "node_modules" / "electron"
    target.mkdir(parents=True)
    (target / "package.json").write_text(json.dumps({"version": "44.7.0"}), encoding="utf-8")

    desktop_build._reuse_electron(stage, cache)

    assert not (target / "dist").exists()


def test_installer_resources_do_not_require_developer_tools(monkeypatch, tmp_path):
    import pytest

    from scripts.desktop_ui import copy_ui

    monkeypatch.setenv("JIUWEN_CUA_DESKTOP_ROOT", str(tmp_path))
    monkeypatch.setattr(desktop_build, "_prepare", lambda: pytest.fail("npm"))
    monkeypatch.setattr(desktop_build, "panel_executable", lambda: pytest.fail("swiftc"))
    source = tmp_path / "desktop"
    (source / "dist").mkdir(parents=True)
    for name in ("dist/main.js", "index.html", "dropdown.html", "package.json", "panel.css"):
        (source / name).touch()
    copy_ui(source, tmp_path / "ui")
    dropdown = tmp_path / "ui/dropdown.html"
    assert dropdown.is_file()
    for platform, executable in [
        ("win32", "electron/electron.exe"),
        ("darwin", "Electron.app/Contents/MacOS/Electron"),
    ]:
        monkeypatch.setattr(desktop_build.sys, "platform", platform)
        with pytest.raises(desktop_build.DesktopBuildError):
            desktop_build.desktop_command()
        for name in ("openJiuwen CUA.app/Contents/MacOS/JiuwenCUA", executable):
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        command = desktop_build.desktop_command()
        assert command[:2] == [str(tmp_path / executable), str(tmp_path / "ui")]
        assert "--native" in command
        if platform == "darwin":
            assert command[command.index("--native") + 1] == str(tmp_path / "openJiuwen CUA.app")
        dropdown.unlink()
        with pytest.raises(desktop_build.DesktopBuildError):
            desktop_build.desktop_command()
        dropdown.touch()


def test_installer_signs_the_product_named_microphone_app(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import desktop_macos

    app = tmp_path / "volume/openJiuwen CUA.app"
    home = app / "Contents/Resources"
    home.mkdir(parents=True)
    calls = []
    monkeypatch.setattr(desktop_macos, "run", lambda *args: calls.append(args))
    monkeypatch.setattr(desktop_macos, "build_ui", lambda *args: None)
    monkeypatch.setattr(desktop_macos.shutil, "which", lambda name: str(tmp_path / "bin" / name))
    monkeypatch.setattr(desktop_macos.subprocess, "run", lambda args, **kwargs: calls.append(tuple(args)))
    cli = Path(desktop_build.__file__).parent
    panel = desktop_macos.frontend(home, cli, None, tmp_path, "arm64")
    assert panel == home / "openJiuwen CUA.app"
    assert any(args[:2] == ("xcrun", "clang") and args[-1] == home / "ui/dist/glass.node" for args in calls)
    swift = next(args for args in calls if args[:2] == ("/usr/bin/xcrun", "swiftc"))
    assert "-O" in swift and "-whole-module-optimization" in swift
    desktop_macos.launcher(app, "arm64", "1.0")
    for bundle, suffix in ((panel, "panel"), (app, "desktop")):
        info = plistlib.loads((bundle / "Contents/Info.plist").read_bytes())
        assert info["CFBundleIdentifier"] == f"com.openjiuwen.cua.{suffix}"
        assert info["CFBundleDisplayName"] == info["CFBundleName"] == bundle.stem
    desktop_macos.sign_app(app, tmp_path, "test", panel)
    signed = [args for args in calls if args[:2] == ("codesign", "--force")]
    audio = tmp_path / "audio.plist"
    assert plistlib.loads(audio.read_bytes())["com.apple.security.device.audio-input"] is True
    assert signed[-2][-3:] == ("--entitlements", audio, panel)
    assert signed[-1][-3:] == ("--entitlements", audio, app)
    assert all(audio not in args for args in signed[:-2])


def test_swiftpm_build_and_product_path_share_the_packaging_architecture(tmp_path, monkeypatch):
    from computer_use_native_tools import native, pointer

    calls = []

    def swift(tool, args, *unused):
        assert tool == "swift"
        calls.append(args)
        return str(tmp_path)

    monkeypatch.setattr(native.sys, "platform", "darwin")
    monkeypatch.setattr(native.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(native, "run", swift)
    monkeypatch.setattr(native, "_bundle_macos_driver", lambda root, binary: binary)
    monkeypatch.setattr(pointer, "generate_pointer_assets", lambda **kw: None)
    assert native.build_mac_os(root=tmp_path) == tmp_path / "computer-use-driver"
    assert calls == [
        ["build", "-c", "release", "--arch", "x86_64"],
        ["build", "-c", "release", "--arch", "x86_64", "--show-bin-path"],
    ]
