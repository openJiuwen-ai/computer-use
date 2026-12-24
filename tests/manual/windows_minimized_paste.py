# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Paste into the current Notepad tab after that tab was opened while minimized.

Drives the real desktop (Notepad and Chrome), so it is not collected by CI. Run on a Windows desktop with:
    pytest tests/manual/windows_minimized_paste.py
"""

import ctypes
import sys
import time
import uuid

import pytest
from computer_use import Computer

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows minimized window paste")

# ctypes.windll exists only on Windows, but pytest imports this module on every platform before skipping it.
_windll = getattr(ctypes, "windll", None)
user32 = _windll.user32 if _windll is not None else None
kernel32 = _windll.kernel32 if _windll is not None else None
SW_MINIMIZE = 6
SW_RESTORE = 9


def _notepad_hwnd():
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def visit(handle, _):
        length = user32.GetWindowTextLengthW(handle)
        if length and (user32.IsWindowVisible(handle) or user32.IsIconic(handle)):
            title = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(handle, title, length + 1)
            if title.value.endswith(" - Notepad"):
                found.append(handle)
        return True

    user32.EnumWindows(visit, 0)
    return found[0] if found else None


def _selected_document(text):
    document = ""
    selected = ""
    for line in (text or "").splitlines():
        stripped = line.strip()
        if "文档 (text-input" in stripped and "Document text:" in stripped and not document:
            document = stripped.split("Document text:", 1)[1].strip()
        if "选项卡项目 (selected)" in stripped and not selected:
            selected = stripped
    return selected, document


def _chrome_hwnd():
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def visit(handle, _):
        if user32.IsWindowVisible(handle) and not user32.IsIconic(handle):
            length = user32.GetWindowTextLengthW(handle)
            if length:
                title = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(handle, title, length + 1)
                if title.value.endswith(" - Google Chrome"):
                    found.append(handle)
        return True

    user32.EnumWindows(visit, 0)
    return found[0] if found else None


def _foreground(handle):
    foreground = user32.GetForegroundWindow()
    current = kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(foreground, None)
    target = user32.GetWindowThreadProcessId(handle, None)
    user32.AttachThreadInput(current, other, True)
    user32.AttachThreadInput(current, target, True)
    user32.ShowWindow(handle, SW_RESTORE)
    user32.BringWindowToTop(handle)
    user32.SetForegroundWindow(handle)
    user32.AttachThreadInput(current, other, False)
    user32.AttachThreadInput(current, target, False)


def _add_button(text):
    for line in (text or "").splitlines():
        if "添加新标签页" in line:
            return int(line.strip().split()[0])
    raise AssertionError("Notepad has no new-tab button")


def _close_selected_tab(note, window, marker):
    observation = note.read(window=window, view="tree")
    close = None
    lines = (observation.text or "").splitlines()
    for index, line in enumerate(lines):
        if "选项卡项目 (selected)" in line and marker in line:
            for follow in lines[index + 1:index + 4]:
                if "关闭标签页" in follow:
                    close = int(follow.strip().split()[0])
                    break
    if close is None:
        return
    note.element(close, window=window).click()
    time.sleep(0.3)
    dialog = note.read(view="tree")
    for line in (dialog.text or "").splitlines():
        if "不保存" in line or "Don't save" in line or "Don't Save" in line:
            note.element(int(line.strip().split()[0])).click()
            return


def test_minimized_notepad_paste_lands_in_the_new_tab():
    """A tab opened while Notepad was minimized kept the previous editor focused."""
    marker = "cua-min-paste-" + uuid.uuid4().hex[:8]
    computer = Computer()
    try:
        windows = computer.list_windows(app_name="Notepad")
        if not windows.windows:
            computer.app("Notepad").read()
            windows = computer.list_windows(app_name="Notepad")
        window = windows.windows[0]
        note = computer.app(window.app_id)
        hwnd = _notepad_hwnd()
        assert hwnd
        user32.ShowWindow(hwnd, SW_RESTORE)
        before = note.read(window=window.window_ref, view="tree")
        previous_selected, previous_document = _selected_document(before.text)
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        time.sleep(0.2)
        assert user32.IsIconic(hwnd)
        minimized = note.read(window=window.window_ref, view="tree")
        note.element(_add_button(minimized.text), window=window.window_ref).click()
        time.sleep(0.3)
        chrome = _chrome_hwnd()
        if chrome:
            for _ in range(5):
                _foreground(chrome)
                time.sleep(0.2)
                if user32.GetForegroundWindow() == chrome:
                    break
            assert user32.GetForegroundWindow() == chrome
        receipt = note.paste(marker, window=window.window_ref)
        assert receipt.status == "dispatched"
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.3)
        after = note.read(window=window.window_ref, view="tree")
        selected, document = _selected_document(after.text)
        assert marker in selected
        assert marker in document
        if previous_document and previous_document not in ('""', ""):
            assert marker not in previous_document
        assert previous_selected
        _close_selected_tab(note, window.window_ref, marker)
    finally:
        computer.close()
        hwnd = _notepad_hwnd()
        if hwnd:
            user32.ShowWindow(hwnd, SW_RESTORE)
