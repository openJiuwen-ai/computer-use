# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Use one explicitly selected, dedicated Android device as a Computer."""

from computer_use import Computer
from computer_use.client.host import global_input_allowed
from computer_use.mobile.session import device_action, open_phone

from .device import Device
from .pipeline import AndroidPipeline

__all__ = ["connect", "go_back", "show_home_screen", "swipe"]


def connect(serial: str, *, adb="adb", apk=None, allow_global_input=True, keep_awake: bool | None = None) -> Computer:
    """Reserve an ADB serial and attach a foreground UI automation session until close()."""
    if not isinstance(allow_global_input, bool):
        raise TypeError("allow_global_input must be a boolean")
    if keep_awake is not None and not isinstance(keep_awake, bool):
        raise TypeError("keep_awake must be a boolean or None")
    port = Device(serial, adb, apk, allow_global_input and global_input_allowed(), keep_awake)
    return open_phone(port, AndroidPipeline, port.start)


def go_back(phone: Computer):
    """Send Android Back once. It can dismiss the on-screen keyboard."""
    return device_action(phone, Device, "back")


def show_home_screen(phone: Computer):
    """Press Android Home once."""
    return device_action(phone, Device, "home")


def swipe(phone: Computer, direction: str):
    """Swipe in the direction the finger moves."""
    if direction not in ("up", "down", "left", "right"):
        raise ValueError("Expected up, down, left or right")
    return device_action(phone, Device, "swipe", direction=direction)
