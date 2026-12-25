# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Recover narrow AX selection and newly published branches in the original window."""

from dataclasses import replace

from computer_use.diagnostics import diagnostic, local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.query.instances.membership import ancestor
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.acquisition.content import (
    has_content_progress,
    prefer_earlier_budget_capture,
    same_content_scope,
)
from computer_use.interaction.read.acquisition.images.fixed import FixedWindowImagePipeline
from computer_use.interaction.read.acquisition.view_facts import captured_metadata, captured_node, field
from computer_use.interaction.read.limits import DEFAULT_WINDOW_MAX_NODES
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.records import instance_state, window_anchor
from computer_use.native.queries import reading_foreground_tree
from computer_use.native.query.directory import select_surface
from computer_use.native.scopes import FixedWindowInvalidated, window_binding
from computer_use.protocol.directory import app_change_epoch
from computer_use.session.events import observation_completed, register_observation_delivery
from computer_use.session.images import image_delivered
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.operations import current_operation_budget
from computer_use.session.surface_content import transient_content

from .preparation import PreparedWindowSource
from .publication import publish
from .related import original_lifecycle
from .window_parts import _SELECTED_ITEM_GAP, _gap_line


def matches_anchored_modal(directory, item, target):
    """AX can anchor a modal capture in its verified parent window."""
    if target.root_window is None or target.root_window == item["window"]:
        return False
    if item["modal"] is not True or not ancestor(directory, item["window"], target.root_window):
        return False
    try:
        selected = select_surface(directory, target.root_window)
    except ComputerUseError:
        return False
    return window_binding(selected) == window_binding(target)


def claim_layout_recovery(controller, changes, original, member, baseline, directory):
    if "nativeWindowReadVisibility" not in controller.transport.capabilities:
        return False
    # The next notification token may advance before AX publishes its tree.
    if original is None or member is None or member["nativeWindow"] is not True:
        return False
    if original.identity != WindowIdentity.of(member) or not changes.has_late_window_layout(
        original, member, baseline, directory
    ):
        return False
    diagnostic(
        {
            "kind": "postwrite_change_window_layout",
            "window": original.identity.window,
            "token": member["windowLayoutToken"],
        }
    )
    return True


async def capture_selected_item(member, ui, item, target):
    """Prove the exact selected control using the existing node collector."""
    # pylint: disable-next=protected-access
    original = WindowIdentity(target.root_window, target.surface, target.instance)
    if instance_state(ui).session != target.session or WindowIdentity.of(item) != original:
        return None
    part = await member(
        ui, item, "tree", max_nodes=4, max_depth=1, component_budget_ms=500,
        fields=[
            "AXRole", "AXTitle", "AXDescription", "AXIdentifier", "AXValue", "AXURL",
            "AXSelected", "AXExpanded", "AXDisclosing",
        ],
        detail=target,
    )
    if part.tree is None or not part.snapshots_numbered or captured_metadata(part.tree).roots != (target.node,):
        return None
    if not part.tree.capture.selected_item_only(target.node):
        return None
    part.gaps += (_SELECTED_ITEM_GAP,)
    return part


async def _supplement_late_layout(controller, member, ui, item, earlier, clicked, prepared):
    """Capture one positively proved new branch without replacing the earlier window tree."""
    baseline = earlier.tree.capture
    ancestor_of = getattr(baseline, "recovery_parent", None)
    parent = ancestor_of(clicked) if clicked is not None and ancestor_of is not None else None
    if parent is None:
        return None
    probe = prepared.bounded(120)
    try:
        # This witness uses roles plus the native collector's standard parent and child relations.
        witness = await controller.reader.reader.collect(
            probe, node=parent, fields=["AXRole"], max_nodes=17, max_depth=1,
            strict_window=getattr(ui, "_strict_window", False),
        )
        if captured_metadata(witness).roots != (parent,):
            return None
        added = baseline.added_recovery_child(witness.capture, parent)
        if added is None:
            return None
        target = replace(earlier.target, node=added)
        # The returned topology has already qualified this branch. Limit
        # its read against the same visibility lease, not the spent probe.
        branch = await member(
            ui, item, "tree", max_nodes=48, max_depth=4, detail=target, read=prepared.bounded(120),
        )
    except (ComputerUseError, TimeoutError):
        return None
    if branch.tree is None or branch.target != target:
        return None
    if not branch.snapshots_numbered or branch.gaps:
        return None
    tree = branch.tree
    overlap = set(tree.source_tokens).intersection(earlier.tree.source_tokens)
    if captured_metadata(tree).roots != (added,) or not tree.capture.has_recovery_parent(added, parent):
        return None
    if not tree.capture.complete_content(added) or any((tree.capture.contains_observed(token) for token in overlap)):
        return None
    role = field(captured_node(tree, added, "role"), "role")
    if role in (None, "group", "unknown") and not any(
        token != added and tree.capture.contains_observed(token) for token in tree.source_tokens
    ):
        return None
    return branch


