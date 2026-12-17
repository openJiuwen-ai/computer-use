# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Select one eligible click delivery using the platform's input policy."""

from dataclasses import replace
from typing import NamedTuple

from computer_use.interaction.write.diagnostics import record_click_selection
from computer_use.interaction.write.routes.policy import preparation_pair_available, refuse, route_key
from computer_use.interaction.write.routes.selection.admission import stage_admission
from computer_use.interaction.write.routes.selection.impact import (
    global_input_denied,
    global_input_failure,
    least_disruptive_group,
)
from computer_use.interaction.write.routes.selection.model import CandidateSet
from computer_use.native.contracts import ClickSelectionDecision, ClickSelectionExclusion, UnitCommand
from computer_use.pipeline import Contract, Pass
from computer_use.pipeline.core import Control


class ClickOptions(NamedTuple):
    choices: list[UnitCommand]
    exclusions: list[ClickSelectionExclusion]
    refinable_pointer: bool


def preferred_clicks(facts, groups):
    """Rank only admitted routes, after permissions and prior attempts have been applied."""
    if facts.platform == "macos" and facts.native_role == "AXPopUpButton":
        # A directed down can make the popup's document key without
        # recording a window loan. A document-bound press prepares and
        # returns that loan. Only rank admitted actions, so a failed
        # preparation still leaves the pointer available.
        ready, background, _ = groups
        if any(command.primitive.click.delivery == "surface_pointer" for command in ready):
            presses = [
                command for command in background
                if command.primitive.action == "AXPress" and command.primitive.click.equivalence == "elementClick"
            ]
            if presses:
                groups = (presses, *groups)
    if facts.platform == "windows":
        # UIA Invoke can raise Click without delivering either mouse button event.
        for group in groups:
            mouse = [command for command in group if command.primitive.click.delivery == "desktop_pointer"]
            if mouse:
                return mouse
    primary = [
        [command for command in group if command.primitive.click.equivalence != "fallbackOnly"] for group in groups
    ]
    return least_disruptive_group(*primary) or least_disruptive_group(*groups)


