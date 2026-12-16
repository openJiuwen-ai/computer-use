# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run the MCP host in a Windows child session (an independent desktop).

The interactive desktop already authenticated the user, but Windows does not
expose that credential to a second interactive logon: RDP SSO can pass NLA and
still leave the child session at LogonUI.  The password is therefore enrolled
once, protected with DPAPI, and reused for every later session.

The child session is created by ``computer-use-child-session.exe`` (MsRdp
ActiveX with ``ConnectToChildSession``).  Child sessions ignore RDP
``StartProgram`` for the bridge host, so a one-shot SYSTEM scheduled task
(RemoteConnect / session logon) runs ``isolated_launcher`` to
``CreateProcessAsUser`` ``launch.cmd``, then exits—no resident broker
process.  The outer MCP process only relays stdio; closing the RDP control
ends the session.
"""

import argparse
import atexit
import ctypes
import json
import logging
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import desktop_bridge

_LOG = logging.getLogger(__name__)


def _say(message=""):
    _LOG.info("%s", message)


def _warn(message):
    _LOG.warning("%s", message)


def _system32(name):
    return str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / name)


def _powershell():
    return str(
        Path(os.environ.get("SystemRoot", r"C:\Windows"))
        / "System32"
        / "WindowsPowerShell"
        / "v1.0"
        / "powershell.exe"
    )


def _child_session_host():
    """Resolve the WinForms RDP host next to the Windows driver."""
    override = os.environ.get("CUA_CHILD_SESSION_HOST")
    if override:
        path = Path(override)
        if not path.is_file():
            raise RuntimeError(f"Isolated desktop host is missing: {path}")
        return path
    from computer_use.paths import native_driver

    path = Path(native_driver()["command"]).with_name("computer-use-child-session.exe")
    if not path.is_file():
        raise RuntimeError(
            "Isolated desktop host is missing. Rebuild the Windows backend with computer-use-build."
        )
    return path


DEFAULT_SIZE = (1872, 1248)
PREVIEW_SCALE_PIXEL = "pixel"
PREVIEW_SCALE_FIT = "fit"
PREVIEW_SCALES = (PREVIEW_SCALE_PIXEL, PREVIEW_SCALE_FIT)


def normalize_preview_scale(value) -> str:
    """Return ``fit`` (whole desktop scaled into the window) or ``pixel`` (1:1); unknown values become fit."""
    if isinstance(value, str) and value.strip().casefold() == PREVIEW_SCALE_PIXEL:
        return PREVIEW_SCALE_PIXEL
    return PREVIEW_SCALE_FIT
CONSOLE_LOGON = 2  # LOGON32_LOGON_INTERACTIVE
DEFAULT_PROVIDER = 0
CRYPTPROTECT_UI_FORBIDDEN = 0x1
READY_TIMEOUT_SECONDS = 120
SETTLE_SECONDS = 4


class CredentialError(RuntimeError):
    """The stored credential is missing, corrupt, or no longer accepted."""


@dataclass(frozen=True)
class Credential:
    username: str
    domain: str
    password: str
    created: str = ""

    @property
    def account(self):
        return f"{self.domain}\\{self.username}" if self.domain else self.username


def state_directory(root=None):
    return Path(root) if root else Path.home() / ".computer-use" / "isolated"


def credential_path(root=None):
    return state_directory(root) / "credential.bin"


if os.name == "nt":
    from ctypes import wintypes

    class _DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

    def _crypt32():
        library = ctypes.WinDLL("crypt32", use_last_error=True)
        library.CryptProtectData.argtypes = [
            ctypes.POINTER(_DataBlob),
            wintypes.LPCWSTR,
            ctypes.POINTER(_DataBlob),
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(_DataBlob),
        ]
        library.CryptProtectData.restype = wintypes.BOOL
        library.CryptUnprotectData.argtypes = [
            ctypes.POINTER(_DataBlob),
            ctypes.POINTER(wintypes.LPWSTR),
            ctypes.POINTER(_DataBlob),
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(_DataBlob),
        ]
        library.CryptUnprotectData.restype = wintypes.BOOL
        return library

    def _kernel32():
        library = ctypes.WinDLL("kernel32", use_last_error=True)
        library.LocalFree.argtypes = [ctypes.c_void_p]
        library.LocalFree.restype = ctypes.c_void_p
        library.CloseHandle.argtypes = [wintypes.HANDLE]
        library.CloseHandle.restype = wintypes.BOOL
        return library

    def _blob(data):
        buffer = (ctypes.c_byte * len(data)).from_buffer_copy(data)
        return _DataBlob(len(data), buffer), buffer

    def protect(data):
        crypt32, kernel32 = _crypt32(), _kernel32()
        source, keepalive = _blob(data)  # noqa: RUF059 - keeps the ctypes buffer alive
        result = _DataBlob()
        if not crypt32.CryptProtectData(
            ctypes.byref(source), "computer-use isolated desktop", None, None, None,
            CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(result),
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return ctypes.string_at(result.pbData, result.cbData)
        finally:
            kernel32.LocalFree(ctypes.cast(result.pbData, ctypes.c_void_p))

    def unprotect(data):
        crypt32, kernel32 = _crypt32(), _kernel32()
        source, keepalive = _blob(data)  # noqa: RUF059 - keeps the ctypes buffer alive
        result = _DataBlob()
        if not crypt32.CryptUnprotectData(
            ctypes.byref(source), None, None, None, None, CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(result)
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return ctypes.string_at(result.pbData, result.cbData)
        finally:
            kernel32.LocalFree(ctypes.cast(result.pbData, ctypes.c_void_p))

    def validate_logon(credential):
        """Return ``(accepted, winerror)`` for the stored interactive credential."""
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        advapi32.LogonUserW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.HANDLE),
        ]
        advapi32.LogonUserW.restype = wintypes.BOOL
        token = wintypes.HANDLE()
        accepted = advapi32.LogonUserW(
            credential.username, credential.domain, credential.password, CONSOLE_LOGON, DEFAULT_PROVIDER,
            ctypes.byref(token),
        )
        if accepted:
            _kernel32().CloseHandle(token)
            return True, 0
        return False, ctypes.get_last_error()

    def enable_child_sessions():
        """Enable the machine-wide child session switch (requires elevation)."""
        wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)
        wtsapi32.WTSEnableChildSessions.argtypes = [wintypes.BOOL]
        wtsapi32.WTSEnableChildSessions.restype = wintypes.BOOL
        if not wtsapi32.WTSEnableChildSessions(True):
            raise ctypes.WinError(ctypes.get_last_error())

    def child_connections_allowed():
        """Report the RDP child-connection policy without requiring elevation."""
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Terminal Server") as key:
                return winreg.QueryValueEx(key, "fDenyChildConnections")[0] == 0
        except OSError:
            return True

    def allow_multiple_sessions():
        """Allow more than one session for this user (requires elevation)."""
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Terminal Server",
            0, winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, "fSingleSessionPerUser", 0, winreg.REG_DWORD, 0)

    def active_console_session():
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.WTSGetActiveConsoleSessionId.restype = wintypes.DWORD
        return int(kernel32.WTSGetActiveConsoleSessionId())

else:  # pragma: no cover - the module is Windows-only; keep imports testable.
    def protect(data):
        raise OSError("DPAPI is only available on Windows")

    def unprotect(data):
        raise OSError("DPAPI is only available on Windows")

    def validate_logon(credential):
        raise OSError("LogonUser is only available on Windows")

    def enable_child_sessions():
        raise OSError("WTSEnableChildSessions is only available on Windows")

    def child_connections_allowed():
        return False

    def allow_multiple_sessions():
        raise OSError("fSingleSessionPerUser is only available on Windows")

    def active_console_session():
        raise OSError("WTSGetActiveConsoleSessionId is only available on Windows")


def load_credential(root=None):
    path = credential_path(root)
    if not path.is_file():
        return None
    try:
        payload = json.loads(unprotect(path.read_bytes()).decode("utf-8"))
    except (OSError, ValueError) as error:
        raise CredentialError(f"Stored isolated-desktop credential is unreadable: {error}") from error
    if not isinstance(payload, dict):
        raise CredentialError("Stored isolated-desktop credential is malformed.")
    values = [payload.get(key) for key in ("username", "domain", "password")]
    if not all(isinstance(value, str) and value for value in values):
        raise CredentialError("Stored isolated-desktop credential is incomplete.")
    return Credential(*values, created=str(payload.get("created", "")))


def save_credential(credential, root=None):
    folder = state_directory(root)
    folder.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {
            "username": credential.username,
            "domain": credential.domain,
            "password": credential.password,
            "created": credential.created,
        },
        ensure_ascii=True,
    ).encode("utf-8")
    destination = credential_path(root)
    temporary = destination.with_suffix(".tmp")
    temporary.write_bytes(protect(payload))
    temporary.replace(destination)


def delete_credential(root=None):
    credential_path(root).unlink(missing_ok=True)


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@contextmanager
def _creation_lock(timeout=180):
    """Serialize child-session creation (Windows allows only one active child)."""
    import msvcrt

    folder = state_directory()
    folder.mkdir(parents=True, exist_ok=True)
    handle = (folder / "create.lock").open("a+b")
    handle.seek(0, 2)
    if handle.tell() == 0:
        handle.write(b"0")
        handle.flush()
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Another isolated desktop is still starting.") from None
                time.sleep(0.2)
        try:
            yield
        finally:
            try:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                _LOG.debug("Could not release the isolated-desktop creation lock.", exc_info=True)
    finally:
        handle.close()


TASK_NAME = "ComputerUseIsolatedBridge"
_LOGON_EVENT_SUBSCRIPTION = (
    "&lt;QueryList&gt;&lt;Query Id=\"0\" "
    "Path=\"Microsoft-Windows-TerminalServices-LocalSessionManager/Operational\"&gt;"
    "&lt;Select Path=\"Microsoft-Windows-TerminalServices-LocalSessionManager/Operational\"&gt;"
    "*[System[(EventID=21)]]&lt;/Select&gt;&lt;/Query&gt;&lt;/QueryList&gt;"
)


def _task_xml(python, launcher, config, account):
    """One-shot SYSTEM task: fires on RemoteConnect / session logon, then exits."""
    from xml.sax.saxutils import escape

    python = escape(str(python))
    launcher = escape(str(launcher))
    config = escape(str(config))
    account = escape(str(account))
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.3" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Computer Use isolated desktop launch (one-shot)</Description></RegistrationInfo>
  <Triggers>
    <SessionStateChangeTrigger>
      <Enabled>true</Enabled>
      <StateChange>RemoteConnect</StateChange>
      <UserId>{account}</UserId>
    </SessionStateChangeTrigger>
    <EventTrigger>
      <Enabled>true</Enabled>
      <Subscription>{_LOGON_EVENT_SUBSCRIPTION}</Subscription>
    </EventTrigger>
  </Triggers>
  <Principals><Principal id="Author"><UserId>S-1-5-18</UserId><RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>Parallel</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT2M</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author"><Exec><Command>{python}</Command>
    <Arguments>"{launcher}" "{config}"</Arguments></Exec></Actions>
</Task>
"""


