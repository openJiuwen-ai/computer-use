# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bind screenshot pixels to the exact frame delivered by Python or MCP."""

import base64
import struct
import time
from uuid import uuid4

from computer_use.client.images import image_delivered
from computer_use.diagnostics import local_failure
from computer_use.mobile.images import MobileImages
from computer_use.native.contracts import Binding
from computer_use.protocol.captures import decode_capture


class Images(MobileImages):
    def capture(self, owner, screen, encoded, start):
        if not encoded:
            raise local_failure("Android screenshot unavailable", "observation_incomplete", screen.package)
        width, height = struct.unpack(">II", base64.b64decode(encoded[:32])[16:24])
        token = uuid4().hex
        kind = "desktop" if owner is None else "window"
        png = decode_capture(
            {
                "id": token,
                "scope": screen.package,
                "kind": kind,
                "png": encoded,
                "width": width,
                "height": height,
                "startedAt": start,
                "completedAt": time.monotonic(),
            },
            kind,
        )
        self.frames[token] = (screen, width, height)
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
            binding = Binding(self.device.session, screen.window, screen.window, screen.package, capture=token)
            self.register_app_image(owner, png, binding, width, height)
        if not self.controller.adapters.image_delivery_required():
            image_delivered(png)
        return png

    def logical(self, binding, points):
        if binding.session != self.device.session or binding.capture not in self.frames:
            raise local_failure("The Android screen capture expired", "snapshot_expired")
        screen, width, height = self.frames[binding.capture]
        size = screen.size
        constraints = {"size": size}
        if screen.geometry:
            constraints["captureGeometry"] = screen.geometry
        return constraints, [[x * size[0] / width, y * size[1] / height] for x, y in points]
