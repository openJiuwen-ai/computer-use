# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Map delivered image pixels to the logical coordinate system used by XCTest."""

import base64
import struct
import time
from uuid import uuid4

from computer_use.client.images import image_delivered
from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.mobile.images import MobileImages
from computer_use.native.contracts import Binding
from computer_use.protocol.captures import decode_capture


class Images(MobileImages):
    async def size(self):
        rect = await self.device.request("window/rect")
        return rect["width"], rect["height"]

    async def _layout(self, screen):
        try:
            keyboard = await self.device.mobile("isKeyboardShown")
        except ComputerUseError as error:
            if error.code not in ("unsupported_operation", "invalid_request"):
                raise
            keyboard = None
        return screen.bundle, screen.pid, screen.orientation, keyboard

    async def capture(self, owner, screen):
        start = time.monotonic()
        size = await self.size()
        layout = await self._layout(screen)
        encoded = await self.device.request("screenshot")
        width, height = struct.unpack(">II", base64.b64decode(encoded[:32])[16:24])
        token = uuid4().hex
        kind = "desktop" if owner is None else "window"
        png = decode_capture(
            {
                "id": token,
                "scope": screen.bundle,
                "kind": kind,
                "png": encoded,
                "width": width,
                "height": height,
                "startedAt": start,
                "completedAt": time.monotonic(),
            },
            kind,
        )
        self.frames[token] = (size, width, height, layout)
        if len(self.frames) > 128:
            self.frames.popitem(last=False)
        if owner is None:
            display = {"captured": True, "rect": {"x": 0, "y": 0, "width": width, "height": height}}
            self.controller.desktop.record(
                {
                    "screenshot": png,
                    "desktopRef": token,
                    "binding": {"session": self.device.session},
                    "observation": {"displays": [display]},
                }
            )
        else:
            binding = Binding(self.device.session, screen.pid, screen.bundle, screen.bundle, capture=token)
            self.register_app_image(owner, png, binding, width, height)
        if not self.controller.adapters.image_delivery_required():
            image_delivered(png)
        return png

    async def logical(self, screen, binding, points, *, size=None):
        if binding.session != self.device.session or binding.capture not in self.frames:
            raise local_failure("The iOS screen capture expired", "snapshot_expired")
        original, width, height, layout = self.frames[binding.capture]
        size = size or await self.size()
        if size != original or layout != await self._layout(screen):
            raise local_failure("The iOS screen geometry changed. Read the screen again.", "stale_target")
        return [(x * size[0] / width, y * size[1] / height) for x, y in points], layout[-1]