async def recover_window_visibility(controller, member, ui, item, earlier, clicked):
    """Return a refresh or whether a complete original tree was reread unchanged."""
    timeout_ms = 1000
    budget = current_operation_budget()
    available = budget.available_ms() if budget is not None else None
    if available is not None:
        timeout_ms = min(timeout_ms, available)
        if timeout_ms < 1:
            return None, False
    target = window_binding(earlier.target)
    async with controller.port.calls.open(target, timeout_ms, window_visibility=True) as prepared:
        if prepared.window_visibility_prepared is not True:
            return None, False
        supplement = await _supplement_late_layout(controller, member, ui, item, earlier, clicked, prepared)
        if supplement is not None:
            return supplement, False
        newer = await member(ui, item, "tree", max_nodes=DEFAULT_WINDOW_MAX_NODES, read=prepared)
        if (
            window_binding(newer.target) != target or not newer.snapshots_numbered
            or prefer_earlier_budget_capture(earlier.tree, newer.tree)
        ):
            return None, False
        if has_content_progress(earlier.tree, newer.tree):
            return newer, False
        unchanged_complete = (
            newer.tree is not None and newer.target == earlier.target and newer.target.node is not None
            and not newer.local_detail and not newer.gaps and same_content_scope(earlier.tree, newer.tree)
            and not newer.tree.capture.collection_issues()
            and newer.tree.capture.complete_content(newer.target.node)
        )
        return None, unchanged_complete


async def capture_omitted(controller, ui, error, view, full, on_observation):
    """Recover pixels for an exact explicit reference, without granting directory membership."""
    directory, target = error.directory, error.binding
    fixed = getattr(ui, "_window_identity", None)
    if fixed != target or directory is None:
        return None
    if directory["session"] != target.session or controller.transport.session != target.session:
        return None
    identity = WindowIdentity(target.root_window, target.surface, target.instance)
    ref = controller.interfaces.windows.reference(target.session, directory["application"], identity)
    if ref is None:
        return None
    attempt = await FixedWindowImagePipeline(
        controller.port, controller.reader.images, confirm_retained_window=True,
    ).arun(target)
    image = attempt.image
    if image is None:
        if attempt.gap is not None:
            error.detail += f" The fixed window's image is unavailable: {attempt.gap.detail}"
        return None
    if window_binding(image.target) != target:
        return None
    from computer_use.interaction.read.acquisition.images.composite.pipeline import InterfaceImagePipeline

    entry = controller.interfaces.windows.resolve(ref, target.session, application=directory["application"])
    item = next(item for item in entry.directory["surfaces"] if WindowIdentity.of(item) == identity)
    images = InterfaceImagePipeline(controller)
    # Exact native capture confirms the image's binding. The retained row
    # supplies its original relation for comparison, not current membership.
    canvas = images.single(identity, image, {identity.window: item})
    summary = images.metadata(canvas, ((identity, image),), (identity,), "single", {identity: ref}, {identity: True})
    images.register(ui, canvas, image.target, summary, historical=(), has_confirmed_pixels=True, retained_ref=ref)

    def observe(observation):
        if not controller.adapters.image_delivery_required():
            register_observation_delivery(observation["state"], lambda: image_delivered(image.image))
        (on_observation or observation_completed)(observation)

    gaps = [ObservationGap("directory", error.code, error.detail)]
    if view == "both":
        gaps.append(ObservationGap("tree", error.code, "The fixed window has no current accessibility tree."))
    lines = [_gap_line(gap) for gap in gaps]
    lines.append(DisplayText("image_header", (summary,)))
    # No tree context or current membership is granted by this read.
    return publish(
        controller, None, DisplayDocument.join(lines), image.image, full=full,
        scope=f"{directory['application']}:window:{identity.window}:{view}", directory=directory,
        partial=True, gaps=tuple(gaps), on_observation=observe,
    )


async def reconcile_close(controller, related, directory, error):
    """Resolve a stale close-family catalogue without reviving its current choices."""
    if related is None or not related.window_family_only or directory is None:
        return
    if not isinstance(error, ComputerUseError):
        return
    if error.code != "stale_target" or isinstance(error, FixedWindowInvalidated):
        return
    session, application = related.original.session, related.window_family_application
    if (directory["session"], directory["application"]) != (session, application):
        return
    if controller.transport.session != session:
        return
    if original_lifecycle(related.original, directory, related.original_window) == "closed":
        raise FixedWindowInvalidated(
            related.original, "The original window ended, and its current directory is unavailable."
        )
    windows = controller.interfaces.windows
    if not windows.application_ended(session, application):
        try:
            # This metadata lookup shares the enclosing write-observation
            # deadline and never binds or launches a replacement instance.
            applications = await controller.reader.directory.applications(include_ended=True)
        except (ComputerUseError, TimeoutError):
            applications = None
        if applications is not None and applications["session"] == session and application in applications.get(
            "endedApplications", ()
        ):
            windows.retire_applications(session, (application,))
    if windows.application_ended(session, application):
        raise FixedWindowInvalidated(related.original, "The original application instance exited.")
    raise local_failure(
        "The original application directory is unavailable. The window lifetime is unconfirmed.",
        "observation_incomplete",
    )


