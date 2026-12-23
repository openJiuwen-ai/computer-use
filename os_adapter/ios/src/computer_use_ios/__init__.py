# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A foreground-only Computer for an iPhone connected to the local Appium host."""

from computer_use import Computer
from computer_use.client.host import global_input_allowed
from computer_use.mobile.session import device_action, open_phone

from .device import Device
from .pipeline import IOSPipeline

__all__ = ["connect", "show_home_screen", "swipe"]


def connect(udid: str, *, server_url="http://127.0.0.1:4723", capabilities=None, allow_global_input=True) -> Computer:
    """Reserve the requested device until Computer.close(), then start an XCUITest session."""
    if not isinstance(allow_global_input, bool):
        raise TypeError("allow_global_input must be a boolean")
    options = dict(capabilities or {})
    device = Device(udid, server_url, allow_global_input and global_input_allowed())
    return open_phone(device, IOSPipeline, lambda: device.start(options))


def show_home_screen(phone: Computer):
    """Press the device's Home button once."""
    return device_action(phone, Device, "home")


def swipe(phone: Computer, direction: str):
    """Swipe in the direction of finger travel."""
    if direction not in ("up", "down", "left", "right"):
        raise ValueError("Expected up, down, left or right")
    return device_action(phone, Device, "swipe", direction=direction)
