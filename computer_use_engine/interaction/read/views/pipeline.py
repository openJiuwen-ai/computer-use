# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Application discovery and fixed Window reads with bounded related content."""

from __future__ import annotations

import time
import warnings
from contextlib import nullcontext
from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.interaction.query.instances.scope import resolve
from computer_use.interaction.read.accessibility.preparation import PrepareSnapshotPipeline
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.acquisition.images.capture import window_family_pixel_time
from computer_use.interaction.read.delivery import repeat as delivery_gate
from computer_use.interaction.read.model import MenuAppObservation
from computer_use.native.preview import follow_window_preview
from computer_use.native.scopes import FixedWindowUnconfirmed
from computer_use.pipeline.core import Control
from computer_use.session.operations import current_operation_budget

from .application_view import application_content, read_unselected
from .menus import InterfaceMenuPipeline
from .related import RelatedRead
from .source import observation_source
from .window_collection import collect_window_batch
from .window_delivery import deliver_windows, displayed_members, render_members
from .window_parts import ViewRequest
from .window_reader import WindowReader, window_images
from .window_transition import finish_window_transition

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computer_use.interaction.controller import SessionController
    from computer_use.interaction.records import UIHandle
    from computer_use.types import Observation


class InterfaceReadPipeline:
    """Read the confirmed windows in an App or Window interface scope.

    Establish the principal window, collect the bounded set of confirmed members, and retain
    each member's facts and menu bindings. Compose the requested tree and image observation
    with window relationships and partial-collection notes.

    Attributes:
        controller: Session services owning interface membership, native collection, and
            observation publication.
    """

    def __init__(self, controller: SessionController) -> None:
        self.controller = controller
        self.windows = WindowReader(controller)
        self.preparation = PrepareSnapshotPipeline()

    async def run(
        self,
        ui: UIHandle,
        view: str,
        full: bool,
        menu_path: Sequence[str] | None,
        *,
        allow_foreground: bool = False,
        related: RelatedRead | None = None,
        on_observation=None,
        explicit_read=False, explicit_window=False,
    ) -> Observation:
        """Read the handle's interface scope and publish its combined observation.

        Args:
            ui: App or request scope whose instance and observation bounds constrain the
                operation.
            view: Requested observation components: tree, image, or both.
            full: Whether delivery requests a complete tree instead of an eligible diff.
            menu_path: Requested menu path; None keeps the ordinary window read.
        """
        # pylint: disable-next=protected-access
        controller, instance = self.controller, ui._instance
        try:
            directory, first = await resolve(
                controller, ui, view, lookup_installed=explicit_read and menu_path is None,
            )
        except ComputerUseError as error:
            source = observation_source(controller.transport.platform)
            explicit_fixed_read = isinstance(error, FixedWindowUnconfirmed) and explicit_read and (related is None)
            if explicit_fixed_read and view in ("image", "both") and (menu_path is None):
                recovered = await source.capture_omitted(controller, ui, error, view, full, on_observation)
                if recovered is not None:
                    return recovered
            await source.reconcile_close(controller, related, instance.directory, error)
            raise
        finally:
            if allow_foreground:
                warning = observation_source(controller.transport.platform).foreground_read_warning
                if warning:
                    warnings.warn(warning, FutureWarning, stacklevel=2)
        source = observation_source(directory["platform"])
        async with source.prepared(controller, ui, directory, first, allow_foreground) as preparation:
            if preparation is not None:
                # A preparation can change geometry or modal membership. Rebind before acquisition.
                directory, _ = await resolve(controller, ui, view)
                first = source.launch_receipt(first)
            return await self.collect_resolved(
                ui, view, full, menu_path, directory, first, preparation, related, on_observation,
                explicit_read=explicit_read, explicit_window=explicit_window,
            )

    async def collect_resolved(
        self, ui, view, full, menu_path, directory, first, preparation, related, on_observation=None, *,
        explicit_read=False, explicit_window=False,
    ):
        source = observation_source(directory["platform"])
        request = ViewRequest(view, full, preparation, related, on_observation, explicit_read, explicit_window)
        collected_started = time.monotonic()
        budget = current_operation_budget()
        presentation_control = Control(
            remaining=budget.remaining if budget is not None else None,
            cancelled=budget.cancelled if budget is not None else None,
            call_id=budget.operation_id if budget is not None else None,
        )
        # pylint: disable-next=protected-access
        controller, instance = self.controller, ui._instance
        # Stage this observation's own lookup configuration, including a
        # catalogue-only result. Previous menu samples are not its content.
        ui._lookup_scopes, ui._menu_only = (), False
        window_family_only = related is not None and related.window_family_only
        if window_family_only:
            # pylint: disable-next=protected-access
            ui._context = None

        related_app_scope = related is not None and not window_family_only
        # pylint: disable-next=protected-access
        if related_app_scope and ui._anchor is None and instance.anchor is None:
            preferred = related.preferred(directory, related.original.root_window)
            if preferred in instance.members:
                instance.anchor = controller.reader.select_working_window(
                    directory["application"], instance.name, directory, preferred
                )
        if explicit_read:
            follow_window_preview(controller.transport, None, directory["application"])
        if menu_path is not None:
            return await InterfaceMenuPipeline(controller).run(
                ui,
                menu_path,
                observed=first if isinstance(first, MenuAppObservation) else None,
                preparation=preparation,
                full=full,
                on_observation=on_observation,
            )

        directory, first, published = await read_unselected(
            controller, ui, request, directory, first, self.preparation, presentation_control, source,
        )
        if published is not None:
            return published
        # Publish the app generation observed by this read's directory collection. The fact
        # stage may then replay a retained tree batch instead of walking the whole window
        # again while no AX notification has advanced the application epoch.
        release = tree_cache.publish(directory.get("appChange") if isinstance(directory, dict) else None)
        try:
            with window_family_pixel_time() if directory["platform"] == "macos" and view != "tree" else nullcontext():
                batch = await collect_window_batch(
                    self.windows, ui, request, directory, first, source, started=collected_started
                )
                notes, terminal = await finish_window_transition(self.windows, ui, request, batch, source)
                if terminal is not None:
                    return terminal
                displayed = displayed_members(batch)
                pixels = await window_images(controller, ui, request, batch, source, displayed)
            document = render_members(
                controller, ui, request, batch, displayed, pixels, source.launch_receipt(first),
                self.preparation, presentation_control,
            )
            # Keep the optional application root behind usable member content in the same budget.
            application = await application_content(
                controller, ui, request, batch.scope.directory, self.preparation, presentation_control,
            )
            observation = deliver_windows(
                controller, ui, request, batch, displayed, pixels, document, application, notes
            )
            # Decide what the caller's text delivery prints; the observation keeps its identity.
            return delivery_gate.note(controller, instance, view, observation, full=full)
        finally:
            tree_cache.release(release)
