# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pure candidate phases shared by selection and narrow resolver probes."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from computer_use.interaction.write.routes.policy import refuse
from computer_use.interaction.write.routes.selection.admission import directed_contract
from computer_use.interaction.write.routes.selection.impact import global_input_denied
from computer_use.interaction.write.routes.selection.model import CandidateSet, SelectionRequest
from computer_use.native.contracts import Binding, Channel, Knowledge, UnitCommand
from computer_use.native.semantics import action_for_intent
from computer_use.protocol.execution import unit_contracts

if TYPE_CHECKING:
    from computer_use.native.contracts import Facts, HostPolicy, Intent, Primitive


def _element_intent(request: SelectionRequest, kind: str) -> bool:
    """Restrict mechanism requirements to the exact addressed element intent."""
    return request.intent.kind == kind and cast("Binding", request.facts.binding).node is not None


def _legacy_physical_click_required(primitive: Primitive) -> bool:
    """Older drivers encode the action catalog's restriction on the pointer offer."""
    return (
        primitive.unit == "pointer_sequence"
        and primitive.supported == Knowledge.YES
        and "geometry" not in primitive.pending
        and primitive.click is not None
        and primitive.click.admission in ("ready", "preparationRequired")
        and primitive.click.preference_profile == "physicalRequired"
    )


def _same_action(facts: Facts, matches: list[Primitive]) -> bool:
    """A name alone is ambiguous unless all methods address the same bound object."""
    return len({p.action for p in matches}) == 1 and all(directed_contract(facts, p) for p in matches)


def _certified_click(request: SelectionRequest, primitive: Primitive, equivalence: str) -> bool:
    """Accept the native proof only for its original binding and plain left click."""
    binding, intent, offer = request.facts.binding, request.intent, primitive.click
    parameters = intent.parameters
    object_selection = (
        equivalence in ("elementClick", "capturedPointClick") and primitive.unit == "native_selection"
        and offer is not None and offer.delivery == "object_selection"
    )
    if intent.kind != "click" or intent.global_input or (not isinstance(binding, Binding)):
        return False
    if (
        parameters.get("button", "left") != "left"
        or parameters.get("count", 1) != 1
        or parameters.get("pointerOnly", False)
    ):
        return False
    if primitive.unit != "native_action" and (not object_selection) or primitive.channel != Channel.OBJECT:
        return False
    if offer is None or offer.interaction != "semantic":
        return False
    if offer.delivery != "object_action" and (not object_selection) or offer.equivalence != equivalence:
        return False
    if equivalence == "capturedPointClick":
        return (
            binding.surface is not None and binding.capture is not None and binding.node is None
            and {"x", "y"} <= parameters.keys() <= {"x", "y", "button", "count", "pointerOnly"}
        )
    return binding.node is not None and parameters.keys() <= {
        "button", "count", "pointerOnly", "windowCloseControl", "windowCloseControlRecovery",
    }


def enumerate_intent_units(request: SelectionRequest) -> CandidateSet:
    """Collect native units whose declared intent set includes the requested operation."""
    facts, intent = request.facts, request.intent
    candidates = []
    needs_address = bool(facts.blocked_by) or Knowledge.UNKNOWN in (facts.identity, facts.within_scope)
    for primitive in facts.primitives:
        # An independently checked address qualifies only that offer.
        if needs_address and not directed_contract(facts, primitive):
            continue
        if intent.kind not in unit_contracts[primitive.unit][1]:
            continue
        if primitive.unit == "native_action" and intent.kind != "action":
            continue
        if facts.action_intent_offers and primitive.unit == "native_selection":
            continue
        candidates.append(primitive)
    return CandidateSet(request, tuple(candidates))


