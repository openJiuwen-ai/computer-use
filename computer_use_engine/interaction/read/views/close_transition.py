# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Confirm original-family changes after an addressed macOS window close."""

from computer_use.diagnostics import diagnostic
from computer_use.interaction.query.instances.membership import ancestor
from computer_use.interaction.read.acquisition.view_facts import captured_node
from computer_use.native.query.directory import SurfaceReadProfile
from computer_use.protocol.session import NativeRequestDeadline
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.operations import current_operation_budget

from .related import window_lifecycle


def _original_sheet(directory, identity):
    return any(
        item["window"] != identity.window
        and item["node"] is not None
        and (item["kind"] == "sheet" or item["modal"] is True)
        and ancestor(directory, item["window"], identity.window)
        for item in directory["surfaces"]
    )


def captured_close_document(snapshot, target):
    if snapshot is None or target is None or target.node is None:
        return False
    capture = snapshot.capture
    if (capture.session, capture.surface) != (target.session, target.surface):
        return False
    if target.node not in capture.roots:
        return False
    facts = captured_node(snapshot, target.node, "supplements") or {}
    return any(
        item["key"] == "document_uri" and isinstance(item["value"], str) and bool(item["value"])
        for item in facts.get("supplements", ())
    )


async def wait_for_close_transition(controller, related, directory, part, *, initial_directory, collection_ms):
    """Use the existing event stream, publishing only proved original-family changes."""
    budget = current_operation_budget()
    stamp = directory.get("appChange")
    identity = related.original_window
    session, application = related.original.session, related.window_family_application
    transport = controller.transport
    connection = transport.session_identity

    def current():
        return (connection is not None and transport.session_identity == connection and transport.session == session
                and not controller.port.calls.retired)

    def scope_matches(value):
        return (value["session"], value["application"]) == (session, application)

    if budget is None or stamp is None or identity is None:
        return None
    if not current() or not scope_matches(directory):
        return None
    if not scope_matches(stamp):
        return None
    member = next((item for item in directory["surfaces"] if WindowIdentity.of(item) == identity), None)
    current_document = (
        member is not None and part is not None and part.target.node == member["node"]
        and captured_close_document(part.tree, part.target)
    )
    lifecycle = window_lifecycle(identity, directory)
    if lifecycle == "closed" or member is not None and _original_sheet(directory, identity):
        return None
    # The first catalogue can lose a window just before its native lifetime
    # ends. With no component to collect, normal reconciliation never runs.
    missing_on_first_read = initial_directory and member is None
    if not (missing_on_first_read or related.close_document_observed or current_document):
        return None

    async def check_transition(available):
        with controller.port.calls.limit(available):
            fresh = await controller.reader.directory.scoped_surfaces(
                application, profile=SurfaceReadProfile.ACCESSIBILITY, capabilities=transport.capabilities,
            )
        if not current() or not scope_matches(fresh):
            return None
        lifecycle = window_lifecycle(identity, fresh)
        if lifecycle == "closed" or lifecycle == "observed" and _original_sheet(fresh, identity):
            return fresh
        return None

    if member is None or member["node"] is None:
        # The native row can outlive a closed interface indefinitely. Recheck
        # the exact lifetime once without waiting on an absent AX receiver.
        # Let the directory's normal claim use the remaining target budget;
        # the preceding collection had no AX work and cannot size this read.
        available = budget.target_available_ms()
        return await check_transition(available) if available > 0 else None

    reserve = max(1, collection_ms)
    token = stamp["token"]
    available = budget.target_available_ms() - reserve
    if available < 1:
        return None
    while current() and available > 0:
        try:
            with controller.port.calls.claim(available) as remaining:
                async with controller.port.calls.operation(None, remaining) as read:
                    timeout = read.remaining()
                    # Give the native wait time to publish before its enclosing
                    # request deadline, especially on its final short segment.
                    delay = min(400, timeout - 5)
                    if delay < 1:
                        break
                    change = await controller.port.app_changes(
                        read.token, read.target, application, timeout, after=token, delay_ms=delay,
                    )
        except (TimeoutError, NativeRequestDeadline):
            # This wait used its own share. The final directory check can
            # still use the reserved time if the original session is current.
            break
        if not current() or change["reason"] not in ("event", "timeout") or (not scope_matches(change)):
            return None
        if change["incarnation"] != stamp["incarnation"] or not change["token"]:
            return None
        token = change["token"]
        events = change.get("events", ())
        diagnostic({"kind": "close_observation_wait", "reason": change["reason"], "events": events})
        available = budget.target_available_ms() - reserve
        if available > 0 and change.get("windowLifecycleChanged"):
            try:
                confirmed = await check_transition(available)
            except (TimeoutError, NativeRequestDeadline):
                # A timed-out event peek has no directory verdict. The final
                # check has its own reserved share of the same operation.
                break
            if confirmed is not None:
                return confirmed
            available = budget.target_available_ms() - reserve

    # An app's notification can predate its usable sheet relation or be
    # omitted. Spend only the reserved time on one final directory snapshot.
    if current():
        final_available = min(reserve, budget.target_available_ms())
        if final_available > 0:
            return await check_transition(final_available)
    return None