def _user_sid():
    import re

    output = subprocess.check_output([_system32("whoami.exe"), "/user", "/fo", "csv", "/nh"], text=True)
    match = re.search(r"S-\d+(?:-\d+)+", output)
    if match is None:
        raise RuntimeError("Could not determine the current user SID.")
    return match.group(0)


def _privileged_launcher_dir():
    return Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "ComputerUseIsolated" / "bin"


def _install_privileged_launcher():
    """Copy the SYSTEM launch module to an admin-controlled directory."""
    source = Path(__file__).with_name("isolated_launcher.py")
    destination_dir = _privileged_launcher_dir()
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / "isolated_launcher.py"
    shutil.copy2(source, destination)
    # Restrict write access to Administrators / SYSTEM; users may still read/execute.
    subprocess.run(
        [
            _system32("icacls.exe"),
            str(destination_dir),
            "/inheritance:r",
            "/grant:r",
            "Administrators:(OI)(CI)(F)",
            "/grant:r",
            "SYSTEM:(OI)(CI)(F)",
            "/grant:r",
            "Users:(OI)(CI)(RX)",
        ],
        check=False,
        capture_output=True,
    )
    return destination


def register_bridge_task(root, account, python):
    """Install the one-shot SYSTEM launch task (requires elevation)."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    launcher = _install_privileged_launcher()
    config = root / "launcher.json"
    config.write_text(
        json.dumps(
            {
                "root": str(root),
                "user": account.split("\\")[-1],
                "sid": _user_sid(),
                "python": str(python),
                "launcher": str(launcher),
            }
        ),
        encoding="ascii",
    )
    xml = root / "bridge-task.xml"
    # Run the ProgramData copy so user-writable package trees cannot redirect SYSTEM.
    xml.write_text(_task_xml(python, launcher, config, account), encoding="utf-16")
    subprocess.run(
        [_system32("schtasks.exe"), "/create", "/tn", TASK_NAME, "/xml", str(xml), "/f"],
        check=True,
        capture_output=True,
    )


def remove_bridge_task():
    """Stop and delete the SYSTEM launch task."""
    schtasks = _system32("schtasks.exe")
    subprocess.run([schtasks, "/end", "/tn", TASK_NAME], check=False, capture_output=True)
    subprocess.run([schtasks, "/delete", "/tn", TASK_NAME, "/f"], check=False, capture_output=True)


def daemon_request(message, timeout=40000):
    """Talk to a leftover resident broker (migration / clean only)."""
    from . import isolated_daemon

    return isolated_daemon.request(message, timeout=timeout)


def daemon_ready():
    try:
        return bool(daemon_request({"ping": True}, timeout=3000).get("ok"))
    except OSError:
        return False


def launch_task_registered():
    """Return whether the isolated-desktop launch scheduled task exists.

    Non-elevated callers may receive Access Denied when querying a SYSTEM task;
    that still means the task is present.
    """
    if os.name != "nt":
        return False
    result = subprocess.run(
        [_system32("schtasks.exe"), "/query", "/tn", TASK_NAME],
        check=False,
        capture_output=True,
    )
    if result.returncode == 0:
        return True
    detail = b" ".join(part for part in (result.stdout, result.stderr) if part).decode("utf-8", "replace")
    return "access is denied" in detail.casefold() or "拒绝访问" in detail


def active_user_session_ids(account):
    """Active non-console session IDs for ``account`` (user part of DOMAIN\\user)."""
    from . import isolated_launcher

    module = isolated_launcher._wts()  # pylint: disable=protected-access
    console = isolated_launcher._console_session()  # pylint: disable=protected-access
    user = str(account).split("\\")[-1]
    return sorted(isolated_launcher._active_sessions(module, user, console))  # pylint: disable=protected-access


def write_launch_request(root, *, port, console, account, mode=None):
    """Write request.json with a pre-connect session baseline for the launcher."""
    root = Path(root)
    payload = {
        "port": port,
        "console": console,
        "state": str(root),
        "baseline": active_user_session_ids(account),
    }
    if mode is not None:
        payload["mode"] = mode
    (root / "request.json").write_text(json.dumps(payload), encoding="ascii")
    return payload


def _stop_legacy_daemon():
    """Best-effort stop of a leftover resident broker process from older installs."""
    try:
        return bool(daemon_request({"stop": True}, timeout=3000).get("ok"))
    except OSError:
        return False


def _cmd_quote(value):
    """Quote a value for cmd.exe so % and " cannot inject or expand unexpectedly."""
    text = str(value)
    if "\n" in text or "\r" in text:
        raise ValueError("worker arguments must not contain newlines")
    text = text.replace("%", "%%").replace('"', '""')
    return f'"{text}"'


