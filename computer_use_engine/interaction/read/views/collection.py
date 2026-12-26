# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Per-call observation work, keyed by existing native window identities.

This plan only schedules reads. Missing relationships or exhausted work never
reject input, invalidate an object, or authorize a new input receiver.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.interaction.query.instances.membership import interaction_contains
from computer_use.interaction.query.instances.scope import allowed
from computer_use.interaction.read.acquisition.loading import needs_visual_feedback, window_content_unexposed
from computer_use.interaction.read.acquisition.view_facts import captured_metadata
from computer_use.native.query.directory import select_surface
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.surface_content import content_host, transient_content

from .capture_companions import sharing_control_context
from .presentations import CLOSED_MENU_GAP, captured_menu_closed
from .related import RelatedRead, window_lifecycle
from .source import observation_source

if TYPE_CHECKING:
    from computer_use.protocol.records import NativeDirectory, SurfaceInfo

    from .capture_companions import SharingControlContext


def components(view: str) -> frozenset[str]:
    return frozenset(("tree", "image")) if view == "both" else frozenset((view,))


def _unowned_transient(item):
    return transient_content(item) and content_host(item) is None and item["parentState"] != "known"


def observation_members(ui, related: RelatedRead | None):
    """Include new/unknown content without widening the fixed input scope.

    A newly discovered dialog or an unparented current menu must be visible to
    the caller even when its relationship to the requested window is unknown.
    Old unrelated document windows remain directory entries, not extra reads.
    """
    permitted = allowed(ui)
    # pylint: disable-next=protected-access
    if ui._anchor is None:
        return permitted
    # pylint: disable-next=protected-access
    instance = ui._instance
    newly_seen = related.new_surfaces(instance.directory) if related is not None else ()
    for key, item in instance.members.items():
        if key in newly_seen or _unowned_transient(item):
            permitted[key] = item
    return permitted


def component_view(requested: frozenset[str]) -> str:
    return "both" if len(requested) == 2 else next(iter(requested))


def complete_content(snapshot, root):
    """An exact shared subtree can cover content; a label or root alone cannot."""
    return snapshot.capture.complete_content(root)


