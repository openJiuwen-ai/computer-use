# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Explicit Computer input, with window-bound click preparation owned by the native write."""

from __future__ import annotations

import asyncio
from dataclasses import asdict

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.identity import freeze_result
from computer_use.interaction.requests import ComputerInput
from computer_use.interaction.write.progress import failure
from computer_use.interaction.write.request.model import ObservedAction
from computer_use.native.contracts import Binding, Cleanup, Confirmation, Dispatch, GlobalTarget, Intent
from computer_use.native.transport import encode_target
from computer_use.pipeline import Contract, Effect
from computer_use.pipeline.core import Node
from computer_use.session.events import action_completed, observations_before_write, publish_cancelled_action


def point_locator(target):
    """Keep the selected image piece and its pixel in the same coordinate space."""
    # pylint: disable=protected-access
    binding, point = target._binding, target._point
    if point is None and target._snapshot is None:
        raise local_failure("a global pointer target requires an Element or an image point")
    if target._image is not None:
        piece, point = target._image.hit(point, scope_required=False)
        binding = piece.image.target
    return binding, point


def uses_global_primitive(port, request):
    """Choose the native transport while the caller's destination is still intact."""
    kind = request.intent.kind
    if kind == "showWindow" and (port.platform != "macos" or "nativeGlobalInput:showWindow" not in port.capabilities):
        raise local_failure(
            "This driver cannot show a window separately. For an intended foreground click, "
            "use computer.click(target=app.point((x, y), window=ref)).",
            "unsupported_operation",
            "Computer",
        )
    held_intents = ("drag_begin", "drag_move", "drag_end")
    required = held_intents if kind == "drag_begin" else (kind,)
    if kind in held_intents and (
        "nativeGlobalInputIntentsV1" not in port.capabilities
        or any(f"nativeGlobalInput:{intent}" not in port.capabilities for intent in required)
    ):
        raise local_failure(
            "The current desktop driver does not support held drags. Update the driver or use a supported desktop.",
            "unsupported_operation", "Computer",
        )
    if port.platform == "windows" and kind == "click":
        point, = request.points
        # The Windows window-bound SendInput route can expose and recheck the original receiver.
        # pylint: disable-next=protected-access
        if not isinstance(point, tuple) and not point._binding.is_desktop:
            return False
    if "nativeGlobalInputIntentsV1" in port.capabilities:
        if f"nativeGlobalInput:{kind}" not in port.capabilities:
            raise local_failure(
                f"The current desktop does not support global {kind}.", "unsupported_operation", "Computer"
            )
        return True
    # These are the raw operations supported by drivers predating per-intent negotiation.
    return port.platform == "macos" or (port.platform == "windows" and kind in ("key", "insert", "paste"))


async def global_parameters(port, request, remaining):
    points = []
    for target in request.points:
        if isinstance(target, tuple):
            points.append(target)
            continue
        binding, point = point_locator(target)
        if port.platform == "macos" and request.intent.kind == "click" and binding.surface is not None:
            if "nativeGlobalWindowClickV1" not in port.capabilities:
                raise local_failure(
                    "Update the macOS driver to click a window target in the foreground.",
                    "unsupported_operation",
                    "Computer",
                )
            locator = {
                "target": encode_target(binding), "point": None if point is None else {"x": point[0], "y": point[1]},
            }
            return {**request.intent.parameters, "windowPoint": locator}
        points.append(await port.locate_point(binding, point, remaining()))
    return input_parameters(request, points)


def input_parameters(request, points):
    parameters = dict(request.intent.parameters)
    if request.intent.kind == "drag":
        if points[0] == points[1]:
            raise local_failure("drag start and end must differ")
        parameters.update(fromX=points[0][0], fromY=points[0][1], toX=points[1][0], toY=points[1][1])
    elif points:
        parameters.update(x=points[0][0], y=points[0][1])
    return parameters


def global_impact(port, step=None, error=None, *, entered=False, window_click=False):
    """Keep actual native effects and uncertainty without inventing a selected route."""
    actual = asdict(step.impact) if step is not None and step.impact is not None else None
    if actual is not None:
        actual["foreground_changed"] = step.impact.foreground_changed.value
        actual["effects"] = tuple(actual["effects"])
    dispatch = (
        step.dispatch.value
        if step is not None
        else "notDispatched"
        if not entered or getattr(error, "effect", None) == "none"
        else "partial"
        if getattr(error, "effect", None) == "partial"
        else "unknown"
    )
    return {
        "global_input_allowed": port.policy.allow_global_input,
        "attempts": (
            {
                "route": "global_input",
                "declared_global_input": "yes",
                "preparation_potential": None,
                "foreground_requested": window_click,
                "preparation_only": False,
                "preparation": step.preparation if step is not None else None,
                "dispatch": dispatch,
                "cleanup": step.cleanup.value if step is not None else "unknown",
                "actual": actual,
            },
        )
        if entered
        else (),
    }


