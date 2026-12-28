# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read-only receipt projections. Expected units never determine admission, retry, or dispatch."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computer_use.interaction.write.dispatch import PlanningGap
from computer_use.interaction.write.progress import interruption
from computer_use.interaction.write.routes.policy import route_key
from computer_use.native.contracts import Binding, Dispatch, Knowledge, UnitCommand

if TYPE_CHECKING:
    from computer_use.interaction.write.model import AttemptOutcome, ResolvedWrite
    from computer_use.interaction.write.progress import WriteDecision, WriteRunState
    from computer_use.native.contracts import Intent, OperationTarget
    from computer_use.protocol.records import Record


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
    if intent.kind == "selectText":
        return ("native_text_edit",)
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


def _review(state: WriteRunState, intent: Intent, target: OperationTarget, attempted=None) -> Record:
    """Explain current offers and exhausted routes without reviving stale alternatives."""
    expected = deliveries(intent, target)
    facts = state.planned_facts
    issue = selection = None
    unavailable = state.attempts.unavailable
    if attempted is not None:
        unavailable = unavailable | {route_key(attempted)}
    declared = {}
    if facts is not None and facts.binding == target:
        if facts.receiver is None and facts.actuator is None:
            declared = dict.fromkeys(
                route_key(UnitCommand(p, target, intent)) for p in facts.primitives
                if p.supported != Knowledge.NO and p.global_input != Knowledge.YES
            )
        if state.minimum and not facts.primitives:
            issue = facts.address_issue
        if intent.kind == "insert" and not any(p.unit == "native_text_edit" for p in facts.primitives):
            selection = facts.selection_issue

    def pending(unit):
        offers = [key for key in declared if key.unit == unit]
        if not offers and not any(
            key.unit == unit and key.target == target and key.actuator is None and key.receiver is None
            for key in unavailable
        ):
            return (unit,)
        return tuple(key.mechanism_family or unit for key in offers if key not in unavailable)

    blocked = set()
    if issue and expected:
        blocked.add(expected[-1])
        if facts.actions_complete:
            blocked.add("native_action")
    if selection:
        blocked.add("native_text_edit")
    remaining = tuple(unit for unit in expected if pending(unit))
    return {
        "expected": expected, "remaining": tuple(unit for unit in remaining if unit not in blocked),
        "unresolved": pending(expected[-1]) if expected and not issue else (),
        "blocked": tuple(unit for unit in remaining if unit in blocked),
        "address_issue": issue, "selection_issue": selection,
    }


def record_selection(state: WriteRunState, resolved: ResolvedWrite, command: UnitCommand | None) -> None:
    """Project native declarations, never intent payloads or element labels."""
    spec, facts = resolved.bound.spec, resolved.target.facts
    if spec.intent.global_input:
        return
    choice = command.primitive if command is not None else None
    state.decisions.append({
        "stage": "selection", "intent": spec.intent.kind, "address": address(spec.target),
        "reason": "noCandidate" if command is None else "prepare" if command.prepare else "selected",
        "minimum": state.minimum,
        "candidates": tuple(
            {"route": p.click.route_family if p.click is not None else p.unit, "unit": p.unit,
             "admission": p.click.admission if p.click is not None else None,
             "global_input": p.global_input.value, "preparation": p.preparation_options,
             "mechanism": p.mechanism_family, "supported": p.supported.value,
             "readiness": p.readiness.value, "pending": p.pending}
            for p in facts.primitives
        ),
        **({"route": choice.click.route_family if choice.click is not None else choice.unit,
            "mechanism": choice.mechanism_family} if choice is not None else {}),
    })


def record_failure(state: WriteRunState, intent: Intent, target: OperationTarget, error: BaseException) -> None:
    if intent.global_input or state.terminated:
        return
    code = getattr(error, "code", "cancelled")
    stopped = state.requested_input_possible or code in (
        "stale_target", "cancelled", "deadline_exceeded", "invalid_request", "ambiguous_target",
    )
    delivery = _review(state, intent, target)
    state.decisions.append({
        "stage": state.planning or ("execution" if state.steps else "binding"),
        "intent": intent.kind, "address": address(target), "reason": code, "error": code,
        "expected": delivery["expected"], "remaining": () if stopped else delivery["remaining"],
        "unresolved": () if stopped else delivery["unresolved"], "minimum": state.minimum,
        "dispatch": state.dispatched.value,
    })


def record_transition(
    state: WriteRunState, outcome: AttemptOutcome | PlanningGap, decision: WriteDecision, continuing: bool
) -> None:
    if isinstance(outcome, PlanningGap):
        spec = outcome.bound.spec
        delivery = _review(state, spec.intent, spec.target)
        reason = decision.action or ("missingMechanism" if delivery["remaining"] else
                                     "addressUnavailable" if delivery["blocked"] else "exhausted")
        state.decisions.append({
            "stage": outcome.stage, "intent": spec.intent.kind, "address": address(spec.target),
            "reason": reason, "error": outcome.error.code, "minimum": state.minimum,
            "dispatch": state.dispatched.value, **delivery,
        })
        return
    spec = outcome.resolved.bound.spec
    if spec.intent.global_input:
        return
    command, step = outcome.command, outcome.step
    primitive = command.primitive if command is not None else None
    attempted = command if decision.action in ("route_unavailable", "refresh_exhausted") else None
    delivery = _review(state, spec.intent, spec.target, attempted)
    progress = step.input_progress if step is not None else None
    # A terminal transition alone does not establish exhaustion.
    # Expose unaccounted routes on an unexplained zero, including a
    # legacy transport which returned no continuation evidence.
    outstanding = continuing or (
        decision.error is not None and step is not None and not state.requested_input_possible
        and step.dispatch == Dispatch.NOT_DISPATCHED and not interruption(step)
        and step.error_code not in ("stale_target", "invalid_request", "ambiguous_target")
    )
    state.decisions.append({
        "stage": "preparation" if outcome.command is not None and outcome.command.prepare
        and spec.intent.kind != "focus" else "execution",
        "address": address(spec.target), "intent": spec.intent.kind, "reason": decision.action or decision.kind,
        "dispatch": step.dispatch.value if step is not None else state.dispatched.value,
        "error": step.error_code if step is not None else None,
        "attempt": len(state.steps) if step is not None else None,
        "cleanup": step.cleanup.value if step is not None else None,
        "stop": progress.stop_reason if progress is not None else None,
        "mechanism": primitive.mechanism_family if primitive is not None else None,
        "route": (primitive.click.route_family if primitive.click is not None else primitive.unit)
        if primitive is not None else None,
        "expected": delivery["expected"], "minimum": state.minimum,
        "remaining": delivery["remaining"] if outstanding else (),
        "unresolved": delivery["unresolved"] if outstanding else (),
    })
