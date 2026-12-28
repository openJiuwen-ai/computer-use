# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Present a captured window batch and commit its actual tree and image delivery."""

from __future__ import annotations

from dataclasses import dataclass, replace

from computer_use.interaction.query.instances.membership import ancestor
from computer_use.interaction.read.accessibility.preparation import (
    SnapshotRenderRequest,
    WindowDisclosureContext,
)
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.acquisition.view_facts import captured_metadata
from computer_use.interaction.read.presentation.content import DisplayText, join, template, tree_heading
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.records import instance_state
from computer_use.session.interfaces import LookupContext, WindowIdentity
from computer_use.session.observation_data import observation_data
from computer_use.session.operations import OperationDeadlineExceeded

from .menus import remember_menu
from .presentations import CLOSED_MENU_GAP, menus_sampled_with_host
from .publication import capture_header, publish, tree_document, window_focus_summary
from .related import window_lifecycle
from .window_parts import WindowPart, _collection_gap, _gap_line, _part_gap_lines


def displayed_members(batch):
    directory, plan, parts = batch.scope.directory, batch.plan, batch.parts
    permitted = batch.scope.members
    # Select the actual document parts once. Header coverage and body delivery
    # must use the same windows, including their original collection objects.
    displayed_parts: list[tuple[str, WindowPart]] = []
    shown: set[WindowIdentity] = set()
    for part in parts:
        identity = part.identity
        current = permitted.get(identity.window)
        key = identity.window if current is not None and WindowIdentity.of(current) == identity else None
        if key is None and part.source is not None and not part.source.scope_confirmed:
            retained = next((
                item for item in part.source.source_directory["surfaces"]
                if WindowIdentity.of(item) == identity
            ), None)
            if (
                retained is not None
                and window_lifecycle(identity, directory) in ("unknown", "closed")
            ):
                key = identity.window
        if key is not None and identity not in shown:
            shown.add(identity)
            displayed_parts.append((key, part))
    displayed_parts.sort(key=lambda entry: entry[0] != plan.principal)
    return displayed_parts


@dataclass
class RenderedWindowTrees:
    """Public document fragments with the exact source trees whose references they contain."""
    lines: list
    trees: list
    by_member: dict
    supplement: tuple
    live_name_windows: frozenset
    empty_tree_heading: int | None


