# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Route identity, attempt history, and target-boundary checks shared by write selection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

from computer_use.errors import ComputerUseError
from computer_use.native.contracts import (
    ApplicationBinding,
    Binding,
    Channel,
    Facts,
    HostPolicy,
    Intent,
    Knowledge,
    OperationTarget,
    SelectedActuator,
    SelectedReceiver,
    UnitCommand,
)

if TYPE_CHECKING:
    from typing import NoReturn

    from computer_use.native.contracts import Primitive


def refuse(
    code: str,
    facts: Facts,
    detail: str,
) -> NoReturn:
    error = ComputerUseError({"code": code, "effect": "none", "target": facts.target_label, "detail": detail})
    if facts.identity != Knowledge.YES or facts.within_scope != Knowledge.YES or facts.blocked_by:
        # Internal failure metadata requests observation without changing the public error.
        # pylint: disable-next=protected-access
        error._observation_reason = "targetState"
    raise error


ReceiverPair = tuple[SelectedActuator | None, SelectedReceiver | None]


def preparation_pair_available(command: UnitCommand, history: RouteHistory, facts: Facts | None = None) -> bool:
    """Bound legacy preparation without charging an independently addressed endpoint."""
    if facts is not None and not command.intent.global_input:
        from computer_use.interaction.write.routes.selection.admission import directed_contract

        # History already bounds preparation of this exact address and mode.
        # Keep the original binding, native lease and total request deadline.
        endpoint = command.target, command.actuator, command.receiver
        if endpoint == (facts.binding, facts.actuator, facts.receiver) and directed_contract(facts, command.primitive):
            return True
    pair = command.actuator, command.receiver
    return pair in history.preparation_pairs or len(history.preparation_pairs) < 2


@dataclass
class Attempts:
    """Route history and preparation-recipient allowance owned by one write call.

    Attributes:
        unavailable: Semantic routes that failed before dispatch and are excluded thereafter.
        background_unavailable: Routes whose background preparation failed.
        prepared: Route/mode preparation attempts consumed, including unsuccessful attempts.
        precondition_changes: Consumed pre-dispatch precondition-change allowance.
        actuators: Distinct selected actuator/receiver pairs observed during the write, for diagnostics.
        preparation_pairs: Pairs whose selected native preparation has started in this write.
    """

    unavailable: set["RouteKey"] = field(default_factory=set)
    background_unavailable: set["RouteKey"] = field(default_factory=set)
    prepared: set[tuple["RouteKey", bool]] = field(default_factory=set)
    precondition_changes: int = 0
    actuators: set[ReceiverPair] = field(default_factory=set)
    preparation_pairs: set[ReceiverPair] = field(default_factory=set)
    refreshed_routes: set[RouteKey] = field(default_factory=set)
    click_refresh: ClickRefresh | None = None
    failed_steps: dict[RouteKey, int] = field(default_factory=dict)

    def observe(self, facts: Facts) -> None:
        """Record fresh receiver evidence without imposing a preparation prerequisite."""
        # A newly resolved editor may already own a ready native mutation. The
        # finite preparation allowance is consumed only by a selected command.
        self.actuators.add((facts.actuator, facts.receiver))


@dataclass(frozen=True)
class RouteKey:
    """Semantic route identity used to share attempt limits across refreshed native contracts.

    Attributes:
        target: Fixed native target of the write.
        intent: Requested operation kind.
        unit: Native unit family, such as key_sequence or pointer_sequence.
        channel: Object, editor, keyboard, or pointer delivery channel.
        actuator: Selected control part or internal editor, when applicable.
        receiver: Selected focus-member, focus-scope, or virtual-focus relation.
    """

    target: OperationTarget
    intent: str
    unit: str
    channel: Channel
    actuator: SelectedActuator | None
    receiver: SelectedReceiver | None
    click_family: str | None = None
    activation: bool | None = None
    mechanism_family: str | None = None
    # Named, independently callable native actions can satisfy the same
    # intent. An opaque instance id does not distinguish implementations.
    action: str | None = None


@dataclass(frozen=True)
class ClickRefresh:
    """A click route whose preconditions are being sampled again."""

    route: RouteKey
    same_candidate: bool


