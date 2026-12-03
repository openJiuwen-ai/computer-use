# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from dataclasses import replace
from types import SimpleNamespace

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.model import AttemptOutcome
from computer_use.interaction.write.progress import WriteRunState, classify_write_progress
from computer_use.interaction.write.routes.policy import Attempts, choose, needs_pointer_member, route_key
from computer_use.native.contracts import (
    ClickContinuation,
    ClickReceipt,
    ClickTransportEvidence,
    Dispatch,
    HostPolicy,
    Intent,
    Knowledge,
    StepResult,
)
from fixtures.directed_click_offers import button_facts


@pytest.mark.parametrize(
    ("dispatch", "continuation", "reason", "fresh_offers", "expected"),
    [
        (
            Dispatch.NOT_DISPATCHED,
            "reselectWithinScope",
            "preconditionChanged",
            "press-and-foreground",
            ("press", False),
        ),
        (Dispatch.NOT_DISPATCHED, "reselectWithinScope", "preconditionChanged", "foreground", None),
        (Dispatch.NOT_DISPATCHED, "reselectWithinScope", "preconditionChanged", "press-without-point", ("press", False)),
        (Dispatch.NOT_DISPATCHED, "sameCandidateRefresh", "preconditionChanged", "press-without-point", None),
        (Dispatch.NOT_DISPATCHED, "reselectWithinScope", "preparationUnavailable", "foreground", None),
        (Dispatch.NOT_DISPATCHED, "sameCandidateRefresh", "preconditionChanged", "ready", ("mouse", False)),
        (Dispatch.NOT_DISPATCHED, "sameCandidateRefresh", "preconditionChanged", "press-and-foreground", None),
        (Dispatch.NOT_DISPATCHED, "sameCandidateRefresh", "preconditionChanged", "both-preparations", ("mouse", False)),
        (Dispatch.NOT_DISPATCHED, "sameCandidateRefresh", "preconditionChanged", "other-foreground-family", None),
        (Dispatch.UNKNOWN, "observe", None, "press-and-foreground", None),
    ],
)
def test_original_click_fallback_uses_fresh_offers_and_native_continuation(
    dispatch,
    continuation,
    reason,
    fresh_offers,
    expected,
):
    facts = button_facts()
    press, pointer = facts.primitives
    intent, policy, state = Intent("click", {}), HostPolicy(allow_global_input=False), WriteRunState()
    command = choose(facts, intent, policy, state.attempts)
    assert command.primitive == pointer
    step = StepResult(
        facts.binding,
        dispatch,
        "original pointer no longer usable",
        error_code="input_unavailable",
        retry_reason=reason,
        click=ClickReceipt(
            (),
            ClickTransportEvidence(kind="posted", call_entered=True)
            if dispatch == Dispatch.UNKNOWN
            else ClickTransportEvidence(),
            ClickContinuation(continuation, facts.binding, pointer.click.route_family),
        ),
    )
    resolved = SimpleNamespace(
        target=SimpleNamespace(facts=facts), bound=SimpleNamespace(spec=SimpleNamespace(intent=intent))
    )
    outcome = AttemptOutcome(resolved, command, step)
    decision = classify_write_progress(outcome, state.view())
    if dispatch == Dispatch.UNKNOWN:
        assert decision.kind == "stop"
        assert not state.attempts.unavailable
        return
    assert decision.kind == ("next_route" if reason == "preparationUnavailable" else "reinspect")
    state.consume(outcome, decision)

    foreground = replace(
        pointer, click=replace(pointer.click, admission="preparationRequired", preparation_options=("foreground",))
    )
    both = replace(foreground, click=replace(foreground.click, preparation_options=("background", "foreground")))
    other_foreground = replace(foreground, click=replace(foreground.click, route_family="other-pointer"))
    fresh = replace(
        facts,
        primitives={
            "ready": (press, pointer),
            "press-without-point": (press, replace(pointer, click=replace(pointer.click, admission="insufficientEvidence"))),
            "press-and-foreground": (press, foreground),
            "foreground": (foreground,),
            "both-preparations": (both,),
            "other-foreground-family": (other_foreground,),
        }[fresh_offers],
    )
    if expected is None:
        with pytest.raises(ComputerUseError, match="No click delivery"):
            choose(fresh, intent, policy, state.attempts)
        return
    selected = choose(fresh, intent, policy, state.attempts)
    assert (selected.primitive.id, selected.foreground) == expected


@pytest.mark.parametrize("parameters", [{"count": 2}, {"button": "right"}])
def test_pointer_fallback_does_not_turn_an_explicit_gesture_into_a_press(parameters):
    facts = button_facts()
    press, pointer = facts.primitives
    intent, policy, attempts = Intent("click", parameters), HostPolicy(allow_global_input=False), Attempts()
    original = choose(facts, intent, policy, attempts)
    attempts.unavailable.add(route_key(original))

    with pytest.raises(ComputerUseError, match="No click delivery"):
        choose(replace(facts, primitives=(press,)), intent, policy, attempts)

    foreground = replace(
        pointer, click=replace(pointer.click, admission="preparationRequired", preparation_options=("foreground",))
    )
    with pytest.raises(ComputerUseError, match="No click delivery"):
        choose(replace(facts, primitives=(press, foreground)), intent, policy, attempts)
    other = replace(pointer, id="local-mouse", click=replace(pointer.click, route_family="other-directed-pointer"))
    selected = choose(replace(facts, primitives=(press, other)), intent, policy, attempts)
    assert not selected.foreground and selected.primitive == other and selected.intent.parameters == parameters


