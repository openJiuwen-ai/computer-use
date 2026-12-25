# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pure desktop-impact ordering for already eligible native commands."""

from collections.abc import Sequence

from computer_use.interaction.write.routes.selection.model import SelectionRequest
from computer_use.native.contracts import ApplicationBinding, Binding, Knowledge, UnitCommand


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
    # App and Element share the non-global input boundary. Explicit
    # desktop captures still use the host's global-input permission.
    target = request.facts.binding
    desktop = request.intent.global_input and isinstance(target, Binding) and target.is_desktop
    return request.facts.platform in ("macos", "windows") and not desktop


def global_input_denied(command: UnitCommand, request: SelectionRequest) -> bool:
    policy = request.policy
    if (
        request.facts.platform == "macos" and request.intent.kind == "launch" and request.intent.activate_on_launch
        and isinstance(command.target, ApplicationBinding) and command.primitive.unit == "launch_application"
    ):
        return requires_global_input(command) and (policy is None or not policy.allow_global_input)
    directed = background_routes_only(request)
    # macOS qualifies legacy raw events at dispatch. A Windows object
    # operation needs the delivery scope declared before entering the unit.
    raw = (
        command.primitive.unit in ("key_sequence", "clipboard_paste", "pointer_sequence")
        and command.primitive.click is None and request.intent.kind != "click"
    )
    if directed and raw and request.facts.platform == "windows":
        return command.primitive.global_input != Knowledge.NO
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