def _launcher_command(port, root, worker_args, python=None):
    """Write launch.cmd; the one-shot SYSTEM task runs it inside the child session."""
    root = Path(root)
    python = python or sys.executable
    log = root / "bridge.log"
    state = str(root)
    arguments = " ".join(f"--worker-arg={_cmd_quote(argument)}" for argument in worker_args)
    line = (
        f"{_cmd_quote(python)} -u -m computer_use_mcp.desktop_bridge serve --port {port} "
        f"--state-dir {_cmd_quote(state)} {arguments} >> {_cmd_quote(log)} 2>&1"
    )
    launch = root / "launch.cmd"
    launch.write_text(
        "@echo off\r\nsetlocal\r\nset PYTHONSAFEPATH=1\r\n"
        "set PATH=C:\\Windows\\System32;%PATH%\r\n"
        f"cd /d {_cmd_quote(state)}\r\n{line}\r\n",
        encoding="utf-8",
        newline="",
    )
    return launch


class ChildSession:
    """One RDP child session owned by a creator process.

    ``start_program`` is the full command line RDP runs as the session shell.
    The creator blocks for the lifetime of the connection; closing it logs the
    session off.
    """

    def __init__(
        self,
        credential,
        *,
        port,
        root,
        start_program="explorer.exe",
        size=DEFAULT_SIZE,
        preview=True,
        topmost=False,
        preview_slot=0,
        preview_width=960,
        preview_scale=PREVIEW_SCALE_FIT,
        timeout=READY_TIMEOUT_SECONDS,
    ):
        self.credential = credential
        self.port = port
        # Keep an existing Path instance: re-wrapping via Path() follows os.name and
        # breaks Linux tests that temporarily pretend to be Windows.
        self.root = root if isinstance(root, Path) else Path(root)
        self.start_program = start_program
        self.size = size
        self.preview = preview
        self.topmost = topmost
        self.preview_slot = preview_slot
        self.preview_width = max(320, int(preview_width))
        self.preview_scale = normalize_preview_scale(preview_scale)
        self.timeout = timeout
        self.log = self.root / "creator.log"
        self._process = None
        self._job = None

    def start(self):
        if os.name != "nt":
            raise OSError("Isolated desktop sessions require Windows.")
        self.root.mkdir(parents=True, exist_ok=True)
        host = _child_session_host()
        environment = os.environ.copy()
        environment.update(
            CUA_CHILD_PASSWORD=self.credential.password,
            CUA_CHILD_USER=self.credential.account,
            CUA_CHILD_START_PROGRAM=self.start_program,
            CUA_CHILD_WIDTH=str(self.size[0]),
            CUA_CHILD_HEIGHT=str(self.size[1]),
            CUA_CHILD_PREVIEW="visible" if self.preview else "hidden",
            CUA_CHILD_TOPMOST="1" if self.topmost else "0",
            CUA_CHILD_PREVIEW_SLOT=str(self.preview_slot),
            CUA_CHILD_PREVIEW_WIDTH=str(self.preview_width),
            CUA_CHILD_PREVIEW_SCALE=self.preview_scale,
            CUA_CHILD_LOG=str(self.log),
            CUA_CHILD_OWNER_PID=str(os.getpid()),
        )
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self._process = subprocess.Popen(
            [str(host)],
            cwd=str(self.root),
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )

    def _tail(self, limit=2000):
        try:
            return self.log.read_text(encoding="utf-8", errors="replace")[-limit:].strip()
        except OSError:
            return ""

    def wait_ready(self):
        token = self.root / "token"
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            if token.is_file() and token.stat().st_size:
                return
            if self._process is not None and self._process.poll() is not None:
                raise RuntimeError(
                    "The isolated desktop creator exited before the bridge was ready."
                    + (f"\n{self._tail()}" if self._tail() else "")
                )
            time.sleep(0.2)
        detail = self._tail()
        raise TimeoutError(
            "Timed out waiting for the isolated desktop. Check the Windows password and child session support."
            + (f"\n{detail}" if detail else "")
        )

    def close(self):
        for name in ("request.json", "claim.txt"):
            try:
                (self.root / name).unlink(missing_ok=True)
            except OSError:
                _LOG.debug("Could not remove %s.", name, exc_info=True)
        try:
            desktop_bridge.stop(self.port, self.root)
        except Exception:  # noqa: BLE001 - best-effort cleanup
            _LOG.debug("Could not stop the desktop bridge.", exc_info=True)
        if self._process is not None and self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(8)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(8)
        if self._job is not None:
            self._job.close()
            self._job = None
        if os.name == "nt":
            try:
                session_id = int((self.root / "session").read_text(encoding="ascii").strip())
            except (OSError, ValueError):
                session_id = None
            if session_id is not None and session_id != active_console_session():
                logoff = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/logoff.exe")
                subprocess.run([logoff, str(session_id)], check=False, capture_output=True)


