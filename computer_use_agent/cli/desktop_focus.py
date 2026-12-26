# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Read foreground metadata after the panel releases keyboard focus, without injecting input."""

import ctypes
import os
import re
import shutil
import subprocess
import sys
from pathlib import PureWindowsPath


def _windows():
    from ctypes import wintypes as win

    user = ctypes.WinDLL("user32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    user.GetForegroundWindow.restype = win.HWND
    user.GetWindowTextW.argtypes = [win.HWND, win.LPWSTR, ctypes.c_int]
    user.GetWindowThreadProcessId.argtypes = [win.HWND, ctypes.POINTER(win.DWORD)]
    kernel.OpenProcess.restype = win.HANDLE
    kernel.OpenProcess.argtypes = [win.DWORD, win.BOOL, win.DWORD]
    kernel.QueryFullProcessImageNameW.argtypes = [win.HANDLE, win.DWORD, win.LPWSTR, ctypes.POINTER(win.DWORD)]
    kernel.CloseHandle.argtypes = [win.HANDLE]
    window = user.GetForegroundWindow()
    pid = win.DWORD()
    if not window or not user.GetWindowThreadProcessId(window, ctypes.byref(pid)):
        return None
    handle = kernel.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        title = ctypes.create_unicode_buffer(4096)
        path = ctypes.create_unicode_buffer(32768)
        length = win.DWORD(len(path))
        if not kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(length)):
            return None
        user.GetWindowTextW(window, title, len(title))
        if window != user.GetForegroundWindow():
            return None
        return PureWindowsPath(path.value).stem, title.value
    finally:
        kernel.CloseHandle(handle)


def _x11():
    executable = shutil.which("xprop")
    if not executable:
        return None
    executable = os.path.abspath(executable)

    def properties(*args):
        return subprocess.check_output(
            [executable, *args], timeout=0.4, stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace"
        )

    key = properties("-root", "_NET_ACTIVE_WINDOW")
    found = re.search(r"0x[0-9a-fA-F]+", key)
    if not found or not int(found[0], 16):
        return None
    info = properties("-id", found[0], "WM_CLASS", "_NET_WM_NAME")
    app = re.search(r'^WM_CLASS.*?, "([^"]+)"', info, re.MULTILINE)
    title = re.search(r'^_NET_WM_NAME.*?= "(.*)"$', info, re.MULTILINE)
    if app and key == properties("-root", "_NET_ACTIVE_WINDOW"):
        return app[1], title[1] if title else ""
    return None


def foreground():
    """Do not treat HWND/XID as macOS identities or fall back to a whole-screen capture."""
    try:
        if sys.platform == "win32":
            return _windows()
        if sys.platform == "linux" and os.getenv("DISPLAY") and not (
            os.getenv("WAYLAND_DISPLAY") or os.getenv("XDG_SESSION_TYPE") == "wayland"
        ):
            return _x11()
    except (OSError, subprocess.SubprocessError):
        pass
    return None
