# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Release runtimes keep their own dependency tree across the Agent and MCP processes."""

import hashlib
import sys
import tomllib
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from computer_use.native import driver_exec

from computer_use_agent import AgentConfig, McpConfig


def test_desktop_includes_realtime_transport():
    root = Path(__file__).resolve().parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    extras = project["project"]["optional-dependencies"]
    assert "openjiuwen-computeruse[realtime]" in extras["desktop"]


@pytest.mark.parametrize("isolated", [False, True])
def test_bundled_mcp_preserves_interpreter_isolation_without_changing_custom_servers(monkeypatch, isolated):
    flags = SimpleNamespace(isolated=isolated, dont_write_bytecode=True)
    monkeypatch.setattr(driver_exec, "sys", SimpleNamespace(flags=flags))
    prefix = ("-I", "-B") if isolated else ()
    for options, args in (
        ({}, ("--with-browser", "--no-allow-global-input")),
        ({"browser_auto": False}, ("--no-allow-global-input",)),
        ({"browser": True}, ("--browser", "--browser-timeout-ms", "15000")),
    ):
        mcp = AgentConfig(allow_global_input=False, **options).mcp_config()
        assert mcp.command == sys.executable
        assert mcp.args == (*prefix, "-m", "computer_use_mcp", *args)
    custom = McpConfig(command="another-runtime", args=("serve",))
    assert AgentConfig(mcp=custom).mcp_config() is custom


@pytest.mark.parametrize("platform", ["arm64", "x86_64", "win32"])
def test_installers_include_the_agent_and_check_the_bundled_interpreter(monkeypatch, tmp_path, platform):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import desktop_macos
    import desktop_windows

    home = tmp_path / "openJiuwen CUA"
    archive = tmp_path / "embed.zip"
    binary = home / "python"
    calls = []

    def run(args, **opts):
        calls.append((list(map(str, args)), opts))
        if args[1:3] == ["pip", "install"]:
            cache = args[args.index("--target") + 1] / "mcp/__pycache__"
            cache.mkdir(parents=True)
            (cache / "types.cpython-313.pyc").touch()

    wheel = tmp_path / "sdk.whl"
    monkeypatch.setattr(desktop_macos.subprocess, "run", run)
    monkeypatch.setattr("shutil.which", lambda _: "uv")
    if platform == "win32":
        with zipfile.ZipFile(archive, "w") as files:
            files.writestr("python.exe", b"")
        monkeypatch.setattr(desktop_windows, "EMBED_SHA256", hashlib.sha256(archive.read_bytes()).hexdigest())
        cli = desktop_windows.runtime(home, archive, wheel)
        # The embedded interpreter must process the bundled pywin32.pth, even under -I.
        assert (binary / "python312._pth").read_text().splitlines() == [
            "python312.zip",
            ".",
            "Lib/site-packages",
            "import site",
        ]
        assert cli == binary / "Lib/site-packages/computer_use_agent/cli"
        binary /= "python.exe"
    else:
        interpreter = tmp_path / "standalone/bin/python3.12"
        interpreter.parent.mkdir(parents=True)
        interpreter.touch()
        (tmp_path / "standalone/lib").mkdir()
        desktop_macos.runtime(home, interpreter, wheel, platform)
        binary /= "bin/python3.12"
    command, options = next(call for call in calls if call[0][1:3] == ["pip", "install"])
    site = Path(command[command.index("--target") + 1])
    assert not (site / "mcp/__pycache__").exists()
    assert f"{wheel}[desktop,agent]" in command
    assert command[command.index("--only-binary") + 1] == ":all:"
    assert Path(command[command.index("--constraints") + 1]).is_file()
    if platform != "win32":
        assert options["env"]["MACOSX_DEPLOYMENT_TARGET"] == "14.0"
        arch = "aarch64" if platform == "arm64" else "x86_64"
        assert command[command.index("--python-platform") + 1] == f"{arch}-apple-darwin"
    assert any(cmd[:3] == [str(binary), "-I", "-B"] for cmd, _ in calls)


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("0.2.0", "0.2.0.0"),
        ("0.2.0b1", "0.2.0.1"),
        ("0.2.0rc12", "0.2.0.12"),
        ("0.2.0b1.post2", "0.2.0.2"),
        ("1.0.0.dev3", "1.0.0.3"),
    ],
)
def test_windows_file_version(monkeypatch, version, expected):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import desktop_windows

    assert desktop_windows.file_version(version) == expected


@pytest.mark.parametrize("version", ["0.2.0build", "0.2.0rc65536", "65536.0.0"])
def test_windows_file_version_rejects_invalid_components(monkeypatch, version):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import desktop_windows

    with pytest.raises(ValueError, match="Windows"):
        desktop_windows.file_version(version)
