# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Application discovery and fixed Window reads with bounded related content."""

from __future__ import annotations

import asyncio
import time
import warnings
from contextlib import nullcontext
from dataclasses import replace
from typing import TYPE_CHECKING

from computer_use.errors import ComputerUseError
from computer_use.interaction.global_input import foreground_enabled
from computer_use.interaction.query.instances.scope import connected_platform, refresh, resolve, sample_directory
from computer_use.interaction.read.accessibility.preparation import PrepareSnapshotPipeline
from computer_use.interaction.read.acquisition.change_events import remember_application
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.acquisition.images.capture import window_family_pixel_time
from computer_use.interaction.read.app_read.startup_tree import (
    STARTUP_TREE_SETTLE_MS,
    launched_view_needs_settle,
    startup_document_unready,
)
from computer_use.interaction.read.delivery import repeat as delivery_gate
from computer_use.interaction.read.model import MenuAppObservation
from computer_use.native.preview import follow_window_preview
from computer_use.native.queries import foreground_tree, write_result_observation
from computer_use.native.query.directory import complete_surface_directory
from computer_use.native.scopes import FixedWindowUnconfirmed
from computer_use.pipeline.core import Control
from computer_use.session.events import sdk_delivers_observation
from computer_use.session.observation_data import observation_data
from computer_use.session.operations import current_operation_budget

