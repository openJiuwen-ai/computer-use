# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Acquire and reconcile the scheduled windows within the retained operation budget."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.query.instances.scope import (
    adopt,
    display_selection,
    member_target,
    retain_fixed_failure,
)
from computer_use.interaction.read.model import (
    AppObservation,
    WindowSelectionRequired,
)
from computer_use.interaction.records import instance_state
from computer_use.native.contracts import Binding
from computer_use.native.scopes import FixedWindowInvalidated, FixedWindowUnconfirmed, window_binding
from computer_use.session.interfaces import WindowIdentity

from .capture_companions import sharing_control_context
from .collection import observation_members, scoped_members
from .related import window_lifecycle
from .window_parts import WindowPart

if TYPE_CHECKING:
    from computer_use.protocol.records import NativeDirectory, SurfaceInfo


def _matches_observed_member(source, directory: NativeDirectory, item: SurfaceInfo, target: Binding) -> bool:
    """Prove an exact member or a native parent-anchored modal view in this catalogue."""
    if directory["session"] != target.session or item["surface"] != target.surface:
        return False
    if WindowIdentity.of(item) == WindowIdentity(target.root_window, target.surface, target.instance):
        return True
    return source.matches_anchored_modal(directory, item, target)


def _attached_feedback_member(instance, plan, directory, permitted, principal):
    if directory["platform"] != "macos" or len(plan.order) != 2 or plan.menu_origin is not None:
        return None
    host, child = plan.order
    if host != plan.related.visual_target or host.window != principal or len(plan.attempted) >= plan.limit:
        return None
    if child in plan.attempted or plan.requested.get(child) != {"tree"}:
        return None
    item = permitted.get(child.window)
    if item is None or item["kind"] != "dialog" or item["modal"] is not False:
        return None
    if item["parentState"] != "known" or item["parent"] != principal:
        return None
    if item.get("node") and directory.get("focusedWindow") != child.window:
        return member_target(instance, item)
    return None


def attached_child(instance, parent, directory, item, principal):
    """Reuse the collected member only if the directory still describes the same request."""
    observation = parent.source
    if observation is None or observation.directory is not directory or observation.attached_tree is None:
        return None
    child = observation.attached_tree
    origin = child.directory
    if child.target != member_target(instance, item):
        return None
    original = next((row for row in origin["surfaces"] if row["window"] == item["window"]), None)
    if original != item or principal != parent.identity.window:
        return None
    if sharing_control_context(original, origin, principal) != sharing_control_context(item, directory, principal):
        return None
    return child


async def read_initial_window(controller, ui, plan, directory, member_view, first, parts, source, retain):
    """Retire only the failed fixed selector; keep the App free to choose its new primary."""
    instance, related, anchor = instance_state(ui), plan.related, plan.anchor
    permitted = scoped_members(ui, related, directory)
    principal, principal_error = plan.principal, plan.selection_error
    selected = controller.reader.select_working_window(
        instance.anchor.application, instance.anchor.name, directory, anchor
    )
    feedback = member_view == "tree" and not plan.capture_access_unavailable and (
        related is not None and related.visual_target is not None
    )
    child = _attached_feedback_member(instance, plan, directory, permitted, principal) if feedback else None
    try:
        observed = (
            first if isinstance(first, AppObservation)
            else await controller.reader.read(
                selected, view=member_view, overview=False, source_directory=directory,
                scope_managed=True, include_menus=related is None or plan.explicit_read,
                feedback_window=window_binding(related.original) if feedback else None,
                feedback_child=child,
            )
        )
    except WindowSelectionRequired as error:
        observed, principal_error = None, error
    except ComputerUseError as error:
        if plan.early_tree is not None:
            # A transition during the optional read is reconciled by the
            # caller. Only the ordinary acquisition can retire a selector.
            raise
        fixed_failure = isinstance(error, (FixedWindowInvalidated, FixedWindowUnconfirmed))
        changed_directory = getattr(error, "directory", None)
        app_reselection = (
            fixed_failure and changed_directory is not None
            and changed_directory["session"] == instance.session
            and changed_directory["application"] == instance.selector
        )
        if related is None and not app_reselection:
            raise
        observed, principal_error = None, error
        if fixed_failure:
            # This exact selector already proved a lifetime or
            # membership change. Preserve that evidence when the
            # accompanying catalogue merely omits the old window.
            retain_fixed_failure(instance, selected, error)
        if changed_directory is not None:
            directory = changed_directory
            adopt(controller, ui, directory)
            permitted = observation_members(ui, related)
        if related is None and app_reselection:
            # This fixed selector was an internal acquisition for
            # an App read, not the public handle's identity. Reuse
            # the newly returned catalogue to observe its current
            # primary; old Window handles retain the failed binding.
            instance.anchor = display_selection(controller, instance, directory)
            if instance.anchor is not None:
                anchor = plan.anchor = instance.anchor.root.root_window
                principal, principal_error = anchor, None
                # pylint: disable-next=protected-access
                ui._context = anchor
    if observed is not None:
        adopt(controller, ui, observed.directory, instance.anchor)
        directory, permitted = observed.directory, observation_members(ui, related)
    plan.update(directory, permitted)
    if observed is not None:
        origin_directory = observed.source_directory
        source_members = []
        if origin_directory["application"] == directory["application"] == observed.selection.application:
            source_members = [
                member for member in origin_directory["surfaces"]
                if _matches_observed_member(source, origin_directory, member, observed.target)
            ]
        item = None
        if len(source_members) == 1:
            original = source_members[0]
            identity = WindowIdentity.of(original)
            current = permitted.get(identity.window)
            if (
                current is not None and WindowIdentity.of(current) == identity
                and _matches_observed_member(source, directory, current, observed.target)
            ):
                item = current
            elif not observed.scope_confirmed and window_lifecycle(identity, directory) in (
                "unknown", "closed",
            ):
                # An omitted or ended exact member can still be
                # shown as history, without granting current scope.
                item = original
        if item is not None:
            part = WindowPart(
                observed.target, observed.tree, observed.image,
                observed.menus, observed.gaps, observed,
                image_directory=observed.source_directory if observed.image is not None else None,
                tree_directory=observed.source_directory if observed.tree is not None else None,
                snapshots_numbered=observed.snapshots_numbered, display_identity=WindowIdentity.of(item),
            )
            parts.append(part)
            plan.captured(item, part)
            current_member = permitted.get(item["window"])
            if current_member is not None and WindowIdentity.of(current_member) == WindowIdentity.of(item):
                retain(part)
            # pylint: disable-next=protected-access
            ui._context = item["window"] if observed.scope_confirmed else None
        else:
            # Exact old objects never acquire a replacement's body.
            principal_error = local_failure(
                "the observed window left the application catalogue during collection",
                "observation_incomplete",
            )
    return directory, permitted, principal, principal_error, observed is not None