def resolve_action_semantics(value: CandidateSet) -> CandidateSet:
    """Match explicit action names and choose native actions for semantic clicks or menu opening."""
    request, candidates = value.request, list(value.primitives)
    facts, intent = request.facts, request.intent
    if intent.kind == "action":
        name = intent.parameters.get("action")
        exact = [p for p in candidates if p.action == name]
        if not exact and intent.action_key is not None:
            refuse("input_unavailable", facts, f"Action {intent.action_key!r} is no longer offered on this element.")
        matches = exact or [p for p in candidates if p.action_description == name]
        if len(matches) > 1 and not _same_action(facts, matches):
            refuse("ambiguous_target", facts, "More than one native action matches this name.")
        if not matches:
            names = sorted({p.action for p in candidates if p.action is not None})
            observed = (
                " Observed names: "
                + ", ".join(names[:8])
                + ("; more in the element observation." if len(names) > 8 else ".")
                if names
                else ""
            )
            refuse(
                "input_unavailable",
                facts,
                f"No native action matches {name!r} on this element." + observed,
            )
        # Matching an action name is distinct from admitting its current route.
        # Preserve unavailable declarations and their blockers for the refusal
        # explanation; stage_admission still prevents preparing or dispatching
        # unsupported candidates. Dropping one here hides known disabled state.
        return CandidateSet(request, tuple(matches))
    # Coordinate requests keep pointer events unless the local native menu
    # plugin explicitly supplies its qualified Press contract. An arbitrary
    # element action never qualifies just because it advertises AXPress.
    matches_key = (
        True
        if intent.parameters.get("pointerOnly") or any(key in intent.parameters for key in ("x", "fromX"))
        or (
            intent.kind == "click"
            and (intent.parameters.get("button", "left") != "left" or intent.parameters.get("count", 1) != 1)
        )
        else False
    )
    if matches_key:
        # An addressed scroll offered for a captured window pixel binds
        # its live viewport and rechecks it before every page.
        binding = facts.binding
        window_scroll = (
            intent.kind == "scroll" and not intent.global_input
            and isinstance(binding, Binding) and binding.surface is not None and binding.capture is not None
            and binding.node is None
        )
        point_routes = []
        for primitive in candidates:
            local_scroll = (
                window_scroll and primitive.unit == "native_scroll" and primitive.global_input == Knowledge.NO
            )
            if primitive.channel == Channel.POINTER or local_scroll:
                point_routes.append(primitive)
        candidates = point_routes
        candidates.extend(p for p in facts.primitives if _certified_click(request, p, "capturedPointClick"))
    elif intent.kind in ("click", "openMenu"):
        actions = [p for p in facts.primitives if p.unit == "native_action" and p.action is not None]
        if facts.action_intent_offers:
            if intent.kind == "openMenu":
                matches = [p for p in actions if p.satisfies_intent == "openMenu"]
            else:
                matches = [p for p in facts.primitives if _certified_click(request, p, "elementClick")]
                candidates.extend(p for p in actions if _certified_click(request, p, "fallbackOnly"))
        else:
            matches = [p for p in actions if _certified_click(request, p, "elementClick")]
            if not matches:
                name = action_for_intent(
                    facts.platform, facts.native_role, [p.action for p in actions], facts.actions_complete,
                    intent.kind, has_submenu=facts.has_submenu,
                )
                matches = [p for p in actions if p.action == name]
        # Certified equivalents and multiple implementations of one named
        # action do not create ambiguity about the requested operation.
        if facts.action_intent_offers or len(matches) <= 1 or _same_action(facts, matches):
            candidates.extend(matches)
        elif not candidates:
            refuse("ambiguous_target", facts, "More than one native action declares the selected intent.")
    return CandidateSet(request, tuple(candidates))


def apply_platform_preferences(value: CandidateSet) -> CandidateSet:
    """Apply native mechanism requirements while preserving the requested operation semantics."""
    request, candidates = value.request, list(value.primitives)
    intent = request.intent
    # Explicit native action matching historically returns before physical
    # interaction preferences. Keep that branch independent.
    if intent.kind == "action":
        return value
    if intent.global_input and request.facts.platform != "macos":
        if intent.kind in ("click", "scroll", "drag"):
            candidates = [p for p in candidates if p.channel == Channel.POINTER]
        elif intent.kind in ("insert", "replace", "paste", "key"):
            candidates = [p for p in candidates if p.unit in ("key_sequence", "clipboard_paste", "prepare_receiver")]
    legacy_clicks = not request.facts.action_intent_offers
    if (
        legacy_clicks and _element_intent(request, "click")
        and any(
            _legacy_physical_click_required(p)
            and (intent.global_input or not global_input_denied(UnitCommand(p, request.facts.binding, intent), request))
            for p in candidates
        )
    ):
        candidates = [p for p in candidates if p.channel == Channel.POINTER]
    if intent.kind == "paste":
        candidates = [p for p in candidates if p.unit in ("clipboard_paste", "prepare_receiver")]
    if intent.kind == "key":
        candidates = [p for p in candidates if p.unit == "key_sequence"]
    if isinstance(request.facts.binding, Binding):
        # Older text-range offers address the control via queue focus.
        # Only a positively different receiver invalidates that address.
        # They also do not promise selection of the entire buffer.
        bound, context = request.facts.binding, request.facts.input
        if (
            intent.kind not in ("insert", "paste")
            or context.focused_node not in (None, bound.node)
            or context.keyboard_surface not in (None, bound.surface)
        ):
            candidates = [p for p in candidates if p.text_route != "legacyTextRange"]
    return CandidateSet(request, tuple(candidates))


