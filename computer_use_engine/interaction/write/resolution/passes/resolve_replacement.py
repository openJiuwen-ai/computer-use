# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Resolve replacement."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

from computer_use.interaction.write.model import ResolutionFrame
from computer_use.interaction.write.resolution.checks import inspect_target, parts, require_actuators
from computer_use.interaction.write.resolution.receiver import ReceiverQuery
from computer_use.interaction.write.routes.policy import (
    has_direct_keyboard_route,
    has_exact_keyboard_edit_route,
    has_independent_text_route,
    has_ready_value_replacement,
)
from computer_use.pipeline import Contract, Effect, Pass

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from computer_use.native.port import NativePort
    from computer_use.pipeline.core import Control


def create(*, native: NativePort) -> Callable[[ResolutionFrame, Control], Awaitable[ResolutionFrame]]:
    async def resolve_replacement(frame: ResolutionFrame, _: object) -> ResolutionFrame:
        """Resolve the editing target for full-text replacement.

        Inspect the addressed control and, when needed, resolve its confirmed
        internal editor. Record any remaining need for editing-capability evidence
        and attach the selected actuator and evidence to the scope, marking facts
        for reinspection when an internal editor is selected.
        """
        intent, target, operation, remaining = parts(frame)
        capabilities = getattr(native, "capabilities", ())
        facts = await inspect_target(native, frame, **frame.scope)

        frame = replace(frame, facts=facts)
        if (
            has_independent_text_route(facts, intent, frame.request.history)
            or has_exact_keyboard_edit_route(facts, intent, frame.request.history)
            or has_ready_value_replacement(facts, intent, native.policy, frame.request.history)
        ):
            # A candidate's own editing proof never authorizes a sibling keyboard route.
            return replace(frame, needs_editing_evidence=True)
        if has_direct_keyboard_route(facts, intent, native.policy, frame.request.history):
            return frame
        if cast("Binding", target).node is None:
            raise ValueError("Full-text replacement requires a specified text control")
        query = ReceiverQuery(native, operation, target, remaining)
        receiver = await query.resolve(
            require_editable=True,
            allow_preparation="nativeEditorPreparation" in capabilities,
            focused=facts.input.focused_node if "nativeActuators" in capabilities else None,
            allow_internal="nativeActuators" in capabilities,
        )
        frame = replace(frame, needs_editing_evidence=receiver.needs_editing_evidence)
        if receiver.actuator is not None:
            require_actuators(capabilities, facts)
            # Retain the dependencies of the exact query that selected this editor.
            frame = replace(
                frame, facts=None, scope={**frame.scope, "actuator": receiver.actuator, "basis": query.basis}
            )
        return frame

    return resolve_replacement


stage = Pass.factory(
    name="ReplacementReceiverPipeline",
    factory=create,
    contract=Contract(
        ResolutionFrame,
        ResolutionFrame,
        {Effect.QUERY},
        requires=("pinned original target", "active native lease"),
        failures=("query", "target boundary"),
    ),
)
if TYPE_CHECKING:
    from computer_use.native.contracts import Binding
