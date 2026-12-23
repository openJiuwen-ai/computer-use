# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bind visual references to their own image without publishing new coordinate defaults."""

import weakref
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace

from computer_use.diagnostics import local_failure
from computer_use.identity import WeakIdentityMap
from computer_use.protocol.png import png_size

from .image_coordinates import ImageCoordinates
from .images import register_image_delivery, retain_visual_point
from .interface_images import InterfaceImage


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


_delivered = WeakIdentityMap()


def _retain(frames, index, app, image, epoch, windows, coordinates=None):
    # Keep the same capture tokens as a retained point. The index identity
    # (not PNG bytes or a window number) bounds the lifetime of this binding.
    frame = _Frame(app, image, epoch, coordinates, pending=frames is not _delivered)
    frames.set(index, frame)
    windows.retain_target_capture(
        frame, *(part.image.target.capture for part in image.pieces if part.scope_confirmed)
    )


def bind_visual_delivery(instance, observation, image, epoch, windows):
    """Keep the original map for as long as its exact delivered table is retained."""
    if observation.source_screenshot is not image.png:
        return
    table, source = weakref.ref(observation.visual), weakref.ref(image)
    app, registry = weakref.ref(instance), weakref.ref(windows)

    def delivered():
        index, canvas, references = table(), source(), registry()
        if index is None or canvas is None or references is None:
            return
        if canvas.delivered != epoch or canvas.expired:
            return
        # Preserve the same map an explicit point would retain. Never apply the
        # table's center to whichever window image another App last displayed.
        _retain(_delivered, index, app, replace(canvas), epoch, references)

    register_image_delivery(image.png, delivered)


def retain_visual_frame(instance, observation, image, epoch, windows):
    """Only an exact table returned to this script can identify a pending image."""
    scope = _scope.get()
    if scope is None or not scope.active or observation.source_screenshot is not image.png:
        return
    from .observation import observation_presentation

    presentation = observation_presentation(observation)
    coordinates = presentation.coordinates if presentation is not None else None
    if coordinates is None:
        size, shown = png_size(image.png), png_size(observation.screenshot)
        if size != shown:
            coordinates = ImageCoordinates((size["width"], size["height"]), (shown["width"], shown["height"]))
    _retain(scope.frames, observation.visual, weakref.ref(instance), image, epoch, windows, coordinates)


@dataclass(frozen=True, eq=False)
class _Frame:
    application: weakref.ReferenceType
    source: InterfaceImage
    epoch: int
    coordinates: ImageCoordinates | None
    pending: bool

    def canvas(self, instance, window, epoch):
        """Use this script's exact presentation grid, without changing its source."""
        image = self.source
        if self.application() is not instance or self.epoch != epoch:
            raise local_failure("visual reference belongs to an earlier observation", "stale_frame")
        if window is not None:
            image = image.for_window(window)
        if image is None or image.expired:
            raise local_failure("visual reference belongs to an expired window image", "stale_frame")
        if not self.pending:
            return image
        # Identical source pixels may carry the previous map's delivery
        # epoch, even though this frame's visual table was never displayed.
        return replace(image, delivered=None, delivered_coordinates=self.coordinates)

    def register(self, image):
        """Authorize the resolved point copy only, never its source or an equal PNG."""
        _scope.get().targets.set(image, self.epoch)
        retain_visual_point(image, self.epoch)


def visual_frame(index):
    scope = _scope.get()
    inline = scope.frames.get(index) if scope is not None else None
    return inline or _delivered.get(index)


def script_visual_target(image, epoch):
    scope = _scope.get()
    return scope is not None and scope.targets.get(image) == epoch