def route_key(command: UnitCommand) -> RouteKey:
    """Identify a semantic route across changing native contract IDs.

    The key retains the target, intent, unit/channel, and selected receiver.
    Refreshing an opaque primitive ID therefore preserves the attempt history.
    """
    return RouteKey(
        command.target,
        command.intent.kind,
        command.primitive.unit,
        command.primitive.channel,
        command.actuator,
        command.receiver,
        command.primitive.click.route_family if command.primitive.click is not None else None,
        command.foreground if command.primitive.click is not None else None,
        command.primitive.mechanism_family,
        command.primitive.action if command.primitive.satisfies_intent == "openMenu" else None,
    )


def _candidates(facts: Facts, intent: Intent, policy: HostPolicy | None = None) -> list[Primitive]:
    # Internal probes reuse the same pure candidate implementation.
    from computer_use.interaction.write.routes.selection.candidates import enumerate_candidates

    return list(enumerate_candidates(facts, intent, policy))


def validate_target(facts: Facts) -> None:
    """Validate target identity, working-window scope, and modal state."""
    installation = isinstance(facts.binding, ApplicationBinding)
    if (
        not installation
        and cast("Binding", facts.binding).surface is None
        and not cast("Binding", facts.binding).is_desktop
    ):
        refuse("invalid_request", facts, "Session discovery has no input target.")
    if facts.identity == Knowledge.NO or facts.within_scope == Knowledge.NO:
        refuse("stale_target", facts, "The original target identity or working-window boundary changed.")
    if facts.blocked_by or facts.identity != Knowledge.YES or facts.within_scope != Knowledge.YES:
        from computer_use.interaction.write.routes.selection.admission import directed_contract

        # The native unit is still bound to the original address. A modal
        # owner can block UIA or foreground preparation without disabling
        # a window message. Each offered unit rechecks its own endpoint.
        if any(directed_contract(facts, p) for p in facts.primitives):
            return
    if facts.blocked_by:
        # Native surface identities are diagnostic facts, not public window or
        # element references. A fresh read supplies the actionable references.
        refuse(
            "blocked_by_modal",
            facts,
            "A modal dialog blocks the requested target.",
        )
    if facts.identity != Knowledge.YES or facts.within_scope != Knowledge.YES:
        refuse("input_unavailable", facts, "Current target identity or input scope cannot be confirmed.")


def has_independent_text_route(facts: Facts, intent: Intent, attempts: RouteHistory | None = None) -> bool:
    """Check for an object-editing route ready independently of the input receiver."""
    from computer_use.interaction.write.routes.selection.admission import stage_admission

    for primitive in _candidates(facts, intent):
        if primitive.unit != "native_text_edit" or primitive.channel != Channel.OBJECT:
            continue
        if not stage_admission(primitive, facts).ready:
            continue
        if attempts is not None:
            command = UnitCommand(primitive, facts.binding, intent, facts.actuator, receiver=facts.receiver)
            if route_key(command) in attempts.unavailable:
                continue
        return True
    return False


def has_ready_route(
    facts: Facts, intent: Intent, policy: HostPolicy, attempts: RouteHistory, *, needs_editing_evidence: bool = False
) -> bool:
    """Check for an eligible ready native route other than property replacement."""
    from computer_use.interaction.write.routes.selection.admission import stage_admission
    from computer_use.interaction.write.routes.selection.model import CandidateSet, SelectionRequest
    from computer_use.interaction.write.routes.selection.unit_choice import eligible_unit_routes

    request = SelectionRequest(facts, intent, policy, attempts, needs_editing_evidence)
    eligible = eligible_unit_routes(CandidateSet(request, tuple(_candidates(facts, intent, policy))))
    return any(
        stage_admission(c.primitive, facts).ready and c.primitive.unit != "native_value_replace"
        for c in eligible.commands
    )


