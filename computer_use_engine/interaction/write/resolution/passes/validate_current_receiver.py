# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep current-receiver delegation inside the originally requested container."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computer_use.diagnostics import local_failure
from computer_use.interaction.write.model import ResolutionFrame
from computer_use.interaction.write.resolution.current_receiver import CurrentReceiverQuery
from computer_use.pipeline import Contract, Effect, Pass

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from computer_use.native.port import NativePort
    from computer_use.pipeline.core import Control


def create(*, native: NativePort) -> Callable[[ResolutionFrame, Control], Awaitable[ResolutionFrame]]:
    async def validate(frame: ResolutionFrame, _: Control) -> ResolutionFrame:
        """Confirm that the original container still forwards to the pinned receiver."""
        bound, facts = frame.request.bound, frame.facts
        spec = bound.spec
        if spec.forward_scope is None:
            return frame

        accepted = {spec.target.node}
        if facts.actuator is not None:
            accepted.add(facts.actuator.node)
        focused = facts.input.focused_node
        if focused in accepted or accepted.intersection(facts.input.focus_ancestors):
            return frame
        if focused is None:
            # An optional focused-node token can be missing even when the native provider
            # still knows the recipient. Ask the original container, keeping the pinned target.
            query = CurrentReceiverQuery(native, bound.operation, spec.forward_scope, bound.remaining)
            recipient, _ = await query.resolve(spec.intent)
            if recipient.node in accepted:
                return frame
        raise local_failure(
            "The current receiver changed after the container input target was resolved.",
            "input_unavailable",
            facts.target_label,
        )

    return validate


stage = Pass.factory(
    name="ValidateCurrentReceiver",
    factory=create,
    contract=Contract(
        ResolutionFrame,
        ResolutionFrame,
        {Effect.QUERY},
        requires=("pinned original target", "active native lease"),
        failures=("query", "target boundary"),
    ),
)
