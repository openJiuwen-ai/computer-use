# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Plan one bounded set of touch contacts. Recording never presses a finger."""

from dataclasses import dataclass, field

from computer_use.diagnostics import local_failure
from computer_use.interaction.agent.requests import UIPointer
from computer_use.interaction.records import instance_state
from computer_use.interaction.requests import ComputerInput
from computer_use.native.contracts import Intent
from computer_use.protocol.primitives import finite
from computer_use.session.operations import operation

from . import parameters
from .execution import on_session, synchronous
from .targets import as_target, image_target


def _milliseconds(seconds):
    if not finite(seconds) or seconds <= 0 or not finite(seconds * 1000):
        raise local_failure("gesture duration must be a finite positive number of seconds")
    return max(1, round(seconds * 1000))


@dataclass
class _Finger:
    # Records are (kind, absolute milliseconds, endpoint index). A pause
    # between contacts advances this finger's clock without touching the screen.
    events: list = field(default_factory=list)
    time: int = 0
    pressed: int | None = None

    def lift_time(self):
        # A down and up in the very same tick is not a discernible tap.
        return self.time + 40 if self.time == self.pressed else self.time

    def finish(self, end):
        events = tuple(self.events)
        return events if self.pressed is None else (*events, ("up", end, None))


class _Plan:
    def __init__(self, controller, app):
        if "touchGesture" not in controller.port.capabilities:
            raise local_failure("This driver does not support touch gestures", "unsupported_operation")
        self.controller, self.app = controller, app
        self.session = controller.port.session_identity
        self.fingers = {}
        self.points = []
        self.image = None
        self.sent = False

    def endpoint(self, target):
        if isinstance(target, tuple):
            point = parameters.point(target)
            if self.app is None:
                return point
            target = image_target(self.controller, self.app, point)
        else:
            target = as_target(self.controller, target)
        if self.app is None:
            return target
        # Keep App pixel endpoints tied to the frame delivered when recorded.
        # pylint: disable=protected-access
        if target._owner is None or instance_state(target._owner) is not instance_state(self.app):
            raise local_failure("gesture target belongs to another App", "stale_target")
        point, image = target._app_endpoint(instance_state(self.app))
        if image is not None:
            if self.image is not None and (
                self.image.png is not image.png or self.image.delivered_coordinates != image.delivered_coordinates
            ):
                raise local_failure("gesture points must use one delivered image", "stale_target")
            self.image = image
        return point

    def request(self):
        if not self.points:
            raise local_failure("a gesture requires at least one contact")
        # A delay while up matters only if followed by another press. Ignore
        # idle fingers and trailing gaps when deciding the last release.
        end = max(
            f.lift_time() if f.pressed is not None else f.events[-1][1] for f in self.fingers.values() if f.events
        )
        tracks = tuple(f.finish(end) for _, f in sorted(self.fingers.items()) if f.events)
        points = tuple(self.points)
        if self.app is None:
            intent = Intent("action", {"action": "gesture", "tracks": tracks}, global_input=True)
            return ComputerInput(intent, points)
        return UIPointer(self.app, "gesture", points, {"tracks": tracks}, image=self.image)


class TouchGesture:
    """A one-shot touch plan. Finger views share a start time, targets and one perform()."""

    def __init__(self, plan=None, index=0):
        if not isinstance(plan, _Plan):
            raise TypeError("Use Computer.gesture() or App.gesture()")
        self._plan = plan
        self._controller = plan.controller
        self._executor = self._controller._executor
        self._track = plan.fingers.setdefault(index, _Finger())

    def _check(self):
        if self._plan.sent:
            raise local_failure("gesture already submitted; create a new plan for a new action")
        if self._plan.session != self._controller.port.session_identity:
            raise local_failure("gesture session has ended", "stale_target")

    @on_session
    def finger(self, index):
        """Select a finger. Re-selecting a finger continues its own timeline."""
        self._check()
        if not isinstance(index, int) or isinstance(index, bool) or index < 0:
            raise local_failure("finger index must be a nonnegative integer")
        return TouchGesture(self._plan, index)

    @on_session
    def down(self, target):
        self._check()
        if self._track.pressed is not None:
            raise local_failure("lift this finger before another down")
        self._plan.points.append(self._plan.endpoint(target))
        self._track.pressed = self._track.time
        self._track.events.append(("down", self._track.time, len(self._plan.points) - 1))
        return self

    @on_session
    def move_to(self, target, *, duration=0.3):
        self._check()
        if self._track.pressed is None:
            raise local_failure("move_to requires a finger down")
        dt = _milliseconds(duration)
        self._plan.points.append(self._plan.endpoint(target))
        self._track.time += dt
        self._track.events.append(("move", self._track.time, len(self._plan.points) - 1))
        return self

    @on_session
    def hold(self, duration):
        """Advance time in seconds. While down, remain at the current point."""
        self._check()
        self._track.time += _milliseconds(duration)
        if self._track.pressed is not None:
            self._track.events.append(("hold", self._track.time, None))
        return self

    @on_session
    def up(self):
        self._check()
        if self._track.pressed is None:
            raise local_failure("up requires a finger down")
        self._track.time = self._track.lift_time()
        self._track.events.append(("up", self._track.time, None))
        self._track.pressed = None
        return self

    @synchronous
    async def perform(self):
        """Submit once, lifting all remaining fingers at the end of the longest track."""
        self._check()
        request = self._plan.request()
        self._plan.sent = True
        return await operation(lambda: self._controller.run(request))


def touch_gesture(controller, app, start):
    gesture = TouchGesture(_Plan(controller, app))
    return gesture if start is None else gesture.down(start)
