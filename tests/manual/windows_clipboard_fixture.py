# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Clipboard round trips for an isolated test desktop with an initially empty clipboard."""

import ctypes
import ctypes.wintypes as wt
import struct
from contextlib import contextmanager

from windows_app_held_drag import wait_until


class ClipboardFixture:
    def __init__(self, owner, path):
        self.owner = owner
        self.takeover = "Concurrent copy " + path.name
        self.user = user = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel = kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        user.OpenClipboard.argtypes = [wt.HWND]
        user.SetClipboardData.argtypes, user.SetClipboardData.restype = (wt.UINT, wt.HANDLE), wt.HANDLE
        user.GetClipboardData.argtypes, user.GetClipboardData.restype = (wt.UINT,), wt.HANDLE
        user.RegisterClipboardFormatW.argtypes = [wt.LPCWSTR]
        kernel.GlobalAlloc.argtypes, kernel.GlobalAlloc.restype = (wt.UINT, ctypes.c_size_t), wt.HANDLE
        kernel.GlobalLock.argtypes, kernel.GlobalLock.restype = (wt.HANDLE,), wt.LPVOID
        kernel.GlobalUnlock.argtypes = [wt.HANDLE]
        kernel.GlobalFree.argtypes = [wt.HANDLE]
        kernel.GlobalSize.argtypes, kernel.GlobalSize.restype = (wt.HANDLE,), ctypes.c_size_t
        html = user.RegisterClipboardFormatW("HTML Format")
        dib = struct.pack("<IiiHHIIiiII", 40, 1, 1, 1, 24, 0, 4, 0, 0, 0, 0) + bytes((7, 21, 34, 0))
        drop = struct.pack("<IiiII", 20, 0, 0, 0, 1) + (str(path) + "\0\0").encode("utf-16-le")
        self.payloads = {13: (path.name + "\0").encode("utf-16-le"), html: b"<b>seed</b>\0", 8: dib, 15: drop}

    @contextmanager
    def lock(self):
        wait_until(lambda: self.user.OpenClipboard(self.owner))
        try:
            yield
        finally:
            assert self.user.CloseClipboard()

    def matches(self, format_id, expected):
        handle = self.user.GetClipboardData(format_id)
        if not handle or self.kernel.GlobalSize(handle) < len(expected):
            return False
        data = self.kernel.GlobalLock(handle)
        assert data
        try:
            return ctypes.string_at(data, len(expected)) == expected
        finally:
            self.kernel.GlobalUnlock(handle)

    def __enter__(self):
        with self.lock():
            assert self.user.CountClipboardFormats() == 0, "Use an isolated empty clipboard for the seeded test"
            assert self.user.EmptyClipboard()
            for kind, payload in self.payloads.items():
                handle = self.kernel.GlobalAlloc(2, len(payload))
                assert handle
                try:
                    data = self.kernel.GlobalLock(handle)
                    assert data
                    ctypes.memmove(data, payload, len(payload))
                    self.kernel.GlobalUnlock(handle)
                    assert self.user.SetClipboardData(kind, handle)
                    handle = None
                finally:
                    if handle:
                        self.kernel.GlobalFree(handle)
        self.verify()
        return self

    def advertise_delayed(self):
        kind = self.user.RegisterClipboardFormatW("CUA.Test.Delayed")
        with self.lock():
            self.user.SetClipboardData(kind, None)
            assert self.user.IsClipboardFormatAvailable(kind)
        return kind

    def verify(self):
        with self.lock():
            for kind, payload in self.payloads.items():
                assert self.matches(kind, payload), f"clipboard format {kind} was lost"

    def concurrent_copy(self):
        return self.matches(13, (self.takeover + "\0").encode("utf-16-le"))

    def __exit__(self, *args):
        with self.lock():
            if self.concurrent_copy() or all(self.matches(kind, payload) for kind, payload in self.payloads.items()):
                assert self.user.EmptyClipboard()