def click_options(value: CandidateSet) -> ClickOptions:
    """Evaluate current offers once, including whether an owned hit could qualify a remaining pointer."""
    request = value.request
    facts, intent, history = request.facts, request.intent, request.history
    exclusions, ready, background, foreground = [], [], [], []
    refinable_pointer = False
    selected_ids = {p.id for p in value.primitives}
    click_refresh = history.click_refresh
    refresh = click_refresh.route if click_refresh is not None and click_refresh.same_candidate else None
    for primitive in facts.primitives:
        offer = primitive.click
        if offer is None:
            raise ValueError("A click inspection mixed plain and integrated contracts")
        command = UnitCommand(primitive, facts.binding, intent, facts.actuator, receiver=facts.receiver)
        admission = stage_admission(primitive)
        key = route_key(command)
        # Foreground preparation may make the retained target ready. The same
        # family can consume its single refresh without reacquiring foreground.
        refreshed_ready = (
            offer.admission == "ready"
            and refresh is not None
            and refresh.activation is True
            and route_key(replace(command, foreground=True)) == refresh
        )
        reason = None
        if primitive.id not in selected_ids:
            reason = "semanticOrPreferenceExclusion"
        elif refresh is not None and key != refresh and route_key(replace(command, foreground=True)) != refresh:
            reason = "continuationScope"
        if reason is None and not admission.available:
            incomplete_pointer = (
                offer.admission == "insufficientEvidence"
                and primitive.unit == "pointer_sequence"
                and ("enabled" not in primitive.pending)
            )
            if incomplete_pointer and (key not in history.unavailable or key == refresh):
                if not global_input_denied(command, request.policy, facts.platform):
                    refinable_pointer = True
            reason = offer.admission + (": " + offer.reason if offer.reason else "")
        if reason is None and not admission.ready and not preparation_pair_available(command, history):
            reason = "receiverPreparationAllowance"
        if reason is None and global_input_denied(command, request.policy, request.facts.platform):
            reason = (
                "explicitGlobalInputRequired"
                if facts.platform == "macos"
                else "globalInputPermissionRequired"
            )
        if reason is not None:
            exclusions.append(ClickSelectionExclusion(offer.route_family, reason, facts.observed))
            continue
        matches_refreshed_ready = (
            (key not in history.unavailable or key == refresh or refreshed_ready)
            and (refresh is None or key == refresh or refreshed_ready)
        )
        if matches_refreshed_ready:
            if admission.ready:
                ready.append(command)
            elif "background" in admission.preparation and key not in history.background_unavailable:
                background.append(command)
        foreground_command = replace(command, foreground=True)
        fgkey = route_key(foreground_command)
        can_prepare_foreground = facts.platform != "macos" and "foreground" in admission.preparation
        available_foreground = fgkey == refresh or (refresh is None and fgkey not in history.unavailable)
        if can_prepare_foreground and available_foreground:
            foreground.append(foreground_command)
        reason = (
            "priorFailure"
            if key in history.unavailable or (not admission.ready and key in history.background_unavailable)
            else "noBackgroundPreparation"
            if offer.admission != "ready" and "background" not in offer.preparation_options
            else "eligibleBackground"
        )
        exclusions.append(
            ClickSelectionExclusion(offer.route_family, reason, facts.observed, history.failed_steps.get(key))
        )
    choices = preferred_clicks(facts, (ready, background, foreground))
    if click_refresh is not None and not click_refresh.same_candidate:
        # Within this impact tier give each qualified route a first attempt
        # before spending another one's pre-dispatch refresh.
        untried = [command for command in choices if route_key(command) not in history.failed_steps]
        alternatives = [command for command in choices if route_key(command) != click_refresh.route]
        choices = untried or alternatives or choices
    return ClickOptions(choices, exclusions, refinable_pointer)


def execute(value: CandidateSet, control: Control) -> UnitCommand:
    """Select one permitted click delivery and publish its decision."""
    request, facts = value.request, value.request.facts
    choices, exclusions, _ = click_options(value)
    if not choices:
        record_click_selection(control, request, tuple(exclusions), None)
        blockers = {item.reason for item in exclusions if item.reason != "semanticOrPreferenceExclusion"}
        permission = {"globalInputPermissionRequired", "explicitGlobalInputRequired"}
        if blockers and blockers <= permission:
            code, detail = global_input_failure(request.policy, facts.platform)
            refuse(code, facts, detail)
        detail = (
            facts.unavailable_reason or "No click delivery can satisfy the original target and requested semantics."
        )
        reasons = dict.fromkeys(
            p.click.reason
            for p in value.primitives
            if p.click.admission in ("unavailable", "insufficientEvidence") and p.click.reason
        )
        if blockers & permission:
            _, detail_permission = global_input_failure(request.policy, facts.platform)
            reasons[detail_permission] = None
        if "continuationScope" in blockers:
            reasons["The previous attempt only permitted refreshing its original click route."] = None
        for reason in reasons:
            if reason not in detail:
                detail += " " + reason
        refuse("input_unavailable", facts, detail)
    order = {p.id: index for index, p in enumerate(value.primitives)}
    command = min(choices, key=lambda c: order[c.primitive.id])
    decision = ClickSelectionDecision(
        command.primitive.click.route_family,
        command.foreground,
        tuple(item for item in exclusions if item.reason != "eligibleBackground"),
    )
    record_click_selection(control, request, decision.exclusions, command)
    return replace(command, click_selection=decision)


stage = Pass.define(
    name="select_click_offer",
    function=execute,
    contract=Contract(
        CandidateSet,
        UnitCommand,
        requires=("fixed intent", "route-local admission", "read-only attempts"),
        failures=("no permitted click route", "mixed click contracts"),
    ),
)
