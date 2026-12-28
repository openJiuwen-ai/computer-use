# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Acquire and reconcile the scheduled windows within the retained operation budget."""

from __future__ import annotations

import time
from contextlib import nullcontext
from dataclasses import replace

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
    require_observation_session,
    retain_expired_image_trees,
)
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.limits import DEFAULT_WINDOW_MAX_NODES
from computer_use.interaction.records import instance_state, window_anchor
from computer_use.native.preview import follow_window_preview
from computer_use.native.queries import (
    OptionalObservationBudgetExceeded,
    optional_observation_budget,
    reading_foreground_tree,
    remaining_observation_budget_ms,
    write_result_observation,
)
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observed_lookup import scope_key
from computer_use.session.operations import OperationDeadlineExceeded

from .capture_companions import (
    SHARING_CONTROL_BUDGET_MS,
    SHARING_CONTROL_FIELDS,
    CapturedSharingControl,
    captured_family_parent,
    optional_classification_exhausted,
    sharing_control_context,
    unclassified_visual_child,
)
from .close_transition import wait_for_close_transition
from .collection import CollectionPlan, components, scoped_members
from .initial_window import attached_child, read_initial_window
from .notices import collect_notices, pending_image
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

# Related image reads keep a short cap so pixels and directory reconciliation still fit.
RELATED_COMPONENT_BUDGET_MS = 2000


def related_component_budget(related, *, explicit_read, view):
    """Choose the hard cap for one related member read.

    A related tree uses the enclosing post-write budget. The driver already
    returns a partial tree when its collection slice ends; a 2000ms hard cap
    discards that tree and the caller pays for another full read.
    """
    if related is None or explicit_read or view == "tree":
        return None
    return RELATED_COMPONENT_BUDGET_MS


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
            # A delivered companion needs name evidence as well as the actions
            # and absence evidence that distinguish a system indicator.
            fields = None if request.full else list(SHARING_CONTROL_FIELDS)
            if reading_foreground_tree.get():
                fields = list(SHARING_CONTROL_FIELDS)
                if request.view == "both":
                    fields.append("AXIdentifier")
            probe = await reader.member(ui, item, "tree", max_nodes=8, max_depth=2, fields=fields)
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
    if same_source and reading_foreground_tree.get():
        # A new sharing window can precede its button without a second AX
        # notification. Keep the child's pixels now and probe again next read.
        tree_cache.discard(probe.target.instance, session=session, surface=probe.target.surface)
    if same_source and any(optional_classification_exhausted(gap.code, gap.detail) for gap in probe.gaps):
        return directory, permitted, defer_image(probe)
    return directory, permitted, None


