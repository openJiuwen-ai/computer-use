# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pure desktop-impact ordering for already eligible native commands."""

from collections.abc import Sequence

from computer_use.interaction.write.routes.selection.model import SelectionRequest
from computer_use.native.contracts import Binding, Knowledge, UnitCommand


def requires_global_input(command: UnitCommand) -> bool:
    """Known global delivery from exact target/offer evidence, never channel alone.

    A generic keyboard or pointer unit can still be process-directed. Its native
    mechanism checks the permission when resolving the actual delivery.
    """
    if isinstance(command.target, Binding) and command.target.is_desktop:
        return True
    if command.primitive.global_input == Knowledge.YES:
        return True
    offer = command.primitive.click
    return offer is not None and offer.delivery == "desktop_pointer"


def background_routes_only(request: SelectionRequest) -> bool:
    """Keep desktop input and foreground preparation out of directed object calls."""
    if request.facts.platform != "windows":
        return request.facts.platform == "macos"
    target = request.facts.binding
    # Windows drivers predating the global-input primitive also use this selector
    # for an explicit Computer click bound to a desktop capture.
    return not (request.intent.global_input and isinstance(target, Binding) and target.is_desktop)


def global_input_denied(command: UnitCommand, request: SelectionRequest) -> bool:
    policy = request.policy
    # Older Windows drivers may dispatch these units via SendInput even when
    # the primitive predates delivery evidence. Keep independent UIA routes.
    directed = background_routes_only(request)
    if directed and request.facts.platform == "windows":
        legacy_input = (
            request.intent.kind in ("insert", "replace", "key", "paste", "scroll", "drag")
            and command.primitive.unit in ("key_sequence", "clipboard_paste", "pointer_sequence")
        )
        if legacy_input and command.primitive.global_input == Knowledge.UNKNOWN:
            return True
    return requires_global_input(command) and (directed or policy is None or not policy.allow_global_input)


def global_input_failure(request: SelectionRequest):
    if background_routes_only(request):
        system = "Windows" if request.facts.platform == "windows" else "macOS"
        return (
            "input_unavailable",
            (
                f"This {system} object operation has no remaining non-global input route. "
                "Use an explicit Computer input method if global input is intended. "
                "Check recorded input progress before another action."
            ),
        )
    return "permission_required", "The available route requires global input, which this session has not authorized."


def input_impact_rank(command: UnitCommand) -> int:
    """Prefer proven non-global routes before unresolved and known global input.

    The middle rank is uncertainty, not a claim of tier-one or tier-two impact.
    Native qualification and final authorization still apply to that candidate.
    Unit or channel names alone do not establish its actual transport.
    """
    if requires_global_input(command):
        return 2
    if command.primitive.global_input == Knowledge.NO:
        return 0
    offer = command.primitive.click
    return 0 if offer is not None else 1


def least_disruptive_group(*groups: Sequence[UnitCommand]) -> list[UnitCommand]:
    """Prefer evidenced low impact, retaining each caller's semantic tiers."""
    for impact in (0, 1, 2):
        for group in groups:
            choices = [command for command in group if input_impact_rank(command) == impact]
            if choices:
                return choices
    return []
