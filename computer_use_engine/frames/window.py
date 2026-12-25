# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Select the session's exact-window producer, independently of explicit watch streams."""

import os
from contextvars import ContextVar

frame_owner = ContextVar("computer_use_frame_controller", default=None)


def use_window_frames(controller=None):
    controller = controller if controller is not None else frame_owner.get()
    if getattr(controller, "input_mode", None) != "foreground":
        return False
    transport = controller.transport
    return (
        getattr(transport, "platform", None) == "macos"
        and "nativeWindowFrameV1" in transport.capabilities
        and os.environ.get("COMPUTER_USE_LIVE_OBSERVATION", "1") != "0"
    )