def has_direct_keyboard_route(facts: Facts, intent: Intent, policy: HostPolicy, attempts: RouteHistory) -> bool:
    """An exact input contract is ready or offers an unused background preparation."""
    edit = intent.kind in ("insert", "replace", "paste")
    if not edit and intent.kind not in ("key", "focus"):
        return False
    if facts.actuator is not None or facts.receiver is not None:
        return False
    from computer_use.interaction.write.routes.selection.admission import directed_contract
    from computer_use.interaction.write.routes.selection.model import CandidateSet, SelectionRequest
    from computer_use.interaction.write.routes.selection.unit_choice import eligible_unit_routes

    if edit and not any(directed_contract(facts, p) for p in facts.primitives):
        return False
    unit = "key_sequence" if intent.kind == "key" else "prepare_receiver"
    request = SelectionRequest(facts, intent, policy, attempts)
    # A driver can address its retained editor directly. Requiring
    # an independent tree walk here used to lose the only callable route.
    primitives = tuple(
        p for p in _candidates(facts, intent, policy)
        if (directed_contract(facts, p) and p.keyboard_editing in (None, intent.kind) if edit else p.unit == unit)
    )
    return any(
        not command.foreground and (
            not command.prepare or command.primitive.readiness == Knowledge.YES and not command.primitive.pending
            or "background" in (command.primitive.preparation_options or ())
        )
        for command in eligible_unit_routes(CandidateSet(request, primitives)).commands
    )


def has_exact_keyboard_edit_route(facts: Facts, intent: Intent, attempts: RouteHistory) -> bool:
    """Use a native exact-owner keyboard recipe without interpreting AX setters."""
    if intent.kind not in ("insert", "replace", "paste"):
        return False
    binding = facts.binding
    if not isinstance(binding, Binding) or binding.node is None or binding.capture is not None:
        return False
    if facts.actuator is not None or facts.receiver is not None:
        return False
    from computer_use.interaction.write.routes.selection.model import CandidateSet, SelectionRequest
    from computer_use.interaction.write.routes.selection.unit_choice import eligible_unit_routes

    request = SelectionRequest(facts, intent, history=attempts)
    exact = tuple(primitive for primitive in facts.primitives if primitive.keyboard_editing == intent.kind)
    return bool(eligible_unit_routes(CandidateSet(request, exact)).commands)


def has_ready_value_replacement(facts: Facts, intent: Intent, policy: HostPolicy, attempts: RouteHistory) -> bool:
    """An independent entire-value contract can execute without resolving an internal keyboard receiver."""
    if intent.kind != "replace" or facts.actuator is not None or facts.receiver is not None:
        return False
    from computer_use.interaction.write.routes.selection.model import CandidateSet, SelectionRequest
    from computer_use.interaction.write.routes.selection.unit_choice import eligible_unit_routes

    values = tuple(p for p in facts.primitives if p.unit == "native_value_replace" and p.channel == Channel.OBJECT)
    request = SelectionRequest(facts, intent, policy, attempts)
    return any(not cmd.prepare for cmd in eligible_unit_routes(CandidateSet(request, values)).commands)


def needs_pointer_member(
    facts: Facts, intent: Intent, attempts: RouteHistory, policy: HostPolicy | None = None
) -> bool:
    """Determine whether proving the hit's membership could enable this click."""
    from computer_use.interaction.write.routes.selection.model import CandidateSet, SelectionRequest
    from computer_use.interaction.write.routes.selection.passes.select_click_offer import click_options

    candidates = _candidates(facts, intent, policy)
    if any(p.click is not None for p in candidates):
        if intent.kind != "click" or facts.identity != Knowledge.YES or facts.within_scope != Knowledge.YES:
            return False
        if facts.enabled == Knowledge.NO or facts.blocked_by:
            return False
        if not any(
            (
                p.unit == "pointer_sequence" and p.click and (p.click.admission == "insufficientEvidence")
                for p in candidates
            )
        ):
            return False
        request = SelectionRequest(facts, intent, policy, attempts)
        options = click_options(CandidateSet(request, tuple(candidates)))
        return options.refinable_pointer and not options.choices

    remaining = []
    for primitive in candidates:
        if "enabled" in primitive.pending:
            continue
        command = UnitCommand(primitive, facts.binding, intent, facts.actuator, receiver=facts.receiver)
        if route_key(command) not in attempts.unavailable:
            remaining.append(primitive)
    return any(p.unit == "pointer_sequence" and "geometry" in p.pending for p in remaining) and not any(
        "geometry" not in p.pending for p in remaining
    )


def choose(
    facts: Facts,
    intent: Intent,
    policy: HostPolicy,
    attempts: Attempts,
    *,
    needs_editing_evidence: bool = False,
) -> UnitCommand:
    """Select a route through the staged selection implementation."""
    from computer_use.interaction.write.routes.selection.pipeline import choose_route

    return choose_route(facts, intent, policy, attempts, needs_editing_evidence=needs_editing_evidence)


if TYPE_CHECKING:
    from computer_use.interaction.write.routes.selection.model import RouteHistory
