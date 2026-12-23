# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read one exact window and its independent tree, pixels and bounded related detail."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import replace
from typing import TYPE_CHECKING

from computer_use.interaction.query.instances.membership import interaction_contains
from computer_use.interaction.query.instances.scope import member_target
from computer_use.interaction.read.acquisition.components.support import (
    ObservationGap,
    catalogue_options,
    collect_component,
    retain_expired_image_trees,
)
from computer_use.interaction.read.acquisition.images.fixed import FixedWindowImagePipeline
from computer_use.interaction.read.acquisition.images.refresh import IMAGE_REFRESH_MINIMUM_MS
from computer_use.interaction.read.acquisition.loading import window_content_unexposed
from computer_use.interaction.read.acquisition.view_facts import (
    captured_metadata,
    captured_node,
    field,
)
from computer_use.native.contracts import Binding
from computer_use.native.scopes import window_binding
from computer_use.pipeline.core import Control
from computer_use.session.capture_options import window_visual_text
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.operations import OperationDeadlineExceeded, current_operation_budget
from computer_use.session.surface_content import content_kind

from .publication import retain_retired_read
from .window_parts import ViewImages, WindowPart, _collection_gap

if TYPE_CHECKING:
    from computer_use.interaction.read.acquisition.model import AttachedTree
    from computer_use.interaction.records import UIHandle
    from computer_use.native.lifecycle import OperationLease
    from computer_use.protocol.records import NativeDirectory, SurfaceInfo


