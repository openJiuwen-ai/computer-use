# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The Windows activity banner shows the current step title and step number."""

import asyncio
import ctypes
import sys
from ctypes import wintypes

import pytest
from computer_use_mcp.windows_banner import WindowsExecutionBanner, banner_text, show_command


class Pipe:
    def __init__(self):
        self.lines = []

    def write(self, data):
        self.lines.append(data.decode("utf-8"))


class Process:
    def __init__(self):
        self.stdin = Pipe()


def test_banner_text_collapses_step_titles():
    assert banner_text("  打开\n浏览器  ") == "打开 浏览器"
    assert banner_text(None) == ""
    assert show_command(4, 3, "打开浏览器") == "show\t4\t3\t打开浏览器"


def test_banner_show_sends_the_current_step():
    banner = WindowsExecutionBanner("Jiuwen")
    banner._process = Process()
    banner.start = lambda: None
    banner.show(7, lambda _execution: None, title="打开浏览器", step=3)
    assert banner._process.stdin.lines == ["show\t7\t3\t打开浏览器\n"]
    banner.finish(7)
    assert banner._process.stdin.lines[-1] == "0\n"
    banner.reset()
    assert banner._process.stdin.lines[-1] == "reset\n"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows activity banner")
def test_activity_banner_stays_above_other_windows():
    async def scenario():
        banner = WindowsExecutionBanner("Jiuwen")
        banner.start()
        try:
            await asyncio.sleep(1)
            banner.show(1, lambda _execution: None, title="打开浏览器", step=1)
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
            user32.FindWindowW.restype = wintypes.HWND
            user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.GetWindowLongPtrW.restype = ctypes.c_void_p
            hwnd = 0
            for _ in range(20):
                hwnd = user32.FindWindowW(None, "ComputerUse.ActivityBanner.v1")
                if hwnd:
                    break
                await asyncio.sleep(0.1)
            assert hwnd
            ex_style = int(user32.GetWindowLongPtrW(hwnd, -20) or 0)
            assert ex_style & 0x8
        finally:
            await banner.close()

    asyncio.run(scenario())
