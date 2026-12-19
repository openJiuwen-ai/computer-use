# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep the isolated desktop's credential, launcher, and readiness contracts local."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from computer_use_mcp import isolated


class _WindowsOs:
    """Present as Windows to ``isolated`` without flipping the process-wide ``os.name``.

    Patching ``isolated.os.name`` mutates the shared ``os`` module, so ``pathlib.Path``
    on Linux would try to build ``WindowsPath`` and crash pytest reporting.
    """

    name = "nt"

    def __getattr__(self, item):
        return getattr(os, item)


def test_launcher_quotes_paths_and_forwards_worker_arguments(tmp_path):
    root = tmp_path / "state dir"
    root.mkdir()
    launch = isolated._launcher_command(  # pylint: disable=protected-access
        18767,
        root,
        ("--allow-global-input", "--agent-display-name", "My Agent"),
        python=r"C:\Program Files\Python\python.exe",
    )
    assert launch == root / "launch.cmd"
    launcher = launch.read_text(encoding="utf-8")
    assert r'"C:\Program Files\Python\python.exe"' in launcher
    assert f'--state-dir "{root}"' in launcher
    assert '--worker-arg="--allow-global-input" --worker-arg="--agent-display-name" --worker-arg="My Agent"' in launcher
    assert "set PYTHONSAFEPATH=1" in launcher


def test_launcher_escapes_cmd_metacharacters_in_worker_arguments(tmp_path):
    launch = isolated._launcher_command(  # pylint: disable=protected-access
        1,
        tmp_path,
        ("--agent-display-name", 'Bot "A"%B'),
        python=r"C:\py.exe",
    )
    launcher = launch.read_text(encoding="utf-8")
    assert '--worker-arg="Bot ""A""%%B"' in launcher
    with pytest.raises(ValueError, match="newlines"):
        isolated._launcher_command(1, tmp_path, ("bad\nname",), python=r"C:\py.exe")  # pylint: disable=protected-access


def test_launch_task_registered_treats_access_denied_as_present(monkeypatch):
    class _Result:
        returncode = 1
        stdout = b""
        stderr = b"ERROR: Access is denied.\r\n"

    monkeypatch.setattr(isolated, "os", _WindowsOs())
    monkeypatch.setattr(isolated, "_system32", lambda name: name)
    monkeypatch.setattr(isolated.subprocess, "run", lambda *_args, **_kwargs: _Result())
    assert isolated.launch_task_registered() is True


def test_launch_task_xml_is_one_shot_not_resident():
    xml = isolated._task_xml(  # pylint: disable=protected-access
        r"C:\code\computer-use\.venv\Scripts\python.exe",
        r"C:\ProgramData\ComputerUseIsolated\bin\isolated_launcher.py",
        r"C:\Users\admin\.computer-use\isolated\launcher.json",
        r"DESKTOP\admin",
    )
    assert "<BootTrigger>" not in xml
    assert "isolated_daemon" not in xml
    assert r'Arguments>"C:\ProgramData\ComputerUseIsolated\bin\isolated_launcher.py"' in xml
    assert r"C:\Users\admin\.computer-use\isolated\launcher.json" in xml
    assert "-m computer_use_mcp.isolated_launcher" not in xml
    assert "<StateChange>RemoteConnect</StateChange>" in xml
    assert "EventID=21" in xml
    assert "<ExecutionTimeLimit>PT2M</ExecutionTimeLimit>" in xml
    assert "<UserId>DESKTOP\\admin</UserId>" in xml
    assert "<UserId>S-1-5-18</UserId>" in xml


def test_newest_request_matches_the_requested_port(tmp_path):
    from computer_use_mcp import isolated_daemon

    for index, port in enumerate((1111, 2222)):
        folder = tmp_path / f"session-{index}"
        folder.mkdir()
        (folder / "request.json").write_text(json.dumps({"port": port}), encoding="ascii")
    found = isolated_daemon._newest_request(tmp_path, 2222)  # pylint: disable=protected-access
    assert found is not None and found.parent.name == "session-1"


