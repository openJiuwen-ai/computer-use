# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Foreground Ctrl+L must reach the window message loop."""

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TITLE = "ForegroundAccelerator"
READY = "AcceleratorReceived"


def _focus(hwnd):
    import ctypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    foreground = user32.GetForegroundWindow()
    current = kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(foreground, None)
    user32.AttachThreadInput(current, other, True)
    user32.ShowWindow(hwnd, 9)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    user32.AttachThreadInput(current, other, False)


def _find(title):
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if buf.value == title:
                    found.append(hwnd)
        return True

    user32.EnumWindows(visit, 0)
    return found[0] if found else 0


def _title(hwnd):
    import ctypes

    user32 = ctypes.windll.user32
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


@pytest.mark.skipif(sys.platform != "win32", reason="Windows directed accelerators")
def test_foreground_ctrl_l_reaches_the_message_loop(tmp_path):
    compiler = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    driver = ROOT / "os_adapter/windows/.build/computer-use-driver.exe"
    if not compiler.is_file():
        pytest.skip("requires the Windows backend C# compiler")
    if not driver.is_file():
        pytest.skip("requires the built Windows driver")
    source = ROOT / "tests/manual/fixtures/ForegroundAccelerator.cs"
    program = tmp_path / "ForegroundAccelerator.exe"
    subprocess.run(
        [
            str(compiler),
            "/nologo",
            "/target:winexe",
            "/platform:x64",
            f"/out:{program}",
            "/reference:System.Windows.Forms.dll",
            "/reference:System.Drawing.dll",
            str(source),
        ],
        check=True,
        timeout=30,
    )
    proc = subprocess.Popen([str(program)])
    try:
        hwnd = 0
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            hwnd = _find(TITLE)
            if hwnd:
                break
            time.sleep(0.1)
        assert hwnd, "accelerator fixture did not open"
        _focus(hwnd)
        time.sleep(0.3)
        from computer_use import Computer

        with Computer() as computer:
            computer.list_apps()
            windows = computer.list_windows(app_name=TITLE).windows
            assert windows, "SDK did not observe the accelerator fixture"
            app = computer.app(windows[0].app_id)
            app.press_key("ctrl+l", window=windows[0].window_ref)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and _title(hwnd) != READY:
            time.sleep(0.05)
        assert _title(hwnd) == READY
        assert ctypes_foreground() == hwnd
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def ctypes_foreground():
    import ctypes

    return ctypes.windll.user32.GetForegroundWindow()
