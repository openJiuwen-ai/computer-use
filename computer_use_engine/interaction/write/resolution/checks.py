# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from computer_use.errors import ComputerUseError
from computer_use.interaction.write.routes.policy import validate_target
from computer_use.native.contracts import Knowledge

if TYPE_CHECKING:
    from collections.abc import Iterable

    from computer_use.interaction.records import Remaining
    from computer_use.interaction.write.model import ResolutionFrame
    from computer_use.native.contracts import Facts, Intent, OperationTarget
    from computer_use.native.port import NativePort


class ResolutionParts(NamedTuple):
    """Original write intent, target, operation token, and shared call budget."""

    intent: Intent
    target: OperationTarget
    operation: str
    remaining: Remaining


def parts(frame: ResolutionFrame) -> ResolutionParts:
    """Extract the fixed intent, identity, native operation token, and remaining budget."""
    bound = frame.request.bound
    return ResolutionParts(bound.spec.intent, bound.spec.target, bound.operation, bound.remaining)


async def inspect_target(native: NativePort, frame: ResolutionFrame, **scope) -> Facts:
    """Accept a new observation only for its original binding and requested ancestry."""
    _, target, operation, remaining = parts(frame)

    async def sample():
        facts = await native.inspect(operation, target, remaining(), **scope)
        if not facts.binding.same_target(target):
            raise ComputerUseError(
                {
                    "code": "stale_target",
                    "effect": "none",
                    "target": facts.target_label,
                    "detail": "Native inspection returned a different target.",
                }
            )
        return facts

    facts = await sample()
    boundary = (facts.identity, facts.within_scope)
    if Knowledge.UNKNOWN in boundary and Knowledge.NO not in boundary and not facts.blocked_by:
        # Only a read can fill missing identity evidence. Never rebind by name,
        # widen the scope, or try a dispatch to discover who would receive it.
        facts = await sample()
    validate_target(facts)
    return facts


def require_actuators(capabilities: Iterable[str], facts: Facts) -> None:
    """Require driver support for binding a resolved internal editor."""
    if "nativeActuators" not in capabilities:
        raise ComputerUseError(
            dict(
                code="unsupported_operation",
                effect="none",
                target=facts.target_label,
                detail="The driver cannot bind the selected internal editor.",
            )
        )
