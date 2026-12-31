# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Translate public UI handles into scoped session reads, queries, and input."""

from __future__ import annotations

import asyncio
from contextlib import nullcontext
from dataclasses import replace
from string import ascii_lowercase
from time import monotonic
from typing import TYPE_CHECKING, cast

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.identity import FrozenRecord, freeze, freeze_result
from computer_use.interaction.agent.observations import current_observations
from computer_use.interaction.global_input import foreground_enabled
from computer_use.interaction.query.instances.membership import (
    ancestor,
    ancestry,
    in_scope,
    native_retained_input,
    retained_window_node,
)
from computer_use.interaction.query.instances.pipeline import ApplicationDiscoveryPipeline
from computer_use.interaction.query.instances.scope import (
    allowed,
    coalesce_menu_matches,
    connected_platform,
    display_selection,
    member_target,
    reconcile_lookup_source,
    refresh,
    resolve,
    retain_fixed_failure,
    validate_session,
)
from computer_use.interaction.read.acquisition.components.support import (
    expired_image_tree_scope,
    expired_image_trees,
    require_observation_session,
)
from computer_use.interaction.read.presentation.content import DisplayText, template
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.views.pipeline import InterfaceReadPipeline
from computer_use.interaction.read.views.publication import publish, publish_expired_trees, strict_public_directory
from computer_use.interaction.records import instance_state
from computer_use.interaction.requests import ExecuteAction, FindElement
from computer_use.interaction.write.ui.pipeline import InterfacePointerPipeline
from computer_use.native.contracts import Binding, Intent, Knowledge
from computer_use.native.preview import follow_window_preview
from computer_use.native.scopes import (
    FixedWindowInvalidated,
    FixedWindowUnconfirmed,
    QueryRootUnavailable,
    RunningApplication,
    window_binding,
)
from computer_use.pipeline import Contract, Effect
from computer_use.pipeline.core import Node
from computer_use.protocol.element_path import element_path
from computer_use.session.cursors import TextCursors
from computer_use.session.events import explicit_observation_completed, observation_completed
from computer_use.session.interfaces import (
    ApplicationEntry,
    ApplicationReferences,
    LookupContext,
    WindowIdentity,
    WindowLifetime,
)
from computer_use.session.operations import OperationDeadlineExceeded, current_operation_budget
from computer_use.session.window_catalogue import retain_foreground_window, retain_window_identity
from computer_use.session.windows import WindowReferences

from .requests import (
    ActOnElement,
    CloseWindow,
    DiscoverApps,
    DiscoverWindows,
    ObserveDesktop,
    ObserveDrag,
    ObserveElement,
    ObserveText,
    ObserveUI,
    ReopenApplication,
    ResolveElement,
    UIKeyboard,
    UIPointer,
)

if TYPE_CHECKING:
    from typing import Sequence

    from computer_use.interaction.agent.requests import InterfaceRequest
    from computer_use.interaction.controller import SessionController
    from computer_use.interaction.query.pipeline import QueryPipeline
    from computer_use.interaction.records import ElementSnapshot, UIHandle
    from computer_use.pipeline.core import Control, Step
    from computer_use.protocol.records import Record
    from computer_use.types import ActionResult, AppInfo, ElementPath, Observation, Point, TextPage, WindowCatalogue


