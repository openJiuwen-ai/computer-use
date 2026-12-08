# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Held application input through the ordinary operation and supervised owner."""

from computer_use_linux.contracts.protocol import Failure, require
from computer_use_linux.control.native_drag_session import DRAG_INTENTS, drag_intent
from computer_use_linux.control.native_target import NativeTarget
from computer_use_linux.system.app_drag_pointer import receiver_route


def app_scope(target):
    keys = ("session", "instance", "rootWindow", "surface")
    require(
        not target.get("global") and all(isinstance(target.get(key), str) for key in keys),
        "App drag requires its original application window scope.",
    )
    return tuple(target[key] for key in keys)


class NativeAppDrag:
    def __init__(self, backend, store, directory, captures, drags):
        self.b, self.directory, self.captures, self.drags = backend, directory, captures, drags
        self.target = NativeTarget(backend, store, directory)

    def begin(self, intent, target):
        app_scope(target)
        require(self.drags.app_supported, "Window-directed drag requires X11.", "unsupported_operation")
        require(intent["kind"] in DRAG_INTENTS, "Invalid App drag intent.")
        element = target["node"] is not None and target["capture"] is None
        if intent["kind"] != "drag_end":
            require(
                element or target["capture"] is not None and target["node"] is None,
                "App drag requires an original element or window image.",
            )
        return drag_intent(intent, element=element)

    def endpoint(self, target, parameters, ctx):
        selected, native = self.target.window(target, ctx)
        require(native.mapped, "The original App window is not mapped.", "input_unavailable")
        if target["capture"] is not None:
            image = self.captures.input(target)
            point = self.b.desktop.points(image.capture, ((parameters["x"], parameters["y"]),), current=native)[0]
        else:
            obj, _, interfaces, _, enabled = self.target.read(target, (), ctx)
            require(
                enabled and "Component" in interfaces, "The App element has no usable geometry.", "input_unavailable"
            )
            rect = self.target.call("Component", "get_extents", obj, self.b.ax.atspi.CoordType.SCREEN)
            require(
                rect is not None and rect.width > 0 and rect.height > 0,
                "The original App element has no current extent.",
                "input_unavailable",
            )
            point = (round(rect.x + rect.width / 2), round(rect.y + rect.height / 2))
            self.target.validate_scope(target, (), ctx)
            native = self.b.desktop.validate(selected)
        ctx.check()
        return point, native

    def execute(self, operation, command, ctx):
        target, intent = operation.target, operation.intent
        scope = app_scope(target)
        require(
            command["kind"] == command["primitiveId"] == "app_drag"
            and command["target"] == target
            and command["foreground"] is False,
            "App drag requires one original directed operation.",
        )
        kind, parameters = intent["kind"], dict(intent["parameters"])
        # Scope rejection is not ownership of the original pair. Only an
        # admitted continuation may ask the owner to clean up later failure.
        self.drags.admit(intent, True, scope=scope)
        result, dispatch, confirmation, error_code = None, "notDispatched", "unavailable", None
        detail = "No App pointer packet dispatched."

        def entered():
            nonlocal dispatch
            operation.dispatched, dispatch = True, "unknown"

        try:
            ctx.check()
            route = None
            if kind != "drag_end":
                point, native = self.endpoint(target, parameters, ctx)
                parameters.update(x=point[0], y=point[1])
                if kind == "drag_begin":
                    route = receiver_route(self.b.desktop, native, point)
            result = self.drags.execute(
                {"kind": kind, "parameters": parameters}, ctx, on_dispatch=entered, scope=scope, app_route=route
            )
            operation.dispatched = bool(result.get("entered"))
            dispatch = "partial" if result.get("accepted") else "unknown" if operation.dispatched else "notDispatched"
            if result.get("error"):
                raise Failure(result["error"]["detail"], result["error"]["code"], effect="possible")
            if result.get("accepted"):
                dispatch, detail = (
                    "dispatched",
                    "XSendEvent dispatched to the original App receiver; observe its effect.",
                )
            elif kind == "drag_end":
                dispatch, confirmation, detail = (
                    "notDispatched",
                    "confirmed",
                    "App drag ended; no release packet was needed or the original recipient is gone.",
                )
            ctx.check()
        except Exception as error:  # noqa: BLE001 - preserve dispatch evidence across provider failures
            self.drags.interrupt("operation_failed", identifier=parameters["gestureId"])
            detail = str(error)
            error_code = getattr(error, "code", "execution_unknown" if operation.dispatched else "input_unavailable")
        uncertain = (result or {}).get("cleanup") == "failed" or error_code and result is None and operation.dispatched
        if (
            self.drags.cleanup_failure(parameters["gestureId"])
            or uncertain
            and not self.drags.cleanup_complete(parameters["gestureId"])
        ):
            operation.cleanup = "failed"
            error_code = error_code or "execution_unknown"
        facts = result or {}
        effect = (
            "invoked"
            if facts.get("inputAccepted")
            else "possible"
            if facts.get("inputEntered") or result is None and operation.dispatched
            else "notInvoked"
        )
        effects = [
            {"stage": "input", "device": "mouse", "transport": "process", "mechanism": "XSendEvent", "state": effect}
        ]
        if facts.get("cleanupAccepted") or facts.get("cleanupEntered"):
            effects.append(
                {
                    "stage": "cleanup",
                    "device": "mouse",
                    "transport": "process",
                    "mechanism": "XSendEvent",
                    "state": "invoked" if facts.get("cleanupAccepted") else "possible",
                }
            )
        return {
            "target": dict(target),
            "dispatch": dispatch,
            "confirmation": confirmation,
            "detail": detail,
            "preparation": [],
            "cleanup": operation.cleanup,
            "errorCode": error_code,
            "retryReason": None,
            "context": None,
            "impact": {
                "coverage": "partial",
                "effects": effects,
                "foregroundChanged": "unknown",
                "clipboardRestoration": "notUsed",
            },
        }