def render_members(controller, ui, request, batch, displayed_parts, pixels, launch, render, presentation_control):
    instance = instance_state(ui)
    related = request.related
    window_family_only = related is not None and related.window_family_only
    directory, plan = batch.scope.directory, batch.plan
    collection_gaps, supplemental = batch.gaps, batch.supplemental
    permitted = batch.scope.members
    current_member = permitted.get(plan.principal)
    current_identity = WindowIdentity.of(current_member) if current_member is not None else None
    current_identities = {WindowIdentity.of(item) for item in directory["surfaces"]}
    included_images = pixels.included_windows
    lines = list(pixels.notes)
    has_current_capture = any(
        (part.tree is not None or part.image is not None)
        and part.identity in current_identities
        for _, part in displayed_parts
    )
    summarized_history = (
        {id(part) for _, part in displayed_parts if part.identity not in current_identities}
        if has_current_capture else set()
    )
    header = capture_header(
        controller, ui, directory, parts=displayed_parts,
        image_windows=included_images,
    )
    lines.insert(0, DisplayText("interface_header", (header,)))
    if launch is not None and "detail" in launch:
        lines.insert(1, template("Launch: {0}", launch["detail"]))
    trees = []
    member_trees = {}
    delivered_supplement = ()
    live_name_windows = frozenset()
    presentation_exhausted = any(not part.snapshots_numbered for _, part in displayed_parts)
    heading_index = len(lines)
    if any(part.tree is not None and CLOSED_MENU_GAP not in part.gaps for _, part in displayed_parts):
        lines.append(tree_heading())
    elif window_family_only and not permitted:
        lines.append("Tree: not expanded; directory only.")
    elif any("tree" in requested for requested in plan.requested.values()):
        lines.append("Tree: unavailable")
    else:
        lines.append("Tree: not requested")
    recovery_prefix = 0
    reported_directory_reasons = set(header.directory_gaps)
    capture_statuses = []
    for key, part in displayed_parts:
        ref = controller.interfaces.windows.reference(
            part.target.session, directory["application"],
            part.identity,
        )
        if len(header.scoped) != 1 or header.scoped[0].native_window != key:
            lines.append(
                DisplayText("member_heading", (next(window for window in header.windows if window.ref == ref),))
            )
        if part.source is not None:
            lines.extend(part.source.context_notes)
        if part.capture_status is not None:
            lines.append(template(
                "Capture status (system sharing indicator, Window {0}): identified by its current "
                "accessibility tree; separate indicator pixels were not collected.", ref,
            ))
        capture_statuses.append((len(lines), key, part))
        lines.append("")
        blockers = [
            other
            for other in permitted.values()
            if other["modal"] is True and other["window"] != key and ancestor(directory, other["window"], key)
        ]
        if blockers:
            lines.append(
                template(
                    "Blocked by: {0}",
                    join(
                        (
                            template("{0}", next(r for r, w in instance.windows.items() if w == item["window"]))
                            for item in blockers
                        ),
                        ", ",
                    ),
                )
            )
        if part.tree is not None and CLOSED_MENU_GAP in part.gaps:
            lines.append(template(
                "Historical AX capture {0}, intervalNs={1}.",
                captured_metadata(part.tree).id, captured_metadata(part.tree).interval_ns,
            ))
        elif part.tree is not None and id(part) in summarized_history:
            lines.append(template(
                "Captured AX source retained: {0}, intervalNs={1}; outside current read scope, tree not expanded.",
                captured_metadata(part.tree).id, captured_metadata(part.tree).interval_ns,
            ))
        elif part.tree is not None and part.snapshots_numbered:
            member = next(window for window in header.windows if window.ref == ref)
            window_context = WindowDisclosureContext(
                ref,
                member.current,
                member.modal,
                tuple(next(r for r, w in instance.windows.items() if w == item["window"]) for item in blockers),
                directory_complete=not directory["stopReasons"],
                scope_confirmed=(
                    captured_metadata(part.tree).session == part.target.session
                    and captured_metadata(part.tree).roots == (part.target.node,)
                ),
            )
            prepared = None
            if not presentation_exhausted:
                try:
                    prepared = render.run(
                        SnapshotRenderRequest(
                            part.tree, compact=True, public_api=True, window_context=window_context,
                            recovery_prefix_units=recovery_prefix,
                        ), presentation_control,
                    )
                except OperationDeadlineExceeded:
                    # Bindings and capture already completed. Keep prepared
                    # siblings and pixels; never full-render an unprepared
                    # snapshot after the original operation deadline.
                    presentation_exhausted = True
            if prepared is None:
                collection_gaps.append(ObservationGap(
                    "presentation", "observation_incomplete",
                    f"Window {ref}: facts were captured but its tree presentation exceeded "
                    "the original operation budget.",
                ))
            else:
                trees.append((part.target, part.tree))
                member_trees[part.identity] = part.tree
                if not member.current and any(menus_sampled_with_host(part)):
                    evidence = instance.evidence.get(part.identity)
                    if evidence is not None:
                        controller.remember_observation(
                            controller.state(ui), part.target, part.tree, historical_window=evidence,
                        )
                        live_name_windows |= {part.identity}
                recovery_prefix = prepared.recovery_units
                same_action_window = (
                    related is not None and part.target.session == related.original.session
                    and part.identity == current_identity == related.original_window
                )
                target_identity = WindowIdentity(
                    part.target.root_window, part.target.surface, part.target.instance
                )
                exact_scope = window_context.scope_confirmed and part.identity == current_identity == target_identity
                accepts_focus = related is None or same_action_window
                if exact_scope and accepts_focus and directory.get("focusedWindow") == key:
                    focus = window_focus_summary(part.target, prepared, ref)
                    if focus is not None:
                        lines.append(focus)
                lines.append(tree_document(controller, part.target, part.tree, prepared=prepared))
                supplemental_window = (
                    supplemental is not None and supplemental.identity == part.identity == current_identity
                )
                current_root = current_member["node"] if current_member is not None else None
                if supplemental_window:
                    # An observed branch defeats the first tree's name authority even if the
                    # root is no longer confirmed and the branch cannot be presented.
                    live_name_windows |= {part.identity}
                if supplemental_window and current_root is not None and current_root == part.target.node:
                    try:
                        branch = render.run(
                            SnapshotRenderRequest(supplemental.tree, compact=True, public_api=True),
                            presentation_control,
                        )
                    except OperationDeadlineExceeded as error:
                        collection_gaps.append(_collection_gap("presentation", error))
                    else:
                        branch_tree = (supplemental.target, supplemental.tree)
                        lines.append(template(
                            "Additional AX content captured after the window tree (intervalNs={0}).",
                            captured_metadata(supplemental.tree).interval_ns,
                        ))
                        lines.append(tree_document(controller, *branch_tree, prepared=branch))
                        controller.remember_observation(
                            controller.state(instance.owners[key]), *branch_tree,
                        )
                        for element_ref in supplemental.tree.refs:
                            instance.refs[element_ref]["window_identity"] = part.identity
                        trees.append(branch_tree)
                        delivered_supplement = (branch_tree,)
        if part.menus is not None and part.snapshots_numbered:
            lines.append("Application menu:")
            # A retained capture may outlive its catalogue entry or window slot.
            owners, menu_trees = remember_menu(controller, ui, part.menus, part.identity)
            ui._lookup_scopes += owners
            for target, tree in menu_trees:
                prepared = None
                if not presentation_exhausted:
                    try:
                        prepared = render.run(
                            SnapshotRenderRequest(tree, compact=True, public_api=True), presentation_control
                        )
                    except OperationDeadlineExceeded:
                        presentation_exhausted = True
                if prepared is not None:
                    trees.append((target, tree))
                    lines.append(tree_document(controller, target, tree, prepared=prepared))
                else:
                    collection_gaps.append(ObservationGap(
                        "presentation", "observation_incomplete",
                        f"Window {ref}: its captured menu tree was not prepared within the original budget.",
                    ))
        lines.extend(_part_gap_lines(part, directory, reported_directory_reasons, window_ref=ref))
        if part.image is not None:
            from computer_use.protocol.captures import capture_metadata

            lines += [
                template("Image note: {0}", note)
                for note in capture_metadata(part.image.image).get("stopReasons", ())
            ]
    # Reused content is available through its host, not a failed capture.
    # Decide after presentation so an exhausted host render cannot claim
    # that the model received the reused menu's tree.
    for index, key, part in capture_statuses:
        identity = part.identity
        requested = plan.requested.get(identity, ())
        reused_tree, reused_image = plan.reused_content.get(identity), plan.reused_images.get(identity)
        ax_status = (
            "collected" if part.tree is not None else "included in host tree"
            if reused_tree is not None and WindowIdentity.of(reused_tree) in member_trees
            else "unavailable" if "tree" in requested else "not requested"
        )
        image_status = (
            "collected" if key in included_images else "included in host image"
            if reused_image is not None and reused_image["window"] in included_images
            else "unavailable" if "image" in requested else "not requested"
        )
        lines[index] = f"AX: {ax_status}; Image: {image_status}."
    if presentation_exhausted:
        lines[heading_index] = tree_heading(
            "presentation budget exhausted; unprepared captured facts not expanded", partial=True
        )
        prepared_windows = {identity.window for identity in member_trees}
        header = replace(header, windows=tuple(
            replace(member, expanded=member.expanded and (
                member.native_window in prepared_windows or member.native_window in included_images
            )) for member in header.windows
        ))
        headings = {member.ref: member for member in header.windows}
        lines[0] = DisplayText("interface_header", (header,))
        lines = [
            DisplayText("member_heading", (headings[line.values[0].ref],))
            if isinstance(line, DisplayText) and line.kind == "member_heading" else line
            for line in lines
        ]
    return RenderedWindowTrees(
        lines, trees, member_trees, delivered_supplement, live_name_windows,
        heading_index if not trees and not presentation_exhausted else None,
    )