from . import freshness
from .application_view import application_content, read_unselected
from .collection import observation_members
from .menus import InterfaceMenuPipeline
from .related import RelatedRead, original_lifecycle
from .source import observation_source
from .window_collection import collect_window_batch, raise_unrecoverable_observation_error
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

    async def _early_directory(self, ui, view, related):
        """A speculative sample must not retire a binding or publish an empty app."""
        controller, changes = self.controller, related.changes
        if view != "image" and changes.can_compare_tree:
            generation = controller.port.connection.session_identity
            try:
                sampled = await sample_directory(controller, ui, response_window=related.original.root_window)
            except (ComputerUseError, TimeoutError) as error:
                raise_unrecoverable_observation_error(controller, related.original.session, generation, error)
            else:
                ready = complete_surface_directory(sampled) and changes.can_start_tree(sampled)
                if (
                    ready and original_lifecycle(related.original, sampled, related.original_window) == "observed"
                    and not related.new_surfaces(sampled)
                ):
                    return sampled
        await changes.settle_response(controller)
        return None

    async def run(
        self,
        ui: UIHandle,
        view: str,
        full: bool,
        menu_path: Sequence[str] | None,
        *,
        allow_foreground: bool | None = None,
        related: RelatedRead | None = None,
        on_observation=None, on_related=None,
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
        # Follow-up observations must not steal focus back from a newly opened window.
        foreground_read = explicit_read and foreground_enabled(controller)
        # A live sample needs the foreground tree, not keyboard focus. Raising
        # its owner can dismiss a temporary editor before the tree is read.
        passive = foreground_read and allow_foreground is False
        visible = False
        if foreground_enabled(controller) and menu_path is None:
            platform = await connected_platform(controller)
            features = controller.transport.capabilities
            visible = (
                platform == "macos" and "nativeForegroundTreeV1" in features
                or platform == "windows" and foreground_read and view in ("tree", "both")
                and "nativeForegroundUiaV1" in features
            )
        changes = getattr(related, "changes", None)
        response = getattr(changes, "response", None)
        allow_replay = sdk_delivers_observation() and not foreground_read and not explicit_window
        try:
            if allow_replay and not tree_cache.forced_generation():
                replayed = await delivery_gate.replay(
                    controller, instance, view, full=full, menu_path=menu_path, related=related,
                )
                if replayed is not None:
                    return replayed
            sampled = None
            if response is not None and response.collecting_early():
                sampled = await self._early_directory(ui, view, related)
            # An explicit read joined to the Windows result needs the same
            # late window inventory as the automatic image. Keep its own
            # body profile and delivery options outside this narrow scope.
            joined = explicit_read and related is not None and controller.transport.platform == "windows"
            with (
                write_result_observation() if joined else nullcontext(),
                foreground_tree() if visible else nullcontext(),
            ):
                directory, first = await resolve(
                    controller, ui, view, lookup_installed=explicit_read and menu_path is None and not passive,
                    **({"allow_startup": False} if passive else {}),
                    **({"sampled": sampled} if sampled is not None else {}),
                )
            if response is not None and await response.check_presentation(controller, related, directory):
                # A presentation wait can change the recipient or replace
                # the newly discovered window. Collect current facts again.
                directory, first = await resolve(controller, ui, view, allow_startup=not passive)
        except ComputerUseError as error:
            source = observation_source(controller.transport.platform)
            explicit_fixed_read = isinstance(error, FixedWindowUnconfirmed) and explicit_read
            if explicit_fixed_read and view in ("image", "both") and (menu_path is None):
                recovered = await source.capture_omitted(controller, ui, error, view, full, on_observation)
                if recovered is not None:
                    return recovered
            await source.reconcile_close(controller, related, instance.directory, error)
            raise
        finally:
            if allow_foreground and not foreground_read:
                warning = observation_source(controller.transport.platform).foreground_read_warning
                if warning:
                    warnings.warn(warning, FutureWarning, stacklevel=2)
        source = observation_source(directory["platform"])
        prepare = (foreground_read and not passive) or (allow_foreground is True and directory["platform"] == "windows")
        async with source.prepared(controller, ui, directory, first, prepare) as preparation:
            already_front = (
                foreground_read and preparation is not None and preparation["foreground"]
                and preparation["activation"] == "notRequested" and preparation["raiseStatus"] == "notRequested"
            )
            if preparation is not None and not already_front:
                # Activation and window ordering can change geometry or modal membership.
                with foreground_tree() if visible else nullcontext():
                    directory, _ = await resolve(controller, ui, view)
                first = source.launch_receipt(first)
            track = (
                allow_replay and not visible and view == "tree" and menu_path is None and related is None
                and preparation is None and first is None and not directory.get("appChange")
                and tree_cache.enabled() and delivery_gate.enabled() and freshness.enabled()
                and "nativeReadEvents" in getattr(controller.transport, "capabilities", ())
            )
            if track and not full and not tree_cache.forced_generation():
                replayed = await delivery_gate.replay(controller, instance, view, full=False, directory=directory)
                if replayed is not None:
                    return replayed
            with (
                foreground_tree() if visible else nullcontext(),
                tree_cache.track_window() if track else nullcontext(),
            ):
                return await self.collect_resolved(
                    ui, view, full, menu_path, directory, first, preparation, related, on_observation,
                    on_related=on_related, explicit_read=explicit_read, explicit_window=explicit_window,
                )

    async def collect_resolved(
        self, ui, view, full, menu_path, directory, first, preparation, related, on_observation=None, *,
        on_related=None, explicit_read=False, explicit_window=False,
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
        # stage may then replay a retained tree batch instead of walking the whole window again
        # while no AX notification has advanced the application epoch.
        release = tree_cache.publish(directory.get("appChange") if isinstance(directory, dict) else None)
        shared = related is not None and explicit_read
        try:
            with window_family_pixel_time() if directory["platform"] == "macos" and view != "tree" else nullcontext():
                # Any tree accompanying an image-only request is automatic. It
                # must not query selection ranges merely to obtain the screenshot.
                with write_result_observation() if shared and view == "image" else nullcontext():
                    batch = await collect_window_batch(
                        self.windows, ui, request, directory, first, source, started=collected_started
                    )
                if shared:
                    # A new independent dialog belongs outside the explicitly
                    # selected window's tree, image coordinates and lookup context.
                    requested = observation_members(ui, None) if explicit_window else batch.scope.members
                    extras = batch.separate_related(requested)
                    if extras is not None:
                        supplementary = replace(
                            request, view=extras.plan.view, on_observation=on_related,
                            explicit_read=False, explicit_window=False,
                        )
                        owner = ui if getattr(ui, "_strict_window", False) else getattr(ui, "_app", ui)
                        try:
                            with write_result_observation():
                                await self.present(owner, supplementary, extras, source, None, presentation_control)
                        except (ComputerUseError, TimeoutError) as error:
                            # Optional text or popup delivery cannot veto a usable
                            # explicit image. Keep cleanup and session errors fatal.
                            if (
                                on_related is None or controller.port.calls.retired
                                or getattr(error, "scope_cleanup", None) is not None
                            ):
                                raise
                            if budget is not None:
                                budget.checkpoint()
                            on_related(error)
                        request = replace(request, related=None)
                observation = await self.present(ui, request, batch, source, first, presentation_control)
                observation = await self._settle_launched_view(
                    ui, request, directory, first, source, view, menu_path, presentation_control, observation,
                )
                return self._deliver_text(instance, request, observation)
        finally:
            tree_cache.release(release)

    def _deliver_text(self, instance, request, observation):
        # A launch retry or window transition can replace the initial directory.
        # Use the generation of the actual publication, including for internal waits.
        data = observation_data(observation) or {}
        generation = (data.get("directory") or {}).get("appChange")
        # The wait cursor tracks acquisition even when no SDK text is delivered.
        remember_application(generation)
        # MCP selects, compacts and acknowledges its own text. Rendering the raw
        # tree here would duplicate that work and advance an unseen baseline.
        if not sdk_delivers_observation() or request.explicit_window or data.get("partial"):
            return observation
        if generation is None and request.view == "tree":
            generation = delivery_gate.window_generation(data.get("directory"))
        return delivery_gate.note(
            self.controller, instance, request.view, observation, full=request.full, generation=generation,
        )

    async def _settle_launched_view(
        self, ui, request, directory, first, source, view, menu_path, control, observation,
    ):
        """Re-read a just-launched window while its document text is still a startup placeholder."""
        launch = source.launch_receipt(first)
        if launch is None:
            return observation
        text = getattr(observation, "text", "") or ""
        if not launched_view_needs_settle(launch, view, menu_path, text):
            return observation
        deadline = time.monotonic() + STARTUP_TREE_SETTLE_MS / 1000
        current = observation
        while startup_document_unready(getattr(current, "text", "") or "") and time.monotonic() < deadline:
            await asyncio.sleep(0.3)
            try:
                directory = await refresh(self.controller, ui, accessibility=view != "image")
                tree_cache.republish(directory.get("appChange") if isinstance(directory, dict) else None)
                with tree_cache.forced():
                    batch = await collect_window_batch(
                        self.windows, ui, request, directory, first, source, started=time.monotonic(),
                    )
                current = await self.present(ui, request, batch, source, first, control)
            except Exception:  # noqa: BLE001 - the launched observation remains usable if the later read fails
                return observation
        return current

    async def present(self, ui, request, batch, source, first, control):
        controller = self.controller
        notes, terminal = await finish_window_transition(self.windows, ui, request, batch, source)
        if terminal is not None:
            return terminal
        displayed = displayed_members(batch)
        pixels = await window_images(controller, ui, request, batch, source, displayed)
        document = render_members(
            controller, ui, request, batch, displayed, pixels, source.launch_receipt(first),
            self.preparation, control,
        )
        # Keep the optional application root behind usable member content in the same budget.
        application = await application_content(
            controller, ui, request, batch.scope.directory, self.preparation, control,
        )
        return deliver_windows(controller, ui, request, batch, displayed, pixels, document, application, notes)
