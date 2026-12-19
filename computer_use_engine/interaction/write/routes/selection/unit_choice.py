# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pure eligibility and strategy shared by resolution and final unit choice."""

from __future__ import annotations

from dataclasses import replace

from computer_use.interaction.write.routes.policy import preparation_pair_available, route_key
from computer_use.interaction.write.routes.selection.admission import stage_admission
from computer_use.interaction.write.routes.selection.impact import (
    background_routes_only,
    global_input_denied,
    least_disruptive_group,
)
from computer_use.interaction.write.routes.selection.model import CandidateSet, EligibleRoutes, RouteOptions
from computer_use.native.contracts import UnitCommand


def eligible_unit_routes(value: CandidateSet) -> EligibleRoutes:
    """Filter current route evidence without preparing, dispatching or consuming history."""
    request = value.request
    facts, intent, attempts = request.facts, request.intent, request.history
    commands = []
    for primitive in value.primitives:
        needs_route_evidence = request.needs_editing_evidence and primitive.unit not in (
            "prepare_receiver",
            "native_text_edit",
            "native_value_replace",
        )
        if (
            needs_route_evidence
            and primitive.keyboard_editing != intent.kind
            and (primitive.text_route not in ("contextualReplacement", "focusedWritableRange"))
        ):
            continue
        command = UnitCommand(primitive, facts.binding, intent, facts.actuator, receiver=facts.receiver)
        key = route_key(command)
        if global_input_denied(command, request) or key in attempts.unavailable:
            continue
        admission = stage_admission(primitive, facts)
        if admission.ready:
            commands.append(command)
            continue
        if not preparation_pair_available(command, attempts, facts):
            continue
        background = "background" in admission.preparation and key not in attempts.background_unavailable
        if background and (key, False) not in attempts.prepared:
            commands.append(replace(command, prepare=True))
        elif (
            not background and "foreground" in admission.preparation and (key, True) not in attempts.prepared
            and not background_routes_only(request)
        ):
            commands.append(replace(command, prepare=True, foreground=True))
    return EligibleRoutes(request, value.primitives, tuple(commands))


def select_unit_route(eligible: EligibleRoutes) -> RouteOptions:
    """Order admitted commands by semantic suitability and actual input impact."""
    intent = eligible.request.intent
    ready, background, properties, foreground = [], [], [], []
    for command in eligible.commands:
        if command.foreground:
            foreground.append(command)
        elif command.prepare:
            background.append(command)
        elif command.primitive.unit == "native_value_replace":
            properties.append(command)
        else:
            ready.append(command)
    groups = (ready, properties, background, foreground)
    # Prefer the contextual editing path only while it has an actual ready or
    # unconsumed preparation command. Candidate generation retains independent
    # setters, so a keyboard refusal before requested input cannot erase them.
    # The operation Gate alone decides whether a refusal permits another route.
    preferred = []
    if intent.kind == "replace":
        contextual_routes = ("contextualReplacement", "legacyContextualReplacement")
        contextual = []
        for group in groups:
            contextual.append([command for command in group if command.primitive.text_route in contextual_routes])
        preferred = least_disruptive_group(*contextual)
    choices = preferred or least_disruptive_group(*groups)
    return RouteOptions(eligible, selected=choices[0] if choices else None)
