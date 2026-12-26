# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Only executable installations from absolute paths qualify for automatic discovery."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from computer_use_browser import chrome


def _binary(path):
    path.parent.mkdir(parents=True)
    path.touch(mode=0o755)
    return str(path)


def test_windows_discovers_native_installation_and_rejects_relative_roots(tmp_path, monkeypatch):
    monkeypatch.setattr(chrome, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.chdir(tmp_path)
    suffix = "Google/Chrome/Application/chrome.exe"
    _binary(tmp_path / "wrong" / suffix)
    expected = _binary(tmp_path / "user" / suffix)
    monkeypatch.setenv("PROGRAMW6432", "wrong")
    monkeypatch.setenv("PROGRAMFILES", "")
    monkeypatch.delenv("PROGRAMFILES(X86)", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "user"))
    assert chrome.chrome_binary(None) == expected
    native = _binary(tmp_path / "native" / suffix)
    monkeypatch.setenv("PROGRAMW6432", str(tmp_path / "native"))
    assert chrome.chrome_binary(None) == native


def test_explicit_executable_takes_priority_and_missing_path_does_not_fall_back(tmp_path):
    binary = tmp_path / "test" / "chrome"
    assert chrome.chrome_binary(_binary(binary)) == str(binary.resolve())
    with pytest.raises(FileNotFoundError):
        chrome.chrome_binary(str(tmp_path / "missing"))


def test_edge_selection_is_explicit_and_does_not_override_chrome(tmp_path, monkeypatch):
    monkeypatch.setattr(chrome, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(chrome.shutil, "which", lambda name: None)
    for name in ("PROGRAMW6432", "PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path))
    installed = _binary(tmp_path / "Google/Chrome/Application/chrome.exe")
    with pytest.raises(FileNotFoundError, match="Edge"):
        chrome.chrome_binary("msedge")
    edge = _binary(tmp_path / "Microsoft/Edge/Application/msedge.exe")
    assert chrome.chrome_binary("msedge") == edge
    assert chrome.chrome_binary(None) == installed
    (tmp_path / "Google/Chrome/Application/chrome.exe").unlink()
    assert chrome.chrome_binary(None) == edge


def test_edge_user_installation_on_macos(tmp_path, monkeypatch):
    monkeypatch.setattr(chrome, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(chrome.Path, "home", lambda: tmp_path)
    app = tmp_path / "Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
    _binary(app)
    monkeypatch.setattr(chrome.Path, "is_file", lambda path: path == app)
    assert chrome.chrome_binary("msedge") == str(app)


def test_edge_on_path_after_chromium(monkeypatch):
    monkeypatch.setattr(chrome, "sys", SimpleNamespace(platform="linux"))
    paths = {"microsoft-edge-stable": "/opt/msedge", "chromium": "/opt/chromium"}
    monkeypatch.setattr(chrome.shutil, "which", paths.get)
    assert chrome.chrome_binary("msedge") == paths["microsoft-edge-stable"]
    assert chrome.chrome_binary(None) == paths["chromium"]
    del paths["chromium"]
    assert chrome.chrome_binary(None) == paths["microsoft-edge-stable"]


def test_macos_path_alias_resolves_to_bundle_executable(tmp_path, monkeypatch):
    if chrome.sys.platform != "darwin":
        pytest.skip("macOS bundle symlinks")
    app = tmp_path / "Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
    alias = tmp_path / "msedge"
    alias.symlink_to(_binary(app))
    monkeypatch.setattr(chrome.Path, "is_file", lambda path: False)
    monkeypatch.setattr(chrome.shutil, "which", lambda name: str(alias) if name == "msedge" else None)
    assert chrome.chrome_binary("msedge") == str(app.resolve())


def test_cold_browser_can_publish_its_port_after_twenty_seconds(monkeypatch, tmp_path):
    async def exercise():
        loop = asyncio.get_running_loop()
        clock = loop.time
        offset = 0
        monkeypatch.setattr(loop, "time", lambda: clock() + offset)

        async def launch(binary, directory, *args, **kwargs):
            profile = Path(directory.removeprefix("--user-data-dir="))

            def ready():
                nonlocal offset
                offset = 50
                (profile / "DevToolsActivePort").write_text("8123\n/devtools/browser/test", encoding="ascii")

            loop.call_soon(ready)
            return SimpleNamespace(returncode=None)

        monkeypatch.setattr(asyncio, "create_subprocess_exec", launch)
        managed = chrome.ManagedChrome()
        try:
            url = await managed.start(_binary(tmp_path / "test/browser"), headless=True)
            assert url == "ws://127.0.0.1:8123/devtools/browser/test"
        finally:
            managed.process = None
            await managed.close()

    asyncio.run(exercise())
