# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Resolve the app-level menu, content or window choice using the current directory."""

from __future__ import annotations

from collections.abc import Mapping

from computer_use.interaction.application_reopen import APP_REOPEN_HINT, can_reopen_application
from computer_use.interaction.query.instances.scope import observe_application
from computer_use.interaction.read.accessibility.preparation import SnapshotRenderRequest
from computer_use.interaction.read.model import (
    AppObservation,
    MenuAppObservation,
)
from computer_use.interaction.read.presentation.content import DisplayText, template, tree_heading
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.records import instance_state
from computer_use.session.operations import OperationDeadlineExceeded

from .application_content import collect_application_content, remember_application_content
from .menus import InterfaceMenuPipeline
from .publication import capture_header, publish, related_window_summary, tree_document
from .window_parts import _collection_gap, _gap_line


async def application_content(controller, ui, request, directory, render, presentation_control):
    view = request.view
    window_family_only = request.related is not None and request.related.window_family_only
    # pylint: disable-next=protected-access
    if window_family_only or ui._anchor is not None or view == "image":
        return None, None
    if "nativeApplicationContent" not in controller.transport.capabilities or any(
        surface["node"] is not None for surface in directory["surfaces"]
    ):
        return None, None
    content, gap = await collect_application_content(controller, directory["application"], presentation_control)
    if content is None:
        return None, gap
    target, tree = content
    try:
        (tree,) = controller.reader.number_snapshots((tree,), _control=presentation_control)
        prepared = render.run(
            SnapshotRenderRequest(tree, compact=True, public_api=True), presentation_control
        )
    except OperationDeadlineExceeded as error:
        return None, _collection_gap("application content", error)
    owner = remember_application_content(controller, ui, target, tree)
    return (target, tree, tree_document(controller, target, tree, prepared=prepared), owner), gap


async def read_unselected(controller, ui, request, directory, first, render, presentation_control, source):
    related, view, full = request.related, request.view, request.full
    preparation, on_observation = request.preparation, request.on_observation
    window_family_only = related is not None and related.window_family_only
    instance = instance_state(ui)

    def unselected_application():
        # Reevaluate after observing an application can select its first window.
        # pylint: disable-next=protected-access
        return not window_family_only and instance.anchor is None and ui._anchor is None

    content_gap = None
    reopen_hint = (
        request.explicit_read
        and related is None
        and preparation is None
        and can_reopen_application(controller, directory)
    )
    unselected_member_images = source.use_unselected_members(ui, request)
    if unselected_application() and not unselected_member_images:
        state = controller.state(ui)
        launch = first.launch if isinstance(first, (AppObservation, MenuAppObservation)) else first
        # pylint: disable-next=protected-access
        ui._context = None
        content, content_gap = await application_content(
            controller, ui, request, directory, render, presentation_control
        )
        if content is not None:
            target, tree, document, owner = content
            lines = [
                DisplayText("interface_header", (capture_header(controller, ui, directory, parts=()),)),
                "Application content",
                tree_heading(),
                document,
            ]
            if view == "both":
                lines.append("Image: unavailable for application content.")
            if isinstance(launch, Mapping) and "detail" in launch:
                lines.append(template("Launch: {0}", launch["detail"]))
            return directory, first, publish(
                controller, ui, DisplayDocument.join(lines), trees=((target, tree),), full=full,
                scope=target.surface + ":" + view, directory=directory, content_owner=owner,
                preparation=preparation,
                partial=bool(directory["stopReasons"]), on_observation=on_observation,
            )
        matches_view = (
            bool(
                not directory["surfaces"] and not directory["stopReasons"] and state.running is not None
                and view != "image" and "nativeApplicationRoots" in controller.transport.capabilities
            )
        )
        if matches_view:
            if not isinstance(first, MenuAppObservation):
                # A starting application can publish its first window between
                # these reads. Continue with the retained application and let
                # its actual observation select the window or menu branch.
                directory, first = await observe_application(controller, ui, state.running, view)
                # pylint: disable-next=protected-access
                instance = instance_state(ui)
                if (
                    isinstance(first, AppObservation) and instance.anchor is not None
                    and first.selection.root != instance.anchor.root
                ):
                    first = first.launch
            if not directory["surfaces"] and isinstance(first, MenuAppObservation):
                return directory, first, await InterfaceMenuPipeline(controller).run(
                    ui, (), observed=first, preparation=preparation, reopen_hint=reopen_hint,
                    full=full, on_observation=on_observation,
                )
    if unselected_application() and not unselected_member_images:
        state = controller.state(ui)
        launch = first.launch if isinstance(first, (AppObservation, MenuAppObservation)) else first
        choices = controller.interfaces.windows.choices(directory, state.name or str(instance.selector))
        lines = [
            DisplayText("interface_header", (capture_header(controller, ui, directory, parts=()),)),
            "Tree: not expanded; no unique observation window was selected.",
        ]
        if not choices:
            lines.append("Observable working window: unavailable.")
            if reopen_hint:
                lines.append(APP_REOPEN_HINT)
        if related is not None:
            lines.append(related_window_summary(related, directory, instance.windows))
        if isinstance(launch, Mapping) and "detail" in launch:
            lines.append(template("Launch: {0}", launch["detail"]))
        if content_gap is not None:
            lines.append(_gap_line(content_gap))
        return directory, first, publish(
            controller,
            ui,
            DisplayDocument.join(lines),
            full=True,
            scope="choices:" + str(instance.selector),
            directory=directory,
            preparation=preparation,
            content_available=False,
            partial=bool(directory["stopReasons"] or content_gap),
            gaps=(content_gap,) if content_gap is not None else (),
            on_observation=on_observation,
        )
    return directory, first, None