class AgentInterfacePipeline:
    """Translate public UI operations into scoped session execution.

    Apps and request scopes supply instance membership; Element snapshots supply
    observed native bindings. This adapter resolves those scopes and retains
    the public references and cursors used by later calls.

    Attributes:
        controller: Session readers, native connection, and write entry point.
        references: Registry mapping public application numbers to application identities.
        text_cursors: Registry linking text continuation tokens to captured sources.
        discovery: Flow publishing application choices.
        read_pipeline: Flow observing App/window views and publishing their results.
        write: Shared action flow, entered after public-scope validation.
        lookup: Shared lookup flow, entered once for each observed scope.
    """

    def __init__(
        self,
        controller: SessionController,
        write: Step[ExecuteAction, ActionResult],
        lookup: QueryPipeline,
    ) -> None:
        self.controller = controller
        self.write = write
        self.lookup = lookup
        self.references = ApplicationReferences()
        self.windows = WindowReferences()
        controller.reader.window_registry = self.windows
        self.text_cursors = TextCursors()
        self.discovery = ApplicationDiscoveryPipeline(controller.reader.directory, self.references, self.windows)
        self.read_pipeline = InterfaceReadPipeline(controller)

    def application(self, ref: int) -> Record:
        """Create App initialization state from a published application choice.

        Args:
            ref: Integer application reference returned by discovery.

        Returns:
            Selector and native state for constructing the corresponding App handle.
        """
        from computer_use.session.state import AppState

        entry = self.references.resolve(ref, self.controller.transport.session)
        state = AppState(entry.selector)
        if entry.running:
            state.running = RunningApplication(entry.selector, entry.display_name, entry.session)
        return dict(selector=entry.selector, _nativeState=state, _identifier=entry.identifier)

    async def list_applications(self) -> list[AppInfo]:
        return await self.discovery.run()

    async def list_windows(self, app_name: str, *, focused_process: int | None = None) -> WindowCatalogue:
        if focused_process is None:
            catalogue = await self._window_catalogue(app_name)
        else:
            catalogue = await self.controller.reader.directory.window_catalogue(
                app_name, focused_process=focused_process
            )
        items = catalogue["windows"]
        display_name = catalogue["appName"]
        refs = self._publish_window_catalogue(items, catalogue["observed"], app_name=display_name)
        windows = []
        for index, item in enumerate(items):
            ref = refs.get(str(index))
            if ref is not None:
                app_entry = ApplicationEntry(catalogue["session"], item["selector"], display_name, True)
                app_id = self.references.publish(app_entry)
                title = item["window"]["title"] or None
                foreground = item["appIsForeground"]
                state = {True: "foreground app", False: "background app", None: "app foreground unknown"}[foreground]
                windows.append(FrozenRecord(
                    {"app_id": app_id, "window_ref": ref, "title": title, "app_is_foreground": foreground},
                    display=f"app={app_id} window={ref} {repr(title) if title else '<untitled>'} ({state})",
                ))
                if item.get("windowIsForeground") is True:
                    retain_foreground_window(windows[-1])
                if catalogue.get("platform") == "macos":
                    native = item.get("nativeIdentity")
                    retain_window_identity(windows[-1], native)
                    self.windows.retain_native_identity(ref, catalogue["session"], item["selector"], native)
        reasons = tuple(catalogue["stopReasons"])
        if len(windows) != len(items):
            reasons += ("Some matching windows no longer have a usable reference.",)
        rows = [str(window) for window in windows] or [f"No visible windows observed for {app_name!r}."]
        return FrozenRecord({"windows": tuple(windows), "stop_reasons": reasons}, display="\n".join((*rows, *reasons)))

    async def _window_catalogue(self, app_name: str):
        directory = self.controller.reader.directory
        options = {"include_foreground_window": True} if foreground_enabled(self.controller) else {}
        exact = await directory.window_catalogue(app_name, **options)
        if exact["windows"]:
            return exact

        bound = self.controller.bindings.bound_running(app_name, exact["session"])
        if bound is not None and bound.name.casefold() != app_name.strip().casefold():
            try:
                catalogue = await directory.window_catalogue(bound.name, **options)
            except ComputerUseError as error:
                if error.code == "observation_incomplete" and error.effect == "none" and error.scope_cleanup is None:
                    return exact
                raise
            if catalogue["session"] == exact["session"]:
                rows = [item for item in catalogue["windows"] if item["selector"] == bound.application]
                if rows:
                    return {**catalogue, "appName": app_name, "windows": rows}

        if exact["stopReasons"]:
            return exact

        try:
            applications = await directory.applications(running_only=True)
            if applications["session"] != exact["session"]:
                return exact
            # macOS collects running instances before applying the budget to the installed scan.
            reasons = [
                reason for reason in applications["stopReasons"]
                if reason != "application catalogue time budget; installed entries may be missing"
            ]
            if reasons:
                return {**exact, "stopReasons": reasons}
            running = [item for item in applications["applications"] if item["isRunning"]]
            if any(item["displayName"] == app_name for item in running):
                return exact
            matches = [item for item in running if app_name in item.get("aliases", ())]
            if len(matches) != 1:
                return exact
            match = matches[0]
            catalogue = await directory.window_catalogue(match["displayName"], **options)
        except ComputerUseError as error:
            # An inconclusive optional alias lookup cannot invalidate the exact result.
            if error.code == "observation_incomplete" and error.effect == "none" and error.scope_cleanup is None:
                return exact
            raise
        if catalogue["session"] != applications["session"]:
            return exact
        rows = [item for item in catalogue["windows"] if item["selector"] == match["id"]]
        return {**catalogue, "windows": rows}

    def _publish_window_catalogue(self, items, observed, *, app_name=None):
        # Both desktop pixels and metadata-only discovery publish the same
        # positive visible-window subset, never a complete AX directory.
        catalogues = {}
        names = {}
        for item in items:
            if "window" not in item or not item.get("selector"):
                continue
            selector = item["selector"]
            if selector not in catalogues:
                names[selector] = app_name if app_name is not None else item["app"]
                catalogues[selector] = dict(
                    kind="surfaces",
                    session=self.controller.transport.session,
                    platform=self.controller.transport.platform,
                    application=selector,
                    observed=observed,
                    surfaces=[],
                    focusedWindow=None,
                    rootDiscoveryComplete=False,
                    stopReasons=["desktop catalogue is a visible-window subset"],
                    provider=dict(status="notRequested", attribute=None, writeStatus=None),
                )
            catalogues[selector]["surfaces"].append(item["window"])
        by_selector = {}
        for selector, directory in catalogues.items():
            registered = self.windows.register_directory(directory, names[selector], identity_only=app_name is not None)
            by_selector[selector] = {window: int(ref) for ref, window in registered.items()}
        refs = {}
        for index, item in enumerate(items):
            if "window" not in item:
                continue
            registered = by_selector.get(item.get("selector"))
            if registered is None:
                continue
            ref = registered.get(item["window"]["window"])
            if ref is not None:
                refs[str(index)] = ref
        return refs

    async def read(
        self,
        ui: UIHandle,
        view: str,
        full: bool,
        menu_path: Sequence[str] | None,
        allow_foreground: bool | None = None,
        *,
        related=None,
        on_related=None,
        explicit_read: bool = False,
        explicit_window: bool = False,
    ) -> Observation:
        # A failed optional refresh can leave the previous window catalogue intact.
        # Keep it from becoming a new observation after the driver has changed.
        session = instance_state(ui).session
        generation = self.controller.transport.session_identity if session is not None else None

        def deliver(observation):
            require_observation_session(self.controller.port, session or instance_state(ui).session, generation)
            (explicit_observation_completed if explicit_read else observation_completed)(observation)

        def deliver_related(observation):
            if isinstance(observation, Exception):
                on_related(observation)
                return
            require_observation_session(self.controller.port, session or instance_state(ui).session, generation)
            on_related(observation["state"])
            observation_completed(observation)

        with expired_image_tree_scope(enabled=explicit_read and view == "both"):
            try:
                return await self.read_pipeline.run(
                    ui, view, full, menu_path, allow_foreground=allow_foreground, related=related,
                    on_observation=deliver, on_related=deliver_related if on_related is not None else None,
                    explicit_read=explicit_read, explicit_window=explicit_window,
                )
            except (FixedWindowInvalidated, FixedWindowUnconfirmed) as error:
                # A principal read performs its own later directory collection;
                # consume its exact root evidence just like the initial refresh.
                # pylint: disable-next=protected-access
                selection = self.controller.state(ui).selection or ui._instance.anchor
                if selection is not None:
                    # pylint: disable-next=protected-access
                    retain_fixed_failure(ui._instance, selection, error)
                raise
            except (ComputerUseError, TimeoutError) as error:
                trees = expired_image_trees(error)
                if trees:
                    return publish_expired_trees(self.controller, error, trees, explicit_observation_completed)
                raise

    async def read_desktop(self, view: str, full: bool) -> Observation:
        """Publish a desktop image or a selectable application directory.

        Args:
            view: Image/combined view, or tree for the application directory.
            full: Request a full observation from the publication service.

        Returns:
            Desktop observation assembled from the requested view.
        """
        screenshot, lines = None, []
        if view != "tree":
            try:
                self.controller.port.capture_references = self.windows.capture_references()
                observed = await self.controller.desktop_reader.read()
                self.controller.desktop.record(observed)
            except BaseException:
                self.controller.desktop.reset()
                raise
            screenshot = observed["screenshot"]
            # Publish the same public reference namespace as list_apps, without
            # another directory scan or an accessibility-tree prerequisite.
            applications = {}
            desktop = observed["observation"]
            for item in [desktop["frontmost"], *desktop["windows"]]:
                selector = item.get("selector") if item is not None else None
                if selector:
                    name = item.get("app", item.get("name"))
                    applications[selector] = self.references.publish(
                        ApplicationEntry(self.controller.transport.session, selector, name, True)
                    )
            window_refs = self._publish_window_catalogue(desktop["windows"], observed["observed"])
            document = observed["document"]
            lines.append(
                replace(
                    document,
                    parts=tuple(
                        replace(part, values=(*part.values, freeze(applications), freeze(window_refs)))
                        if isinstance(part, DisplayText) and part.kind == "desktop"
                        else part
                        for part in document.parts
                    ),
                )
            )
        if view == "tree":
            apps = await self.list_applications()
            lines.append("Desktop application directory (not a recursive system tree):")
            lines.extend(
                template(
                    "{0} {1!r} ({2}); computer.app({0})",
                    app.id,
                    app.display_name,
                    "running" if app.is_running else "installed",
                )
                for app in apps
            )
            if not apps:
                lines.append("No applications were discovered in the completed native directory.")
        return publish(
            self.controller, None, DisplayDocument.join(lines), screenshot, full=full, view="desktop",
            on_observation=explicit_observation_completed,
        )

    def validate_snapshot(self, ui: UIHandle, snapshot: ElementSnapshot, *, allow_unknown: bool = False) -> None:
        """Check that a retained element still belongs to the handle's scope.

        Args:
            ui: App/window view constraining the element's allowed membership.
            snapshot: Element identity and the scope recorded when it was observed.
            allow_unknown: Retain the original reference before discovery, or pass an
                exactly bound window/node to the native operation for final validation.
        """
        validate_session(self.controller, ui)
        target = snapshot["binding"]
        self.controller.validate_element(target)
        if getattr(ui, "_strict_window", False) and (
            # pylint: disable-next=protected-access
            window_binding(target) != ui._window_identity or snapshot.get("native_window_outside", False)
        ):
            raise local_failure("this element is outside the exact titled window", "stale_target")
        identity = snapshot.get("window_identity")
        # pylint: disable-next=protected-access
        if identity is None and snapshot.get("scope_kind") == "window":
            # A numbered reference may be used for the first time after the old
            # physical slot has been reused. Prefer its bound generation to the current surface.
            direct = WindowIdentity(target.root_window, target.surface, target.instance)
            if direct in instance_state(ui).evidence:
                identity = direct
        evidence = instance_state(ui).surface_evidence(target.surface, identity)
        invalid_identity = (
            True
            if (identity is not None and evidence is None)
            or (evidence is not None and evidence.lifetime is WindowLifetime.RETIRED)
            else False
        )
        if invalid_identity:
            raise local_failure(
                "the observed element window identity was retired",
                "stale_target",
            )
        if in_scope(ui, target.surface) and (evidence is None or evidence.membership is Knowledge.YES):
            if evidence is not None and "window_identity" not in snapshot:
                snapshot["window_identity"] = evidence.identity
            return
        # pylint: disable-next=protected-access
        if ui._anchor is None and target.root_window is None and snapshot.get("scope_kind") == "applicationContent":
            # The reference came from this App. Native read admission proves
            # the original application and the node's content membership.
            return
        if snapshot.get("scope_kind") == "applicationMenu" and "menu_window_identity" in snapshot:
            menu_window = snapshot["menu_window_identity"]
            if menu_window is None:
                # pylint: disable-next=protected-access
                if ui._anchor is None:
                    return
            else:
                # The containing window is part of this snapshot's provenance,
                # not whatever another menu read last recorded for the surface.
                from computer_use.interaction.query.instances.scope import require_identity

                require_identity(ui, menu_window, current=not allow_unknown)
                # pylint: disable-next=protected-access
                if ui._anchor is None or ancestor(ui._instance.directory, menu_window.window, ui._anchor):
                    return
        membership = evidence.membership if evidence is not None else Knowledge.NO
        # pylint: disable-next=protected-access
        if membership is Knowledge.YES and ui._anchor is not None:
            # pylint: disable-next=protected-access
            membership = ancestry(cast("DirectoryFacts", ui._instance.directory), evidence.identity.window, ui._anchor)
        if membership is Knowledge.UNKNOWN:
            if allow_unknown:
                return
            raise local_failure(
                "the retained element window membership is temporarily unconfirmed",
                "observation_incomplete",
            )
        raise local_failure(
            "this element is outside the allowed App/window scope",
            "stale_target",
        )

    async def element(
        self, ui: UIHandle, target: int | str | ElementPath, timeout_ms: int, control: Control, *, fresh: bool = False
    ) -> ElementSnapshot:
        """Resolve an observed number, exact name, or path within this UI view.

        Args:
            ui: App/window view constraining lookup and reference ownership.
            target: Integer reference, exact accessible name, or semantic path.
            timeout_ms: Total wait allowed for path lookup, in milliseconds.
            control: Parent execution metadata passed to each lookup child.

        Returns:
            The uniquely matched element's binding and retained observation sources.

        Raises:
            ComputerUseError: The reference is stale, lookup is ambiguous, or an
                incomplete scope prevents confirming a unique result.
        """
        # Exact types preserve scalar validation and identity contracts.
        # pylint: disable-next=unidiomatic-typecheck
        if type(target) is int:
            try:
                # pylint: disable-next=protected-access
                snapshot = cast("ElementSnapshot", ui._instance.refs[str(target)])
            except KeyError:
                raise local_failure(
                    "element reference was not observed in this application",
                    "stale_target",
                ) from None
            self.validate_reference_owner(ui, snapshot)
            return snapshot
        if not isinstance(target, (str, list)):
            raise local_failure(
                "element expects an integer, exact name, or path",
            )
        try:
            path = element_path([target] if isinstance(target, str) else target)
        except Exception as error:
            raise local_failure(str(error)) from error
        validate_session(self.controller, ui)
        # pylint: disable-next=protected-access
        instance = ui._instance

        def lookup_remaining():
            # This adapter also owns pure-Python polling. A loop with no native
            # query must not escape the parent operation's original clock.
            cancelled = getattr(control, "cancelled", None)
            if cancelled is not None and cancelled():
                raise asyncio.CancelledError("Element lookup cancelled")
            remaining = getattr(control, "remaining", None)
            if remaining is not None:
                available = remaining()
            else:
                budget = current_operation_budget()
                if budget is None:
                    return None
                available = budget.remaining()
            if available is not None and available < 1:
                raise OperationDeadlineExceeded("Element lookup exhausted its original operation budget")
            return available

        lookup_remaining()
        # Application aliases share the delivered lookup scope, or a semantic
        # result already returned within this host execution. This continuation
        # never advances model-delivery, image or default keyboard-input state.
        # A window scope uses its own menu view and always bounds window
        # lookup by its original root. Unreturned/background reads grant no
        # new name/path context. A retired popup is not
        # the App's lifetime: a fresh name query may use the App's already
        # actually delivered primary. A fixed Windows scope may
        # renew the UIA proxy of its original window only. Numbered references
        # keep their original binding. Input and image delivery do not advance.
        from computer_use.session.lookup_continuation import current_lookup_continuation

        # pylint: disable-next=protected-access
        anchor = ui._anchor
        continuation = current_lookup_continuation(instance) if anchor is None else None
        platform = getattr(self.controller.transport, "platform", None)
        first_scope = None
        initial = anchor is None and continuation is None and instance.lookup_context is None
        if initial and platform is None and instance.session is None:
            platform = await connected_platform(self.controller)
        windows = platform == "windows"
        if windows and initial:
            # An exact name/path can be the first call on a running App.
            # Discover its roots without launching, choosing a focus window,
            # publishing an observation or changing the default input scope.
            await resolve(self.controller, ui, "tree", allow_startup=False)
            instance = instance_state(ui)
            continuation = current_lookup_continuation(instance)
            if continuation is None and instance.lookup_context is None:
                first_scope = frozenset(WindowIdentity.of(item) for item in allowed(ui).values())
        if continuation is not None:
            lookup_context = continuation.context
        elif first_scope is not None:
            lookup_context = LookupContext(None)
        else:
            lookup_context = instance.lookup_context if anchor is None else ui.lookup_context
        lookup_windows = instance.delivered_lookup_windows | (
            continuation.windows if continuation is not None else frozenset()
        ) | (first_scope or frozenset())
        if anchor is None and lookup_context is None:
            raise local_failure(
                "this App has no delivered lookup scope",
                "stale_target",
            )
        if anchor is not None:
            from .scope import lookup_window

            # Acquire only the specified root's query facts inside this lookup.
            # No publication or change to the App's delivered default context.
            query_window = lookup_window(ui)
            source_owner = instance.owners.get(query_window)
            query = self.controller.state(source_owner).query_target if source_owner is not None else None
            if query is None or query.node is None:
                if instance.members.get(query_window, {}).get("node") is None:
                    await refresh(self.controller, ui, accessibility=True)
                for key, item in allowed(ui).items():
                    if item.get("node") is not None:
                        native = self.controller.state(instance.owners[key])
                        native.query_target = member_target(instance, item)
                        native.query_scope_kind = "window"
                        native.selection, native.observation = None, None
        menu_only = lookup_context.menu_only if lookup_context is not None else False
        content_owner = lookup_context.application_content if lookup_context is not None else None

        def observed_query(item):
            owner = instance.owners.get(item["window"])
            query = self.controller.state(owner).query_target if owner is not None else None
            return query is not None and query.node is not None and (
                query.session, query.instance, query.root_window, query.surface
            ) == (instance.session, item["instance"], item["window"], item["surface"])

        def lookup_sources():
            if first_scope is not None:
                # Search all members in the original App directory. Two
                # actual matches are ambiguous even if one has local focus.
                owners = [
                    instance.owners[key] for key, item in allowed(ui).items()
                    if WindowIdentity.of(item) in first_scope and observed_query(item)
                ]
                return owners, [] if owners else ["application"], None
            context = (
                # pylint: disable-next=protected-access
                lookup_window(ui) if ui._anchor is not None
                else lookup_context.window.window if lookup_context.window is not None else None
            )
            owners = list(lookup_context.menus) if lookup_context is not None else []

            # pylint: disable-next=protected-access
            if ui._anchor is None and not menu_only:
                reselected = False
                old = instance.members.get(context)
                previous_matches = (
                    lookup_context.window is not None
                    and old is not None
                    and WindowIdentity.of(old) == lookup_context.window
                )
                if not previous_matches or not observed_query(old):
                    # A delivered popup image/old child is not the App's lifetime.
                    # Use a current display root only if its semantic query scope
                    # was actually delivered, never an unseen pending observation.
                    current = display_selection(self.controller, instance, instance.directory)
                    replacement = instance.members.get(current.root.root_window) if current is not None else None
                    if (
                        replacement is not None
                        and WindowIdentity.of(replacement) in lookup_windows
                        and observed_query(replacement)
                    ):
                        context = replacement["window"]
                        owners = []
                        reselected = True
                if not reselected and lookup_context.window is not None:
                    from computer_use.interaction.query.instances.scope import require_identity

                    require_identity(ui, lookup_context.window)
            choices = {} if menu_only else allowed(ui)
            choices = {
                key: item
                for key, item in choices.items()
                if context is not None and ancestor(instance.directory, key, context)
            }
            incomplete = []
            if not menu_only and context is None and content_owner is None:
                incomplete.append("application")
            if not menu_only and context is not None and context not in choices:
                incomplete.append(context)
            for key, item in choices.items():
                owner = instance.owners.get(key)
                # A visual catalogue reports window geometry and identity without
                # asking AX for a node. Its node=None does not revoke the observed
                # query root held by this exact window lifetime. Native lookup
                # revalidates that root and still searches every relevant scope.
                query_available = observed_query(item)
                if query_available:
                    owners.append(owner)
                elif key == context and content_owner is None:
                    incomplete.append(key)
                # Ancillary name scopes come from owned AX query evidence. A new
                # child seen only as pixels is not a new required AX search scope;
                # every previously AX-observed descendant still participates.
            # pylint: disable-next=protected-access
            if content_owner is not None and ui._anchor is None:
                owners.append(content_owner)
            return owners, incomplete, context

        lookup_remaining()
        reconciled = False
        window_lookup = not menu_only and content_owner is None
        if windows and anchor is None and window_lookup:
            # An App read may have delivered just the Win32 window and pixels
            # while UIA was busy. Acquire the missing query root on demand,
            # without advancing input context or following the current focus.
            roots = first_scope if first_scope is not None else (lookup_context.window,)
            members = [item for item in allowed(ui).values() if WindowIdentity.of(item) in roots]
            if members and not any(item.get("node") is not None or observed_query(item) for item in members):
                await refresh(self.controller, ui, accessibility=True)
                reconciled = True
                if first_scope is None:
                    from computer_use.interaction.query.instances.scope import require_identity

                    require_identity(ui, lookup_context.window)
                members = [item for item in allowed(ui).values() if WindowIdentity.of(item) in roots]
            for item in members:
                if item.get("node") is not None and (first_scope is not None or not observed_query(item)):
                    native = self.controller.state(instance.owners[item["window"]])
                    native.query_target = member_target(instance, item)
                    native.query_scope_kind = "window"
        owners, incomplete, context = lookup_sources()
        reuse_observation = not fresh and first_scope is None
        if reuse_observation and owners and not incomplete:
            from computer_use.session.observed_lookup import resolve_observed

            cached = await resolve_observed(
                self.controller, instance, owners, path, lookup_remaining, current_lookup_continuation(instance),
                expand=self.lookup.expand_viewport if foreground_enabled(self.controller) else None,
            )
            if cached is not None:
                self.validate_snapshot(ui, cached)
                return cached
        from computer_use.native.query.graph import UnavailableRelationSlots
        from computer_use.session.observed_lookup import describe_published_name_candidates, invalidate_lookup_result

        matched = {}
        end = monotonic() + timeout_ms / 1000
        # Waiting belongs to the complete lookup, not its first member. A
        # toolbar with no match must not consume the deadline before the
        # already-observed document has even been searched.
        while True:
            lookup_remaining()
            invalidate_lookup_result(self.controller, instance, owners, path, current_lookup_continuation(instance))
            matched.clear()
            recovery = None
            for owner in dict.fromkeys(owners):
                lookup_remaining()
                try:
                    snapshot = await self.lookup.arun(
                        FindElement(owner, path, 0, False, strict_window=getattr(ui, "_strict_window", False)), control
                    )
                except ComputerUseError as error:
                    if error.code == "element_not_found":
                        continue
                    if isinstance(error, UnavailableRelationSlots):
                        describe_published_name_candidates(instance, error)
                    lost_root = isinstance(error, QueryRootUnavailable) or error.code == "stale_target"
                    if not reconciled and not menu_only and lost_root:
                        lookup_remaining()
                        if await reconcile_lookup_source(self.controller, ui, owner, context, error, lookup_windows):
                            recovery = error
                            break
                    raise
                binding = snapshot["binding"]
                matched[(binding.session, binding.surface, binding.node)] = snapshot
            if recovery is not None:
                reconciled = True
                owners, incomplete, context = lookup_sources()
                if not owners or incomplete:
                    raise recovery
                continue
            stop_search = bool(matched or incomplete) or not owners
            if stop_search or monotonic() >= end:
                break
            delay = min(0.025, max(0, end - monotonic()))
            remaining = lookup_remaining()
            if remaining is not None:
                delay = min(delay, remaining / 1000)
            await asyncio.sleep(delay)
        if len(matched) > 1:
            targets = (self.controller.state(owner).query_target for owner in owners)
            coalesce_menu_matches(instance, matched, targets)
        if len(matched) > 1:
            raise local_failure(
                "the name/path matches controls in several member windows",
                "ambiguous_target",
            )
        if incomplete:
            raise local_failure(
                "some member lookup scopes have not been observed or have no AX root",
                "observation_incomplete",
            )
        if not matched:
            raise local_failure(
                "no matching element in the completed observed scope",
                "element_not_found",
            )
        snapshot = next(iter(matched.values()))
        self.validate_snapshot(ui, snapshot)
        from computer_use.session.observed_lookup import remember_lookup_result

        remember_lookup_result(
            self.controller, instance, owners, path, snapshot, current_lookup_continuation(instance),
        )
        return snapshot

    def validate_reference_owner(self, ui: UIHandle, snapshot: ElementSnapshot) -> None:
        """Retrieve a known handle without claiming its target is still alive.

        The application's reference table establishes where the number came
        from. Construction grants neither input nor live read access. Those
        boundaries check current Window scope and lifetime, including ended
        descendants whose former ancestry is no longer in the directory. A
        failed write can then return its related observation in the same call.
        """
        target = snapshot["binding"]
        self.controller.validate_element(target)
        # pylint: disable-next=protected-access
        instance = ui._instance
        if instance.session is not None and instance.session != target.session:
            raise local_failure("element belongs to another session", "stale_target")

    @staticmethod
    def keyboard_context(ui: UIHandle, *, require_observed: bool = True) -> Binding:
        """Pin explicit Window or the last application context actually delivered."""
        from computer_use.interaction.query.instances.scope import require_identity

        # pylint: disable-next=protected-access
        instance = ui._instance
        fixed = getattr(ui, "_window_identity", None)
        if fixed is not None:
            # pylint: disable-next=protected-access
            root_identity = WindowIdentity(ui._anchor, fixed.surface, fixed.instance)
            require_identity(ui, root_identity)
            # pylint: disable-next=protected-access
            identity = ui._input_context or root_identity
            evidence = instance.evidence.get(identity)
            if evidence is not None and evidence.lifetime is WindowLifetime.RETIRED:
                # A completed close can end a delivered child before the
                # next observation is delivered. Keep the explicitly pinned
                # root; the normal write path still proves its live receiver.
                identity = root_identity
        else:
            identity = instance.input_context
        if identity is None:
            raise local_failure(
                "this App has no delivered input context",
                "stale_target",
            )
        require_identity(ui, identity)
        if require_observed and identity.window not in instance.observed:
            raise local_failure(
                "the selected input window has not been observed",
                "stale_target",
            )
        return Binding(instance.session, identity.instance, identity.window, identity.surface, None)

    def _application_command_target(self, ui: UIHandle, key: object) -> Binding | None:
        """Use the delivered menu scope for a windowless Command-letter shortcut."""
        if "nativeApplicationCommand" not in self.controller.transport.capabilities:
            return None
        if not isinstance(key, str) or len(key) != 7 or not key.startswith("super+"):
            return None
        if (
            key[-1] not in ascii_lowercase
            # pylint: disable-next=protected-access
            or ui._anchor is not None
            or getattr(ui, "_window_identity", None) is not None
        ):
            return None
        # pylint: disable-next=protected-access
        instance = ui._instance
        state = self.controller.state(ui)
        running, lookup = state.running, instance.lookup_context
        # StartingApplication and SelectedApplicationWindow represent other
        # lifecycle states and cannot admit a windowless command.
        # pylint: disable-next=unidiomatic-typecheck
        if type(running) is not RunningApplication or running.session != instance.session:
            return None
        if state.selection is not None or instance.anchor is not None or instance.input_context is not None:
            return None
        if instance.members or instance.evidence or instance.delivered_lookup_windows:
            return None
        if lookup is None or lookup.window is not None:
            return None
        if not lookup.menu_only or len(lookup.menus) != 1:
            return None
        source = self.controller.state(lookup.menus[0])
        target = source.query_target
        if source.running != running or source.query_scope_kind != "applicationMenu":
            return None
        if source.menu_window_identity is not None or target is None or target.session != running.session:
            return None
        if target.instance is None or target.surface is None:
            return None
        if target.root_window is not None or target.capture is not None:
            return None
        return replace(target, node=None)

    def _bound_window_input(self, ui: UIHandle, target: Binding, identity: WindowIdentity, key: object) -> bool:
        """A delivered root needs no child selection. Native input still proves the live boundary."""
        transport = self.controller.transport
        plain_key = isinstance(key, str) and "+" not in key
        if not native_retained_input(transport) and (not plain_key or getattr(transport, "platform", None) != "macos"):
            return False
        if (
            target != getattr(ui, "_window_identity", None)
            # pylint: disable-next=protected-access
            or ui._input_context != identity
            or not {"nativeWindowScope", "nativeKeyboardIntents"}.issubset(transport.capabilities)
        ):
            return False
        # pylint: disable-next=protected-access
        instance = ui._instance
        root = instance.members.get(identity.window)
        evidence = instance.evidence.get(identity)
        if root is None or evidence is None or evidence.membership is not Knowledge.YES:
            return False
        if transport.platform == "windows":
            # A delivered HWND has its own live validation, including a
            # visual-only root. A child receiver still needs live selection.
            return (
                root["nativeWindow"] and root["kind"] == "window" and root["parentState"] == "none"
                and evidence.lifetime is WindowLifetime.RETAINED and WindowIdentity.of(root) == identity
            )
        # A visual-only first read may still need the directory's provider opt-in.
        status = ((instance.directory or {}).get("provider") or {}).get("status")
        prepared = status in {"alreadyEnabled", "alreadyAttempted", "requestReturned", "unsupported"}
        if not prepared and not (
            plain_key and status == "notRequested" and "nativeWindowKeyProviderV1" in transport.capabilities
        ):
            return False
        content = root.get("content")
        return (
            root["nativeWindow"] and root["kind"] == "window" and root["parentState"] == "none"
            and (root["accessibility"] or (content is not None and content["evidence"] == "AXRole"))
        )

    @staticmethod
    def _refreshed_key_root(ui: UIHandle, selected: WindowIdentity, directory: DirectoryFacts) -> Binding | None:
        """Retain the caller's fixed root when the implicit receiver has ended."""
        fixed = getattr(ui, "_window_identity", None)
        if directory["platform"] != "macos" or fixed is None or fixed.root_window == selected.window:
            return None
        if any(item["window"] == selected.window for item in directory["surfaces"]):
            return None
        # pylint: disable-next=protected-access
        evidence = ui._instance.evidence.get(selected)
        # Match keyboard_context when this refresh first confirms closure.
        # The original root still needs current membership and native resolution.
        if evidence is not None and evidence.lifetime is WindowLifetime.RETIRED:
            return fixed
        if directory.get("focusedWindow") != fixed.root_window or evidence is None:
            return None
        if evidence.lifetime is not WindowLifetime.RETAINED or evidence.membership is not Knowledge.UNKNOWN:
            return None
        # pylint: disable-next=protected-access
        root = ui._instance.members.get(fixed.root_window)
        if root is None or not root["nativeWindow"] or not root["accessibility"]:
            return None
        if root["parentState"] == "none" and WindowIdentity.of(root) == WindowIdentity(
            fixed.root_window, fixed.surface, fixed.instance,
        ):
            return fixed
        return None

    async def keyboard(
        self, ui: UIHandle, method: str, parameters: Record, control: Control, *, global_input=False, target=None
    ) -> ActionResult:
        from computer_use.interaction.query.instances.scope import require_identity

        # Capture before a new query: neither focus changes nor hidden sampling
        # may turn this operation into input in another document.
        validate_session(self.controller, ui)
        intent = Intent({"type_text": "insert", "press_key": "key"}.get(method, method), parameters, global_input)
        implicit = target is None and not global_input
        select_key_context = implicit and method == "press_key"
        if select_key_context:
            command_target = self._application_command_target(ui, parameters.get("key"))
            if command_target is not None:
                return await self.write.arun(ExecuteAction(ui, intent, command_target), control)
        # pylint: disable-next=protected-access
        target = target or self.keyboard_context(ui, require_observed=ui._anchor is None)
        identity = WindowIdentity(target.root_window, target.surface, target.instance)
        bound = implicit and self._bound_window_input(ui, target, identity, parameters.get("key"))
        observations = current_observations(self.controller) if implicit else None
        with observations.receiver_scope() if observations is not None else nullcontext():
            directory = None if bound else await refresh(self.controller, ui)
            if observations is not None:
                refreshed, live = await observations.refresh_receiver(ui, directory)
        if observations is not None:
            if refreshed:
                # Re-evaluate the convenience receiver only. An Element never
                # inherits a new window from the preceding action.
                # pylint: disable-next=protected-access
                target = self.keyboard_context(ui, require_observed=ui._anchor is None)
                directory = live = instance_state(ui).directory
            elif directory is not None:
                directory = live
            target = observations.modal_receiver(ui, target, live)
            identity = WindowIdentity(target.root_window, target.surface, target.instance)
        if select_key_context and directory is not None:
            root = self._refreshed_key_root(ui, identity, directory)
            if root is not None:
                target = root
                identity = WindowIdentity(root.root_window, root.surface, root.instance)
        require_identity(ui, identity, current=True)
        # pylint: disable-next=protected-access
        if ui._anchor is not None and not ancestor(ui._instance.directory, identity.window, ui._anchor):
            raise local_failure(
                "the delivered receiver is no longer confirmed inside this fixed Window",
                "observation_incomplete",
            )
        return await self.write.arun(ExecuteAction(ui, intent, target), control)

    async def act_element(
        self, ui: UIHandle, snapshot: ElementSnapshot, intent: str, parameters: Record, control: Control,
        *, global_input=False, observe=True,
    ) -> ActionResult:
        """Validate an element and dispatch direct or current-container input.

        Args:
            ui: App/window view owning the element and its member-window scope.
            snapshot: Bound element and its container classification.
            intent: Requested operation, such as insert, replace, click, or key.
            parameters: Text, key, or other parameters for the operation.
            control: Parent execution metadata passed to the write child.

        Returns:
            Execution outcome reported by the session's write branch.
        """
        # The container hint selects forwarding only. Full replacement
        # always asks the original node for its own editing contracts.
        forward = (
            snapshot.get("container")
            and intent in ("insert", "paste", "key", "focus")
            and not (intent in ("insert", "paste") and parameters.get("text") == "")
        )
        return await self.write.arun(
            ExecuteAction(
                ui, Intent(intent, parameters, global_input), snapshot["binding"],
                forward_current=bool(forward), snapshot=snapshot, observe=observe
            ),
            control,
        )

    async def pointer(
        self, ui: UIHandle, intent: str, points: tuple[Point | ElementSnapshot, ...], options: Record, control: Control,
        *, global_input=False, image=None, observe=True,
    ) -> ActionResult:
        if intent == "key" and not foreground_enabled(self.controller):
            transport = self.controller.transport
            if global_input or transport.platform != "macos" or "nativeWindowPointKeyV1" not in transport.capabilities:
                raise local_failure(
                    "the backend cannot position a window key at an image point", "unsupported_operation"
                )
        if (
            intent == "click" and "pointerOnly" in options
            and self.controller.transport.platform not in ("macos", "windows")
        ):
            # Older coordinate-only adapters do not accept this wire option.
            options = {key: value for key, value in options.items() if key != "pointerOnly"}
        return await InterfacePointerPipeline(self.controller, self.write).run(
            ui, intent, points, options, control, global_input=global_input, image=image, observe=observe
        )

    async def read_element(
        self, ui: UIHandle, snapshot: ElementSnapshot, cursor: str | None, *,
        until_text: str | None = None, timeout_ms: int | None = None,
    ) -> Observation:
        from computer_use.interaction.read.element.agent import AgentElementReadPipeline

        self.validate_snapshot(ui, snapshot, allow_unknown=True)
        follow_window_preview(self.controller.transport, snapshot["binding"].surface)
        original = snapshot.copy()
        with self.controller.port.calls.limit(timeout_ms) if timeout_ms is not None else nullcontext() as available:
            if self._snapshot_needs_refresh(ui, original):
                await refresh(self.controller, ui)
            return await AgentElementReadPipeline(self.controller).run(
                ui, original, cursor, until_text=until_text, available=available, retained=snapshot
            )

    async def read_text(self, ui: UIHandle, snapshot: ElementSnapshot, cursor: str | None, length: int) -> TextPage:
        from computer_use.interaction.read.text.agent import AgentTextReadPipeline

        self.validate_snapshot(ui, snapshot, allow_unknown=True)
        follow_window_preview(self.controller.transport, snapshot["binding"].surface)
        if self._snapshot_needs_refresh(ui, snapshot):
            await refresh(self.controller, ui)
        return await AgentTextReadPipeline(self.controller, self.text_cursors).run(ui, snapshot, cursor, length)

    @staticmethod
    def _snapshot_needs_refresh(ui: UIHandle, snapshot: ElementSnapshot) -> bool:
        """Use the saved lifetime's evidence, not another window's surface slot."""
        # pylint: disable-next=protected-access
        if ui._instance.session is None:
            return False
        surface = snapshot["binding"].surface
        # pylint: disable-next=protected-access
        evidence = ui._instance.surface_evidence(surface, snapshot.get("window_identity"))
        return evidence is not None and evidence.membership is Knowledge.UNKNOWN or not in_scope(ui, surface)


