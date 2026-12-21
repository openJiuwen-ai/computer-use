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
        try:
            return self._publish(owner, screen, encoded, start)
        except (ValueError, struct.error):
            raise local_failure("Invalid HarmonyOS screenshot", "observation_incomplete", screen.bundle) from None

    def _publish(self, owner, screen, encoded, start):
        if not encoded:
            raise local_failure("HarmonyOS screenshot unavailable", "observation_incomplete", screen.bundle)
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
            binding = Binding(self.device.session, screen.pid, screen.window, screen.bundle, capture=token)
            self.register_app_image(owner, png, binding, width, height)
        if not self.controller.adapters.image_delivery_required():
            image_delivered(png)
        return png

    def check(self, binding, screen):
        if binding.session != self.device.session or binding.capture not in self.frames:
            raise local_failure("The HarmonyOS capture expired", "snapshot_expired")
        original, width, height = self.frames[binding.capture]
        # UITest reports physical pixels. SDK delivery has already inverted any MCP resize.
        # During a rotation the display can already have a new basis while
        # WMS still reports the preceding full-screen application bounds.
        latest, w, h = next(reversed(self.frames.values()))
        if screen != original or (latest == screen and (width, height) != (w, h)):
            raise local_failure("The window or its geometry changed. Read it again.", "stale_target")
        return width, height
