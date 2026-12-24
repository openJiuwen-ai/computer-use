# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An internal, cancel-only native open-panel handoff bound to the originating driver."""

from dataclasses import dataclass, field

from computer_use.diagnostics import local_failure


@dataclass(frozen=True)
class PanelTicket:
    session: tuple[int, str]
    token: str = field(repr=False)


async def _request(controller, session, method, fields, timeout_ms):
    connection = controller.transport
    if "nativeOpenPanelV1" not in connection.capabilities:
        raise local_failure("This driver cannot verify an attached Open panel", "unsupported_operation", method)
    with connection.retain_session(session), controller.port.calls.claim(timeout_ms) as remaining:
        return await connection.request(method, fields, {"timeoutMs": remaining()})


async def prepare_open_panel(controller, pid, app_id, window_ref, timeout_ms):
    """Pin a published foreground window before triggering any page action."""
    connection = controller.transport
    interfaces = controller.interfaces
    valid_parent = type(app_id) is int and type(window_ref) is int
    if type(pid) is not int or pid < 1 or not valid_parent:
        raise local_failure("Invalid Open panel parent")
    app = interfaces.references.resolve(app_id, connection.session)
    entry = interfaces.windows.resolve(window_ref, connection.session, application=app.selector)
    window = entry.identity
    fields = {"pid": pid, "instance": window.instance, "rootWindow": window.window, "surface": window.surface}
    session = connection.session_identity
    result = await _request(controller, session, "prepareOpenPanel", fields, timeout_ms)
    return PanelTicket(session, result["ticket"])


async def observe_open_panel(controller, ticket, timeout_ms):
    """Return 'pending' or 'open' without exposing the dialog's contents."""
    reply = await _request(controller, ticket.session, "observeOpenPanel", {"ticket": ticket.token}, timeout_ms)
    return reply["status"]


async def cancel_open_panel(controller, ticket, timeout_ms):
    """Consume the observed panel grant. A lost reply never authorizes another press."""
    return await _request(controller, ticket.session, "cancelOpenPanel", {"ticket": ticket.token}, timeout_ms)
