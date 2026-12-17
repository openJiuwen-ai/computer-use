# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Script-local visual targets without publishing a raw coordinate canvas."""

import weakref
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace

from computer_use.diagnostics import local_failure
from computer_use.identity import WeakIdentityMap
from computer_use.protocol.png import png_size

from .image_coordinates import ImageCoordinates
from .images import retain_visual_point
from .interfaces import WindowIdentity


@dataclass
class _VisualScope:
    frames: WeakIdentityMap = field(default_factory=WeakIdentityMap)
    targets: WeakIdentityMap = field(default_factory=WeakIdentityMap)
    active: bool = True
    coordinates: Callable[[object], ImageCoordinates | None] | None = None


_scope = ContextVar("computer_use_visual_continuation", default=None)


@contextmanager
def visual_continuation_scope(coordinates):
    scope = _VisualScope(coordinates=coordinates)
    token = _scope.set(scope)
    try:
        yield
    finally:
        scope.active = False
        scope.coordinates = None
        scope.frames.clear()
        scope.targets.clear()
        _scope.reset(token)


def script_visual_coordinates(png):
    """Plan only the display grid. Input always uses the eventual delivery."""
    scope = _scope.get()
    project = scope.coordinates if scope is not None and scope.active else None
    return project(png) if project is not None else None


def retain_visual_frame(instance, observation, image, epoch):
    """Only an exact table returned to this script can identify a pending image."""
    scope = _scope.get()
    if scope is None or not scope.active or observation.source_screenshot is not image.png:
        return
    size, shown = png_size(image.png), png_size(observation.screenshot)
    coordinates = None if size == shown else ImageCoordinates(
        (size["width"], size["height"]), (shown["width"], shown["height"])
    )
    scope.frames.set(observation.visual, _Frame(weakref.ref(instance), weakref.ref(image), epoch, coordinates))


@dataclass(frozen=True)
class _Frame:
    application: weakref.ReferenceType
    source: weakref.ReferenceType
    epoch: int
    coordinates: ImageCoordinates | None

    def canvas(self, instance, window, epoch):
        """Use this script's exact presentation grid, without changing its source."""
        image = self.source()
        if self.application() is not instance or self.epoch != epoch or image is None:
            raise local_failure("visual reference belongs to an earlier observation", "stale_frame")
        if window is not None:
            image = image.for_window(window)
        if image is None or image.expired:
            raise local_failure("visual reference belongs to an expired window image", "stale_frame")
        # Identical source pixels may carry the previous map's delivery
        # epoch, even though this frame's visual table was never displayed.
        return replace(image, delivered=None, delivered_coordinates=self.coordinates)

    def register(self, image, binding):
        """Authorize the resolved point copy only, never its source or an equal PNG."""
        identity = WindowIdentity(binding.root_window, binding.surface, binding.instance)
        source = self.application().sampled_window_images.get(identity)
        if source is None or source.png is not image.png:
            raise local_failure("visual reference belongs to a superseded image", "stale_frame")
        _scope.get().targets.set(image, self.epoch)
        retain_visual_point(image, self.epoch)


def script_visual_frame(index):
    scope = _scope.get()
    return scope.frames.get(index) if scope is not None else None


def script_visual_target(image, epoch):
    scope = _scope.get()
    return scope is not None and scope.targets.get(image) == epoch
