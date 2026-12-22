# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Acquire and reconcile the scheduled windows within the retained operation budget."""

from __future__ import annotations

import time
from contextlib import nullcontext

from computer_use.diagnostics import diagnostic
from computer_use.errors import ComputerUseError
from computer_use.interaction.query.instances.scope import (
    adopt,
    member_target,
    refresh,
)
from computer_use.interaction.read.acquisition.components.support import (
    ObservationGap,
    expired_image_trees,
    retain_expired_image_trees,
)
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.limits import DEFAULT_WINDOW_MAX_NODES
from computer_use.interaction.records import instance_state, window_anchor
from computer_use.native.preview import follow_window_preview
from computer_use.native.queries import (
    OptionalObservationBudgetExceeded,
    optional_observation_budget,
    remaining_observation_budget_ms,
)
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.operations import OperationDeadlineExceeded

from .capture_companions import (
    SHARING_CONTROL_BUDGET_MS,
    SHARING_CONTROL_FIELDS,
    CapturedSharingControl,
    captured_family_parent,
    optional_classification_exhausted,
    unclassified_visual_child,
)
from .close_transition import wait_for_close_transition
from .collection import CollectionPlan, components, scoped_members
from .initial_window import read_initial_window
from .presentations import menus_sampled_with_host
from .window_parts import (
    _OPTIONAL_COMPANION_IMAGE_GAP,
    CollectedWindowScope,
    WindowBatch,
    WindowPart,
    _collection_gap,
    merge_member_capture,
    remember,
)


def raise_unrecoverable_observation_error(controller, session, generation, error):
    """Preserve failures that cannot be isolated to an optional component."""
    if isinstance(error, OperationDeadlineExceeded):
        raise error
    if (
        controller.port.calls.retired or controller.transport.session != session
        or controller.port.connection.session_identity != generation
    ):
        raise error
    if isinstance(error, ComputerUseError):
        local = error.code in (
            "observation_incomplete", "execution_failed", "stale_target", "snapshot_expired",
            "unsupported_operation",
        )
        if error.effect != "none" or error.scope_cleanup == "unknown" or not local:
            raise error


async def probe_capture_status(reader, ui, request, plan, directory, permitted, identity, parts):
    """Classify a capture companion with a narrow, optional AX query."""
    controller = reader.controller
    supports_budget = "nativeOptionalObservationBudgetV1" in controller.transport.capabilities
    item = permitted[identity.window]
    unclassified = supports_budget and request.view == "image" and unclassified_visual_child(item, directory)

    def captured_parent(candidate, *, allow_unclassified=False):
        return captured_family_parent(
            candidate, directory, parts, allow_unclassified=allow_unclassified, allow_focused_sheet=supports_budget,
        )

    parent = captured_parent(item, allow_unclassified=unclassified)
    if parent is None:
        return directory, permitted, None
    session = directory["session"]
    generation = controller.port.connection.session_identity

    def ensure_current_session():
        if (
            controller.port.calls.retired or controller.transport.session != session
            or controller.port.connection.session_identity != generation
        ):
            raise ComputerUseError({
                "code": "connection", "effect": "none", "target": "read",
                "detail": "Native session changed during optional child classification.",
            })

    def defer_image(probe=None):
        current = permitted.get(identity.window)
        if current is None or WindowIdentity.of(current) != identity or identity.window == plan.principal:
            return None
        if captured_parent(current) is None:
            return None
        if probe is None:
            probe = WindowPart(member_target(instance_state(ui), current))
        probe.gaps += (_OPTIONAL_COMPANION_IMAGE_GAP,)
        plan.defer_companion_image(identity, current, directory)
        return probe

    try:
        with optional_observation_budget(SHARING_CONTROL_BUDGET_MS) if supports_budget else nullcontext():
            if request.view == "image" and item.get("node") is None:
                # A visual catalogue may omit AX. Enrichment and the exact
                # child's probe consume one allowance, not two fresh budgets.
                directory = await refresh(controller, ui, accessibility=True)
                tree_cache.republish(directory.get("appChange") if isinstance(directory, dict) else None)
                ensure_current_session()
                permitted = scoped_members(ui, request.related, directory)
                plan.update(directory, permitted)
                item = permitted.get(identity.window)
                if item is None or WindowIdentity.of(item) != identity:
                    return directory, permitted, None
                parent = captured_parent(item) if identity.window != plan.principal else None
            if parent is None or item.get("node") is None or item.get("accessibility") is not True:
                return directory, permitted, None
            remaining_observation_budget_ms()
            probe = await reader.member(
                ui, item, "tree", max_nodes=8, max_depth=2,
                fields=None if request.full else list(SHARING_CONTROL_FIELDS),
            )
    except (ComputerUseError, TimeoutError) as error:
        raise_unrecoverable_observation_error(controller, session, generation, error)
        if isinstance(error, OptionalObservationBudgetExceeded) or (
            isinstance(error, ComputerUseError) and optional_classification_exhausted(error.code, error.detail)
        ):
            return directory, permitted, defer_image()
        return directory, permitted, None
    ensure_current_session()
    matches_window = probe.tree is not None and probe.snapshots_numbered and probe.identity == identity
    if matches_window and probe.target.session == session and probe.target.node == item["node"]:
        signature = probe.tree.capture.sharing_control_signature(probe.target.node)
        if signature is not None:
            probe.capture_status = CapturedSharingControl(parent, *signature)
            plan.fold_capture_status(identity, item, directory)
            return directory, permitted, probe
    same_source = probe.identity == identity and probe.target.session == session and probe.target.node == item["node"]
    if same_source and any(optional_classification_exhausted(gap.code, gap.detail) for gap in probe.gaps):
        return directory, permitted, defer_image(probe)
    return directory, permitted, None


