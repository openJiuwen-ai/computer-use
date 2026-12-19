# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Directed planning failures and bounded inspection of the original target."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.interaction.write.routes.policy import route_key
from computer_use.native.contracts import Binding, Knowledge, UnitCommand
from computer_use.pipeline import Sequence

if TYPE_CHECKING:
    from computer_use.interaction.write.model import AttemptOutcome, BoundWrite
    from computer_use.interaction.write.progress import WriteRunState
    from computer_use.native.port import NativePort
    from computer_use.pipeline.core import Control, Step


def prefer_address_inspection(outcome: AttemptOutcome, unavailable) -> bool:
    """Avoid probing an exhausted provider when only a window pointer remains."""
    command = outcome.command
    if command is None or command.primitive.click is None or command.primitive.click.interaction != "semantic":
        return False
    facts = outcome.resolved.target.facts
    deliveries_left = set()
    for offer in facts.primitives:
        if offer.click is None or offer.global_input != Knowledge.NO or offer.supported == Knowledge.NO:
            continue
        candidate = UnitCommand(offer, command.target, command.intent, facts.actuator, receiver=facts.receiver)
        if route_key(candidate) not in unavailable:
            deliveries_left.add(offer.click.delivery)
    return deliveries_left == {"surface_pointer"}


@dataclass(frozen=True)
class PlanningGap:
    """No native step entered during this planning pass."""

    bound: BoundWrite
    error: ComputerUseError
    stage: str
    inspect_address: bool


class WriteAttemptPipeline(Sequence):
    """Return local, pre-execution gaps to the same Gate that handles receipts."""

    def __init__(self, native: NativePort, state: WriteRunState, steps: list[Step]) -> None:
        self.native, self.state = native, state
        super().__init__(name="WriteAttemptPipeline", steps=steps)

    async def _arun(self, bound: BoundWrite, control: Control) -> AttemptOutcome | PlanningGap:
        state, spec = self.state, bound.spec
        state.planning = "resolution"
        state.checked_address |= state.minimum
        state.planned_facts = None
        state.exhaustion_error = None
        start = len(state.steps)
        try:
            return await super()._arun(bound, control)
        except ComputerUseError as error:
            # Selection clears planning before execution. A transport error, an
            # unrecorded command or a confirmed obstacle cannot reach this branch.
            if not state.planning or spec.intent.global_input:
                raise
            if not isinstance(spec.target, Binding) or spec.target.surface is None or spec.target.is_desktop:
                raise
            if state.in_flight or len(state.steps) != start or state.requested_input_possible:
                raise
            # A purely local selection error can carry preparation from
            # an earlier receipt. It has no new native effects of its own.
            prior_preparation = state.planning == "selection" and state.preparation and error.effect == "possible"
            if error.effect != "none" and not prior_preparation:
                raise
            if error.code not in (
                "input_unavailable", "observation_incomplete", "observation_unavailable", "unsupported_operation",
                "blocked_by_modal", "permission_required",
            ):
                raise
            # A different query can reveal an original-address route. Do not
            # repeat an ordinary inspection that already covered that scope.
            retry = not state.checked_address and (
                getattr(self.native, "supports_address_inspection", False)
                or state.inspections.selected and not state.inspections.original
            )
            detail = error if retry else state.exhaustion_error or error
            return PlanningGap(bound, detail, state.planning, retry)
