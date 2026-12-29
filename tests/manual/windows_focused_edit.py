# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Windows desktop regression. Run on an unlocked, idle test desktop, without network or model calls."""

import ctypes
import json
import logging
import re
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path
from uuid import uuid4


def fixture(title):
    """Own a real Windows Edit, including a length limit that accepts only a prefix."""
    user = ctypes.windll.user32
    create = user.CreateWindowExW
    create.restype = wintypes.HWND
    create.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        ctypes.c_void_p,
    ]
    # These Win32 calls create only the test's own content. All observations and inputs go through the SDK.
    window = create(0, "STATIC", title, 0x10CF0000, 80, 80, 660, 150, None, None, None, None)
    edit = create(0, "EDIT", "abc", 0x50800080, 20, 20, 600, 32, window, None, None, None)
    assert window and edit
    user.SendMessageW(wintypes.HWND(edit), 0x00C5, 48, 0)  # EM_LIMITTEXT
    user.SetForegroundWindow(wintypes.HWND(window))
    user.SetFocus(wintypes.HWND(edit))
    message = wintypes.MSG()
    while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        user.TranslateMessage(ctypes.byref(message))
        user.DispatchMessageW(ctypes.byref(message))


def exercise():
    from computer_use import Computer
    from computer_use.realtime_interface import Runtime

    title = "FocusedEdit" + uuid4().hex[:10]
    with subprocess.Popen([sys.executable, "-IB", __file__, title]) as child:
        try:
            time.sleep(0.8)
            with Computer(allow_global_input=True, input_mode="foreground") as computer:
                windows = computer.list_windows(app_name=Path(sys.executable).stem).windows
                (owned,) = (w for w in windows if w.title == title)
                computer.show_window(window=owned.window_ref)
            time.sleep(0.25)
            with Runtime("hybrid", interval=None, action_gap=0.02) as desktop:
                frame = desktop.observe(timeout=16)
                assert frame.image.jpeg and title in frame.text[:800]
                ref = re.search(r"(?m)^\s*(\d+) .*abc", frame.text)
                assert ref, frame.text[:700]
                assert desktop.execute("click " + ref[1], frame=frame).ok
                time.sleep(0.12)
                assert desktop.execute("key ctrl+a", frame=frame).ok
                value = r"D:\目录\test 123.txt"
                result = desktop.execute("type " + json.dumps(value), frame=frame)
                assert result.status == "verified", (result.status, result.detail, frame.text[:590])
                assert "EM_REPLACESEL" in str(result.impact)
                frame = desktop.observe(after=result, timeout=16)
                assert frame.image.jpeg and title in frame.text[:800] and "test 123.txt" in frame.text
                # Select one character only. Comparing just the inserted text would fail this edit.
                assert desktop.execute("key end", frame=frame).ok
                assert desktop.execute("key shift+left", frame=frame).ok
                result = desktop.execute('type "X"', frame=frame)
                assert result.status == "verified", (result.status, result.detail)
                frame = desktop.observe(after=result, timeout=16)
                assert frame.image.jpeg and title in frame.text[:800] and "test 123.txX" in frame.text
                (failed,) = desktop.execute_batch(["type " + "q" * 80, "type unintended"], frame=frame)
                assert failed.status == "error" and failed.code == "execution_unknown", failed
                assert failed.effect != "none" and "observed 48" in failed.detail, failed
                logging.getLogger(__name__).info(
                    "PASS verified, selected range, truncated edit, skipped remaining input"
                )
        finally:
            child.terminate()


if __name__ == "__main__":
    if len(sys.argv) == 2:
        fixture(sys.argv[1])
    else:
        logging.basicConfig(level=logging.INFO)
        exercise()
