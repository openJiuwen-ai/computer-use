# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Global input and window-bound foreground input share one native transaction."""

from __future__ import annotations

import asyncio
from dataclasses import asdict

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.identity import freeze_result
from computer_use.interaction.requests import ComputerInput
from computer_use.interaction.write.impact import transport_evidence
from computer_use.interaction.write.progress import failure
from computer_use.interaction.write.request.model import ObservedAction
from computer_use.native.contracts import Binding, Cleanup, Confirmation, Dispatch, GlobalTarget, Intent
from computer_use.native.transport import encode_target
from computer_use.pipeline import Contract, Effect
from computer_use.pipeline.core import Node
from computer_use.session.events import action_completed, observations_before_write, publish_cancelled_action


def foreground_enabled(controller):
    """Only explicit session opt-in enables system input for object operations."""
    return getattr(controller, "input_mode", "default") == "foreground"


def point_locator(target):
    """Keep the selected image piece and its pixel in the same coordinate space."""
    # pylint: disable=protected-access
    binding, point = target._binding, target._point
    if point is None and target._snapshot is None:
        raise local_failure("a global pointer target requires an Element or an image point")
    if target._visual_center is not None:
        # Its visible member has already been resolved through any transparent child.
        return binding, target._visual_center
    if target._image is not None:
        piece, point = target._image.hit(point, scope_required=False)
        binding = piece.image.target
    return binding, point


def uses_global_primitive(port, request):
    """Choose the native transport while the caller's destination is still intact."""
    kind = request.intent.kind
    if kind == "showWindow" and (
        "nativeGlobalInputIntentsV1" not in port.capabilities or "nativeGlobalInput:showWindow" not in port.capabilities
    ):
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
    if "nativeGlobalInputIntentsV1" in port.capabilities:
        if f"nativeGlobalInput:{kind}" not in port.capabilities:
            raise local_failure(
                f"The current desktop does not support global {kind}.", "unsupported_operation", "Computer"
            )
        return True
    if port.platform == "windows" and kind == "click" and not isinstance(request.points[0], tuple):
        binding, _ = point_locator(request.points[0])
        if binding.surface is not None:
            raise local_failure(
                "Update the Windows driver to click a window target in the foreground.",
                "unsupported_operation", "Computer",
            )
    # These are the raw operations supported by drivers predating per-intent negotiation.
    return port.platform == "macos" or (port.platform == "windows" and kind in ("key", "insert", "paste"))


def window_locator(target, point=None):
    return {"target": encode_target(target), "point": None if point is None else {"x": point[0], "y": point[1]}}


def require_foreground(port, kind):
    if not port.policy.allow_global_input:
        raise local_failure("Foreground input requires global input permission.", "permission_required", kind)
    capability = "nativeGlobalWindowClickV1" if kind == "click" else "nativeForegroundInputV1"
    if port.platform not in ("macos", "windows") or capability not in port.capabilities:
        raise local_failure(
            "Foreground input requires a compatible macOS or Windows driver.", "unsupported_operation", kind
        )


def foreground_parameters(target, intent):
    """Preserve the original node or image until the driver has brought the window forward."""
    args = dict(intent.parameters)
    args.pop("pointerOnly", None)
    args.pop("windowCloseControl", None)
    args.pop("windowCloseControlRecovery", None)

    def endpoint(value):
        if "element" in value:
            return {"target": value["element"], "point": None}
        return {"target": encode_target(target), "point": value}

    if intent.kind == "drag":
        if "from" in args:
            start, end = endpoint(args.pop("from")), endpoint(args.pop("to"))
        else:
            start = window_locator(target, (args.pop("fromX"), args.pop("fromY")))
            end = window_locator(target, (args.pop("toX"), args.pop("toY")))
        return {"windowPoint": start, "windowEnd": end}
    point = args.pop("at", None)
    if "x" in args:
        point = {"x": args.pop("x"), "y": args.pop("y")}
    return dict(args, windowPoint={"target": encode_target(target), "point": point})


async def global_parameters(port, request, remaining, *, foreground=False):
    points = []
    for target in request.points:
        if isinstance(target, tuple):
            points.append(target)
            continue
        binding, point = point_locator(target)
        if port.platform in ("macos", "windows") and request.intent.kind == "click" and binding.surface is not None:
            if "nativeGlobalWindowClickV1" not in port.capabilities:
                raise local_failure(
                    "Update the desktop driver to click a window target in the foreground.",
                    "unsupported_operation",
                    "Computer",
                )
            return {**request.intent.parameters, "windowPoint": window_locator(binding, point)}
        foreground_window = foreground and not points and binding.surface is not None
        if foreground_window and request.intent.kind in ("scroll", "drag", "drag_begin"):
            require_foreground(port, request.intent.kind)
            args = dict(request.intent.parameters, windowPoint=window_locator(binding, point))
            if request.intent.kind == "drag":
                end = request.points[1]
                if not isinstance(end, tuple):
                    last, pixel = point_locator(end)
                    if last.surface is not None:
                        args["windowEnd"] = window_locator(last, pixel)
                        return args
                    end = await port.locate_point(last, pixel, remaining())
                args["windowEnd"] = {"x": end[0], "y": end[1]}
            return args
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


