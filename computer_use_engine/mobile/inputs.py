# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Resolve one mobile input on the existing Agent and Computer routes."""

from dataclasses import dataclass

from computer_use.diagnostics import local_failure
from computer_use.interaction.agent.pipeline import AgentInterfacePipeline
from computer_use.interaction.global_input import point_locator
from computer_use.interaction.write.ui.pipeline import input_image
from computer_use.session.operations import current_operation_budget


def _window_identity(binding):
    return binding.session, binding.surface, binding.root_window, binding.instance


@dataclass(frozen=True)
class TouchTargets:
    """Points may be native screen coordinates, delivered pixels or retained elements."""

    locations: tuple

    @property
    def nodes(self):
        return tuple(dict.fromkeys(b for b, _ in self.locations if b and b.node))

    @property
    def capture(self):
        return next((b for b, _ in self.locations if b and b.capture), None)

    @property
    def pixels(self):
        return [p for b, p in self.locations if b and b.capture]

    def receiver(self):
        frame = self.capture
        receiver = None
        for binding, _ in self.locations:
            if not binding:
                continue
            if binding.capture and binding != frame:
                raise local_failure("gesture points must use one capture", "stale_target")
            if binding.is_desktop:
                continue
            if receiver and _window_identity(binding) != _window_identity(receiver):
                raise local_failure("gesture targets belong to different windows", "stale_target")
            receiver = binding
        return receiver or frame

    def resolve(self, pixels, node_point):
        mapped = iter(pixels)
        return [
            node_point(b.node) if b and b.node else next(mapped) if b and b.capture else p for b, p in self.locations
        ]


def touch_tracks(args, endpoints):
    """Materialize the plan after mapping. Native Android also accepts node IDs."""

    def event(kind, at, index):
        result = {"kind": kind, "at": at}
        if index is not None:
            point = endpoints[index]
            result["point"] = point if isinstance(point, str) else list(point)
        return result

    return [[event(*item) for item in track] for track in args["tracks"]]


def check_duration(args, limit_ms):
    """A complete timeline must fit inside this device command and the caller's budget."""
    check_duration_ms(max(track[-1][1] for track in args["tracks"]), limit_ms)


def check_duration_ms(duration, limit_ms):
    budget = current_operation_budget()
    remaining = budget.remaining() if budget else None
    if duration >= limit_ms or (remaining is not None and duration >= remaining):
        raise local_failure("Gesture duration exceeds the available execution time", "input_unavailable")


class MobileInputs(AgentInterfacePipeline):
    async def pointer(self, ui, intent, points, options, control, *, global_input=False, image=None):
        canvas = None
        locations = []
        for point in points:
            if intent == "gesture" and not isinstance(point, tuple):
                locations.append((point["binding"], None))
                continue
            if canvas is None:
                canvas = input_image(self.controller, ui, image)
            piece, position = canvas.hit(point, scope_required=False)
            locations.append((piece.image.target, position))
        return await self._pointer_input(ui, intent, options, locations, global_input)

    async def device_input(self, request, control):
        args = request.intent.parameters
        kind = args["action"] if request.intent.kind == "action" else request.intent.kind
        locations = [(None, p) if isinstance(p, tuple) else point_locator(p) for p in request.points]
        return await self._pointer_input(None, kind, args, locations, True)

    async def _pointer_input(self, ui, kind, args, locations, global_input):
        if kind == "gesture":
            points = TouchTargets(tuple(locations))
            binding = points.receiver()
        else:
            binding = locations[0][0] if locations else None
            if kind == "drag":
                if any(key and key.node for key, _ in locations):
                    raise local_failure(
                        "Mobile drag by element is unsupported. Use gesture().", "unsupported_operation"
                    )
                if any(key != binding for key, _ in locations):
                    raise local_failure("Cannot drag between different captures", "unsupported_operation")
            points = [p for _, p in locations if p is not None]
        return await self.perform(ui, kind, args, binding, points, global_input=global_input)
