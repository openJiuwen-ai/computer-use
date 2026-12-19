# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Windows planning failures and the original operation's delivery obligations."""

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

    def address_checked(self, issue: str | None, selection: str | None = None) -> DeliveryReview:
        # Report the result of a completed original-address inspection.
        # Never infer failure of the other units, or use this to prune offers.
        if issue == "noMenuSurface" and self.expected == ("native_action", "pointer_sequence"):
            # Reported only when the parent and item have lost their popup
            # surface and neither an action nor a point remains available.
            return DeliveryReview(self.expected, (), (), issue, self.remaining)
        unit = {"otherControl": "pointer_sequence", "sharedReceiver": "key_sequence"}.get(issue or "")
        direct = unit in self.remaining and unit == self.expected[-1]
        # An inherited HWND rules out only the standalone Edit protocol.
        # It has no bearing on local editor recovery or addressed key pairs.
        inherited = selection == "ancestorWindow" and self.expected == ("native_text_edit", "key_sequence")
        if not direct and not inherited:
            return self
        blocked = tuple(
            step for step in self.remaining if (direct and step == unit) or (inherited and step == "native_text_edit")
        )
        return DeliveryReview(
            self.expected, tuple(step for step in self.remaining if step not in blocked),
            () if direct else self.unresolved, issue if direct else None, blocked, selection if inherited else None,
        )


def review(intent, target, features, unavailable) -> DeliveryReview:
    """Recompute obligations from the original binding and actual route history only."""
    expected = deliveries(intent, target)
    if not expected:
        return DeliveryReview((), (), ())
    direct = expected[-1]
    # Preparation history is separate. A different receiver or a failed
    # prepared editor cannot exhaust a direct command on the original target.
    exhausted = {
        (key.unit, key.mechanism_family) for key in unavailable
        if key.target == target and key.intent == intent.kind and key.receiver is None and key.actuator is None
    }
    families = ()
    if "nativeDispatchEvidenceV1" in features:
        families = {
            "key_sequence": ("windowMessages",),
            "clipboard_paste": ("windowMessages", "pasteKey"),
            "prepare_receiver": ("localFocus",),
        }.get(direct, ())
    if families:
        pending = tuple(family for family in families if (direct, family) not in exhausted)
    else:
        pending = () if any(unit == direct for unit, _ in exhausted) else (direct,)
    remaining = tuple(unit for unit in expected[:-1] if not any(done == unit for done, _ in exhausted))
    if pending:
        remaining += (direct,)
    return DeliveryReview(expected, remaining, pending)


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
            if (
                not state.windows
                or not state.planning
                or state.in_flight
                or len(state.steps) != start
                or state.requested_input_possible
                # A purely local selection error can carry preparation from
                # an earlier receipt. It has no new native effects of its own.
                or error.effect != "none"
                and not (state.planning == "selection" and state.preparation and error.effect == "possible")
                or error.code in ("blocked_by_modal", "permission_required")
                and "nativeDispatchEvidenceV1" not in features
                or error.code
                not in (
                    "input_unavailable",
                    "observation_incomplete",
                    "observation_unavailable",
                    "unsupported_operation",
                    "blocked_by_modal",
                    "permission_required",
                )
            ):
                raise
            delivery = review(spec.intent, spec.target, features, state.attempts.unavailable)
            if "nativeDispatchEvidenceV1" in features:
                delivery = delivery.address_checked(state.address_issue, state.selection_issue)
            retry = (
                bool(delivery.unresolved) and not state.minimum
                and "nativeDirectedFallbackV1" in features
            )
            detail = error if retry else state.exhaustion_error or error
            return PlanningGap(bound, detail, state.planning, retry, delivery)