def order_supported_candidates(value: CandidateSet) -> CandidateSet:
    """Order supported object, editor, keyboard, and pointer units for route selection."""
    request, candidates = value.request, value.primitives
    intent = request.intent
    if intent.kind == "action":
        return value  # Keep observed order for the explicit-action branch.
    # Independent object edits remain first. Contextual text setters can report
    # success without driving the editor's ordinary input/commit callbacks. If
    # a keyboard contract is already ready, use that editing path instead.
    # choose() still requires editing evidence before permitting keyboard input.
    order = {Channel.OBJECT: 0, Channel.EDITOR: 2, Channel.KEYBOARD: 3, Channel.POINTER: 4}

    declared_order = any(p.mechanism_family or p.satisfies_intent for p in candidates)

    def priority(primitive: Primitive) -> tuple[int, int, int, str]:
        channel_order = order.get(primitive.channel)
        if channel_order is None:
            raise KeyError(primitive.channel)
        if primitive.click is not None:
            offer = primitive.click
            preferred_window_pointer = (
                offer.preference_profile == "windowDirectedPreferred" and offer.delivery == "surface_pointer"
            )
            if preferred_window_pointer and offer.admission == "ready" and _element_intent(request, "click"):
                # The receiver qualifies its window-local mouse route. Retain
                # AXPress for a later selection if the mouse never dispatched.
                channel_order = -1
            return (
                channel_order,
                1 if primitive.unit == "native_selection" else 0,
                1 if offer.delivery == "desktop_pointer" else 0,
                # Equivalent native methods on this binding retain the driver's order.
                "" if request.facts.action_intent_offers and primitive.unit == "native_action" else offer.route_family,
            )
        ready_text_keys = (
            intent.kind in ("insert", "replace")
            and primitive.unit == "key_sequence"
            and primitive.channel == Channel.KEYBOARD
            and primitive.readiness == Knowledge.YES
        )
        return (
            1 if ready_text_keys else channel_order,
            1 if primitive.unit == "native_value_replace" else 0,
            0,
            # A mechanism identifies failures across refreshes. Lexical
            # ordering would override the receiver's declared preference.
            "" if declared_order else primitive.id,
        )

    # Click admission carries the reason even when a native route is unavailable.
    # The click selector owns eligibility; dropping these offers here erases that
    # evidence before it can explain the failure.
    return CandidateSet(
        request,
        tuple(sorted((
            p for p in candidates
            if p.supported == Knowledge.YES or p.click is not None or directed_contract(request.facts, p)
        ), key=priority)),
    )


CANDIDATE_PHASES = (
    ("enumerate_intent_units", enumerate_intent_units, SelectionRequest, CandidateSet, ()),
    (
        "resolve_action_semantics",
        resolve_action_semantics,
        CandidateSet,
        CandidateSet,
        ("ambiguous action", "missing action"),
    ),
    ("apply_platform_preferences", apply_platform_preferences, CandidateSet, CandidateSet, ()),
    ("order_supported_candidates", order_supported_candidates, CandidateSet, CandidateSet, ()),
)


def enumerate_candidates(facts: Facts, intent: Intent, policy: HostPolicy | None = None) -> tuple[Primitive, ...]:
    """Run the pure candidate phases for resolver capability checks."""
    # Resolver predicates reuse the pure phases without starting another graph.
    value = SelectionRequest(facts, intent, policy)
    for _, phase, _, _, _ in CANDIDATE_PHASES:
        value = phase(value)
    return cast("CandidateSet", value).primitives