@dataclass
class CollectionPlan:
    """Reconcile known local work without requiring a complete app catalogue."""

    anchor: str | None
    view: str
    related: RelatedRead | None = None
    limit: int = 6
    strict_window: bool = field(default=False, kw_only=True)
    explicit_read: bool = field(default=False, kw_only=True)
    explicit_window: bool = field(default=False, kw_only=True)
    requested: dict[WindowIdentity, frozenset[str]] = field(default_factory=dict)
    attempted: dict[WindowIdentity, frozenset[str]] = field(default_factory=dict)
    captured_components: dict[WindowIdentity, frozenset[str]] = field(default_factory=dict)
    tree_roots: dict[WindowIdentity, str | None] = field(default_factory=dict)
    attempted_tree_roots: dict[WindowIdentity, str | None] = field(default_factory=dict)
    tree_upgrades: set[WindowIdentity] = field(default_factory=set)
    pending_upgrades: set[WindowIdentity] = field(default_factory=set)
    changed_components: dict[WindowIdentity, frozenset[str]] = field(default_factory=dict)
    order: tuple[WindowIdentity, ...] = ()
    principal: str | None = None
    selection_error: ComputerUseError | None = None
    reused_content: dict[WindowIdentity, dict] = field(default_factory=dict)
    reused_images: dict[WindowIdentity, dict] = field(default_factory=dict)
    menu_origin: WindowIdentity | None = None
    refreshed_menu_hosts: set[WindowIdentity] = field(default_factory=set)
    focused_editor: tuple[WindowIdentity, WindowIdentity] | None = None
    capture_access_unavailable: bool = False
    previous_indicators: dict[WindowIdentity, SharingControlContext] = field(default_factory=dict, kw_only=True)
    capture_status: dict[WindowIdentity, SharingControlContext] = field(default_factory=dict)
    deferred_images: dict[WindowIdentity, SharingControlContext] = field(default_factory=dict)
    early_tree: WindowIdentity | None = None

    def automatic_only(self, directory, item):
        """A new independent window is outside the explicitly requested family."""
        return (
            self.explicit_window and self.related is not None and self.anchor is not None
            and not interaction_contains(directory, item["window"], self.anchor) and not _unowned_transient(item)
        )

    def update(self, directory: NativeDirectory, permitted: dict[str, SurfaceInfo]) -> None:
        anchor = self.anchor
        if self.related is not None and not self.explicit_window:
            anchor = self.related.preferred(directory, anchor)
        self.selection_error = None
        try:
            options = {"follow_modal": False} if self.strict_window else {}
            selected = select_surface(directory, anchor, **options)
            self.principal = next(
                (key for key, item in permitted.items() if item["surface"] == selected.surface), anchor
            )
        except ComputerUseError as error:
            # Ambiguity affects convenience selection only. Each independently
            # bound member remains a read candidate, including both modals.
            self.principal, self.selection_error = anchor, error
        attached = [key for key in permitted if key != self.principal and interaction_contains(directory, key, anchor)]
        newly_seen = self.related.new_surfaces(directory) if self.related is not None else ()
        if self.related is not None and self.related.original.root_window not in permitted:
            # Recover the surviving form after a popup ends. Unchanged auxiliary
            # siblings are not missing result content; keep their directory
            # entries without rereading every old child of the recovered form.
            attached = [
                key for key in attached
                if key in newly_seen or permitted[key]["modal"] is True or transient_content(permitted[key])
            ]
        if self.previous_indicators:
            def changed_indicator(item):
                prior = self.previous_indicators.get(WindowIdentity.of(item))
                return prior != sharing_control_context(item, directory, self.principal)

            attached = [key for key in attached if changed_indicator(permitted[key])]
        # Prioritize actual blockers before ordinary attached or new peers.
        attached.sort(key=lambda key: permitted[key].get("modal") is not True)
        presented = [key for key, item in permitted.items() if transient_content(item)]
        source = observation_source(directory["platform"]) if self.related is not None else None
        preserve_images = source is not None and source.preserve_visual_view(self.view)
        keys = dict.fromkeys(
            (*(newly_seen if preserve_images else ()), self.principal, *attached, *newly_seen, *presented)
        )
        can_reselect = (
            preserve_images and not self.related.window_family_only and not self.strict_window
        )
        if can_reselect and self.principal not in permitted:
            keys.update(dict.fromkeys(permitted))
            self.principal, self.selection_error = None, None
        if self.focused_editor is not None:
            host, editor = self.focused_editor
            if self.principal == host.window and host.window in permitted and editor.window in permitted:
                exact_host = WindowIdentity.of(permitted[host.window]) == host
                if exact_host and WindowIdentity.of(permitted[editor.window]) == editor:
                    attached_editor = interaction_contains(directory, editor.window, host.window)
                    if attached_editor and directory.get("focusedWindow") in (None, host.window, editor.window):
                        keys.pop(host.window, None)
                        self.requested.pop(host, None)
        self.menu_origin = None
        origin = self.related.menu_origin if self.related is not None else None
        original = permitted.get(origin.window) if origin is not None else None
        has_origin = original is not None and original.get("node") is not None
        if (
            has_origin and WindowIdentity.of(original) == origin
            and directory["session"] == self.related.original.session
        ):
            self.menu_origin = origin
        priority = (self.menu_origin.window,) if self.menu_origin is not None else ()
        self.order = tuple(
            WindowIdentity.of(permitted[key]) for key in dict.fromkeys((*priority, *keys)) if key in permitted
        )
        # A new dialog can also change the opener's content. Prioritize
        # the dialog, then finish only the original still-live window.
        early = self.early_tree
        eligible = early is not None and early in self.requested and early.window in permitted
        retained = eligible and WindowIdentity.of(permitted[early.window]) == early
        if retained and (newly_seen or early not in self.order):
            self.order = tuple(identity for identity in self.order if identity != early) + (early,)
        source_window = self.related.original_window if self.related is not None else None
        source_live = (
            source_window is not None and source_window.window in permitted
            and WindowIdentity.of(permitted[source_window.window]) == source_window
        )
        check_attached = preserve_images and source_live and not self.strict_window
        for identity in self.order:
            item = permitted[identity.window]
            root = item.get("node")
            self.tree_roots[identity] = root
            # A visual catalogue deliberately has no AX root. One attempted
            # read under that evidence does not satisfy a tree obligation when
            # this same lifetime subsequently supplies its accessible root.
            previous_root = self.attempted_tree_roots.get(identity)
            first_ax_root = identity in self.attempted_tree_roots and previous_root is None
            # An isolated Windows worker can lose all its UIA references
            # while the supervisor retains the exact same window lifetimes.
            replaced_root = (
                source is not None and source.replaceable_tree_roots
                and previous_root is not None and previous_root != root
            )
            needs_tree_upgrade = root is not None and ((first_ax_root and not preserve_images) or replaced_root)
            if (
                needs_tree_upgrade and "tree" not in self.captured_components.get(identity, ())
                and identity not in self.tree_upgrades
            ):
                self.tree_upgrades.add(identity)
                self.pending_upgrades.add(identity)
            if identity in self.capture_status:
                if self.capture_status[identity] == sharing_control_context(item, directory, self.principal):
                    continue
                del self.capture_status[identity]
                # A sharing child can become a real dialog during this same
                # read. Its earlier status tree no longer fulfils the request.
                self.changed_components[identity] = components(self.view)
            if (
                identity in self.deferred_images
                and self.deferred_images[identity] != sharing_control_context(item, directory, self.principal)
            ):
                del self.deferred_images[identity]
                self.changed_components[identity] = components(self.view)
            companion = self.automatic_only(directory, item)
            view = self.related.result_view if companion else self.view
            requested = components(view)
            if not companion and self.explicit_read and self.related is not None:
                requested |= components(self.related.result_view)
            if view != "tree" and self.related is not None and not preserve_images:
                needs_both = identity not in self.related.known_windows or (
                    item["modal"] is True and identity.window == self.principal
                    and identity != self.related.original_window
                )
                if needs_both:
                    requested = components("both")
            # A newly attached dialog needs its own delivered query root.
            # A visual-only directory may acquire that root during the existing
            # recheck. Keep the pixels and request only the missing component.
            new_root = check_attached and root is not None and identity.window in newly_seen
            if (
                new_root and not transient_content(item)
                and interaction_contains(directory, identity.window, source_window.window)
            ):
                requested = components("both")
            if identity == self.menu_origin:
                requested = requested | {"tree"} if identity.window in keys else frozenset({"tree"})
            self.requested[identity] = self.requested.get(identity, frozenset()) | requested

    def next(self, *, trees_only: bool = False) -> tuple[WindowIdentity, str, bool] | None:
        for identity in self.order:
            if trees_only and (identity.window != self.principal or self.attempted):
                continue
            attempted = self.attempted.get(identity, frozenset())
            if identity not in self.attempted and len(self.attempted) >= self.limit:
                continue
            missing = self.requested[identity] - attempted
            if identity in self.reused_images:
                missing -= {"image"}
            changed = self.changed_components.pop(identity, frozenset())
            missing |= changed
            if identity in self.pending_upgrades and "tree" in self.requested[identity]:
                missing |= {"tree"}
            missing = self.available_components(missing)
            if identity in self.deferred_images:
                missing -= {"image"}
            if trees_only:
                # Pixels have no AX witness. Leave them outstanding until the
                # protected click's last catalogue can select the right window.
                missing &= {"tree"}
            if missing:
                if identity == self.menu_origin and "tree" in missing:
                    missing = frozenset({"tree"})
                self.attempted[identity] = attempted | missing
                if "tree" in missing:
                    if trees_only:
                        self.early_tree = identity
                    self.attempted_tree_roots[identity] = self.tree_roots.get(identity)
                    self.pending_upgrades.discard(identity)
                return identity, component_view(missing), bool(missing & changed)
        return None

    def available_components(self, requested: frozenset[str]) -> frozenset[str]:
        """Stop new pixel requests within this read after authority refuses access."""
        return requested - {"image"} if self.capture_access_unavailable else requested

    def refresh_closed_menu_hosts(self, directory, parts, members) -> None:
        """Re-read a contradicted host tree once, within the same observation budget."""
        for part in parts:
            identity = part.identity
            if identity not in self.order or CLOSED_MENU_GAP in part.gaps:
                continue
            if "tree" not in self.requested[identity] or not captured_menu_closed(part, directory, members):
                continue
            # If the refresh fails or another menu closes, keep the earlier
            # tree with its timing gap. A successful replacement clears the gap.
            part.gaps += (CLOSED_MENU_GAP,)
            if identity not in self.refreshed_menu_hosts:
                self.refreshed_menu_hosts.add(identity)
                self.changed(identity, self.changed_components.get(identity, frozenset()) | {"tree"})

    def reuse_attached_content(self, directory, parts, members) -> None:
        """Reuse complete menu content and confirmed host pixels independently."""
        # A host satisfies the pixel request only while the directory confirms
        # the relationship. Never consume the child's independent image attempt.
        self.reused_images.clear()
        for identity in self.order:
            item = members.get(identity.window)
            content = item.get("content", {}) if item is not None else {}
            node, host = content.get("hostNode"), content.get("host")
            if host not in members:
                continue
            for source in parts:
                source_identity = WindowIdentity(
                    source.target.root_window, source.target.surface, source.target.instance,
                )
                if source_identity == WindowIdentity.of(members[host]):
                    break
            else:
                source = None
            if source is None:
                continue
            if (
                content.get("evidence") == "nativeWindowID" and source.image is not None
                and source.confirms_image(directory)
            ):
                self.reused_images[identity] = {"window": host, "surface": source.target.surface}
                self.attempted.setdefault(identity, frozenset())
            if source.source is not None and not source.source.scope_confirmed:
                continue
            if node is None or identity in self.reused_content or source.tree is None:
                continue
            if not complete_content(source.tree, node):
                continue
            self.reused_content[identity] = {
                "window": host, "surface": source.target.surface, "instance": source.target.instance,
                "node": node,
                "observation": captured_metadata(source.tree).id,
            }
            self.attempted[identity] = self.attempted.get(identity, frozenset()) | {"tree"}
            self.captured_components[identity] = self.captured_components.get(identity, frozenset()) | {"tree"}

    def changed(self, identity: WindowIdentity, requested: frozenset[str]) -> None:
        """Schedule only event-invalidated components, preserving attempt history."""
        if identity in self.order:
            self.changed_components[identity] = self.requested[identity] & requested

    def fold_capture_status(self, identity: WindowIdentity, item: SurfaceInfo, directory: NativeDirectory) -> None:
        """Retain this automatic companion's AX facts without claiming a pixel attempt.

        Its window identity and explicit read capability remain intact. Only
        this read's incidental status child has been positively classified.
        """
        self.requested[identity] = frozenset({"tree"})
        self.capture_status[identity] = sharing_control_context(item, directory, self.principal)
        self.attempted[identity] = self.attempted.get(identity, frozenset()) & {"tree"}

    def defer_companion_image(self, identity: WindowIdentity, item: SurfaceInfo, directory: NativeDirectory) -> None:
        """Keep an unclassified automatic child's image missing, not captured or attempted.

        This is local to the current collection and exact relationship context.
        An explicit later read or a changed window context keeps its normal image path.
        """
        self.deferred_images[identity] = sharing_control_context(item, directory, self.principal)
        self.attempted[identity] = self.attempted.get(identity, frozenset()) - {"image"}

    def captured(self, item, part) -> None:
        """An inner collector may already have captured the newly selected modal."""
        if any(gap.capture_access_unavailable for gap in part.gaps):
            self.capture_access_unavailable = True
        identity = WindowIdentity.of(item)
        captured = frozenset(name for name in ("tree", "image") if getattr(part, name) is not None)
        self.attempted[identity] = self.attempted.get(identity, frozenset()) | captured
        self.captured_components[identity] = self.captured_components.get(identity, frozenset()) | captured
        if self.related is not None and identity not in self.capture_status and "tree" in self.attempted[identity]:
            # A fresh tree can lose its body after a key or a gesture. For a
            # text follow-up, supplement only the previously delivered canvas.
            if self.view != "tree":
                add_image = part.tree is None or window_content_unexposed(part.tree)
            else:
                attempted_image = part.image is not None or any(gap.component == "image" for gap in part.gaps)
                add_image = self.related.visual_target == identity and (
                    attempted_image or needs_visual_feedback(part.tree)
                )
                if add_image and attempted_image:
                    self.attempted[identity] |= {"image"}
            if add_image:
                self.requested[identity] = self.requested.get(identity, frozenset()) | {"image"}
        if "tree" in captured:
            self.pending_upgrades.discard(identity)

    def coverage(self, directory, parts, included_images=(), *, included_trees=None):
        """Account for exact members, including content delivered through a proven host."""
        current = {WindowIdentity.of(item) for item in directory["surfaces"]}
        records = []
        for identity, requested in self.requested.items():
            part = next((part for part in parts if part.identity == identity), None)
            captured = tuple(name for name in ("tree", "image") if part is not None and getattr(part, name) is not None)
            reused = self.reused_content.get(identity)
            if reused is not None and "tree" not in captured:
                captured = ("tree", *captured)
            shared_image = self.reused_images.get(identity)
            attempted = self.attempted.get(identity, frozenset())
            if shared_image is not None:
                attempted |= {"image"}
            if shared_image is not None and "image" not in captured:
                captured = (*captured, "image")
            lifecycle = window_lifecycle(identity, directory)
            included_components = []
            for name in captured:
                needs_shared_image = name == "image" and identity.window not in included_images
                if needs_shared_image and (shared_image is None or shared_image["window"] not in included_images):
                    continue
                needs_shared_tree = name == "tree" and included_trees is not None and identity not in included_trees
                if needs_shared_tree and (reused is None or WindowIdentity.of(reused) not in included_trees):
                    continue
                included_components.append(name)
            included = tuple(included_components)
            records.append(
                {
                    "window": identity.window,
                    "surface": identity.surface,
                    "instance": identity.instance,
                    "requested": tuple(sorted(requested)),
                    "attempted": tuple(sorted(attempted)),
                    "captured": captured,
                    "included": included,
                    "delivered": (),
                    "required": identity in self.order,
                    "missing": tuple(sorted(requested - set(included)))
                    if identity in self.order and lifecycle != "closed"
                    else (),
                    "lifecycle": lifecycle,
                    **({"reused": {
                        **({"tree": reused} if reused is not None else {}),
                        **({"image": shared_image} if shared_image is not None else {}),
                    }} if reused is not None or shared_image is not None else {}),
                    **({
                        "treeCollection": {
                            "session": captured_metadata(part.tree).session,
                            "observation": captured_metadata(part.tree).id,
                            "intervalNs": captured_metadata(part.tree).interval_ns,
                        },
                    } if part is not None and part.tree is not None and "tree" not in included else {}),
                    **({"historical": included} if identity not in current and included else {}),
                }
            )
        return tuple(records)


def scoped_members(ui, related, directory):
    if getattr(ui, "_strict_window", False):
        return allowed(ui)
    if related is not None and related.window_family_only:
        return related.content_members(directory, allowed(ui))
    return observation_members(ui, related)
