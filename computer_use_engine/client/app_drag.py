# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Immutable input and observation scope for an App-created drag handle."""

from computer_use.diagnostics import local_failure
from computer_use.interaction.agent.scope import request_scope
from computer_use.interaction.records import instance_state
from computer_use.interaction.requests import AppDragInput
from computer_use.interaction.write.ui.pipeline import input_image
from computer_use.native.contracts import Intent
from computer_use.native.scopes import window_binding
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.operations import operation

from . import parameters
from .targets import as_target, image_target, retained_window_ref


class AppDragScope:
    """Retain a destination once; neither focus nor a later App read may retarget it."""

    def __init__(self, controller, app, owner, window, binding):
        self.controller = controller
        self.app, self.owner, self.window = app, owner, window
        self.binding = window_binding(binding)

    @staticmethod
    async def create(controller, app, start, window):
        if window is None:
            window = retained_window_ref(start, None, "drag_begin", controller, app)
        owner = await request_scope(controller, app, window)
        point = AppDragScope._point(controller, owner, start)
        binding, _ = AppDragScope._locator(controller, owner, point)
        if any(value is None for value in (binding.instance, binding.root_window, binding.surface)):
            raise local_failure("App drag requires a retained application window", "stale_target")
        if getattr(owner, "_anchor", None) is not None:
            # A retained Target may come from another window of this same App.
            # The requested image scope must contain the actual receiving member.
            # pylint: disable-next=protected-access
            anchor = owner._anchor
            if binding.root_window != anchor:
                scoped_image = input_image(controller, owner, current=False)
                if window_binding(binding) not in {
                    window_binding(piece.image.target) for piece in scoped_image.pieces
                }:
                    raise local_failure("drag start is outside the requested window", "stale_target")
        if window is None:
            # Resolve a published original alias once, before input. The App's
            # current window may change after a later read and is not a lease.
            directory = instance_state(owner).directory
            window = controller.interfaces.windows.reference(
                binding.session, directory["application"],
                WindowIdentity(binding.root_window, binding.surface, binding.instance),
            ) if directory is not None else None
            if window is None:
                raise local_failure("the drag's window has no retained reference; read it again", "stale_target")
        owner = await request_scope(controller, app, window)
        scope = AppDragScope(controller, app, owner, window, binding)
        scope.input_point(point)
        return scope, point

    @staticmethod
    def _point(controller, owner, value):
        target = image_target(controller, owner, parameters.point(value)) if isinstance(value, tuple) else as_target(
            controller, value
        )
        # Targets keep their original application even when two windows share pixels.
        # pylint: disable-next=protected-access
        if target._owner is None or instance_state(target._owner) is not instance_state(owner):
            raise local_failure("drag target belongs to another App", "stale_target")
        return target

    @staticmethod
    def _locator(controller, owner, target, *, binding=None):
        # Retained target coordinates belong to their image, never the most recent screen scale.
        # pylint: disable=protected-access
        if target._image is not None:
            image = input_image(controller, owner, target._image)
            # After down, transparent pixels within the pressed window remain
            # valid drag destinations. Visible pixels from another member do not.
            source = next((piece for piece in image.pieces
                           if piece.scope_confirmed and window_binding(piece.image.target) == binding), None)
            piece, point = image.hit(target._point, drag_source=source)
            return piece.image.target, point
        if target._snapshot is not None:
            return target._binding, None
        raise local_failure("App drag cannot use a desktop point", "stale_target")

    def input_point(self, value):
        target = self._point(self.controller, self.owner, value)
        binding, _ = self._locator(self.controller, self.owner, target, binding=self.binding)
        if window_binding(binding) != self.binding:
            raise local_failure("drag target must remain in its original window", "stale_target")
        return target

    async def send_input(self, kind, options, points=()):
        binding, params = self.binding, dict(options)
        if points:
            binding, point = self._locator(
                self.controller, self.owner, self.input_point(points[0]), binding=self.binding,
            )
            if point is not None:
                params.update(x=point[0], y=point[1])
        request = AppDragInput(self.owner, Intent(kind, params), binding)
        return await operation(lambda: self.controller.run(request))
