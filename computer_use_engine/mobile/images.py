# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bind a mobile App's single captured surface to the exact pixels delivered to the caller."""

import hashlib
import weakref
from collections import OrderedDict

from computer_use.interaction.read.acquisition.images.capture import WindowImage
from computer_use.interaction.records import instance_state
from computer_use.session.interface_images import ImagePiece, InterfaceImage


class MobileImages:
    """Keep the newest capture alive per App until it is replaced or the handle expires."""

    def __init__(self, controller):
        self.controller = controller
        self.device = controller.port
        self.frames = OrderedDict()
        self._captures = weakref.WeakKeyDictionary()

    def register_app_image(self, owner, png, binding, width, height):
        adapters = self.controller.adapters
        piece = ImagePiece(binding.surface, WindowImage(binding, png, {}, {}), (0, 0, width, height))
        captured = InterfaceImage(png, (piece,), (), digest=hashlib.sha256(png).digest())
        self._captures[owner] = captured
        canvas, instance = weakref.ref(captured), weakref.ref(instance_state(owner))

        def deliver(coordinates=None):
            image, state = canvas(), instance()
            if image is not None and state is not None:
                image.delivered_coordinates = coordinates
                image.delivered = adapters.image_delivery_epoch()
                state.delivered_image = image

        adapters.register_image(
            png,
            {
                "kind": "window",
                "selector": binding.surface,
                "coordinateScope": (self.device.platform, binding.session, binding.surface),
                "delivered": deliver,
                "current": lambda: canvas() is not None,
            },
        )
