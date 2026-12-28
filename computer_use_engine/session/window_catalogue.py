# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Private native facts about exact window catalogue entries."""

from computer_use.identity import WeakIdentityMap

_native_windows = WeakIdentityMap()
_foreground_windows = WeakIdentityMap()


def retain_foreground_window(choice):
    """Mark only the record for the foreground HWND in this catalogue snapshot."""
    _foreground_windows.set(choice, True)


def is_foreground_window(choice) -> bool:
    return _foreground_windows.has(choice)


def retain_window_identity(choice, native):
    """Keep native identifiers out of public WindowChoice fields and model-facing repr."""
    if native is not None:
        _native_windows.set(choice, (native["pid"], native["windowId"]))


def native_window_identity(choice) -> tuple[int, int] | None:
    """Return the verified PID and CGWindowNumber of this exact catalogue record."""
    return _native_windows.get(choice)