def deliver_windows(controller, ui, request, batch, displayed_parts, pixels, document, application, notes):
    """Commit precisely the prepared text, source bindings, pixels and coverage; never query a provider."""
    instance, related, view = instance_state(ui), request.related, request.view
    directory, plan, parts = batch.scope.directory, batch.plan, batch.parts
    permitted = batch.scope.members
    current_identities = {WindowIdentity.of(item) for item in directory["surfaces"]}
    collection_gaps = batch.gaps
    included_images = pixels.included_windows
    lines, trees, member_trees = document.lines, document.trees, document.by_member
    content, content_gap = application
    content_owner = None
    if content is not None:
        target, tree, app_document, content_owner = content
        if document.empty_tree_heading is not None:
            lines[document.empty_tree_heading] = tree_heading()
        trees.append((target, tree))
        lines.extend(("Application content", app_document))
    if content_gap is not None:
        collection_gaps.append(content_gap)
    try:
        coverage = plan.coverage(directory, parts, included_images, included_trees=member_trees)
    except Exception as error:  # noqa: BLE001 - accounting cannot veto already acquired content or the action
        coverage = ()
        collection_gaps.append(_collection_gap("coverage", error))
    for record in coverage:
        if record["missing"]:
            ref = next((ref for ref, key in instance.windows.items() if key == record["window"]), record["window"])
            collection_gaps.append(
                ObservationGap(
                    "window",
                    "observation_incomplete",
                    f"Window {ref}: {', '.join(record['missing'])} content was not included in this observation.",
                )
            )
    lines += [_gap_line(gap) for gap in collection_gaps]
    lines += notes
    lines.extend(batch.notices)
    from .presentations import collect_presentations, presentation_notices

    presentations = collect_presentations(instance.content_presentations, directory, parts)
    instance.content_presentations = {item["id"]: item for item in presentations}
    lines.extend(presentation_notices(presentations, instance.windows))
    # pylint: disable-next=protected-access
    scope = directory["application"] + (":app" if ui._anchor is None else ":window:" + ui._anchor) + ":" + view
    if any(part.local_detail for _, part in displayed_parts):
        scope += ":selection"
    elif plan.focused_editor is not None and plan.focused_editor[0] not in member_trees:
        scope += ":editor"
    transient_window = None
    if related is not None and len(displayed_parts) == 1:
        identity = displayed_parts[0][1].identity
        displayed_current_member = identity in current_identities and (
            identity in member_trees or identity.window in included_images
        )
        if displayed_current_member and identity.window in related.new_windows(directory) and all(
            (target.root_window, target.surface, target.instance)
            == (identity.window, identity.surface, identity.instance) for target, _ in trees
        ):
            ref = controller.interfaces.windows.reference(directory["session"], directory["application"], identity)
            if ref is not None:
                transient_window = (identity, ref)
    # Member gaps describe the parts in the published document. A window
    # omitted during final reconciliation can still have an earlier attempt.
    gaps = tuple(gap for _, part in displayed_parts for gap in part.gaps) + tuple(collection_gaps)
    observation = publish(
        controller,
        ui,
        DisplayDocument.join(lines),
        pixels.screenshot,
        trees=tuple(trees),
        captured_trees=tuple((part.target, part.tree) for part in parts if part.tree is not None) + document.supplement,
        full=request.full,
        scope=scope,
        directory=directory,
        preparation=request.preparation,
        content_available=bool(trees) or pixels.screenshot is not None,
        gaps=gaps,
        window_coverage=coverage,
        presentations=presentations,
        member_trees=member_trees,
        live_name_windows=document.live_name_windows,
        lookup_context=LookupContext(None) if pixels.desktop and not trees else None,
        context_owner=related.context_owner if related is not None else None,
        content_owner=content_owner,
        partial=bool(
            batch.scope.principal_error and (related is None or not related.window_family_only or permitted)
            or directory["stopReasons"]
            or gaps
        ),
        on_observation=request.on_observation,
        transient_window=transient_window,
    )
    if batch.notice_image is not None and (data := observation_data(observation)) is not None:
        data["notice_image"] = batch.notice_image
    return observation
