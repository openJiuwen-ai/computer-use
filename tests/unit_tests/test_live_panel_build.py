# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The native panel must be usable from installed packages without leaking provider settings."""

import os
import plistlib
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from PIL import Image

from computer_use_agent.cli import panel_build


@pytest.fixture
def mac(tmp_path_factory, monkeypatch):
    # Keep the nested bundle and source digest within Windows path limits.
    tmp_path = tmp_path_factory.mktemp("mac")
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(panel_build.platform, "mac_ver", lambda: ("14.0", (), "arm64"))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "JiuwenCUA.png").write_bytes((panel_build._SOURCES / "JiuwenCUA.png").read_bytes())
    monkeypatch.setattr(panel_build, "_SOURCES", sources)
    (sources / "Main.swift").write_text("@main struct Panel {}")
    (sources / "Mic.swift").write_text("struct Mic {}")
    calls = []

    def run(command, *, env, check, **kwargs):
        assert check and env.get("HOME") == str(tmp_path)
        assert not {
            "QWEN_API_KEY",
            "QWEN_BASE_URL",
            "OTHER_TOKEN",
            "DASHSCOPE_API_KEY",
            "DASHSCOPE_WORKSPACE_ID",
        }.intersection(env)
        calls.append(command)
        if command[0] == "/usr/bin/xcrun":
            executable = Path(command[command.index("-o") + 1])
            executable.write_bytes(b"synthetic")
            executable.chmod(0o755)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setenv("QWEN_API_KEY", "placeholder")
    monkeypatch.setenv("QWEN_BASE_URL", "placeholder")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "placeholder")
    monkeypatch.setenv("DASHSCOPE_WORKSPACE_ID", "placeholder")
    monkeypatch.setenv("OTHER_TOKEN", "placeholder")
    monkeypatch.setattr(subprocess, "run", run)
    return sources, calls


def test_signed_bundle_is_cached_by_source_and_target(mac, monkeypatch):
    sources, calls = mac
    first = panel_build.panel_executable()
    assert first.is_file() and os.access(first, os.X_OK)
    plist = plistlib.loads((first.parents[1] / "Info.plist").read_bytes())
    assert first.parents[2].name == "openJiuwen CUA.app"
    assert first.name == "JiuwenCUA"
    assert plist["CFBundleName"] == "openJiuwen CUA"
    assert plist["CFBundleDisplayName"] == first.parents[2].stem
    assert plist["CFBundleExecutable"] == first.name
    assert plist["CFBundleIdentifier"] == "com.openjiuwen.cua.panel"
    resources = first.parents[1] / "Resources"
    assert (resources / "JiuwenCUA.png").read_bytes() == (sources / "JiuwenCUA.png").read_bytes()
    with Image.open(resources / plist["CFBundleIconFile"]) as icon:
        assert icon.format == "ICNS"
    assert plist["LSUIElement"] and "麦克风" in plist["NSMicrophoneUsageDescription"]
    assert "本机" in plist["NSMicrophoneUsageDescription"]
    assert "实时模式" in plist["NSMicrophoneUsageDescription"] and "原始语音" in plist["NSMicrophoneUsageDescription"]
    assert "NSSpeechRecognitionUsageDescription" not in plist
    assert calls[0][:5] == ["/usr/bin/xcrun", "swiftc", "-swift-version", "5", "-parse-as-library"]
    assert {Path(str(arg)).name for arg in calls[0] if str(arg).endswith(".swift")} == {"Main.swift", "Mic.swift"}
    assert calls[1][:4] == ["/usr/bin/codesign", "--force", "--sign", "-"]
    assert calls[2][:3] == ["/usr/bin/codesign", "--verify", "--strict"]
    assert panel_build.panel_executable() == first
    assert len(calls) == 3

    (sources / "Mic.swift").write_text("struct Input {}")
    second = panel_build.panel_executable()
    assert second != first and first.is_file()
    assert len(calls) == 6
    monkeypatch.setattr(panel_build.platform, "machine", lambda: "another-arch")
    assert panel_build.panel_executable() != second


def test_replacing_the_logo_changes_the_cached_bundle(mac):
    sources, _ = mac
    first = panel_build.panel_executable()
    logo = sources / "JiuwenCUA.png"
    # Valid PNG files may have identical pixel data and different trailing bytes.
    logo.write_bytes(logo.read_bytes() + b"\n")
    second = panel_build.panel_executable()
    assert first != second
    assert (second.parents[1] / "Resources/JiuwenCUA.png").read_bytes() == logo.read_bytes()


def test_signing_error_does_not_publish_a_partial_app(mac, monkeypatch):
    _, calls = mac
    run = subprocess.run

    def fail_verify(command, **kwargs):
        if "--verify" in command:
            raise subprocess.CalledProcessError(1, command, stderr="verification failed")
        return run(command, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", fail_verify)
        with pytest.raises(RuntimeError, match="签名"):
            panel_build.panel_executable()

    assert not list(Path.home().rglob("*.app"))
    assert panel_build.panel_executable().is_file()
    assert sum(call[0] == "/usr/bin/xcrun" for call in calls) == 2


def test_platform_and_missing_sources_fail_before_compiling(mac, monkeypatch):
    sources, calls = mac
    monkeypatch.setattr(panel_build, "_SOURCES", sources / "missing")
    with pytest.raises(FileNotFoundError, match="Swift"):
        panel_build.panel_executable()
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(RuntimeError, match="macOS"):
        panel_build.panel_executable()
    assert not calls


def test_panel_entry_and_sources_are_in_packaging_metadata():
    root = Path(__file__).resolve().parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    assert not {"jiuwen-cua", "jiuwen-cua-voice"}.intersection(project["project"]["scripts"])
    assert project["project"]["scripts"]["openjiuwen-cua"] == "computer_use_agent.cli.live:main"
    assert project["project"]["scripts"]["computer-use-realtime"] == "computer_use_agent.cli.realtime:cli"
    entries = project["tool"]["setuptools"]["package-data"]["computer_use_agent.cli"]
    assert {"config.example.yaml", "panel/*.swift", "panel/JiuwenCUA.png"}.issubset(entries)
    assert (root / "computer_use_agent/cli/config.example.yaml").is_file()
    manifest = (root / "MANIFEST.in").read_text(encoding="utf-8")
    assert "include computer_use_agent/cli/config.example.yaml" in manifest.splitlines()
    assert "recursive-include computer_use_agent/cli/panel *.swift" in manifest
    assert "include computer_use_agent/cli/panel/JiuwenCUA.png" in manifest

    assert "computer_use_agent.live" not in project["tool"]["setuptools"]["package-data"]
    assert "computer_use_agent/live" not in manifest
    for fixture in ("Browser.swift", "cars.html", "studio.html"):
        assert (root / "tests/manual/live" / fixture).is_file()
        assert not (root / "computer_use_agent/live" / fixture).exists()
    assert "live" in project["project"]["optional-dependencies"]