async def collect_window_batch(reader, ui, request, directory, first, source, *, started):
    controller, instance = reader.controller, instance_state(ui)
    view, related = request.view, request.related
    window_family_only = related is not None and related.window_family_only
    permitted = scoped_members(ui, related, directory)
    # A fixed close must not fall through to the App's new display anchor.
    # pylint: disable-next=protected-access
    anchor = related.original.root_window if window_family_only else ui._anchor or (
        instance.anchor.root.root_window if instance.anchor is not None else None
    )
    if related is not None:
        anchor = related.preferred(directory, anchor)
    plan = CollectionPlan(anchor, view, related, strict_window=getattr(ui, "_strict_window", False))
    plan.update(directory, permitted)
    principal, principal_error = plan.principal, plan.selection_error
    if request.explicit_read:
        item = permitted.get(principal) if principal_error is None else None
        follow_window_preview(controller.transport, item["surface"] if item is not None else None)
    parts, collection_gaps = [], []
    pending_hosts = {}

    def retain(part):
        # A later catalogue can still contradict a captured host menu. Defer
        # its bindings until reconciliation, leaving unrelated windows alone.
        if any(menus_sampled_with_host(part)):
            pending_hosts[part.identity] = part
        else:
            pending_hosts.pop(part.identity, None)
            remember(controller, ui, part)

    ui._lookup_scopes, ui._menu_only = (), False
    initial = True
    recheck_pending = False
    reconciled_captures = None
    change_waited = False
    visibility_attempted = False
    visibility_retry = None
    supplemental = None
    settling_started = None
    first_collection_ms = 0
    if related is not None and related.seek_editor and principal_error is None:
        editor = await reader.related_editor(ui, plan, directory, permitted)
        if editor is not None:
            item = permitted[editor.identity.window]
            parts.append(editor)
            plan.captured(item, editor)
            retain(editor)
            initial, recheck_pending, change_waited = False, True, True
    # Only an epoch sampled before this component batch proves which
    # notifications its capture may cover. A later catalogue reconciliation
    # can see an event whose tree/pixels we have not acquired yet.
    change_directory = directory
    layout_baseline = directory
    while True:
        plan.refresh_closed_menu_hosts(directory, parts, permitted)
        plan.reuse_attached_content(parts, permitted)
        work = plan.next()
        if work is None:
            can_wait_for_change = not recheck_pending and not change_waited and related is not None
            has_change_baseline = (
                can_wait_for_change and related.changes is not None and related.changes.baseline is not None
            )
            close_transition = can_wait_for_change and related.close_dispatched
            if close_transition or has_change_baseline and not related.new_windows(directory):
                change_waited = True
                original = None
                for candidate in parts:
                    if (
                        candidate.target.root_window, candidate.target.surface, candidate.target.instance
                    ) == (related.original.root_window, related.original.surface, related.original.instance):
                        original = candidate
                        break
                if close_transition:
                    try:
                        confirmed_directory = await wait_for_close_transition(
                            controller, related, directory, original,
                            collection_ms=int((time.monotonic() - started) * 1000),
                        )
                        if confirmed_directory is not None:
                            adopt(controller, ui, confirmed_directory)
                            directory = confirmed_directory
                            # The close transition moved this read onto a newer generation
                            # than the one the batch started with.
                            tree_cache.republish(directory.get("appChange") if isinstance(directory, dict) else None)
                            permitted = scoped_members(ui, related, directory)
                            plan.update(directory, permitted)
                            continue
                    except Exception as error:  # noqa: BLE001 - keep the already captured close observation
                        diagnostic({"kind": "close_observation_incomplete", "error": type(error).__name__})
                elif related.changes.needs_observation(original):
                    original_item = permitted.get(plan.principal)
                    if not visibility_attempted and source.claim_layout_recovery(
                        controller, related.changes, original, original_item, layout_baseline, directory,
                    ):
                        visibility_attempted, visibility_retry = True, (original, directory)
                        plan.changed(original.identity, frozenset({"tree"}))
                        continue
                    first_wait = settling_started is None
                    if first_wait:
                        settling_started = time.monotonic()
                        first_collection_ms = int((settling_started - started) * 1000)
                    try:
                        changed = await related.changes.wait(
                            controller, change_directory,
                            collection_ms=first_collection_ms, settling_started=settling_started,
                        )
                        if changed:
                            directory = await refresh(controller, ui, accessibility=True)
                            # The change woke a newer generation; collect the re-read member
                            # against it instead of the batch's opening token.
                            tree_cache.republish(directory.get("appChange") if isinstance(directory, dict) else None)
                            permitted = scoped_members(ui, related, directory)
                            plan.update(directory, permitted)
                            if not related.new_windows(directory) and original is not None:
                                identity = WindowIdentity(
                                    original.target.root_window, original.target.surface, original.target.instance
                                )
                                plan.changed(identity, components(view))
                                # A focus or sibling event can wake the first
                                # retry before the selected window publishes.
                                # Both attempts share the original allowance.
                                change_directory = directory
                                change_waited = not first_wait
                            continue
                    except Exception as error:  # noqa: BLE001 - the first capture remains available
                        collection_gaps.append(_collection_gap("changes", error))
            capture_changes = (
                {part.image.target for part in parts if part.image is not None and part.image.scope_changed}
                if related is None and view != "tree" else set()
            )
            capture_recheck = bool(capture_changes) and reconciled_captures is None
            if not recheck_pending and not capture_recheck:
                if reconciled_captures is not None and capture_changes - reconciled_captures:
                    collection_gaps.append(ObservationGap(
                        "directory", "observation_incomplete",
                        "Window scope changed again after its bounded capture refresh.",
                    ))
                break
            # Reconcile once after the currently known component batch,
            # not once for every child toolbar/tree/image. Any new member
            # or newly available AX root becomes concrete missing work.
            recheck_pending = False
            if capture_recheck:
                reconciled_captures = capture_changes
            try:
                directory = await refresh(controller, ui, accessibility=related is not None or view != "image")
                tree_cache.republish(directory.get("appChange") if isinstance(directory, dict) else None)
                permitted = scoped_members(ui, related, directory)
                plan.update(directory, permitted)
            except Exception as error:  # noqa: BLE001 - optional recheck cannot erase captured content
                await source.reconcile_close(controller, related, directory, error)
                collection_gaps.append(_collection_gap("directory", error))
                break
            continue
        identity, member_view, recollecting = work
        key = identity.window
        item = permitted[key]
        selecting_initial_member = initial and principal_error is None and (related is not None)
        if selecting_initial_member and source.selected_member is not None:
            selected = await source.selected_member(reader, ui, related, directory, item, permitted)
            if selected is not None:
                parts.append(selected)
                plan.captured(item, selected)
                retain(selected)
                initial, recheck_pending, change_waited = False, True, True
                continue
        # The App reader can follow another modal from its working root.
        # A scoped close and menu evidence need the scheduled member's own root.
        # A new independent modal selected as its own root needs image-first
        # collection. Its exact AX root can precede a visual catalogue mapping.
        initial_app_root = (
            initial
            and not window_family_only
            and principal_error is None
            and window_anchor(ui) is None
            and identity != plan.menu_origin
            and source.read_app_root(plan, directory, item, anchor, member_view)
        )
        if initial_app_root:
            initial = False
            directory, permitted, principal, principal_error, observed = await read_initial_window(
                controller, ui, plan, directory, member_view, first, parts, source, retain,
            )
            anchor = plan.anchor
            if observed:
                continue
        initial = False
        if key not in permitted or WindowIdentity.of(permitted[key]) != identity:
            continue
        item = permitted[key]
        part = None
        if visibility_retry is not None and visibility_retry[0].identity == identity and recollecting:
            (earlier, triggered_directory), visibility_retry = visibility_retry, None
            unchanged_complete = False
            try:
                part, unchanged_complete = await source.recover_layout(
                    controller, reader.member, ui, item, earlier, related.original.node,
                )
            except Exception as error:  # noqa: BLE001 - keep the already captured tree and dispatch
                collection_gaps.append(_collection_gap("changes", error))
            if part is None:
                change_waited = False
                if unchanged_complete and view == "tree" and directory is triggered_directory:
                    change_directory = source.next_change_baseline(change_directory, triggered_directory, item)
                continue
            if part.local_detail:
                supplemental = part
                diagnostic({"kind": "postwrite_change_window_branch", "window": identity.window,
                            "node": part.target.node})
                recheck_pending = True
                continue
        companion_image = "image" in components(member_view) and key not in (window_anchor(ui), plan.principal)
        if part is None and companion_image and identity != plan.menu_origin:
            directory, permitted, part = await probe_capture_status(
                reader, ui, request, plan, directory, permitted, identity, parts,
            )
            item = permitted.get(key)
            if item is None or WindowIdentity.of(item) != identity:
                continue
        if part is None:
            # Missing AX evidence does not remove this child's own pixel route.
            optional_pixels = (
                companion_image and member_view == "image" and key != plan.principal and identity != plan.menu_origin
                and unclassified_visual_child(item, directory)
                and captured_family_parent(
                    item, directory, parts, allow_unclassified=True, allow_focused_sheet=True,
                ) is not None
            )
            generation = controller.port.connection.session_identity if optional_pixels else None
            try:
                with controller.port.calls.limit(600) if optional_pixels else nullcontext():
                    # A component that was explicitly invalidated (a host whose menu closed,
                    # a window whose scope changed) is collected again on purpose: its retained
                    # batch describes the state before that evidence arrived.
                    capture = tree_cache.forced() if recollecting else nullcontext()
                    with capture:
                        part = await reader.member(
                            ui,
                            item,
                            member_view,
                            max_nodes=DEFAULT_WINDOW_MAX_NODES
                            if not parts or recollecting or identity == plan.menu_origin
                            else 200,
                            component_budget_ms=2000 if related is not None else None,
                            **source.member_options(controller, ui, request, item, member_view, recollecting),
                        )
            except (ComputerUseError, TimeoutError) as error:
                if not optional_pixels:
                    if expired_image_trees(error) is not None:
                        retain_expired_image_trees(error, (part.tree for part in parts if part.tree is not None))
                    raise
                raise_unrecoverable_observation_error(controller, directory["session"], generation, error)
                part = WindowPart(member_target(instance, item), gaps=(_collection_gap("image", error),))
        part = merge_member_capture(
            parts, part, recollecting=recollecting,
            upgraded_tree=identity in plan.tree_upgrades and "tree" in components(member_view),
        )
        plan.captured(item, part)
        retain(part)
        if related is not None:
            # Only automatic related reads follow member transitions.
            recheck_pending = True
    for part in pending_hosts.values():
        if part.identity.window in permitted:
            remember(controller, ui, part)
    scope = CollectedWindowScope(directory, permitted, principal, principal_error)
    return WindowBatch(scope, plan, parts, collection_gaps, supplemental)