class MacWindowSource(PreparedWindowSource):
    foreground_read_warning = "macOS reads stay in the background. Use app.reopen() if the running app needs a window."
    capture_omitted = staticmethod(capture_omitted)
    reconcile_close = staticmethod(reconcile_close)

    matches_anchored_modal = staticmethod(matches_anchored_modal)
    claim_layout_recovery = staticmethod(claim_layout_recovery)
    recover_layout = staticmethod(recover_window_visibility)

    @staticmethod
    def next_change_baseline(sampled_directory, triggered_directory, item):
        sampled = sampled_directory.get("appChange")
        triggered = triggered_directory.get("appChange")
        prior_epoch = app_change_epoch(sampled, field(sampled, "token"))
        current_epoch = app_change_epoch(triggered, field(triggered, "token"))
        layout_epoch = app_change_epoch(triggered, item.get("windowLayoutToken"))
        if prior_epoch is not None and prior_epoch + 1 == layout_epoch == current_epoch:
            return triggered_directory
        return sampled_directory

    @staticmethod
    async def selected_member(reader, ui, related, directory, item, permitted):
        if reading_foreground_tree.get():
            # The window sample already contains selection. A separate selected-item
            # probe can replace the entire feedback tree with four elements.
            return None
        key, identity = item["window"], WindowIdentity.of(item)
        has_initial_selection = related is not None and related.selection_target is not None
        original_selected_member = (
            has_initial_selection and identity == related.original_window
        )
        same_selection_scope = (
            original_selected_member and not related.new_windows(directory)
            and directory.get("focusedWindow") in (None, key)
        )
        if same_selection_scope and not any(
            other["window"] != key and (other["modal"] is True or transient_content(other))
            for other in permitted.values()
        ):
            return await capture_selected_item(reader.member, ui, item, related.selection_target)
        return None

    @staticmethod
    def member_options(controller, ui, request, item, member_view, recollecting):
        if not request.explicit_read or not item["nativeWindow"]:
            return {}
        return {
            "settle_result_rows": (
                request.explicit_window
                and request.full
                and request.preparation is None
                and not recollecting
                and WindowIdentity.of(item) == ui.identity
                and member_view in ("tree", "both")
                and item["node"] is not None
            ),
            "window_visibility": (
                window_anchor(ui) == item["window"]
                # A covered document may initially publish only its host. The
                # driver checks the exact window and an existing grant. A tree
                # request still delivers no image or visual references.
                and (
                    member_view in ("both", "image")
                    or (
                        member_view == "tree" and request.explicit_window
                        and item["node"] is not None and not recollecting
                    )
                )
                and "nativeWindowReadVisibility" in controller.port.connection.capabilities
            ),
        }

    @staticmethod
    def read_app_root(plan, directory, item, anchor, view):
        # A new independent modal can publish its AX root before visual mapping. Read its
        # two components as an exact member first, bypassing the app reader's modal following.
        related = plan.related
        # The foreground viewport needs only the current main window. The
        # full app root also walks the menu bar and repeats window discovery.
        # Leave explicit menus and modal/focus transitions with the app reader.
        if (
            reading_foreground_tree.get() and related is None and plan.explicit_read
            and plan.menu_origin is None and item["window"] == plan.principal == directory.get("focusedWindow")
            and item["node"] is not None and item["nativeWindow"] and item["kind"] == "window"
            and not any(member["modal"] is True for member in directory["surfaces"])
        ):
            return False
        # The foreground write already selected this exact, still focused window.
        # Collect it with its companions and reconcile once at the end of the
        # batch. Keep the app reader for a new focus, modal or stale root.
        if (
            reading_foreground_tree.get() and related is not None and not plan.explicit_read and view == "tree"
            and item["window"] == plan.principal == related.original.root_window == directory.get("focusedWindow")
            and directory["session"] == related.original.session and item["node"] is not None
            and item["nativeWindow"] and item["modal"] is not True
        ):
            return False
        return not (
            related is not None and view == "both" and item["window"] == anchor == plan.principal
            and directory["session"] == related.original.session and item["modal"] is True
            and item["parentState"] == "none" and item["node"] is not None
            and WindowIdentity.of(item) not in related.known_windows
        )
