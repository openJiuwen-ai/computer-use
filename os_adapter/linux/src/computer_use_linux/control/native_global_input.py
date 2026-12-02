# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Explicit XTEST events with one pinned gesture and no retained input receiver."""

from computer_use_linux.contracts.input_authority import require_global_input
from computer_use_linux.contracts.protocol import Failure, fields, require, string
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
}


class NativeGlobalInput:
    def __init__(self, backend):
        self.backend = backend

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
                if kind == "key":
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
                dispatch, detail = "dispatched", "XTEST sent the requested input to the current desktop."
                ctx.check()
        # Xlib and the text codec can raise provider-specific exceptions after transport entry.
        except Exception as error:  # noqa: BLE001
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