def primitive_failure(kind, target, step):
    """A rejected move can still release the earlier press and finish a drop."""
    released = kind == "drag_move" and step.impact is not None and any(
        event.stage == "cleanup" and event.device == "mouse" and event.state in ("invoked", "possible")
        for event in step.impact.effects
    )
    return failure(
        step.error_code or "execution_unknown",
        target,
        step.detail,
        step.dispatch,
        step.preparation,
        minimum_effect="possible" if released else "none",
    )


def primitive_impact(port, intent, step=None, error=None, *, entered=False, window_target=False):
    """One primitive receipt for both explicit global input and a bound held drag step."""
    route = "global_input" if intent.global_input else "app_drag"
    address = "window" if window_target or not intent.global_input else "desktop"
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
    progress = step.input_progress if step is not None else None
    result = {
        "global_input_allowed": port.policy.allow_global_input,
        "decisions": (),
        "attempts": (
            {
                "route": route,
                "declared_global_input": "yes" if intent.global_input else "no",
                "preparation_potential": None,
                "foreground_requested": window_target,
                "preparation_only": False,
                "preparation": step.preparation if step is not None else None,
                "dispatch": dispatch,
                "cleanup": step.cleanup.value if step is not None else "unknown",
                "actual": actual,
                "mechanism_family": None,
                "transport": transport_evidence(step),
                "input_progress": asdict(progress) if progress is not None else None,
            },
        )
        if entered
        else (),
    }
    if port.platform == "windows":
        code = getattr(error, "code", None) or getattr(step, "error_code", None)
        if isinstance(error, asyncio.CancelledError):
            code = "cancelled"
        cleanup = step.cleanup.value if step is not None else "unknown"
        reason = code or ("alreadySatisfied" if dispatch == "notDispatched" else "complete")
        stage = "execution" if entered else "binding"
        if step is not None:
            failed_after_step = error is not None and not step.error_code
            if cleanup != "complete" or failed_after_step:
                stage = "cleanup"
        result["decisions"] = ({
            "stage": stage, "intent": intent.kind, "address": address, "reason": reason, "route": route,
            "error": code, "attempt": 1 if entered else None, "dispatch": dispatch, "cleanup": cleanup,
            "stop": progress.stop_reason if progress is not None else None, "remaining": (),
        },)
    # Success is frozen by the session result constructor. Errors escape directly.
    return freeze_result(result) if error is not None else result


async def global_receipt(port, scope, intent, remaining):
    """Keep native input and cleanup progress independent of the caller's observation policy."""
    window_target = "windowPoint" in intent.parameters or intent.kind == "showWindow"
    step, entered = None, False
    receipt = None
    try:
        async with port.calls.operation(scope, remaining, intent=intent) as operation:
            timeout = remaining()
            entered = True
            step = await port.execute_global(operation.token, scope, intent, timeout)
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
            confirmed_noop |= intent.kind == "focus" and step.confirmation == Confirmation.CONFIRMED
            input_missing = step.dispatch != Dispatch.DISPATCHED and not confirmed_noop
            if input_missing or step.error_code is not None or step.cleanup != Cleanup.COMPLETE:
                raise primitive_failure(intent.kind, "Computer", step)
            receipt = {
                "status": "verified" if step.confirmation == Confirmation.CONFIRMED else "dispatched",
                "detail": step.detail,
                "target": "Computer",
                "intent": intent.kind,
                "impact": primitive_impact(port, intent, step, entered=True, window_target=window_target),
            }
    except asyncio.CancelledError as caught:
        caught.impact = primitive_impact(port, intent, step, caught, entered=entered, window_target=window_target)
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
        error.impact = primitive_impact(port, intent, step, error, entered=entered, window_target=window_target)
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
    return receipt


async def foreground_write(port, target, intent, remaining):
    require_foreground(port, intent.kind)
    scope = GlobalTarget(target.session)
    if intent.kind == "drag_end":
        args = intent.parameters
    elif intent.kind == "drag_move":
        # A held drag owns the desktop. Do not reactivate a window mid-gesture.
        args = dict(intent.parameters)
        pixel = (args.pop("x"), args.pop("y")) if "x" in args else None
        args["x"], args["y"] = await port.locate_point(target, pixel, remaining())
    else:
        args = foreground_parameters(target, intent)
    return await global_receipt(port, scope, Intent(intent.kind, args, global_input=True), remaining)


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
            try:
                primitive = uses_global_primitive(port, request)
            except ComputerUseError as error:
                if port.platform == "windows":
                    error.impact = primitive_impact(port, request.intent, error=error)
                raise
            if primitive:
                return await self._primitive(request, GlobalTarget(session.session), remaining)
        return await self._captured_input(request)

    async def _primitive(self, request, scope, remaining):
        port = self.controller.port
        try:
            if request.intent.kind == "showWindow":
                ref = request.intent.parameters["window"]
                entry = self.controller.interfaces.windows.resolve(ref, scope.session)
                window = entry.identity
                binding = Binding(entry.session, window.instance, window.window, window.surface)
                parameters = {"window": encode_target(binding)}
            else:
                parameters = await global_parameters(
                    port, request, remaining, foreground=foreground_enabled(self.controller)
                )
        except ComputerUseError as error:
            error.impact = primitive_impact(port, request.intent, error=error)
            raise
        intent = Intent(request.intent.kind, parameters, global_input=True)
        receipt = await global_receipt(port, scope, intent, remaining)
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
