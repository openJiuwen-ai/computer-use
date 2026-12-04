# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Place the isolated-desktop bridge into a freshly connected RDP session.

``computer-use-isolated setup`` registers this module as a one-shot SYSTEM task
on RemoteConnect / session logon.  Running as SYSTEM lets the helper obtain a
user token for the child session and start ``launch.cmd`` there, then exit.
"""

from __future__ import annotations

import ctypes
import json
import os
import sys
import time
from pathlib import Path

_SERVER = 0
_ACTIVE = 0
_USER_NAME = 5
_UNICODE_ENV = 0x400
_USE_SHOW = 1
_HIDE = 0
_NO_TOKEN = 1008
_READY_SECONDS = 30

# STARTUPINFOW / PROCESS_INFORMATION sizes on Win64 (and Win32 for STARTUPINFOW).
_STARTUP_BYTES = 104 if ctypes.sizeof(ctypes.c_void_p) == 8 else 68
_PROCESS_BYTES = 24 if ctypes.sizeof(ctypes.c_void_p) == 8 else 16
_CB_OFFSET = 0
_DESKTOP_OFFSET = 16 if ctypes.sizeof(ctypes.c_void_p) == 8 else 8
_FLAGS_OFFSET = 60 if ctypes.sizeof(ctypes.c_void_p) == 8 else 44
_SHOW_OFFSET = _FLAGS_OFFSET + 4
_HPROCESS_OFFSET = 0
_HTHREAD_OFFSET = ctypes.sizeof(ctypes.c_void_p)
_PID_OFFSET = 2 * ctypes.sizeof(ctypes.c_void_p)
_CHILD_DESKTOP = "winsta0\\default"


class _WtsRow(ctypes.Structure):
    _fields_ = (("id", ctypes.c_uint32), ("station", ctypes.c_wchar_p), ("state", ctypes.c_int))


def _bind(function, result, *parameters):
    function.restype = result
    function.argtypes = list(parameters)
    return function


def _wts():
    module = ctypes.WinDLL("wtsapi32", use_last_error=True)
    _bind(
        module.WTSEnumerateSessionsW,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.POINTER(_WtsRow)),
        ctypes.POINTER(ctypes.c_uint32),
    )
    _bind(module.WTSFreeMemory, None, ctypes.c_void_p)
    _bind(
        module.WTSQuerySessionInformationW,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_int,
        ctypes.POINTER(ctypes.c_wchar_p),
        ctypes.POINTER(ctypes.c_uint32),
    )
    _bind(module.WTSQueryUserToken, ctypes.c_int, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))
    return module


def _kernel():
    return ctypes.WinDLL("kernel32", use_last_error=True)


def _sessions(module):
    rows = ctypes.POINTER(_WtsRow)()
    count = ctypes.c_uint32()
    if not module.WTSEnumerateSessionsW(_SERVER, 0, 1, ctypes.byref(rows), ctypes.byref(count)):
        return []
    try:
        return [(rows[index].id, rows[index].state) for index in range(count.value)]
    finally:
        module.WTSFreeMemory(rows)


def _user_for(module, session_id):
    text = ctypes.c_wchar_p()
    size = ctypes.c_uint32()
    if not module.WTSQuerySessionInformationW(
        _SERVER, session_id, _USER_NAME, ctypes.byref(text), ctypes.byref(size)
    ):
        return ""
    try:
        return text.value or ""
    finally:
        module.WTSFreeMemory(text)


def _active_sessions(module, account, console_id):
    wanted = account.casefold()
    found = set()
    for session_id, state in _sessions(module):
        if state != _ACTIVE or session_id in (0, console_id):
            continue
        if _user_for(module, session_id).casefold() != wanted:
            continue
        found.add(session_id)
    return found


def _console_session():
    return int(_kernel().WTSGetActiveConsoleSessionId())


def _target_session(module, account, console_id, seen, timeout=_READY_SECONDS):
    """Pick a session that appeared after launch; never fall back to older RDP IDs."""
    deadline = time.monotonic() + timeout
    baseline = set(seen)
    while time.monotonic() < deadline:
        current = _active_sessions(module, account, console_id)
        fresh = current - baseline
        if fresh:
            return max(fresh)
        time.sleep(0.5)
    return None


def _await_reported_child_session(folder, timeout=_READY_SECONDS):
    """Wait for the RDP creator to publish WTSGetChildSessionId into ``session``."""
    path = Path(folder) / "session"
    deadline = time.monotonic() + max(timeout, 0)
    while True:
        try:
            if path.is_file():
                session_id = int(path.read_text(encoding="ascii").strip())
                if session_id > 0:
                    return session_id
        except (OSError, ValueError):
            pass
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.2)


def _store_u32(buffer, offset, value):
    ctypes.c_uint32.from_buffer(buffer, offset).value = value


def _store_u16(buffer, offset, value):
    ctypes.c_uint16.from_buffer(buffer, offset).value = value


def _load_handle(buffer, offset):
    return ctypes.c_void_p.from_buffer(buffer, offset).value or 0


def _launch(session_id, command, working_directory):
    wts = _wts()
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    kernel = _kernel()
    _bind(userenv.CreateEnvironmentBlock, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, ctypes.c_int)
    _bind(userenv.DestroyEnvironmentBlock, ctypes.c_int, ctypes.c_void_p)
    _bind(
        advapi.CreateProcessAsUserW,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_wchar_p,
        ctypes.c_wchar_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_wchar_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    )

    token = ctypes.c_void_p()
    if not wts.WTSQueryUserToken(session_id, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())

    environment = ctypes.c_void_p()
    if not userenv.CreateEnvironmentBlock(ctypes.byref(environment), token, False):
        environment.value = None

    startup = (ctypes.c_byte * _STARTUP_BYTES)()
    process = (ctypes.c_byte * _PROCESS_BYTES)()
    desktop = ctypes.create_unicode_buffer(_CHILD_DESKTOP)
    _store_u32(startup, _CB_OFFSET, _STARTUP_BYTES)
    ctypes.c_void_p.from_buffer(startup, _DESKTOP_OFFSET).value = ctypes.addressof(desktop)
    _store_u32(startup, _FLAGS_OFFSET, _USE_SHOW)
    _store_u16(startup, _SHOW_OFFSET, _HIDE)
    line = ctypes.create_unicode_buffer(command)
    try:
        ok = advapi.CreateProcessAsUserW(
            token,
            None,
            line,
            None,
            None,
            False,
            _UNICODE_ENV,
            environment,
            working_directory,
            ctypes.byref(startup),
            ctypes.byref(process),
        )
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        if environment:
            userenv.DestroyEnvironmentBlock(environment)
        kernel.CloseHandle(token)
        process_handle = _load_handle(process, _HPROCESS_OFFSET)
        thread_handle = _load_handle(process, _HTHREAD_OFFSET)
        if process_handle:
            kernel.CloseHandle(process_handle)
        if thread_handle:
            kernel.CloseHandle(thread_handle)
        _ = desktop  # keep lpDesktop pointer alive through CreateProcessAsUserW


def _missing_token(error):
    code = getattr(error, "winerror", None)
    if code is None:
        code = getattr(error, "errno", None)
    return code == _NO_TOKEN


def _launch_when_ready(session_id, command, working_directory, timeout=_READY_SECONDS):
    """Retry while interactive logon is still minting a usable token."""
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        try:
            _launch(session_id, command, working_directory)
            return
        except OSError as error:
            last_error = error
            if not _missing_token(error):
                raise
            time.sleep(0.5)
    if last_error is not None:
        raise last_error
    raise RuntimeError("no active child session token")


def _append_log(folder, name, message):
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / name).open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")
    except OSError:
        pass


def _log(folder, message):
    _append_log(folder, "launcher.log", message)


def _trace(folder, message):
    _append_log(folder, "launcher-trace.log", message)


def _claim(folder):
    try:
        descriptor = os.open(folder / "claim.txt", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    os.close(descriptor)
    return True


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else argv
    base = (
        Path(arguments[0]).parent
        if arguments
        else Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "ComputerUseIsolated"
    )
    _trace(base, f"start argv={arguments}")
    if not arguments:
        return 2
    try:
        config = json.loads(Path(arguments[0]).read_text(encoding="utf-8"))
        root = Path(config["root"])
        account = str(config["user"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        _trace(base, f"config failed: {error}")
        return 2
    _trace(base, f"config root={root} user={account}")
    module = _wts()
    console_id = _console_session()
    initial = _active_sessions(module, account, console_id)
    _trace(base, f"console={console_id} initial={sorted(initial)}")
    requests = sorted(root.glob("session-*/request.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    for request_path in requests[:1]:
        folder = request_path.parent
        _trace(base, f"candidate {request_path}")
        try:
            request = json.loads(request_path.read_text(encoding="utf-8"))
            launch = folder / "launch.cmd"
            if not launch.is_file():
                continue
        except (OSError, ValueError, TypeError) as error:
            _trace(base, f"request failed: {error}")
            continue
        if not _claim(folder):
            _trace(base, "already claimed")
            continue
        try:
            # Baseline must be captured before Connect: the SYSTEM trigger often
            # fires after the child session is already visible in WTS, so using
            # "sessions at launcher start" as the refuse set rejects the real child.
            raw_baseline = request.get("baseline")
            if isinstance(raw_baseline, list):
                baseline = {int(item) for item in raw_baseline}
            else:
                baseline = set(initial)
            _trace(base, f"baseline={sorted(baseline)} initial={sorted(initial)}")
            # Prefer the ID reported by the ConnectToChildSession owner; never
            # log off an unrelated interactive RDP session that merely shares the user.
            session_id = _await_reported_child_session(folder)
            if session_id is None:
                session_id = _target_session(module, account, console_id, baseline)
            if session_id is None:
                raise RuntimeError("no active child session")
            if session_id in baseline:
                raise RuntimeError(
                    f"refusing to enter pre-existing session {session_id}; waiting for a new child session"
                )
            _launch_when_ready(session_id, f'cmd.exe /c ""{launch}""', str(folder))
            (folder / "session").write_text(str(session_id), encoding="ascii")
            _log(folder, f"launched session={session_id} port={request.get('port')}")
            _trace(base, f"launched session={session_id}")
        except Exception as error:  # noqa: BLE001 - retry on the next connection
            (folder / "claim.txt").unlink(missing_ok=True)
            _log(folder, f"launch failed: {error}")
            _trace(base, f"launch failed: {error}")
    return 0


# Compatibility aliases for unit tests and transitional imports.
_wtsapi = _wts
READY_TIMEOUT_SECONDS = _READY_SECONDS
ERROR_NO_TOKEN = _NO_TOKEN

if __name__ == "__main__":
    raise SystemExit(main())
