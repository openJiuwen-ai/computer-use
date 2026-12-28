# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Captured window content, read bounds and exact source bindings."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.interaction.query.instances.scope import member_target
from computer_use.interaction.read.acquisition.components.support import ObservationGap
from computer_use.interaction.read.acquisition.content import prefer_earlier_budget_capture
from computer_use.interaction.read.model import AppObservation
from computer_use.interaction.read.presentation.content import DisplayText, template
from computer_use.native.contracts import Binding
from computer_use.native.query.directory import select_surface
from computer_use.native.scopes import window_binding
from computer_use.session.interfaces import WindowIdentity

from .capture_companions import CapturedSharingControl
from .collection import CollectionPlan, component_view, components
from .presentations import CLOSED_MENU_GAP
from .related import RelatedRead, window_lifecycle

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from computer_use.interaction.controller import SessionController
    from computer_use.interaction.read.accessibility.snapshot import ReadSnapshot
    from computer_use.interaction.read.acquisition.images.capture import WindowImage
    from computer_use.interaction.read.acquisition.menus.query import MenuRead
    from computer_use.interaction.records import UIHandle
    from computer_use.protocol.png import PNG
    from computer_use.protocol.records import NativeDirectory, SurfaceInfo


@dataclass
class WindowPart:
    """Facts, pixels, and menus collected for one member of an interface scope.

    Attributes:
        target: Original native acquisition and execution binding.
        display_identity: Confirmed member identity when the native binding is anchored at its parent.
        tree: Semantic snapshot with retained native facts and display-reference bindings.
        image: Captured pixels and their original coordinate/identity metadata, when available.
        menus: Menu snapshots collected for the same application scope.
        gaps: Explicit collection failures or omissions retained in the observation.
        source: Full application observation used to construct this window part, when available.
        image_confirmed: Coordinate evidence held separately when pixels and tree have different sources.
        snapshots_numbered: Whether tree and menu refs may be registered and publicly presented.
        local_detail: A bounded element capture whose query root remains the window.
    """

    target: Binding
    tree: ReadSnapshot | None = None
    image: WindowImage | None = None
    menus: MenuRead | None = None
    gaps: tuple[ObservationGap, ...] = ()
    source: AppObservation | None = None
    image_directory: NativeDirectory | None = None
    snapshots_numbered: bool = True
    display_identity: WindowIdentity | None = None
    local_detail: bool = False
    capture_status: CapturedSharingControl | None = None
    tree_directory: NativeDirectory | None = None
    image_confirmed: bool | None = None

    def recheck_image_after_timeout(self, directory: NativeDirectory) -> None:
        """An already scheduled later directory can confirm the original image alone."""
        source, image = self.source, self.image
        if source is None or source.scope_confirmed or image is None:
            return
        if source.image is not image or self.image_confirmed is not None or image.rechecked_scope is not None:
            return
        if (
            image.target.root_window != self.identity.window
            or not any(gap.component == "directory" for gap in source.gaps)
            or directory["observed"]["id"] == source.directory["observed"]["id"]
        ):
            return
        try:
            current = select_surface(directory, self.identity.window)
        except ComputerUseError:
            return
        self.image = image.recheck_member(current, source.source_directory, directory)

    def confirms_image(self, directory: NativeDirectory) -> bool:
        """Keep the image's own scope across tree and image upgrades."""
        image = self.image
        if image is not None and image.rechecked_scope is not None:
            return (
                image.target.root_window == self.identity.window
                and image.rechecked_scope == image.member_scope(directory)
            )
        if self.image_confirmed is None:
            return self.source is None or self.source.scope_confirmed
        if not self.image_confirmed or image is None or window_binding(image.target) != window_binding(self.target):
            return False
        # A known change in the captured member's parent chain supersedes
        # its original confirmation. Do not require a second directory query.
        origin = self.image_directory
        if origin is None or origin is directory:
            return True
        scope = image.member_scope(origin)
        return scope is None or scope == image.member_scope(directory)

    @property
    def identity(self) -> WindowIdentity:
        """The display member does not change the native binding."""
        return self.display_identity or WindowIdentity(
            self.target.root_window, self.target.surface, self.target.instance,
        )


def _gap_line(gap: ObservationGap, *, concise: bool = False) -> DisplayText:
    """Present the component and its observed collection gap."""
    if concise and gap.component == "directory" and gap.code == "observation_incomplete":
        return template("Directory incomplete: {0}.", gap.detail)
    return template("{0}: {1}: {2}", gap.component, gap.code, gap.detail)


_SELECTED_ITEM_GAP = ObservationGap(
    "tree", "observation_incomplete", "Selected item observed. Other window content was not expanded.",
)