@pytest.mark.parametrize("alternative, probe", [
    ("unproven-action", True), ("ready-action", False), ("forbidden-pointer", True), ("consumed-pointer", True),
])
def test_member_qualification_depends_on_eligible_alternatives(alternative, probe):
    facts = button_facts()
    press, pointer = facts.primitives
    pending = replace(pointer, click=replace(pointer.click, admission="insufficientEvidence"))
    intent = Intent("click", {})
    history = Attempts()
    if alternative.endswith("action"):
        other = press if alternative == "ready-action" else replace(
            press, click=replace(press.click, admission="insufficientEvidence")
        )
    else:
        other = replace(pointer, id="other", click=replace(pointer.click, route_family="other.pointer"))
        if alternative == "forbidden-pointer":
            other = replace(other, global_input=Knowledge.YES)
        else:
            history.unavailable.add(route_key(choose(replace(facts, primitives=(other,)), intent, None, history)))
    assert needs_pointer_member(replace(facts, primitives=(pending, other)), intent, history) == probe


@pytest.mark.parametrize("with_blocked_action", [False, True])
def test_click_exhaustion_reports_permission_only_when_it_is_the_only_blocker(with_blocked_action):
    facts = button_facts()
    press, pointer = facts.primitives
    pointer = replace(pointer, click=replace(pointer.click, delivery="desktop_pointer"), global_input=Knowledge.YES)
    press = replace(press, action="Invoke.Invoke", click=replace(press.click, equivalence="elementClick",
                   admission="insufficientEvidence", reason="The original button's action could not be qualified."))
    facts = replace(facts, platform="windows", native_role="ControlType.Button", action_intent_offers=True,
                    primitives=(press, pointer) if with_blocked_action else (pointer,))
    with pytest.raises(ComputerUseError) as failed:
        choose(facts, Intent("click", {}), HostPolicy(allow_global_input=False), Attempts())
    assert failed.value.code == ("input_unavailable" if with_blocked_action else "permission_required")
    assert "global input" in failed.value.detail
    if with_blocked_action:
        assert press.click.reason in failed.value.detail


def test_exhausted_background_geometry_leaves_independently_offered_foreground_preparation():
    facts = button_facts()
    _, pointer = facts.primitives
    pointer = replace(
        pointer, click=replace(pointer.click, route_family="windows.sendInput", delivery="desktop_pointer"),
        global_input=Knowledge.YES,
    )
    facts = replace(facts, platform="windows", primitives=(pointer,))
    intent, policy, state = Intent("click", {}), HostPolicy(allow_global_input=True), WriteRunState()
    resolved = SimpleNamespace(
        target=SimpleNamespace(facts=facts), bound=SimpleNamespace(spec=SimpleNamespace(intent=intent))
    )
    for _ in range(2):
        command = choose(facts, intent, policy, state.attempts)
        assert not command.foreground
        receipt = StepResult(
            facts.binding, Dispatch.NOT_DISPATCHED, "background pointer geometry changed",
            error_code="input_unavailable", retry_reason="preconditionChanged",
            click=ClickReceipt((), ClickTransportEvidence(),
                               ClickContinuation("reselectWithinScope", facts.binding, pointer.click.route_family)),
        )
        outcome = AttemptOutcome(resolved, command, receipt)
        state.consume(outcome, classify_write_progress(outcome, state.view()))

    foreground = replace(pointer, click=replace(pointer.click, admission="preparationRequired",
                                                preparation_options=("foreground",)))
    command = choose(replace(facts, primitives=(foreground,)), intent, policy, state.attempts)
    assert command.foreground and command.primitive == foreground


def test_scope_reselection_tries_a_new_eligible_route_before_repeating_an_older_failure():
    facts = button_facts()
    _, pointer = facts.primitives
    pointers = [replace(pointer, id=name, click=replace(pointer.click, route_family=f"directed.{name}"))
                for name in ("a", "b", "c")]
    state, intent = WriteRunState(), Intent("click", {})
    selected = []
    for count in (1, 2, 3):
        current = replace(facts, primitives=tuple(pointers[:count]))
        command = choose(current, intent, None, state.attempts)
        selected.append(command.primitive.id)
        step = StepResult(
            facts.binding, Dispatch.NOT_DISPATCHED, "pointer geometry changed", error_code="input_unavailable",
            retry_reason="preconditionChanged", click=ClickReceipt((), ClickTransportEvidence(),
                ClickContinuation("reselectWithinScope", facts.binding, command.primitive.click.route_family)),
        )
        resolved = SimpleNamespace(
            target=SimpleNamespace(facts=current), bound=SimpleNamespace(spec=SimpleNamespace(intent=intent))
        )
        outcome = AttemptOutcome(resolved, command, step)
        state.consume(outcome, classify_write_progress(outcome, state.view()))
    assert selected == ["a", "b", "c"]


@pytest.mark.parametrize("dispatch", list(Dispatch))
def test_possible_requested_input_includes_dispatch_without_optional_impact(dispatch):
    state = WriteRunState(dispatched=dispatch)
    assert state.view().requested_input_possible == (dispatch != Dispatch.NOT_DISPATCHED)
