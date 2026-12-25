# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Private identity facts for correlating window catalogue entries across local SDK sessions."""

from computer_use.identity import WeakIdentityMap

_native_windows = WeakIdentityMap()


def retain_window_identity(choice, native):
    """Keep native identifiers out of public WindowChoice fields and model-facing repr."""
    if native is not None:
        _native_windows.set(choice, (native["pid"], native["windowId"]))


def native_window_identity(choice) -> tuple[int, int] | None:
    """Return the verified PID and CGWindowNumber of this exact catalogue record."""
    return _native_windows.get(choice)
