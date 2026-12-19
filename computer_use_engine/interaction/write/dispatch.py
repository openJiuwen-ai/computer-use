# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Directed planning failures and the original operation's delivery obligations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.native.contracts import Binding
from computer_use.pipeline import Sequence

if TYPE_CHECKING:
    from computer_use.interaction.write.model import AttemptOutcome, BoundWrite
    from computer_use.interaction.write.progress import WriteRunState
    from computer_use.native.contracts import Intent, OperationTarget
    from computer_use.native.port import NativePort
    from computer_use.pipeline.core import Control, Step


def address(target: OperationTarget) -> str:
    if not isinstance(target, Binding):
        return "application"
    if target.is_desktop:
        return "desktop"
    if target.node is not None:
        return "element"
    if target.capture is not None:
        return "capture"
    return "window" if target.surface is not None else "application"


def deliveries(intent: Intent, target: OperationTarget) -> tuple[str, ...]:
    """Original-intent delivery units, with the independent address route last."""
    if intent.global_input or address(target) not in ("window", "element", "capture"):
        return ()
    if intent.kind == "click":
        options = intent.parameters
        ordinary = (
            not options.get("pointerOnly")
            and options.get("button", "left") == "left" and options.get("count", 1) == 1
        )
        if ordinary and address(target) in ("element", "capture"):
            return ("native_action", "pointer_sequence")
        return ("pointer_sequence",)
    if intent.kind == "drag":
        return ("pointer_sequence",)
    if intent.kind == "scroll":
        return ("native_scroll", "pointer_sequence")
    if intent.kind == "insert":
        return ("native_text_edit", "key_sequence")
    if intent.kind == "replace":
        return ("native_value_replace", "native_text_edit", "key_sequence")
    if intent.kind == "key":
        return ("key_sequence",)
    if intent.kind == "paste":
        return ("clipboard_paste",)
    if intent.kind in ("action", "openMenu"):
        return ("native_action",)
    if intent.kind == "focus":
        return ("prepare_receiver",)
    return ()


@dataclass(frozen=True)
class DeliveryReview:
    """Outstanding units and the lowest-dependency mechanisms that can still address the request."""

    expected: tuple[str, ...]
    remaining: tuple[str, ...]
    unresolved: tuple[str, ...]
    address_issue: str | None = None
    blocked: tuple[str, ...] = ()
    selection_issue: str | None = None

    def address_checked(self, issue: str | None, selection: str | None, actions_complete: bool) -> DeliveryReview:
        # Only an independent check of the original address with no offers
        # supplies an address issue. Provider diagnostics are opaque.
        unavailable = set()
        if issue and self.expected:
            unavailable.add(self.expected[-1])
            if actions_complete:
                unavailable.add("native_action")
        if selection:
            unavailable.add("native_text_edit")
        blocked = tuple(unit for unit in self.remaining if unit in unavailable)
        return DeliveryReview(
            self.expected, tuple(unit for unit in self.remaining if unit not in blocked),
            () if issue else self.unresolved, issue, blocked, selection,
        )


def review(intent, target, offered, unavailable) -> DeliveryReview:
    """Preserve intent obligations without inventing platform mechanisms."""
    expected = deliveries(intent, target)
    if not expected:
        return DeliveryReview((), (), ())

    def pending(unit):
        # Missing observation leaves the intent open. Use the exact same
        # identity as selection, including named actions and click families.
        declared = [key for key in offered if key.unit == unit]
        if not declared:
            return (unit,)
        return tuple(key.mechanism_family or unit for key in declared if key not in unavailable)

    remaining = tuple(unit for unit in expected if pending(unit))
    return DeliveryReview(expected, remaining, pending(expected[-1]))


@dataclass(frozen=True)
class PlanningGap:
    """No native step entered during this planning pass."""

    bound: BoundWrite
    error: ComputerUseError
    stage: str
    inspect_address: bool
    review: DeliveryReview


class WriteAttemptPipeline(Sequence):
    """Return local, pre-execution gaps to the same Gate that handles receipts."""

    def __init__(self, native: NativePort, state: WriteRunState, steps: list[Step]) -> None:
        self.native, self.state = native, state
        super().__init__(name="WriteAttemptPipeline", steps=steps)

    async def _arun(self, bound: BoundWrite, control: Control) -> AttemptOutcome | PlanningGap:
        state, spec = self.state, bound.spec
        state.planning = "resolution"
        state.checked_address |= state.minimum
        state.actions_complete = False
        state.address_issue = None
        state.selection_issue = None
        state.exhaustion_error = None
        start = len(state.steps)
        try:
            return await super()._arun(bound, control)
        except ComputerUseError as error:
            # Selection clears planning before execution. A transport error, an
            # unrecorded command or a confirmed obstacle cannot reach this branch.
            features = getattr(self.native, "capabilities", ())
            if not state.independent_routes or not state.planning:
                raise
            if state.in_flight or len(state.steps) != start or state.requested_input_possible:
                raise
            # A purely local selection error can carry preparation from
            # an earlier receipt. It has no new native effects of its own.
            prior_preparation = state.planning == "selection" and state.preparation and error.effect == "possible"
            if error.effect != "none" and not prior_preparation:
                raise
            has_evidence = "nativeDispatchEvidenceV1" in features
            local_gap = error.code in (
                "input_unavailable", "observation_incomplete", "observation_unavailable", "unsupported_operation",
            )
            checkable_obstacle = has_evidence and error.code in ("blocked_by_modal", "permission_required")
            if not local_gap and not checkable_obstacle:
                raise
            delivery = review(spec.intent, spec.target, state.offered, state.attempts.unavailable)
            if has_evidence:
                delivery = delivery.address_checked(state.address_issue, state.selection_issue, state.actions_complete)
            # The minimum query can discover a different native route even
            # when every previously declared mechanism was exhausted.
            retry = (
                bool(delivery.expected) and not state.checked_address
                and "nativeDirectedFallbackV1" in features
            )
            detail = error if retry else state.exhaustion_error or error
            return PlanningGap(bound, detail, state.planning, retry, delivery)