class GlobalInput(Node):
    """Dispatch a screen primitive or use the original window, element, or capture binding."""

    def __init__(self, controller):
        self.controller, self.children = controller, ()
        super().__init__(
            "GlobalInput", Contract(ComputerInput, object, {Effect.QUERY, Effect.DISPATCH, Effect.RESOURCE})
        )

    async def _arun(self, request, control):
        controller, port = self.controller, self.controller.port
        observations_before_write(controller)
        with port.calls.claim(30000) as remaining:
            session = await port.connect(remaining())
            if uses_global_primitive(port, request):
                return await self._primitive(request, GlobalTarget(session.session), remaining)
        return await self._captured_input(request)

    async def _primitive(self, request, scope, remaining):
        port = self.controller.port
        if request.intent.kind == "showWindow":
            ref = request.intent.parameters["window"]
            entry = self.controller.interfaces.windows.resolve(ref, scope.session)
            window = entry.identity
            binding = Binding(entry.session, window.instance, window.window, window.surface)
            parameters = {"window": encode_target(binding)}
        else:
            parameters = await global_parameters(port, request, remaining)
        window_click = "windowPoint" in parameters or request.intent.kind == "showWindow"
        intent = Intent(request.intent.kind, parameters, global_input=True)
        step, entered = None, False
        receipt = None
        try:
            async with port.calls.operation(scope, remaining, intent=intent) as operation:
                entered = True
                step = await port.execute_global(operation.token, scope, intent, remaining())
                confirmed_noop = (
                    intent.kind in ("insert", "paste")
                    and intent.parameters["text"] == ""
                    and step.dispatch == Dispatch.NOT_DISPATCHED
                    and step.confirmation == Confirmation.CONFIRMED
                ) or (
                    intent.kind in ("drag_end", "showWindow")
                    and step.dispatch == Dispatch.NOT_DISPATCHED
                    and step.confirmation == Confirmation.CONFIRMED
                )
                input_missing = step.dispatch != Dispatch.DISPATCHED and not confirmed_noop
                if input_missing or step.error_code is not None or step.cleanup != Cleanup.COMPLETE:
                    raise failure(
                        step.error_code or "execution_unknown",
                        "Computer",
                        step.detail,
                        step.dispatch,
                        step.preparation,
                    )
                receipt = {
                    "status": "verified" if step.confirmation == Confirmation.CONFIRMED else "dispatched",
                    "detail": step.detail,
                    "target": "Computer",
                    "intent": intent.kind,
                    "impact": global_impact(port, step, entered=True, window_click=window_click),
                }
        except asyncio.CancelledError as caught:
            caught.impact = global_impact(port, step, caught, entered=entered, window_click=window_click)
            if receipt is not None:
                publish_cancelled_action(caught, freeze_result(receipt))
            raise
        except BaseException as caught:
            # Never replay: a lost or partial receipt may already have changed
            # the desktop. Cleanup errors also retain known dispatch evidence.
            if isinstance(caught, ComputerUseError):
                error = caught
                if step is not None:
                    error.effect = failure(
                        error.code, error.target, error.detail, step.dispatch, step.preparation, error.effect
                    ).effect
            else:
                error = failure(
                    "execution_unknown" if entered else "execution_failed",
                    "Computer",
                    str(caught),
                    step.dispatch if step is not None else Dispatch.UNKNOWN if entered else Dispatch.NOT_DISPATCHED,
                    step.preparation if step is not None else (),
                )
            error.impact = global_impact(port, step, error, entered=entered, window_click=window_click)
            if receipt is not None and port.calls.retired:
                # Finish can fail independently of the completed native unit.
                error.action_receipt = freeze_result(receipt)
                error.scope_cleanup = "unknown"
            # The execution boundary supplies the public-method name for error formatting.
            # pylint: disable-next=protected-access
            error._method = intent.kind
            if error is caught:
                raise
            raise error from caught
        try:
            action_completed(receipt)
            # The global route uses the session-owned result constructor without object routing.
            # pylint: disable-next=protected-access
            return self.controller._action_result(
                receipt,
                observation=ObservedAction(
                    receipt, observation_status="not_requested", window_lifecycle="not_applicable",
                ),
            )
        except BaseException as caught:
            if intent.kind == "drag_begin":
                # Native begin and finish succeeded, but no public gesture can
                # be returned. The public-call boundary closes this driver;
                # native shutdown releases its pair independently of registry.
                port.calls.retired = True
                caught.action_receipt = freeze_result(receipt)
            raise

    async def _captured_input(self, request):
        """Execute with the original binding, or with captured coordinates on older drivers."""
        from computer_use.client.targets import Target, target_request

        points, intent = request.points, request.intent
        if intent.kind == "paste":
            raise local_failure(
                "Computer.paste is unavailable on Linux; use App/Element.paste.",
                "unsupported_operation",
                "Computer",
            )
        if any(isinstance(point, Target) for point in points):
            return await self.controller.run(
                target_request(
                    self.controller,
                    points[0],
                    intent.kind,
                    dict(intent.parameters),
                    global_input=True,
                    end=points[1] if len(points) == 2 else None,
                )
            )
        parameters = input_parameters(request, points)
        for x, y in points:
            self.controller.desktop.check_coordinates(x, y)
        method = {"insert": "type_text", "key": "press_key"}.get(intent.kind, intent.kind)
        parameters["desktopRef"] = self.controller.desktop.target(bool(points))
        return await self.controller.act(method, parameters)

    def _run(self, value, control):
        raise TypeError("Global input requires arun()")
