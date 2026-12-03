# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Client for a leftover resident isolated-desktop broker.

Current installs use ``isolated_launcher`` (one-shot task).  This module only
talks to an older named-pipe broker so ``clean`` / ``setup`` can ask it to exit.
It does not host a pipe server.
"""

from __future__ import annotations

import ctypes
import json
import logging
from pathlib import Path

_LOG = logging.getLogger(__name__)

_PIPE = r"\\.\pipe\ComputerUseIsolated"
_ACCESS = 0xC0000000  # GENERIC_READ | GENERIC_WRITE
_OPEN_EXISTING = 3
_MESSAGE_MODE = 2
_BUFFER = 65536


def _api():
    library = ctypes.WinDLL("kernel32", use_last_error=True)
    # Prefer default ctypes marshalling over long Microsoft prototype copies.
    return library


def _invalid(handle):
    return handle in (0, None, ctypes.c_void_p(-1).value)


def _exchange(library, handle, message):
    mode = ctypes.c_uint32(_MESSAGE_MODE)
    if not library.SetNamedPipeHandleState(handle, ctypes.byref(mode), None, None):
        raise ctypes.WinError(ctypes.get_last_error())
    outbound = json.dumps(message).encode("utf-8")
    written = ctypes.c_uint32()
    if not library.WriteFile(handle, outbound, len(outbound), ctypes.byref(written), None):
        raise ctypes.WinError(ctypes.get_last_error())
    inbox = ctypes.create_string_buffer(_BUFFER)
    read = ctypes.c_uint32()
    if not library.ReadFile(handle, inbox, _BUFFER, ctypes.byref(read), None):
        raise ctypes.WinError(ctypes.get_last_error())
    return json.loads(inbox.raw[: read.value].decode("utf-8"))


def request(message, timeout=40000):
    """Send one JSON request to a legacy broker, if one is still listening."""
    library = _api()
    library.WaitNamedPipeW(_PIPE, int(timeout))
    handle = library.CreateFileW(_PIPE, _ACCESS, 0, None, _OPEN_EXISTING, 0, None)
    if _invalid(handle):
        raise OSError(ctypes.get_last_error(), "Computer Use isolated daemon is not running")
    try:
        return _exchange(library, handle, message)
    finally:
        library.CloseHandle(handle)


def newest_request(root, port):
    """Return the newest session request that advertises ``port``."""
    matches = []
    root = Path(root)
    for path in root.glob("session-*/request.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        try:
            if int(payload.get("port", -1)) == int(port):
                matches.append(path)
        except (TypeError, ValueError):
            continue
    return max(matches, key=lambda path: path.stat().st_mtime, default=None)


# Compatibility alias used by older unit tests.
_newest_request = newest_request


def main(argv=None):
    _LOG.error("The resident isolated-desktop broker has been removed; use isolated_launcher.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
