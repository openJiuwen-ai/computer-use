# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Reconcile delivered history and the surviving observation scope after input."""

from __future__ import annotations

from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.records import instance_state
from computer_use.native.queries import reading_write_result
from computer_use.session.interfaces import WindowIdentity

from .collection import component_view, components
from .publication import capture_header, publish, related_window_summary
from .related import original_lifecycle
from .window_parts import remember


async def finish_window_transition(reader, ui, request, batch, source):
    """Reconcile the action's original scope, retaining earlier captured windows as history."""
    controller, instance = reader.controller, instance_state(ui)
    directory, plan, parts, collection_gaps = batch.scope.directory, batch.plan, batch.parts, batch.gaps
    principal_error, principal = batch.scope.principal_error, batch.scope.context_window
    related, view, full = request.related, request.view, request.full
    preparation, on_observation = request.preparation, request.on_observation
    permitted = batch.scope.members
    window_family_only = related is not None and related.window_family_only
    notes = []
    if plan.strict_window and (related is not None or reading_write_result.get()):
        notice = source.owned_window_notice(plan.anchor, directory["surfaces"])
        if notice:
            notes.append(notice)
    empty_related_catalogue = (
        # pylint: disable-next=protected-access
        related is not None and ui._anchor is None
        and directory.get("rootDiscoveryComplete") is True
        and not directory["surfaces"] and not directory["stopReasons"]
    )
    if empty_related_catalogue and not collection_gaps and not any(
        part.tree is not None or part.image is not None for part in parts
    ):
        # A closing window can lose AX before its WindowServer animation
        # ends. The final complete catalogue is now empty: failed attempts
        # contain no historical body to retain as a phantom current card.
        # This is a presentation fact, never proof of native destruction.
        ui._context, ui._image, instance.anchor = None, None, None
        lifetime = original_lifecycle(related.original, directory, related.original_window)
        lines = [
            DisplayText("interface_header", (capture_header(controller, ui, directory, parts=()),)),
            "Current catalogue: no observable windows.",
            "Original window lifetime: closed." if lifetime == "closed"
            else "Original window lifetime: unconfirmed.",
        ]
        previous_failures = tuple(dict.fromkeys(
            f"{gap.component} [{gap.code}]: {gap.detail}" for part in parts for gap in part.gaps
        ))
        if previous_failures:
            lines.append("Earlier window reads during the transition: " + "; ".join(previous_failures))
        lines.append(related_window_summary(related, directory, instance.windows))
        return notes, publish(
            controller, ui, DisplayDocument.join(lines), full=full,
            scope=directory["application"] + ":app:" + view, directory=directory,
            preparation=preparation, content_available=True,
            window_coverage=plan.coverage(directory, parts),
            context_owner=related.context_owner, on_observation=on_observation,
        )
    if related is not None:
        # Only the newly focused principal can use this one optional
        # capture, after the related read's existing directory rechecks.
        member = permitted.get(plan.principal)
        can_capture_principal = (
            not plan.capture_access_unavailable and member is not None and (plan.selection_error is None)
        )
        if can_capture_principal and plan.principal == directory.get("focusedWindow"):
            identity = WindowIdentity.of(member)
            if identity not in related.known_windows:
                part = next((item for item in parts if item.identity == identity), None)
                if part is not None:
                    # Refresh this reader's captured part with the original window and capture budget.
                    # pylint: disable-next=protected-access
                    await reader._refresh_new_native_image(part, directory)
        notes.append(related_window_summary(
            related, directory, instance.windows,
            refresh_incomplete=any(gap.component == "directory" for gap in collection_gaps),
        ))
    captured = {part.identity for part in parts}
    current_identities = {WindowIdentity.of(item) for item in directory["surfaces"]}
    if related is not None and not any(
        (part.tree is not None or part.image is not None)
        and part.identity in current_identities
        for part in parts
    ):
        # Historical content proves acquisition, not a current App view.
        # A popup can remain alive while leaving the current directory.
        # Keep its facts and observe the actual surviving scope using the
        # same deadline and original requested components, without input replay.
        unavailable = frozenset(part.identity.window for part in parts)
        old = permitted.get(related.recovery_window(directory, unavailable))
        fallback_view = view
        needs_visual_fallback = old is not None and view != "tree" and (not source.preserve_visual_view(view))
        if needs_visual_fallback and related.new_windows(directory):
            fallback_view = "both"
        fallback_request = components(fallback_view)
        fallback_available = plan.available_components(fallback_request)
        uncaptured_original = old is not None and WindowIdentity.of(old) not in captured
        if uncaptured_original and len(parts) < 6 and fallback_available:
            fallback = await reader.member(ui, old, component_view(fallback_available), component_budget_ms=2000)
            identity = WindowIdentity.of(old)
            plan.requested[identity] = fallback_request
            plan.attempted[identity] = fallback_available
            parts.append(fallback)
            plan.captured(old, fallback)
            plan.order = tuple(dict.fromkeys((*plan.order, identity)))
            remember(controller, ui, fallback)
            if fallback.tree is not None or fallback.image is not None:
                # pylint: disable-next=protected-access
                ui._context = old["window"]
                # pylint: disable-next=protected-access
                if ui._anchor is None:
                    instance.anchor = controller.reader.select_working_window(
                        directory["application"], instance.name, directory, old["window"]
                    )
                principal_error = None
                plan.anchor, plan.principal, plan.selection_error = old["window"], old["window"], None
                notes.append(
                    "The action's original window closed; the current related window is shown."
                    if original_lifecycle(related.original, directory, related.original_window) == "closed"
                    else
                    "Preferred related-window detail was unavailable; the original window is shown."
                    if old["window"] == related.original.root_window
                    else "The previous detail could not be delivered; the surviving fixed Window is shown."
                    if related.context_root is not None and old["window"] == related.context_root.window
                    else "The previous detail could not be delivered; the App's current window is shown."
                )
    # Convenience context follows locally bound content. Ambiguity still
    # leaves every explicitly bound window readable.
    current_member = permitted.get(plan.principal)
    current_identity = WindowIdentity.of(current_member) if current_member is not None else None
    current_part = next((part for part in parts if part.identity == current_identity), None)
    if current_part is not None and (current_part.tree is not None or current_part.image is not None):
        principal, principal_error = plan.principal, plan.selection_error
        target = current_part.target
        # A partial App-wide read can still identify the focused member by its
        # own exact binding. Delivery commits that member without borrowing
        # the App reader's parent scope or a different window's focus.
        exact_focused_member = (
            directory.get("focusedWindow") == principal
            and current_identity == WindowIdentity(target.root_window, target.surface, target.instance)
        )
        observed_context = related is not None or exact_focused_member
        # pylint: disable-next=protected-access
        if principal_error is None and (observed_context or ui._anchor is not None):
            # pylint: disable-next=protected-access
            ui._context = principal
            # pylint: disable-next=protected-access
            if related is not None and ui._anchor is None:
                instance.anchor = controller.reader.select_working_window(
                    directory["application"], instance.name, directory, principal
                )
    if principal_error is not None:
        # pylint: disable-next=protected-access
        ui._context = None
        if not window_family_only or permitted:
            notes.append(
                "Current input window is not uniquely confirmed; explicit elements remain scoped to their windows."
            )
    # pylint: disable-next=protected-access
    elif parts and ui._anchor is not None:
        # pylint: disable-next=protected-access
        ui._context = principal
    batch.scope.principal_error = principal_error
    batch.scope.context_window = principal
    return notes, None