def run_isolated(
    *,
    preview=True,
    size=DEFAULT_SIZE,
    topmost=False,
    preview_width=960,
    preview_scale=PREVIEW_SCALE_FIT,
    worker_args=(),
    timeout=READY_TIMEOUT_SECONDS,
):
    """Create the child session, then relay MCP stdio to the worker inside it."""
    if os.name != "nt":
        raise RuntimeError("The isolated desktop is only available on Windows.")
    try:
        credential = load_credential()
    except CredentialError as error:
        raise RuntimeError(str(error)) from error
    if credential is None:
        raise RuntimeError(
            "No isolated-desktop credential. Run `computer-use-isolated setup` or `enroll` once."
        )
    accepted, error = validate_logon(credential)
    if not accepted:
        raise RuntimeError(
            f"Windows rejected the stored credential for {credential.account} (error {error}). "
            "Run `computer-use-isolated enroll` again."
        )
    if not launch_task_registered():
        raise RuntimeError(
            "The isolated-desktop launch task is not registered. "
            "Run `computer-use-isolated setup` once from an elevated terminal."
        )
    console = active_console_session()
    if console == 0xFFFFFFFF:
        raise RuntimeError("No active console session to host the child session.")
    session = None
    try:
        with _creation_lock():
            root = state_directory() / f"session-{uuid.uuid4().hex}"
            root.mkdir(parents=True, exist_ok=True)
            port = _free_port()
            _launcher_command(port, root, worker_args)
            write_launch_request(root, port=port, console=console, account=credential.account)
            slot_file = state_directory() / "preview.slot"
            try:
                preview_slot = int(slot_file.read_text(encoding="ascii").strip()) % 4
            except (OSError, ValueError):
                preview_slot = 0
            slot_file.write_text(str((preview_slot + 1) % 4), encoding="ascii")
            session = ChildSession(
                credential,
                port=port,
                root=root,
                start_program="explorer.exe",
                size=size,
                preview=preview,
                topmost=topmost,
                preview_slot=preview_slot,
                preview_width=preview_width,
                preview_scale=preview_scale,
                timeout=timeout,
            )

            def stop(_signum, _frame):
                session.close()
                raise KeyboardInterrupt

            previous = {}
            for name in ("SIGINT", "SIGTERM"):
                number = getattr(signal, name, None)
                if number is not None:
                    try:
                        previous[number] = signal.signal(number, stop)
                    except (ValueError, OSError):
                        pass
            atexit.register(session.close)
            try:
                session.start()
                session.wait_ready()
                time.sleep(SETTLE_SECONDS)
                if active_console_session() != console:
                    raise RuntimeError("The console session changed while creating the isolated desktop.")
                (root / "request.json").unlink(missing_ok=True)
            except BaseException:
                session.close()
                raise
            finally:
                for number, handler in previous.items():
                    try:
                        signal.signal(number, handler)
                    except (ValueError, OSError):
                        pass
        desktop_bridge.connect(port, root)
    finally:
        if session is not None:
            session.close()


