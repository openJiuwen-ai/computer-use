# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Held application input on the ordinary session and native operation spine."""

import asyncio

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.identity import freeze_result
from computer_use.interaction.global_input import (
    foreground_enabled,
    foreground_write,
    primitive_failure,
    primitive_impact,
)
from computer_use.interaction.requests import AppDragInput
from computer_use.interaction.write.progress import failure
from computer_use.interaction.write.request.model import ObservedAction
from computer_use.native.contracts import Cleanup, Confirmation, Dispatch
from computer_use.pipeline import Contract, Effect
from computer_use.pipeline.core import Node
from computer_use.session.events import action_completed, observations_before_write, publish_cancelled_action

APP_DRAG_CAPABILITIES = frozenset((
    "nativeAppHeldDragV1", "nativeAppInput:drag_begin", "nativeAppInput:drag_move", "nativeAppInput:drag_end",
))


def require_app_drag(port):
    """Admit only an explicitly advertised directed backend; never use a global fallback."""
    if not APP_DRAG_CAPABILITIES <= set(port.capabilities):
        raise local_failure(
            "This desktop driver does not support window-directed held drags. No global fallback was used.",
            "unsupported_operation", "App.begin_drag",
        )


class AppDragInputPipeline(Node):
    """Execute a single held step on its immutable captured window owner."""

    def __init__(self, controller):
        self.controller, self.children = controller, ()
        super().__init__(
            "AppDragInput", Contract(AppDragInput, object, {Effect.QUERY, Effect.DISPATCH, Effect.RESOURCE}),
        )

    async def _arun(self, request, control):
        port = self.controller.port
        if request.intent.global_input or request.intent.kind not in ("drag_begin", "drag_move", "drag_end"):
            raise local_failure("App drag accepts only directed held input")
        observations_before_write(self.controller)
        with port.calls.claim(30000) as remaining:
            await port.connect(remaining())
            if foreground_enabled(self.controller):
                receipt = await foreground_write(port, request.target, request.intent, remaining)
                return self._deliver(receipt, request.intent)
            try:
                require_app_drag(port)
            except ComputerUseError as error:
                if port.platform == "windows":
                    error.impact = primitive_impact(port, request.intent, error=error)
                raise
            return await self._primitive(request, request.target, remaining)

    async def _primitive(self, request, scope, remaining):
        port = self.controller.port
        intent = request.intent
        step, entered = None, False
        receipt = None
        try:
            async with port.calls.operation(scope, remaining, intent=intent) as operation:
                timeout = remaining()
                entered = True
                step = await port.execute_app_drag(operation.token, scope, intent, timeout)
                confirmed_noop = (
                    intent.kind == "drag_end"
                    and step.dispatch == Dispatch.NOT_DISPATCHED
                    and step.confirmation == Confirmation.CONFIRMED
                )
                input_missing = step.dispatch != Dispatch.DISPATCHED and not confirmed_noop
                if input_missing or step.error_code is not None or step.cleanup != Cleanup.COMPLETE:
                    raise primitive_failure(intent.kind, "App.begin_drag", step)
                detail = step.detail
                if intent.kind == "drag_begin":
                    detail += (
                        " Directed events do not set session-wide pressed-button state."
                        " Native drag tracking may end before release. Verify the drop target."
                    )
                receipt = {
                    "status": "verified" if step.confirmation == Confirmation.CONFIRMED else "dispatched",
                    "detail": detail,
                    "target": "App.begin_drag",
                    "intent": intent.kind,
                    "impact": primitive_impact(port, intent, step, entered=True),
                }
        except asyncio.CancelledError as caught:
            caught.impact = primitive_impact(port, intent, step, caught, entered=entered)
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
                    "App.begin_drag",
                    str(caught),
                    step.dispatch if step is not None else Dispatch.UNKNOWN if entered else Dispatch.NOT_DISPATCHED,
                    step.preparation if step is not None else (),
                )
            error.impact = primitive_impact(port, intent, step, error, entered=entered)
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
        return self._deliver(receipt, intent)

    def _deliver(self, receipt, intent):
        port = self.controller.port
        try:
            action_completed(receipt)
            # The directed route uses the session-owned result constructor without object routing.
            # pylint: disable-next=protected-access
            return self.controller._action_result(
                receipt,
                observation=ObservedAction(
                    receipt, observation_status="not_requested", window_lifecycle="unknown",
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

    def _run(self, value, control):
        raise TypeError("App drag input requires arun()")
