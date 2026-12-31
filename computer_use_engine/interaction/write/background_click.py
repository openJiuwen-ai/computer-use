# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One scoped, non-upgradable desktop command during unrelated input."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from computer_use.diagnostics import local_failure
from computer_use.native.contracts import Binding, Channel, Knowledge

_bound_click = ContextVar("computer_use_bound_background_click", default=None)


def defer_click():
    return local_failure(
        "No desktop input sent. Wait for the desktop to become idle and observe the target again.",
        "input_unavailable",
    )


@dataclass
class BackgroundClick:
    target: Binding
    attempted: bool = False

    @contextmanager
    def confined(self):
        token = _bound_click.set(self)
        try:
            yield
        finally:
            _bound_click.reset(token)

    def verify_owner(self, catalogue, application):
        target = self.target
        if not (target.node and target.instance and target.surface and target.root_window) or target.capture:
            raise defer_click()
        if catalogue["platform"] != "macos" or catalogue["session"] != target.session:
            raise defer_click()
        matches = [
            row for row in catalogue["windows"]
            if row["selector"] == application and row["window"]["instance"] == target.instance
            and row["window"]["window"] == target.root_window and row["window"]["surface"] == target.surface
        ]
        if len(matches) != 1 or matches[0]["appIsForeground"] is not False:
            raise defer_click()


def check_background_click(command, resolved):
    """Run on every selected command, including preparation and route changes."""
    click = _bound_click.get()
    if click is None:
        return
    facts = resolved.target.facts
    if click.attempted:
        raise local_failure("An input was already attempted. Check its receipt before retrying.", "input_unavailable")
    if (
        command.target != click.target or facts.binding != click.target
        or command.intent.kind != "click" or command.intent.global_input or command.foreground or command.prepare
        or command.actuator is not None or command.receiver is not None
        or facts.platform != "macos" or facts.input.foreground_surface is not None
        or facts.application_menu is not False or facts.has_submenu or facts.blocked_by
        or facts.identity != Knowledge.YES or facts.within_scope != Knowledge.YES or facts.enabled != Knowledge.YES
        or facts.native_role not in ("AXButton", "AXRadioButton", "AXCheckBox")
    ):
        raise defer_click()
    primitive = command.primitive
    offer = primitive.click
    if (
        primitive.unit != "native_action" or primitive.channel != Channel.OBJECT
        or primitive.action != "AXPress" or primitive.global_input != Knowledge.NO
        or offer is None or offer.delivery != "object_action" or offer.admission != "ready"
        or offer.route_family != "macos.axAction.AXPress" or offer.preparation_options
        or offer.equivalence != "elementClick"
    ):
        raise defer_click()
    click.attempted = True