_OPTIONAL_COMPANION_IMAGE_GAP = ObservationGap(
    "image", "observation_incomplete",
    "Automatic child pixels were not requested because the optional classification time budget was exhausted. "
    "The captured parent image is retained; the child has not been classified as a sharing indicator.",
)


def _part_gap_lines(
    part: WindowPart, directory: NativeDirectory, reported: set[str], *, window_ref: int | None = None,
) -> Iterator[DisplayText]:
    """Describe the captured scope and refer to the already published window alias."""
    original = part.source.directory if part.source is not None else None
    same_application = original is not None and (
        original["session"], original["application"]
    ) == (directory["session"], directory["application"])
    for gap in part.gaps:
        if gap == _SELECTED_ITEM_GAP and window_ref is not None:
            yield template(
                "AX scope: selected item only. For current content elsewhere in this window, use app.read(window={0}).",
                window_ref,
            )
            continue
        if same_application and gap.component == "directory" and gap.code == "observation_incomplete":
            if gap.detail in reported:
                continue
            reported.add(gap.detail)
        yield _gap_line(gap, concise=True)
        if gap == _OPTIONAL_COMPANION_IMAGE_GAP and window_ref is not None:
            yield template('To observe this source explicitly, use app.read(window={0}, view="both").', window_ref)


def _collection_gap(component: str, error: Exception) -> ObservationGap:
    return ObservationGap(
        component,
        error.code if isinstance(error, ComputerUseError) else "observation_incomplete",
        error.detail if isinstance(error, ComputerUseError) else str(error) or type(error).__name__,
    )


def remember(controller: SessionController, ui: UIHandle, part: WindowPart) -> None:
    """Retain snapshots and native bindings for the observed interface windows.

    Args:
        controller: Session service owner; this dependency does not create another execution
            route.
        ui: App or request scope whose instance and observation bounds constrain the operation.
    """
    # The pipeline shares retained bindings with their owning service.
    # pylint: disable-next=protected-access
    instance = ui._instance
    identity = part.identity
    window = identity.window
    item = instance.members.get(window)
    if item is None or WindowIdentity.of(item) != identity:
        return
    owner = instance.owners[window]
    state = controller.state(owner)
    previous = state.query_target
    same_window = previous is not None and (
        previous.session,
        previous.instance,
        previous.root_window,
        previous.surface,
    ) == (part.target.session, part.target.instance, part.target.root_window, part.target.surface)
    # Visual directory collection deliberately omits AX roots. That absence
    # does not invalidate an already observed query binding for this exact
    # native window; lookup still validates its node when it is used.
    if part.target.node is not None or not same_window:
        state.query_target = member_target(instance, item) if part.local_detail else part.target
    tree = None if CLOSED_MENU_GAP in part.gaps else part.tree
    if part.tree is not None or not same_window:
        state.query_snapshot = tree
    state.query_scope_kind = "window"
    # The interface branch reconciles membership itself; an old current-modal
    # observation must not retarget a fixed member during a semantic lookup.
    state.selection, state.observation = None, None
    if tree is not None and part.snapshots_numbered:
        controller.remember_observation(state, part.target, tree)
        for element_ref in tree.refs:
            instance.refs[element_ref]["window_identity"] = identity
    # An explicit bounded window read observes its identity even if AX and
    # pixels are unavailable. Native keyboard routing still proves the current
    # receiver at dispatch; image input separately requires delivered pixels.
    instance.observed.add(window)


@dataclass(frozen=True)
class ViewRequest:
    view: str
    full: bool
    preparation: dict | None
    related: RelatedRead | None
    on_observation: Callable | None
    explicit_read: bool
    explicit_window: bool


@dataclass
class CollectedWindowScope:
    directory: NativeDirectory
    members: dict[str, SurfaceInfo]
    context_window: str | None
    principal_error: Exception | None


