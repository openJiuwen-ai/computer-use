# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from computer_use.errors import ComputerUseError
from computer_use.interaction.write.routes.policy import validate_target
from computer_use.interaction.write.routes.selection.admission import directed_contract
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

    checks = frame.request.inspections
    if scope.get("actuator") or scope.get("receiver") or scope.get("basis"):
        checks.selected = True
    else:
        checks.original = True
    if scope.get("minimum") and not getattr(native, "supports_address_inspection", False):
        # A port with only the ordinary query can still inspect the original
        # target after a selected recipient was the only address queried.
        del scope["minimum"]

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
    uncertain = Knowledge.UNKNOWN in boundary and Knowledge.NO not in boundary
    can_refresh = uncertain and not frame.request.minimum and not facts.blocked_by
    if can_refresh and not any(directed_contract(facts, unit) for unit in facts.primitives):
        # A new inspection invalidates earlier contracts. Only request it
        # when no original-address contract can check the endpoint itself.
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
