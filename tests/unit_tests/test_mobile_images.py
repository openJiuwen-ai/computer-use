# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Mobile image delivery is independent of desktop window storage."""

import gc
from types import SimpleNamespace

from computer_use.mobile.images import MobileImages
from computer_use.native.contracts import Binding
from computer_use.session.interfaces import InstanceState


class AppScope:
    __slots__ = ("__weakref__", "_instance")

    def __init__(self, state):
        self._instance = state


def test_only_delivered_mobile_captures_replace_the_coordinate_basis():
    sources = {}

    def register(png, source):
        sources[png] = source

    adapters = SimpleNamespace(register_image=register, image_delivery_epoch=lambda: 1)
    images = MobileImages(SimpleNamespace(adapters=adapters, port=SimpleNamespace(platform="android")))
    state = InstanceState("editor")
    owner = AppScope(state)

    def capture(scope, png):
        binding = Binding("session", "pid", "window", "editor", capture=png.hex())
        images.register_app_image(scope, png, binding, 10, 20)

    capture(owner, b"first")
    sources[b"first"]["delivered"]()
    capture(owner, b"pending")
    gc.collect()
    assert state.delivered_image.png == b"first"
    assert sources[b"pending"]["current"]()
    sources[b"pending"]["delivered"]()
    assert state.delivered_image.png == b"pending"
    gc.collect()
    assert not sources[b"first"]["current"]()

    capture(owner, b"abandoned")
    del owner
    gc.collect()
    assert not sources[b"abandoned"]["current"]()
