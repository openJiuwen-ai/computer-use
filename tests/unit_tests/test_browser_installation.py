# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Only executable installations from absolute paths qualify for automatic discovery."""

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