class WindowReader:
    def __init__(self, controller):
        self.controller = controller

    async def _refresh_new_native_image(self, part: WindowPart, directory: NativeDirectory) -> None:
        """Recover a changed capture after the same member gains a native binding."""
        image, source = part.image, part.image_directory
        if image is None or source is None or part.source is None:
            return
        if part.source.scope_confirmed or image.rechecked_scope is not None or not image.scope_changed:
            return
        if image.target.capture is None or image.target.root_window != part.identity.window:
            return
        if window_binding(image.target) != window_binding(part.target):
            return
        scope = image.native_upgrade_scope(source, directory)
        if scope is None:
            return
        budget = current_operation_budget()
        available = budget.available_ms() if budget is not None else None
        if available is not None and available < IMAGE_REFRESH_MINIMUM_MS:
            return
        # One native read under the caller's remaining deadline. Native
        # capture revalidates its window and geometry before returning.
        target = window_binding(image.target)
        refreshed, gap = await collect_component(
            self.controller.port, "image",
            lambda: self.controller.reader.images.window(target, timeout_ms=600),
        )
        if gap is not None:
            part.gaps += (gap,)
        if refreshed is None or refreshed.scope_changed:
            return
        if (
            refreshed.target.capture is not None and refreshed.target.capture != image.target.capture
            and window_binding(refreshed.target) == target
        ):
            part.image = replace(refreshed, rechecked_scope=scope)
            part.image_directory = directory

    async def related_editor(self, ui, plan, directory, permitted) -> WindowPart | None:
        """Collect a newly surfaced, exactly attached editor ahead of its host."""
        host = permitted.get(plan.principal)
        if host is None or WindowIdentity.of(host) != plan.related.original_window:
            return None
        candidates = []
        for item in permitted.values():
            if WindowIdentity.of(item) in plan.related.known_windows:
                continue
            if item["node"] is None or content_kind(item) != "unknown" or item["modal"] is True:
                continue
            if interaction_contains(directory, item["window"], host["window"]):
                candidates.append(item)
        if len(candidates) != 1:
            return None
        (item,) = candidates
        if directory.get("focusedWindow") not in (None, host["window"], item["window"]):
            return None
        part = await self.member(ui, item, "tree", max_nodes=4, max_depth=3, component_budget_ms=500)
        if part.tree is None or not part.snapshots_numbered:
            return None
        for root in captured_metadata(part.tree).roots:
            node = captured_node(part.tree, root, "role")
            if field(node, "role") not in ("text_field", "text_area"):
                continue
            if part.tree.capture.focused_editor(root):
                break
            # An uncertain editor cannot stand in for its host. A complete
            # capture can still satisfy this member's own tree obligation.
            full_root = part.tree.roots == (part.target.node,) and not part.gaps
            if full_root and not part.tree.capture.collection_issues() and part.tree.capture.complete_content(root):
                return part
        else:
            return None
        plan.focused_editor = (WindowIdentity.of(host), part.identity)
        plan.update(directory, permitted)
        part.gaps += (ObservationGap(
            "tree", "observation_incomplete", "Focused editor observed. Other window content was not expanded.",
        ),)
        return part

    async def member(
        self, ui: UIHandle, item: SurfaceInfo, view: str, *, max_nodes: int = 200,
        component_budget_ms: int | None = None,
        fields: list[str] | None = None, max_depth: int | None = None, detail: Binding | None = None,
        window_visibility: bool = False, read: OperationLease[Binding] | None = None,
        settle_result_rows: bool = False, attached_tree: AttachedTree | None = None,
    ) -> WindowPart:
        """Collect one confirmed window member of the interface scope.

        Args:
            ui: App or request scope whose instance and observation bounds constrain the
                operation.
            view: Requested observation components: tree, image, or both.
            max_nodes: Maximum number of native objects this collection may read.
        """
        controller = self.controller
        # pylint: disable-next=protected-access
        target = detail or member_target(ui._instance, item)
        if window_visibility:
            part = None
            try:
                async with controller.port.calls.open(
                    replace(target, node=None, capture=None), 30000, window_visibility=True,
                    **catalogue_options(
                        controller.port, view == "both" and component_budget_ms is None and detail is None
                    ),
                ) as prepared:
                    part = await self.member(
                        ui, item, view, max_nodes=max_nodes, component_budget_ms=component_budget_ms,
                        fields=fields, max_depth=max_depth, detail=detail, read=prepared,
                        settle_result_rows=settle_result_rows,
                    )
                return part
            except Exception as error:
                # Only the enclosing lease can fail after the member returned.
                # Never publish a current view or reuse a retired target.
                if part is not None and part.tree is not None and controller.port.calls.retired:
                    try:
                        retain_retired_read(error, part.tree)
                    except Exception:  # noqa: BLE001 - preserve the original cleanup failure
                        error.add_note("Historical AX text could not be retained.")
                raise
        # pylint: disable-next=protected-access
        source_directory = attached_tree.directory if attached_tree is not None else ui._instance.directory
        tree = image = None
        snapshots_numbered = True
        gaps = []
        generation = controller.port.connection.session_identity

        def failed(component, error):
            if controller.port.calls.retired or controller.port.connection.session_identity != generation:
                if component == "image":
                    retain_expired_image_trees(error, (tree,) if tree is not None else ())
                raise error
            gaps.append(_collection_gap(component, error))

        async def capture_image():
            nonlocal image
            try:
                with window_visual_text(tree):
                    captured = await FixedWindowImagePipeline(
                        controller.port, controller.reader.images, read=read,
                    ).arun(target)
                image = captured.image
                if captured.gap is not None:
                    gaps.append(captured.gap)
            except Exception as error:  # noqa: BLE001 - preserve the independently acquired tree
                failed("image", error)
        # An isolated provider timeout retires the worker that owns capture
        # coordinates. Acquire this member's pixels after the capped tree lease.
        image_first = (
            component_budget_ms is not None and view == "both"
            and "nativeReadIsolation" not in controller.port.connection.capabilities
        )
        if image_first:
            await capture_image()
        if view != "image":
            try:
                options = {"settle_result_rows": True} if settle_result_rows else {}
                if getattr(ui, "_strict_window", False):
                    options["strict_window"] = True
                # This exact-member component must leave room for pixels and
                # directory reconciliation within the enclosing call deadline.
                with (
                    controller.port.calls.limit(component_budget_ms)
                    if component_budget_ms is not None else nullcontext()
                ):
                    tree, gap = (attached_tree.tree, None) if attached_tree is not None else await collect_component(
                        controller.port, "tree",
                        lambda: controller.reader.reader.collect(
                            read, node=target.node, max_nodes=max_nodes,
                            scope_kind="window" if detail is None else None,
                            fields=fields, max_depth=max_depth, **options,
                        ) if read is not None else controller.reader.reader.read(
                            target, max_nodes=max_nodes, scope_kind="window" if detail is None else None,
                            fields=fields, max_depth=max_depth, **options,
                        ),
                    )
                if attached_tree is not None:
                    gaps.extend(attached_tree.gaps)
                if gap:
                    gaps.append(gap)
                if tree is not None:
                    budget = current_operation_budget()
                    try:
                        (tree,) = controller.reader.number_snapshots((tree,), _control=Control(
                            remaining=budget.remaining if budget is not None else None,
                            cancelled=budget.cancelled if budget is not None else None,
                            call_id=budget.operation_id if budget is not None else None,
                        ))
                    except OperationDeadlineExceeded:
                        snapshots_numbered = False
                        gaps.append(ObservationGap(
                            "presentation", "observation_incomplete",
                            "Captured window facts retained with their original scope and times; display numbering "
                            "did not complete within the original operation budget.",
                        ))
            except Exception as error:  # noqa: BLE001 - preserve pixels and independently collected windows
                tree = None
                failed("tree", error)
            if tree is not None and component_budget_ms is not None:
                try:
                    if window_content_unexposed(tree):
                        gaps.append(
                            ObservationGap(
                                "tree",
                                "observation_incomplete",
                                "AX content unavailable in this observation.",
                            )
                        )
                except Exception as error:  # noqa: BLE001 - a completeness annotation cannot invalidate captured facts
                    gaps.append(_collection_gap("coverage", error))
        if view != "tree" and not image_first:
            await capture_image()
        # A successful fixed capture validates the original process, window
        # identity and geometry at delivery. It does not re-enumerate parents.
        # Keep that evidence separate from the earlier application tree.
        fixed = (
            image is not None and source_directory.get("platform") == "macos"
            and not image.scope_changed and image.target.capture is not None
            and window_binding(image.target) == window_binding(target)
            and image.member_scope(source_directory) is not None
        )
        return WindowPart(
            target, tree, image, gaps=tuple(gaps), image_directory=source_directory if image is not None else None,
            image_confirmed=True if fixed else None,
            snapshots_numbered=snapshots_numbered, local_detail=detail is not None,
            tree_directory=source_directory if tree is not None else None,
        )


