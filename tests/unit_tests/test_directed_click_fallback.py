# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from dataclasses import replace
from types import SimpleNamespace

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.write.model import AttemptOutcome
from computer_use.interaction.write.progress import WriteRunState, classify_write_progress
from computer_use.interaction.write.routes.policy import Attempts, choose, route_key
from computer_use.native.contracts import (
    ClickContinuation,
    ClickPreparationEvidence,
    ClickReceipt,
    ClickTransportEvidence,
    Dispatch,
    HostPolicy,
    Intent,
    StepResult,
)
from fixtures.directed_click_offers import button_facts


def test_ready_window_click_preference_retains_the_alternative_press():
    facts = button_facts()
    press, pointer = facts.primitives
    offer = pointer.click
    intent = Intent("click", {})
    attempts = Attempts()
    selected = choose(facts, intent, None, attempts)
    assert selected.primitive == pointer
    attempts.unavailable.add(route_key(selected))
    assert choose(facts, intent, None, attempts).primitive == press
    for downgraded in (
        replace(offer, preference_profile="default"),
        replace(offer, admission="preparationRequired", preparation_options=("background",)),
    ):
        neighbor = replace(facts, primitives=(press, replace(pointer, click=downgraded)))
        assert choose(neighbor, intent, None, Attempts()).primitive == press


def test_background_click_preparation_refusal_preserves_fresh_ready_pointer_once():
    facts = button_facts()
    _, ready = facts.primitives
    pending = replace(
        ready,
        click=replace(ready.click, admission="preparationRequired", preparation_options=("background", "foreground")),
    )
    intent, policy, state = Intent("click", {"button": "right"}), HostPolicy(allow_global_input=False), WriteRunState()
    pending_facts = replace(facts, primitives=(pending,))
    selected = choose(pending_facts, intent, policy, state.attempts)
    assert selected.primitive == pending and not selected.foreground
    resolved = SimpleNamespace(
        target=SimpleNamespace(facts=facts), bound=SimpleNamespace(spec=SimpleNamespace(intent=intent))
    )
    step = StepResult(
        facts.binding,
        Dispatch.NOT_DISPATCHED,
        "selected click delivery remains unprepared; requested input was not sent",
        error_code="input_unavailable",
        retry_reason="preparationUnavailable",
        click=ClickReceipt(
            (
                ClickPreparationEvidence(
                    "focusNotification", facts.binding, Dispatch.DISPATCHED, "contextOnly", "withinScope"
                ),
            ),
            ClickTransportEvidence(),
            ClickContinuation("reselectWithinScope", facts.binding, ready.click.route_family),
        ),
    )

    def record_refusal(command):
        outcome = AttemptOutcome(resolved, command, step)
        decision = classify_write_progress(outcome, state.view())
        assert decision.kind == "next_route" and decision.action == "preparation_unavailable"
        state.consume(outcome, decision)

    record_refusal(selected)
    with pytest.raises(ComputerUseError, match="No click delivery"):
        choose(pending_facts, intent, policy, state.attempts)

    ready_facts = replace(facts, primitives=(ready,))
    selected = choose(ready_facts, intent, policy, state.attempts)
    assert selected.primitive == ready and not selected.foreground
    assert selected.click_selection.exclusions == ()
    record_refusal(selected)
    with pytest.raises(ComputerUseError, match="No click delivery"):
        choose(ready_facts, intent, policy, state.attempts)