@dataclass
class WindowBatch:
    """Acquisition evidence needed by recovery and publication."""
    scope: CollectedWindowScope
    plan: CollectionPlan
    parts: list[WindowPart]
    gaps: list[ObservationGap]
    supplemental: WindowPart | None
    notices: tuple[DisplayText, ...] = ()
    notice_image: bytes | None = None

    def separate_related(self, requested):
        """Partition acquired components without widening an explicit view or fixed window."""
        allowed = components(self.plan.view)
        primary, additional = {}, {}
        for identity, wanted in self.plan.requested.items():
            visible = wanted & allowed if identity.window in requested else frozenset()
            if visible:
                primary[identity] = visible
            if wanted - visible:
                additional[identity] = wanted - visible
        if not additional:
            return None

        plan = self.plan
        acquired = self.parts

        def project(requirements):
            return replace(
                plan, requested=requirements, order=tuple(k for k in plan.order if k in requirements),
                attempted={k: v & requirements[k] for k, v in plan.attempted.items() if k in requirements},
                reused_content={k: v for k, v in plan.reused_content.items() if "tree" in requirements.get(k, ())},
                reused_images={k: v for k, v in plan.reused_images.items() if "image" in requirements.get(k, ())},
            )

        def parts(requirements):
            for part in acquired:
                keep = requirements.get(part.identity)
                if keep:
                    yield replace(
                        part,
                        tree=part.tree if "tree" in keep else None,
                        menus=part.menus if "tree" in keep else None,
                        image=part.image if "image" in keep else None,
                        gaps=tuple(g for g in part.gaps if g.component not in ("tree", "image") or g.component in keep),
                    )

        # A sheet can close while its parent is being read. Its lifetime
        # belongs in the parent directory. Publish a separate view only if
        # there was actual content or an outstanding, unconfirmed gap.
        captured = {
            part.identity for part in acquired
            if part.tree is not None or part.image is not None or part.menus is not None
        }
        additional = {
            key: value for key, value in additional.items()
            if key in captured or window_lifecycle(key, self.scope.directory) != "closed"
        }
        members = self.scope.members
        self.plan = project(primary)
        self.parts = list(parts(primary))
        self.scope.members = requested
        if not additional:
            return None
        extra_keys = {identity.window for identity in additional}
        extra = {key: item for key, item in members.items() if key in extra_keys}
        principal = plan.related.preferred(self.scope.directory, plan.anchor)
        if principal not in extra:
            principal = next(iter(extra), None)
        view = component_view(frozenset().union(*additional.values()))
        extra_plan = replace(
            project(additional), principal=principal, anchor=principal, selection_error=None, view=view,
        )
        return WindowBatch(
            CollectedWindowScope(self.scope.directory, extra, principal, None), extra_plan,
            list(parts(additional)), list(self.gaps), None,
        )


def merge_member_capture(parts, part, *, recollecting, upgraded_tree):
    previous = next((old for old in parts if old.identity == part.identity), None)
    if previous is None:
        parts.append(part)
        return part
    outdated = CLOSED_MENU_GAP in previous.gaps
    same_scope = window_binding(previous.target) == window_binding(part.target)
    if outdated and same_scope and part.tree is not None:
        earlier = previous.tree
        if earlier is not None and (part.tree.id, part.tree.interval_ns) == (earlier.id, earlier.interval_ns):
            # An alias of the contradicted capture adds no new observation.
            part.tree = None
    retain_tree = (
        recollecting and same_scope and not outdated
        and prefer_earlier_budget_capture(previous.tree, part.tree)
    )
    if retain_tree:
        part.tree = None
        part.gaps += (ObservationGap(
            "tree", "observation_incomplete",
            "The newer content refresh had insufficient collection budget; the earlier more complete "
            "tree and its original capture interval are retained.",
        ),)
    # A late discovery may add image work to an already captured tree.
    resolved = {name for name in ("tree", "image") if getattr(part, name) is not None}
    replacing_missing_tree = upgraded_tree and previous.tree is None
    if replacing_missing_tree:
        # A fresh-root attempt supersedes the old no-root failure
        # even if its new failure is local (for example its budget).
        # Keep the current reason alongside the retained pixels.
        resolved.add("tree")
    previous.gaps = tuple(gap for gap in previous.gaps if gap.component not in resolved)
    fresh_image = part.image is not None and (
        previous.image is None or part.image.target.capture is None
        or previous.image.target.capture != part.image.target.capture
    )
    if fresh_image:
        previous.image, previous.image_directory = part.image, part.image_directory
        previous.image_confirmed = part.image_confirmed
        if (
            previous.source is not None and part.source is None
            and previous.source.source_directory.get("platform") == "macos"
        ):
            # The older application observation cannot vouch for new pixels.
            previous.image_confirmed = part.image_confirmed is True
    elif previous.image is not None and previous.image_confirmed is None:
        # A tree refresh cannot promote historical pixels or revoke a live frame.
        previous.image_confirmed = previous.source is None or previous.source.scope_confirmed
    if part.tree is not None or replacing_missing_tree:
        # The replacement attempt uses the current root. Do not
        # retain the old no-root target or its source observation's
        # collection gaps as this new tree's source.
        previous.target, previous.source = part.target, part.source
        previous.tree_directory = part.tree_directory
        previous.snapshots_numbered = part.snapshots_numbered
    previous.tree = part.tree if part.tree is not None else previous.tree
    previous.capture_status = part.capture_status
    previous.gaps += part.gaps
    return previous


@dataclass(frozen=True)
class ViewImages:
    screenshot: PNG | None
    included_windows: tuple[str, ...]
    notes: list
    desktop: bool