async def window_images(controller, ui, request, batch, source, displayed_parts):
    """Capture or compose the pixels once and retain their original coordinate space."""
    directory, plan, collection_gaps = batch.scope.directory, batch.plan, batch.gaps
    related = request.related
    screenshot, included_images = None, ()
    image_notes = []
    image_parts = [
        part for _, part in displayed_parts
        if part.image is not None or "image" in plan.requested.get(part.identity, ())
    ]
    if image_parts:
        from computer_use.interaction.read.acquisition.images.composite.pipeline import InterfaceImagePipeline

        try:
            image, image_notes = InterfaceImagePipeline(controller).run(
                ui, image_parts, on_gap=collection_gaps.append
            )
            ui._image, screenshot = image, image.png if image is not None else None
            if image is not None:
                included_images = tuple(piece.window for piece in getattr(image, "pieces", ()))
                if not included_images:
                    included_images = tuple(
                        part.identity.window for part in image_parts
                        if part.image is not None and image.png is part.image.image
                    )
        except Exception as error:  # noqa: BLE001 - image composition must not discard independent text content
            collection_gaps.append(_collection_gap("image", error))
    needs_screenshot = screenshot is None and image_parts
    if needs_screenshot and (related is None or request.explicit_read):
        desktop, gap = await source.desktop_image(controller, directory, ui)
        if gap is not None:
            collection_gaps.append(gap)
        if desktop is not None:
            # A desktop frame keeps desktop coordinates and never proves window coverage.
            # Release the window image owned by this view when delivering desktop coordinates.
            # pylint: disable-next=protected-access
            ui._image = None
            return ViewImages(
                desktop["screenshot"],
                (),
                ["Window image unavailable. Showing the visible desktop.", desktop["document"]],
                True,
            )
    return ViewImages(screenshot, included_images, image_notes, False)