def _scope_evidence(controller, request, error):
    """Keep early address failures visible without inventing a native command."""
    intent = getattr(request, "intent", None) or getattr(request, "method", None)
    if isinstance(request, ResolveElement):
        intent = "resolveElement"
    elif isinstance(request, CloseWindow):
        intent = "closeWindow"
    elif isinstance(request, ReopenApplication):
        intent = "reopen"
    address = (
        "desktop" if getattr(request, "global_input", False) else
        "element" if isinstance(request, (ResolveElement, ActOnElement)) else
        "window" if getattr(request, "window", None) is not None else "application"
    )
    decision = {
        "stage": "binding" if error.effect == "none" else "interruption",
        "address": address, "intent": intent, "reason": error.code, "remaining": (),
    }
    if not isinstance(request, ResolveElement):
        decision["dispatch"] = "notDispatched" if error.effect == "none" else "unknown"
    return {"global_input_allowed": controller.port.policy.allow_global_input, "attempts": (), "decisions": (decision,)}


class AgentDispatch(Node["InterfaceRequest", "AgentResult"]):
    """Dispatch public requests to the session's UI adapter.

    The request record selects an observation, lookup, or input operation.
    Its owner, target, and options become arguments to the corresponding adapter.

    Attributes:
        interfaces: Adapter with explicitly shared write and lookup child flows.
    """

    def __init__(self, interfaces: AgentInterfacePipeline) -> None:
        self.interfaces = interfaces
        self.children = (interfaces.write, interfaces.lookup)
        super().__init__("AgentInterface", Contract(object, object, frozenset(Effect)))

    async def _arun(self, request: InterfaceRequest, control: Control) -> AgentResult:
        api = self.interfaces
        owner = getattr(request, "owner", None)
        try:
            if (
                isinstance(request, (ObserveUI, ResolveElement, CloseWindow, UIKeyboard, UIPointer))
                or getattr(owner, "_window_title", None) is not None
            ):
                from .scope import request_scope

                owner = await request_scope(api.controller, owner, getattr(request, "window", None))
            return await self._dispatch(request, control, owner)
        except ComputerUseError as error:
            if (
                isinstance(error, (FixedWindowInvalidated, FixedWindowUnconfirmed))
                and getattr(owner, "_strict_window", False) and error.directory is not None
            ):
                error.directory = strict_public_directory(error.directory, owner.identity)
            missing_evidence = error.impact is None and error.action_receipt is None
            if (
                missing_evidence
                and isinstance(
                    request, (ResolveElement, ActOnElement, UIKeyboard, UIPointer, CloseWindow, ReopenApplication)
                )
                and getattr(api.controller.transport, "platform", None) == "windows"
            ):
                error.impact = freeze_result(_scope_evidence(api.controller, request, error))
            raise

    async def _dispatch(self, request: InterfaceRequest, control: Control, owner: UIHandle | None) -> AgentResult:
        api = self.interfaces
        if isinstance(request, ObserveUI):
            observations = current_observations(api.controller)
            if observations is not None and observations.pending is not None:
                return await observations.read(owner, request, api.read)
            return await api.read(
                owner, request.view, request.full, request.menu_path, request.allow_foreground,
                explicit_read=True, explicit_window=request.window is not None,
            )
        if isinstance(request, ObserveDesktop):
            return await api.read_desktop(request.view, request.full)
        if isinstance(request, ObserveDrag):
            remaining = control.remaining() if control.remaining is not None else None
            timeout = min(2000, remaining) if remaining is not None else 2000
            return await api.controller.port.drag_state(request.gesture_id, timeout_ms=timeout)
        if isinstance(request, ObserveElement):
            return await api.read_element(
                owner, request.snapshot, request.cursor, until_text=request.until_text, timeout_ms=request.timeout_ms
            )
        if isinstance(request, ObserveText):
            return await api.read_text(owner, request.snapshot, request.cursor, request.length)
        if isinstance(request, DiscoverApps):
            return await api.list_applications()
        if isinstance(request, DiscoverWindows):
            return await api.list_windows(request.app_name)
        if isinstance(request, ResolveElement):
            snapshot = await api.element(owner, request.target, request.timeout_ms, control, fresh=request.fresh)
            # Published element references are exact integers, matching the public selector contract.
            # pylint: disable-next=unidiomatic-typecheck
            if type(request.target) is int:
                if getattr(owner, "_strict_window", False):
                    api.validate_snapshot(owner, snapshot, allow_unknown=True)
                elif request.window is not None:
                    # The returned Element keeps its exact node and its App owner.
                    # Confirm the requested window here, before handing it off.
                    try:
                        api.validate_snapshot(owner, snapshot, allow_unknown=retained_window_node(owner, snapshot))
                    except ComputerUseError as error:
                        if error.code != "observation_incomplete":
                            raise
                        await refresh(api.controller, owner)
                        api.validate_snapshot(owner, snapshot)
            follow_window_preview(api.controller.transport, snapshot["binding"].surface)
            return snapshot
        if isinstance(request, ActOnElement):
            return await api.act_element(
                owner, request.snapshot, request.intent, request.parameters, control,
                global_input=request.global_input, observe=request.observe,
            )
        if isinstance(request, ReopenApplication):
            from computer_use.interaction.application_reopen import reopen_application

            return await reopen_application(api.controller, owner, api.read_pipeline.collect_resolved)
        if isinstance(request, CloseWindow):
            # pylint: disable-next=protected-access
            return await api.write.arun(ExecuteAction(owner, Intent("closeWindow"), owner._window_identity), control)
        if isinstance(request, UIKeyboard):
            return await api.keyboard(
                owner, request.method, request.parameters, control,
                global_input=request.global_input, target=request.target,
            )
        if isinstance(request, UIPointer):
            return await api.pointer(
                owner, request.intent, request.points, request.options, control,
                global_input=request.global_input, image=request.image, observe=request.observe,
            )
        raise TypeError("Unknown agent interface request")

    def _run(self, value: InterfaceRequest, control: Control) -> AgentResult:
        raise TypeError("Agent interface requests require arun()")


if TYPE_CHECKING:
    from computer_use.protocol.records import NativeDirectory as DirectoryFacts
if TYPE_CHECKING:
    from computer_use.interaction.records import AgentResult