def _account():
    username = os.environ.get("USERNAME", "")
    domain = os.environ.get("USERDOMAIN", "")
    return username, domain


def _prompt_and_save_credential(state_dir=None, *, reuse_accepted=True):
    """Load a still-valid credential or prompt, validate with LogonUser, and save."""
    credential = None
    try:
        credential = load_credential(state_dir)
    except CredentialError:
        credential = None
    if credential is not None:
        accepted, error = validate_logon(credential)
        if accepted and reuse_accepted:
            _say(f"Using the stored credential for {credential.account}.")
            return credential
        if accepted and not reuse_accepted:
            _say(f"Replacing the stored credential for {credential.account}.")
        else:
            _warn(f"The stored credential is no longer accepted (error {error}); enter it again.")
        credential = None
    username, domain = _account()
    import getpass  # Imported late so non-interactive status/clean stay fast.

    try:
        password = getpass.getpass(f"Windows password for {domain}\\{username}: ")
    except (EOFError, KeyboardInterrupt) as error:
        raise RuntimeError("Cancelled; nothing was saved.") from error
    if not password:
        raise RuntimeError("Empty password; nothing was saved.")
    credential = Credential(
        username=username, domain=domain, password=password, created=time.strftime("%Y-%m-%dT%H:%M:%S")
    )
    accepted, error = validate_logon(credential)
    if not accepted:
        raise RuntimeError(f"Windows rejected this password (error {error}); nothing was saved.")
    save_credential(credential, state_dir)
    _say(f"Saved DPAPI-protected credential for {credential.account}.")
    return credential