def previous_indicators(instance, request, directory, permitted):
    """Prioritize feedback on the target over a previously delivered sharing button.

    Keep the sibling in the catalogue. No old facts are returned as current,
    and an explicit read still probes it before omitting any requested pixels.
    """
    related = request.related
    if not reading_foreground_tree.get() or request.explicit_read or request.view != "tree":
        return {}
    if related is None or related.menu_origin is not None or directory.get("platform") != "macos":
        return {}
    if directory.get("focusedWindow") != related.original.root_window:
        return {}
    prior = getattr(instance, "lookup_observations", {})
    hints = {}
    for item in permitted.values():
        if item["kind"] != "dialog" or item["modal"] is not False or item["parentState"] != "known":
            continue
        if item["parent"] != related.original.root_window or item["surface"] == related.original.surface:
            continue
        if not item.get("node") or item.get("accessibility") is not True:
            continue
        identity = WindowIdentity.of(item)
        observed = prior.get(scope_key(member_target(instance, item)))
        if identity not in related.known_windows or observed is None or observed.facts is None:
            continue
        if observed.facts.capture.sharing_control_signature(item["node"]) is not None:
            hints[identity] = sharing_control_context(item, directory, related.original.root_window)
    return hints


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
    if related is not None and not request.explicit_window:
        anchor = related.preferred(directory, anchor)
    plan = CollectionPlan(
        anchor, view, related, strict_window=getattr(ui, "_strict_window", False),
        explicit_window=request.explicit_window, explicit_read=request.explicit_read,
        previous_indicators=previous_indicators(instance, request, directory, permitted),
    )
    plan.update(directory, permitted)
    principal, principal_error = plan.principal, plan.selection_error
    if request.explicit_read or related is None:
        item = permitted.get(principal) if principal_error is None else None
        follow_window_preview(controller.transport, item["surface"] if item is not None else None)
    parts, collection_gaps = [], []
    pending_hosts = {}
    read_generation = controller.port.connection.session_identity

    def retain(part):
        require_observation_session(controller.port, part.target.session, read_generation)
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
    visual_supplements = set()
    checked_roots = False
    reconciled_captures = None
    change_waited = False
    visibility_attempted = False
    visibility_retry = None
    supplemental = None
    settling_started = None
    first_collection_ms = 0
    response = getattr(getattr(related, "changes", None), "response", None)
    # A speculative directory can itself span the end of the interval.
    # Always reconcile it even when there is no remaining time to sleep.
    check_response = response is not None and response.wait and (
        response.collecting_early() or "responseRevision" in directory
    )
    seek_editor = not request.explicit_read and related is not None and related.seek_editor
    if seek_editor and principal_error is None:
        editor = await reader.related_editor(ui, plan, directory, permitted)
        if editor is not None:
            item = permitted[editor.identity.window]
            parts.append(editor)
            plan.captured(item, editor)
            retain(editor)
            if plan.focused_editor is not None:
                initial, recheck_pending, change_waited = False, True, True
    # Only an epoch sampled before this component batch proves which
    # notifications its capture may cover. A later catalogue reconciliation
    # can see an event whose tree/pixels we have not acquired yet.
    change_directory = directory
    layout_baseline = directory
    notices = await collect_notices(controller, instance, directory, request, plan)
    while True:
        plan.refresh_closed_menu_hosts(directory, parts, permitted)
        plan.reuse_attached_content(directory, parts, permitted)
        # A timed-out worker can invalidate the pending siblings' AX
        # references together. Bring one directory recheck forward before
        # spending the rest of this call on the old references.
        check_roots = recheck_pending and source.replaceable_tree_roots and not checked_roots and any(
            part.tree is None and part.target.node is not None
            and any(gap.component == "tree" for gap in part.gaps) for part in parts
        )
        start_tree = not check_response or (
            plan.principal == related.original.root_window and related.changes.can_start_tree(change_directory)
            and not related.new_surfaces(change_directory)
        )
        work = plan.next(trees_only=check_response) if start_tree and not check_roots else None
        if work is None:
            # The first content capture can already show the response while
            # the app is still presenting its dialog. Reconcile at the end of
            # the original interval even without a second AX notification.
            finish_response = check_response
            if finish_response:
                check_response = False
                await related.changes.settle_response(controller)
                if not parts and plan.early_tree is not None:
                    # A failed speculative capture used none of the ordinary
                    # principal's attempts. Start from the late catalogue.
                    initial = True
                    plan.attempted.pop(plan.early_tree, None)
                    plan.attempted_tree_roots.pop(plan.early_tree, None)
                    plan.early_tree = None
                recheck_pending, change_waited = True, True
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
                            controller, related, directory, original, initial_directory=initial,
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
                            # A projected sheet can share its parent's AX binding.
                            # Recheck the original native window only while it lives.
                            identity = WindowIdentity(
                                related.original.root_window, related.original.surface, related.original.instance,
                            )
                            if original is not None and identity in plan.order and not related.new_windows(directory):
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
                if (request.explicit_read or related is None) and view != "tree" else set()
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
            checked_roots = checked_roots or check_roots
            if capture_recheck:
                reconciled_captures = capture_changes
            try:
                directory = await refresh(
                    controller, ui, accessibility=related is not None or view != "image" or bool(visual_supplements),
                    **({"response_window": plan.early_tree.window} if finish_response and plan.early_tree else {}),
                )
                tree_cache.republish(directory.get("appChange") if isinstance(directory, dict) else None)
                permitted = scoped_members(ui, related, directory)
                if finish_response and not parts and not request.explicit_window:
                    plan.anchor = anchor = related.preferred(directory, anchor)
                plan.update(directory, permitted)
                # An incomplete image stays published. Only add a missing
                # local tree for the same live member on this directory pass.
                for supplement in visual_supplements:
                    if supplement in plan.order and plan.tree_roots.get(supplement) is not None:
                        plan.requested[supplement] |= {"tree"}
                visual_supplements.clear()
                if finish_response and not parts:
                    principal, principal_error = plan.principal, plan.selection_error
                for part in parts:
                    part.recheck_image_after_timeout(directory)
                if finish_response and plan.early_tree in plan.order:
                    for part in parts:
                        if part.identity == plan.early_tree:
                            if related.changes.needs_response_tree(part, change_directory, directory):
                                plan.changed(part.identity, frozenset({"tree"}))
                            break
            except Exception as error:  # noqa: BLE001 - optional recheck cannot erase captured content
                await source.reconcile_close(controller, related, directory, error)
                collection_gaps.append(_collection_gap("directory", error))
                if finish_response:
                    # No proof of stability. Use only the original live
                    # binding and keep any outstanding pixels.
                    raise_unrecoverable_observation_error(controller, directory["session"], read_generation, error)
                    if plan.early_tree in plan.order:
                        plan.changed(plan.early_tree, components(view))
                    continue
                if check_roots:
                    continue
                break
            continue
        identity, member_view, recollecting = work
        key = identity.window
        item = permitted[key]
        selecting_initial_member = (
            initial and principal_error is None and related is not None and not request.explicit_read
        )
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
            try:
                directory, permitted, principal, principal_error, observed = await read_initial_window(
                    controller, ui, plan, directory, member_view, first, parts, source, retain,
                )
            except (ComputerUseError, TimeoutError) as error:
                if not check_response:
                    raise
                raise_unrecoverable_observation_error(controller, directory["session"], read_generation, error)
                continue
            anchor = plan.anchor
            if observed or check_response:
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
        attached_tree = None
        needs_tree = part is None and related is not None and member_view == "tree"
        if needs_tree and not recollecting and len(parts) == 1:
            attached_tree = attached_child(instance, parts[0], directory, item, plan.principal)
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
            automatic = plan.automatic_only(directory, item)
            member_request = replace(
                request, explicit_window=False, explicit_read=False, full=False, view=member_view,
            ) if automatic else request
            replacing_early = recollecting and identity == plan.early_tree and "tree" in components(member_view)
            generation = read_generation if replacing_early else controller.port.connection.session_identity
            try:
                with (
                    controller.port.calls.limit(600) if optional_pixels else nullcontext(),
                    write_result_observation() if automatic else nullcontext(),
                ):
                    # A component that was explicitly invalidated (a host whose menu closed,
                    # a window whose scope changed) is collected again on purpose: its retained
                    # batch describes the state before that evidence arrived.
                    capture = tree_cache.forced() if recollecting else nullcontext()
                    component_budget = related_component_budget(
                        related, explicit_read=member_request.explicit_read, view=member_view,
                    )
                    with capture:
                        part = await reader.member(
                            ui,
                            item,
                            member_view,
                            max_nodes=DEFAULT_WINDOW_MAX_NODES
                            if not parts or recollecting or identity == plan.menu_origin
                            else 200,
                            component_budget_ms=component_budget,
                            **({"attached_tree": attached_tree} if attached_tree is not None else {}),
                            **source.member_options(controller, ui, member_request, item, member_view, recollecting),
                        )
            except (ComputerUseError, TimeoutError) as error:
                if check_response:
                    raise_unrecoverable_observation_error(controller, directory["session"], read_generation, error)
                    continue
                if not (optional_pixels or automatic or replacing_early):
                    if expired_image_trees(error) is not None:
                        retain_expired_image_trees(error, (part.tree for part in parts if part.tree is not None))
                    raise
                raise_unrecoverable_observation_error(controller, directory["session"], generation, error)
                part = WindowPart(member_target(instance, item), gaps=(_collection_gap(member_view, error),))
        part = merge_member_capture(
            parts, part, recollecting=recollecting,
            upgraded_tree=identity in plan.tree_upgrades and "tree" in components(member_view),
        )
        plan.captured(item, part)
        retain(part)
        image_only = member_view == "image" and "tree" not in plan.requested[identity] and not part.capture_status
        if (
            image_only and identity not in plan.deferred_images
            and source.supplement_visual_result(part.image, item)
        ):
            visual_supplements.add(identity)
            recheck_pending = True
        if related is not None and (
            attached_tree is None or attached_tree.directory["observed"]["id"] == directory["observed"]["id"]
        ):
            # A timed-out or repeated catalogue may retain facts. It cannot
            # stand in for the post-acquisition recheck.
            recheck_pending = True
    for part in pending_hosts.values():
        if part.identity.window in permitted:
            remember(controller, ui, part)
    scope = CollectedWindowScope(directory, permitted, principal, principal_error)
    if directory is not layout_baseline:
        notices = await collect_notices(controller, instance, directory, request, plan)
    return WindowBatch(
        scope, plan, parts, collection_gaps, supplemental, notices=notices,
        notice_image=pending_image() if notices else None,
    )
