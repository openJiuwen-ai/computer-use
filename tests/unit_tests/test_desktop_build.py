# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Desktop runtime reuse and installer packaging."""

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
        for name in ("Panel.app/Contents/MacOS/JiuwenCUA", executable):
            path = tmp_path / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        command = desktop_build.desktop_command()
        assert command[:2] == [str(tmp_path / executable), str(tmp_path / "ui")]
        assert "--native" in command
        if platform == "darwin":
            assert str(tmp_path / "Panel.app") in command
        dropdown.unlink()
        with pytest.raises(desktop_build.DesktopBuildError):
            desktop_build.desktop_command()
        dropdown.touch()


def test_macos_installer_signs_only_desktop_and_panel_for_audio_input(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import desktop_macos

    app = tmp_path / "openJiuwen CUA.app"
    home = app / "Contents/Resources"
    home.mkdir(parents=True)
    signatures = {}

    def capture_signature(*args):
        if "--sign" not in args:
            return
        path = args[-1]
        plist = args[args.index("--entitlements") + 1] if "--entitlements" in args else None
        signatures[path] = plistlib.loads(plist.read_bytes()) if plist else {}

    monkeypatch.setattr(desktop_macos, "run", capture_signature)
    desktop_macos.sign_app(app, tmp_path, "test-identity")

    audio = {path for path, rights in signatures.items() if rights.get("com.apple.security.device.audio-input") is True}
    assert audio == {app, home / "Panel.app"}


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