def _setup(argv):
    parser = argparse.ArgumentParser(prog="computer-use-isolated setup", description=__doc__)
    parser.add_argument("--state-dir")
    parser.add_argument(
        "--restart-term-service",
        action="store_true",
        help="Restart Terminal Services after changing multi-session policy (disconnects active RDP).",
    )
    args = parser.parse_args(argv)
    failures = []
    try:
        enable_child_sessions()
        _say("Child sessions: enabled.")
    except OSError as error:
        failures.append(f"enable child sessions: {error}")
        _warn(
            f"Could not enable child sessions ({error}). "
            + (
                "The policy currently allows child connections; if the isolated desktop fails to start, "
                "rerun this command from an elevated terminal."
                if child_connections_allowed()
                else "Rerun this command from an elevated terminal before using the isolated desktop."
            )
        )
    try:
        allow_multiple_sessions()
        _say("Multiple sessions per user: enabled.")
        if args.restart_term_service:
            subprocess.run(
                [_powershell(), "-NoProfile", "-Command", "Restart-Service TermService -Force"],
                check=False,
                capture_output=True,
            )
            _say("Terminal Services restarted.")
        else:
            _say(
                "Terminal Services was not restarted. Pass --restart-term-service if existing "
                "RDP sessions must pick up the multi-session policy (this disconnects them)."
            )
    except OSError as error:
        failures.append(f"multi-session policy: {error}")
        _warn(f"Could not allow multiple sessions per user ({error}).")
    credential = _prompt_and_save_credential(args.state_dir, reuse_accepted=True)
    if _stop_legacy_daemon():
        _say("Stopped a leftover resident isolated-desktop broker from an older install.")
    try:
        remove_bridge_task()
        register_bridge_task(state_directory(args.state_dir), credential.account, sys.executable)
        _say("Installed the one-shot isolated-desktop launch task (no resident broker).")
    except (OSError, subprocess.CalledProcessError) as error:
        failures.append(f"launch task: {error}")
        _warn(
            f"Could not install the isolated-desktop launch task ({error}). "
            "Rerun this command from an elevated terminal before using the isolated desktop."
        )
    return 2 if failures else 0


