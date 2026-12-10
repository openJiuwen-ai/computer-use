# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Explicit XTEST events with one pinned gesture and no retained input receiver."""

from computer_use_linux.contracts.input_authority import require_global_input
from computer_use_linux.contracts.protocol import Failure, fields, require, string
from computer_use_linux.control.native_drag_session import DRAG_INTENTS, NativeHeldDrag, drag_intent
from computer_use_linux.control.native_keyboard import keyboard_intent
from computer_use_linux.control.native_pointer import NativePointer, pointer_intent
from computer_use_linux.control.native_text import text_intent
from computer_use_linux.system.x11_pointer import PointerCallbacks

INTENT_DECODERS = {
    "click": pointer_intent,
    "scroll": pointer_intent,
    "drag": pointer_intent,
    "key": keyboard_intent,
    "insert": text_intent,
    **dict.fromkeys(DRAG_INTENTS, drag_intent),
}


class NativeGlobalInput:
    def __init__(self, backend):
        self.backend = backend
        self.drags = NativeHeldDrag(backend)

    def begin(self, intent):
        fields(intent, ("kind", "parameters", "globalInput"))
        require(intent["globalInput"] is True, "The global target requires an explicit global intent.")
        decoder = INTENT_DECODERS.get(string(intent["kind"]))
        require(
            decoder is not None and self.backend.desktop.can_input,
            "This desktop has no such global input route.",
            "unsupported_operation",
        )
        return decoder({"kind": intent["kind"], "parameters": intent["parameters"]})

    def execute(self, operation, command, ctx):
        require(
            command["kind"] == "global_input"
            and command["primitiveId"] == "global"
            and command["target"] == operation.target
            and command["foreground"] is False,
            "Global input requires its original explicit desktop operation.",
        )
        kind, params = operation.intent["kind"], operation.intent["parameters"]
        desktop = self.backend.desktop
        dispatch, confirmation, error_code = "notDispatched", "notRequested", None
        result = None

        def entered():
            nonlocal dispatch
            operation.dispatched = True
            dispatch = "unknown"

        def event_progress(phase, _kind, _detail, *, cleanup=False):
            nonlocal dispatch
            if phase == "return" and not cleanup:
                dispatch = "partial"

        try:
            ctx.check()
            if kind == "insert" and not params["text"]:
                confirmation, detail = "confirmed", "Empty text completed without input."
            else:
                require_global_input(desktop)
                self.backend.ensure_unlocked()
                if kind in DRAG_INTENTS:
                    result = self.drags.execute(operation.intent, ctx, on_dispatch=entered)
                    operation.dispatched = bool(result.get("entered"))
                    if result.get("accepted"):
                        dispatch = "partial"
                    else:
                        dispatch = "unknown" if result.get("entered") else "notDispatched"
                    if result.get("error"):
                        raise Failure(result["error"]["detail"], result["error"]["code"], effect="possible")
                elif kind == "key":
                    desktop.press_key(params["key"], ctx, before_dispatch=entered)
                elif kind == "insert":
                    desktop.type_text(params["text"], ctx, before_dispatch=entered)
                else:
                    desktop.pointer_sequence(
                        kind,
                        NativePointer.local_points(operation.intent),
                        ctx,
                        **NativePointer.options(operation.intent),
                        callbacks=PointerCallbacks(before_dispatch=entered, event_progress=event_progress),
                    )
                if kind not in DRAG_INTENTS or result.get("accepted"):
                    dispatch = "dispatched"
                detail = "XTEST sent the requested input to the current desktop."
                if kind in DRAG_INTENTS and not result.get("accepted"):
                    confirmation, detail = "confirmed", "Drag gesture already released; no input events were sent."
                ctx.check()
        # Xlib and the text codec can raise provider-specific exceptions after transport entry.
        except Exception as error:  # noqa: BLE001
            if kind in DRAG_INTENTS:
                self.drags.interrupt("operation_failed", identifier=params["gestureId"])
            detail = str(error)
            error_code = (
                error.code
                if isinstance(error, Failure)
                else ("execution_unknown" if operation.dispatched else "input_unavailable")
            )
        if desktop.keys or desktop.buttons:
            operation.cleanup = "failed"
            error_code = error_code or "execution_unknown"
            detail += " Held-input cleanup could not be confirmed."
        if kind in DRAG_INTENTS:
            state = self.drags.state({"gestureId": params["gestureId"]})
            incomplete_cleanup = (result or {}).get("cleanup") == "failed"
            missing_receipt = error_code and result is None and operation.dispatched
            uncertain = incomplete_cleanup or missing_receipt and state["state"] in ("holding", "unknown")
            if (self.drags.cleanup_failure(params["gestureId"])
                    or uncertain and not self.drags.cleanup_complete(params["gestureId"])):
                operation.cleanup = "failed"
                error_code = error_code or "execution_unknown"
                detail += " Held-input cleanup could not be confirmed."
        return {
            "target": dict(operation.target),
            "dispatch": dispatch,
            "confirmation": confirmation,
            "detail": detail,
            "preparation": [],
            "cleanup": operation.cleanup,
            "errorCode": error_code,
            "retryReason": None,
            "context": None,
        }
