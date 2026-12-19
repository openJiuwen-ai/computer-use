# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pure projections of the write owner's attempted commands and native evidence."""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING

from computer_use.native.contracts import Dispatch

if TYPE_CHECKING:
    from computer_use.interaction.write.progress import WriteRunState
    from computer_use.native.contracts import HostPolicy, NativeImpact, StepResult
    from computer_use.protocol.records import Record


def invoked_menu_target(state: WriteRunState):
    """Use the receipt of the final native step, not an admission barrier."""
    if not state.steps:
        return None
    command, receipt = state.steps[-1].command, state.steps[-1].receipt
    if command.prepare or command.intent.kind != "openMenu":
        return None
    if receipt is None or receipt.dispatch == Dispatch.NOT_DISPATCHED:
        return None
    if receipt.observation_intent == "openMenu" and receipt.target == command.target:
        return receipt.target
    return None


def actual_impact(impact: NativeImpact) -> Record:
    actual = asdict(impact)
    actual["foreground_changed"] = impact.foreground_changed.value
    actual["effects"] = tuple(actual["effects"])
    return actual


def transport_evidence(receipt: StepResult | None) -> Record:
    """Expose only observed transport details, including an empty mapping when absent."""
    return asdict(receipt.click.transport_evidence) if receipt is not None and receipt.click is not None else {}


def action_impact(state: WriteRunState, policy: HostPolicy) -> Record:
    """Keep declared effects distinct from what each native invocation reported.

    Missing receipts and incomplete instrumentation remain unknown. Nothing in
    this projection qualifies a route, confirms business success, or retries.
    """
    attempts: list[Record] = []
    for recorded in state.steps:
        command, receipt = recorded.command, recorded.receipt
        primitive = command.primitive
        actual = actual_impact(receipt.impact) if receipt is not None and receipt.impact is not None else None
        potential = primitive.preparation_impact
        attempts.append(
            dict(
                route=primitive.click.route_family if primitive.click is not None else primitive.unit,
                declared_global_input=primitive.global_input.value,
                preparation_potential=None
                if potential is None
                else {key: value.value for key, value in asdict(potential).items()},
                foreground_requested=command.foreground,
                preparation_only=command.prepare and not (
                    state.independent_routes and command.intent.kind == "focus"
                    and (primitive.mechanism_family is not None or receipt is None
                         or receipt.dispatch != Dispatch.NOT_DISPATCHED)
                ),
                preparation=receipt.preparation if receipt is not None else None,
                dispatch=(
                    receipt.dispatch.value
                    if receipt is not None
                    else "notDispatched"
                    if recorded.failure_effect == "none"
                    else "partial"
                    if recorded.failure_effect == "partial"
                    else "unknown"
                ),
                cleanup=receipt.cleanup.value if receipt is not None else "unknown",
                actual=actual,
                mechanism_family=primitive.mechanism_family,
                transport=transport_evidence(receipt),
                input_progress=asdict(receipt.input_progress)
                if receipt is not None and receipt.input_progress is not None
                else None,
            )
        )
    return {
        "global_input_allowed": policy.allow_global_input,
        "attempts": tuple(attempts),
        "decisions": tuple(state.decisions),
    }