def _enroll(argv):
    parser = argparse.ArgumentParser(
        prog="computer-use-isolated enroll",
        description="Enroll or refresh the Windows password used by the isolated desktop (no elevation).",
    )
    parser.add_argument("--state-dir")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Prompt even when the stored credential is still accepted.",
    )
    args = parser.parse_args(argv)
    _prompt_and_save_credential(args.state_dir, reuse_accepted=not args.force)


def _status(argv):
    parser = argparse.ArgumentParser(prog="computer-use-isolated status")
    parser.add_argument("--state-dir")
    args = parser.parse_args(argv)
    try:
        credential = load_credential(args.state_dir)
    except CredentialError as error:
        _warn(str(error))
        return 1
    if credential is None:
        _say("No isolated-desktop credential. Run `computer-use-isolated setup` or `enroll` once.")
        return 0
    accepted, error = validate_logon(credential)
    _say(f"Account: {credential.account}")
    _say(f"Credential: {'accepted' if accepted else f'rejected (error {error})'}")
    if os.name == "nt":
        _say(f"Child connection policy: {'allowed' if child_connections_allowed() else 'denied'}")
        _say(f"Launch task: {'registered' if launch_task_registered() else 'not registered'}")
        if daemon_ready():
            _say("Legacy resident broker: running (run `computer-use-isolated setup` or `clean` to stop).")
        else:
            _say("Legacy resident broker: not running")
    else:
        _say("Child sessions: unsupported platform")
    return 0


def _clean(argv):
    parser = argparse.ArgumentParser(prog="computer-use-isolated clean")
    parser.add_argument("--state-dir")
    args = parser.parse_args(argv)
    stopped = _stop_legacy_daemon()
    had_task = launch_task_registered()
    remove_bridge_task()
    delete_credential(args.state_dir)
    parts = ["credential"]
    if stopped:
        parts.append("legacy broker")
    if had_task:
        parts.append("launch task")
    _say(f"Removed the isolated-desktop {', '.join(parts)}.")
    for folder in state_directory(args.state_dir).glob("session-*"):
        shutil.rmtree(folder, ignore_errors=True)


def cli(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Manage the isolated desktop used by computer-use-mcp.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser(
        "setup",
        help="Enable child sessions, enroll the password, and install the one-shot launch task (elevated).",
    )
    subparsers.add_parser("enroll", help="Enroll or refresh the Windows password (no elevation).")
    subparsers.add_parser("status", help="Show the stored credential and whether Windows still accepts it.")
    subparsers.add_parser("clean", help="Remove the stored credential, launch task, and session state.")
    args, rest = parser.parse_known_args(argv)
    try:
        if args.command == "setup":
            return _setup(rest)
        if args.command == "enroll":
            _enroll(rest)
            return 0
        if args.command == "status":
            return _status(rest)
        _clean(rest)
        return 0
    except RuntimeError as error:
        _warn(str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(cli())