def test_target_session_prefers_the_new_session(monkeypatch):
    from computer_use_mcp import isolated_launcher

    sequence = [{1, 4}, {1, 4, 6}]
    monkeypatch.setattr(isolated_launcher, "_active_sessions", lambda *_args: sequence.pop(0))
    assert isolated_launcher._target_session(None, "admin", 1, {1, 4}) == 6  # pylint: disable=protected-access


def test_target_session_does_not_fall_back_to_preexisting_rdp(monkeypatch):
    from computer_use_mcp import isolated_launcher

    monkeypatch.setattr(isolated_launcher, "_active_sessions", lambda *_args: {1, 7})
    monkeypatch.setattr(isolated_launcher.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(isolated_launcher, "_READY_SECONDS", 0)
    assert isolated_launcher._target_session(None, "admin", 1, {1, 7}, timeout=0) is None  # pylint: disable=protected-access


def test_await_reported_child_session_reads_creator_id(tmp_path, monkeypatch):
    from computer_use_mcp import isolated_launcher

    (tmp_path / "session").write_text("42", encoding="ascii")
    monkeypatch.setattr(isolated_launcher.time, "sleep", lambda _seconds: None)
    assert isolated_launcher._await_reported_child_session(tmp_path, timeout=0) == 42  # pylint: disable=protected-access


def test_write_launch_request_records_preconnect_baseline(tmp_path, monkeypatch):
    monkeypatch.setattr(isolated, "active_user_session_ids", lambda _account: [7, 9])
    payload = isolated.write_launch_request(
        tmp_path, port=4242, console=1, account=r"DESKTOP\admin", mode="eval"
    )
    assert payload["baseline"] == [7, 9]
    assert payload["mode"] == "eval"
    saved = json.loads((tmp_path / "request.json").read_text(encoding="ascii"))
    assert saved["baseline"] == [7, 9]
    assert saved["port"] == 4242


def test_launcher_uses_request_baseline_not_startup_sessions(tmp_path, monkeypatch):
    """RemoteConnect often fires after the child is already in WTS; baseline must be pre-connect."""
    from computer_use_mcp import isolated_launcher

    folder = tmp_path / "session-new"
    folder.mkdir()
    (folder / "request.json").write_text(
        json.dumps({"port": 9, "baseline": []}),
        encoding="ascii",
    )
    (folder / "launch.cmd").write_text("@echo off\r\n", encoding="utf-8")
    (tmp_path / "launcher.json").write_text(
        json.dumps({"root": str(tmp_path), "user": "admin"}),
        encoding="ascii",
    )

    monkeypatch.setattr(isolated_launcher, "_wts", lambda: object())
    monkeypatch.setattr(isolated_launcher, "_console_session", lambda: 1)
    monkeypatch.setattr(isolated_launcher, "_active_sessions", lambda *_args: {49})
    monkeypatch.setattr(isolated_launcher, "_await_reported_child_session", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(isolated_launcher, "_target_session", lambda *_args, **_kwargs: 49)
    launched = {}

    def _launch_when_ready(session_id, command, working_directory, timeout=30):
        launched["session_id"] = session_id
        launched["command"] = command

    monkeypatch.setattr(isolated_launcher, "_launch_when_ready", _launch_when_ready)
    assert isolated_launcher.main([str(tmp_path / "launcher.json")]) == 0
    assert launched["session_id"] == 49
    assert (folder / "session").read_text(encoding="ascii") == "49"


def test_launch_when_ready_retries_missing_token(monkeypatch):
    from computer_use_mcp import isolated_launcher

    attempts = {"count": 0}

    def _flaky(_session_id, _command, _working_directory):
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise OSError(isolated_launcher.ERROR_NO_TOKEN, "no token")

    monkeypatch.setattr(isolated_launcher, "_launch", _flaky)
    monkeypatch.setattr(isolated_launcher.time, "sleep", lambda _seconds: None)
    isolated_launcher._launch_when_ready(9, "cmd", ".")  # pylint: disable=protected-access
    assert attempts["count"] == 3


def test_credential_rejects_incomplete_payload(tmp_path, monkeypatch):
    monkeypatch.setattr(isolated, "unprotect", lambda _value: json.dumps({"username": "admin"}).encode())
    (isolated.credential_path(tmp_path)).parent.mkdir(parents=True, exist_ok=True)
    isolated.credential_path(tmp_path).write_bytes(b"sealed")
    with pytest.raises(isolated.CredentialError, match="incomplete"):
        isolated.load_credential(tmp_path)


def test_credential_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(isolated, "protect", lambda value: b"sealed:" + value)
    monkeypatch.setattr(isolated, "unprotect", lambda value: value.removeprefix(b"sealed:"))
    credential = isolated.Credential(username="admin", domain="DESKTOP", password="secret", created="now")
    isolated.save_credential(credential, tmp_path)
    assert isolated.load_credential(tmp_path) == credential
    assert isolated.credential_path(tmp_path).read_bytes().startswith(b"sealed:")


def test_missing_credential_is_none(tmp_path, monkeypatch):
    monkeypatch.setattr(isolated, "unprotect", lambda _value: b"{}")
    assert isolated.load_credential(tmp_path) is None


def test_free_port_is_loopback_port():
    assert 1024 <= isolated._free_port() <= 65535  # pylint: disable=protected-access


class _Process:
    def __init__(self, returncode=None):
        self.returncode = returncode

    def poll(self):
        return self.returncode


def test_child_session_start_launches_native_host(tmp_path, monkeypatch):
    host = tmp_path / "computer-use-child-session.exe"
    host.write_bytes(b"host")
    launched = {}

    class _FakeProcess(_Process):
        def __init__(self, *args, **kwargs):
            launched["args"] = args
            launched["kwargs"] = kwargs
            super().__init__()

    monkeypatch.setattr(isolated, "os", _WindowsOs())
    monkeypatch.setattr(isolated, "_child_session_host", lambda: host)
    monkeypatch.setattr(isolated.subprocess, "Popen", _FakeProcess)
    monkeypatch.setattr(isolated.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)

    session = isolated.ChildSession(
        isolated.Credential("admin", "DESKTOP", "secret"),
        port=1,
        root=tmp_path / "session",
        start_program="explorer.exe",
        preview=False,
        topmost=True,
        preview_slot=2,
        size=isolated.DEFAULT_SIZE,
    )
    session.start()

    assert launched["args"][0] == [str(host)]
    environment = launched["kwargs"]["env"]
    assert environment["CUA_CHILD_USER"] == r"DESKTOP\admin"
    assert environment["CUA_CHILD_PASSWORD"] == "secret"
    assert environment["CUA_CHILD_START_PROGRAM"] == "explorer.exe"
    assert environment["CUA_CHILD_PREVIEW"] == "hidden"
    assert environment["CUA_CHILD_TOPMOST"] == "1"
    assert environment["CUA_CHILD_PREVIEW_SLOT"] == "2"
    assert "CUA_CHILD_PREVIEW_WIDTH" not in environment
    assert environment["CUA_CHILD_WIDTH"] == "1872"
    assert environment["CUA_CHILD_HEIGHT"] == "1248"
    assert "CUA_CHILD_AUTO_SIZE" not in environment
    assert "CUA_CHILD_PREVIEW_MATCH" not in environment
    assert "CUA_CHILD_PREVIEW_SCALE" not in environment
    assert environment["CUA_CHILD_LOG"] == str(session.log)
    assert session._process is not None  # pylint: disable=protected-access


def test_omitted_isolated_size_follows_the_screen(tmp_path, monkeypatch):
    host = tmp_path / "computer-use-child-session.exe"
    host.write_bytes(b"host")
    launched = {}

    class _FakeProcess(_Process):
        def __init__(self, *args, **kwargs):
            launched["kwargs"] = kwargs
            super().__init__()

    monkeypatch.setattr(isolated, "os", _WindowsOs())
    monkeypatch.setattr(isolated, "_child_session_host", lambda: host)
    monkeypatch.setattr(isolated.subprocess, "Popen", _FakeProcess)
    monkeypatch.setattr(isolated.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)

    session = isolated.ChildSession(
        isolated.Credential("admin", "DESKTOP", "secret"),
        port=1,
        root=tmp_path / "session-auto",
        start_program="explorer.exe",
    )
    session.start()
    environment = launched["kwargs"]["env"]
    assert environment["CUA_CHILD_AUTO_SIZE"] == "1"
    assert "CUA_CHILD_PREVIEW_WIDTH" not in environment
    assert "CUA_CHILD_PREVIEW_MATCH" not in environment
    assert "CUA_CHILD_WIDTH" not in environment
    assert "CUA_CHILD_HEIGHT" not in environment
    assert session._process is not None  # pylint: disable=protected-access


def test_isolated_preview_has_no_scale_mode():
    root = Path(__file__).resolve().parents[2]
    server = (root / "interface_adapter/mcp/server.py").read_text(encoding="utf-8")
    host = (root / "interface_adapter/mcp/isolated.py").read_text(encoding="utf-8")
    assert "--isolated-preview-scale" not in server
    assert "--isolated-preview-width" not in server
    assert "preview_scale" not in host
    assert "preview_width" not in host
    assert "CUA_CHILD_PREVIEW_SCALE" not in host


def test_wait_ready_returns_when_token_exists(tmp_path):
    session = isolated.ChildSession(
        isolated.Credential("admin", "DESKTOP", "secret"),
        port=1,
        root=tmp_path,
        start_program="cmd",
        timeout=1,
    )
    session._process = _Process()  # pylint: disable=protected-access
    (tmp_path / "token").write_text("abc", encoding="ascii")
    session.wait_ready()


def test_wait_ready_reports_creator_exit(tmp_path):
    session = isolated.ChildSession(
        isolated.Credential("admin", "DESKTOP", "secret"),
        port=1,
        root=tmp_path,
        start_program="cmd",
        timeout=1,
    )
    session._process = _Process(returncode=1)  # pylint: disable=protected-access
    session.log.write_text("ERROR the password was rejected\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="password was rejected"):
        session.wait_ready()


@pytest.mark.skipif(os.name != "nt", reason="Windows child sessions only")
def test_isolated_mode_requires_enrolled_credential(monkeypatch):
    monkeypatch.setattr(isolated, "load_credential", lambda *_args, **_kwargs: None)
    with pytest.raises(RuntimeError, match="setup` or `enroll"):
        isolated.run_isolated()


@pytest.mark.skipif(os.name != "nt", reason="Windows child sessions only")
def test_run_isolated_uses_request_json_and_not_daemon(tmp_path, monkeypatch):
    calls = {"daemon": 0}
    started = {}

    class _FakeSession:
        def __init__(self, credential, **kwargs):
            started.update(kwargs)
            self.root = Path(kwargs["root"])
            self.port = kwargs["port"]

        def start(self):
            (self.root / "token").write_text("ready", encoding="ascii")

        def wait_ready(self):
            assert (self.root / "token").is_file()

        def close(self):
            return None

    monkeypatch.setattr(
        isolated,
        "load_credential",
        lambda *_args, **_kwargs: isolated.Credential("admin", "DESKTOP", "secret"),
    )
    monkeypatch.setattr(isolated, "validate_logon", lambda *_args, **_kwargs: (True, 0))
    monkeypatch.setattr(isolated, "launch_task_registered", lambda: True)
    monkeypatch.setattr(isolated, "active_console_session", lambda: 1)
    monkeypatch.setattr(isolated, "state_directory", lambda *_args, **_kwargs: tmp_path)
    monkeypatch.setattr(isolated, "_free_port", lambda: 18767)
    monkeypatch.setattr(isolated, "ChildSession", _FakeSession)
    monkeypatch.setattr(isolated, "SETTLE_SECONDS", 0)
    monkeypatch.setattr(
        isolated,
        "daemon_request",
        lambda *_args, **_kwargs: calls.__setitem__("daemon", calls["daemon"] + 1) or {"ok": True},
    )
    monkeypatch.setattr(isolated.desktop_bridge, "connect", lambda port, root: None)
    monkeypatch.setattr(isolated, "_creation_lock", lambda: _nullcontext())

    isolated.run_isolated(preview=False, timeout=1)

    assert calls["daemon"] == 0
    assert started["start_program"] == "explorer.exe"
    assert (Path(started["root"]) / "launch.cmd").is_file()
    # request.json is removed after a successful wait_ready
    assert not (Path(started["root"]) / "request.json").exists()


class _nullcontext:
    def __enter__(self):
        return None

    def __exit__(self, *_args):
        return False


def test_enroll_saves_credential_without_registering_a_task(tmp_path, monkeypatch):
    saved = {}

    monkeypatch.setattr(isolated, "load_credential", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(isolated, "_account", lambda: ("admin", "DESKTOP"))
    monkeypatch.setattr("getpass.getpass", lambda _prompt: "secret")
    monkeypatch.setattr(isolated, "validate_logon", lambda credential: (True, 0))

    def _save(credential, root=None):
        saved["credential"] = credential
        saved["root"] = root

    monkeypatch.setattr(isolated, "save_credential", _save)

    isolated._enroll(["--state-dir", str(tmp_path)])  # pylint: disable=protected-access
    assert saved["credential"].username == "admin"
    assert saved["root"] == str(tmp_path)


def test_clean_removes_launch_task_and_legacy_daemon(monkeypatch, tmp_path):
    actions = []
    monkeypatch.setattr(isolated, "daemon_request", lambda *_args, **_kwargs: actions.append("stop") or {"ok": True})
    monkeypatch.setattr(isolated, "launch_task_registered", lambda: True)
    monkeypatch.setattr(isolated, "remove_bridge_task", lambda: actions.append("remove"))
    monkeypatch.setattr(isolated, "delete_credential", lambda *_args, **_kwargs: actions.append("credential"))
    monkeypatch.setattr(isolated, "state_directory", lambda *_args, **_kwargs: tmp_path)
    isolated._clean(["--state-dir", str(tmp_path)])  # pylint: disable=protected-access
    assert actions == ["stop", "remove", "credential"]


@pytest.mark.skipif(sys.platform != "win32", reason="Child session preview chrome is Windows-only")
def test_preview_stays_fixed_and_shows_the_whole_desktop(tmp_path):
    root = Path(__file__).resolve().parents[2]
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    source = root / "os_adapter/windows/Workers/ChildSession/Program.cs"
    probe = tmp_path / "preview-layout.exe"
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/define:PREVIEW_LAYOUT_TEST",
            f"/out:{probe}",
            "/reference:System.Windows.Forms.dll",
            "/reference:System.Drawing.dll",
            source,
        ],
        check=True,
        timeout=30,
    )
    completed = subprocess.run([probe], check=True, timeout=15, capture_output=True, text=True)
    assert "preview layout ok" in completed.stdout
    source_text = source.read_text(encoding="utf-8")
    assert "ScalePixel" not in source_text
    assert "CUA_CHILD_PREVIEW_SCALE" not in source_text
    assert "F2 for pixel" not in source_text
    assert "F2 for fit" not in source_text
    assert "double-click title for pixel" not in source_text
    assert "preview live pixel" not in source_text
    assert "DwmRegisterThumbnail" in source_text
    assert "preview live fit" in source_text
    assert "FitClientSize" in source_text
    assert "FormBorderStyle.Sizable" in source_text
    assert "MaximizeBox = true" in source_text
    assert "FormBorderStyle.FixedSingle" not in source_text
    assert "SetProcessDpiAwarenessContext" in source_text
    assert "NativeDesktopHost" in source_text
    assert "HideFromUser" in source_text
    assert "Opacity = 0" in source_text
    assert "FitInside" in source_text
    assert "PrintWindow" not in source_text
    assert "Location = new Point(-32000, -32000)" not in source_text.split("class NativeDesktopHost")[1].split("class DwmPreview")[0]
