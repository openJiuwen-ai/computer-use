# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Application discovery and independently retained fixed Window lifetimes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.global_input import foreground_enabled
from computer_use.interaction.query.instances.membership import ancestor, interaction_contains, retained_window_node
from computer_use.interaction.read.model import PreparedWindow, WindowSelectionRequired
from computer_use.interaction.records import instance_state
from computer_use.native.contracts import Binding, Knowledge
from computer_use.native.lifecycle import NativeClaimDeadline
from computer_use.native.query.directory import (
    SurfaceReadProfile,
    select_or_query_application,
)
from computer_use.native.scopes import (
    FixedWindowInvalidated,
    FixedWindowUnconfirmed,
    QueryRootUnavailable,
    RunningApplication,
    StartingApplication,
    window_binding,
)
from computer_use.protocol.session import NativeRequestDeadline
from computer_use.session.interfaces import (
    SurfaceOwner,
    WindowIdentity,
    WindowLifetime,
)
from computer_use.session.operations import current_operation_budget
from computer_use.session.state import AppState
from computer_use.session.surface_content import content_host, content_kind, display_host, transient_content

if TYPE_CHECKING:
    from computer_use.interaction.controller import SessionController
    from computer_use.interaction.records import UIHandle
    from computer_use.native.scopes import WorkingWindow
    from computer_use.protocol.records import SurfaceInfo
    from computer_use.session.interfaces import InstanceState


def member_target(instance: InstanceState, item: SurfaceInfo) -> Binding:
    return Binding(instance.directory["session"], item["instance"], item["window"], item["surface"], item["node"])


def coalesce_menu_matches(instance: InstanceState, matched, targets) -> None:
    """Keep the working-window binding for an exact, separately queried UIA popup."""
    if not any(snapshot.get("lookup_menu_nodes") for snapshot in matched.values()):
        return
    if not instance.directory or instance.directory.get("platform") != "windows":
        return
    live = set()
    for target in targets:
        if target is None or target.node is None:
            continue
        member = instance.members.get(target.root_window)
        if member is not None and target == member_target(instance, member):
            live.add(target.root_window)
    by_window = {s["binding"].root_window: s for s in matched.values()}
    for key, snapshot in tuple(matched.items()):
        window = snapshot["binding"].root_window
        if window not in live:
            continue
        item = instance.members[window]
        content = item.get("content") or {}
        host = content.get("host")
        if host not in live or host not in by_window or host == window:
            continue
        # Require two successful paths through the two identities of
        # this menu. Equal labels, bounds and owner HWNDs are insufficient.
        if content.get("kind") != "menu" or content.get("evidence") != "UIA.ControlType.Menu":
            continue
        if (
            item["node"] in snapshot.get("lookup_menu_nodes", ())
            and content.get("hostNode") in by_window[host].get("lookup_menu_nodes", ())
        ):
            del matched[key]


async def connected_platform(controller: SessionController) -> str:
    """Negotiate the platform if the first App operation needs it before discovery."""
    if controller.transport.platform is None:
        with controller.port.calls.claim(30000) as remaining:
            await controller.port.connect(remaining())
    return controller.transport.platform


def validate_session(controller: SessionController, ui: UIHandle) -> None:
    """Validate application session and this Window, never another display primary."""
    if controller.port.calls.retired:
        raise local_failure(
            "native session is retired after unconfirmed cleanup",
            "stale_target",
        )
    # pylint: disable-next=protected-access
    instance = ui._instance
    session = instance.session
    running = controller.state(ui).running
    if session is None and running is not None:
        session = running.session
    if session is not None:
        if session != controller.transport.session:
            raise local_failure("the application belongs to an expired session", "stale_target")
        application = running.application if running is not None else instance.selector
        if controller.interfaces.windows.application_ended(session, application):
            raise local_failure("the observed application lifetime expired", "stale_target")
    identity = getattr(ui, "_window_identity", None)
    if identity is not None:
        controller.validate_element(identity)
        # pylint: disable-next=protected-access
        require_identity(ui, WindowIdentity(ui._anchor, identity.surface, identity.instance))


def require_identity(ui: UIHandle, identity: WindowIdentity, *, current: bool = False) -> None:
    """Retained unknown identities can refresh; retired windows never come back."""
    # pylint: disable-next=protected-access
    evidence = ui._instance.evidence.get(identity)
    if evidence is None or evidence.lifetime is WindowLifetime.RETIRED:
        # A rebuilt dialog keeps its title but not its identity; tell the caller
        # how to recover instead of only that the handle is dead.
        raise local_failure(
            "the fixed Window identity no longer exists: the window was closed or rebuilt. "
            "Read the application again and use the window handle it returns.",
            "stale_target",
        )
    # pylint: disable-next=protected-access
    item = ui._instance.members.get(identity.window)
    if item is not None and WindowIdentity.of(item) != identity:
        raise local_failure(
            "the fixed Window identity changed: the window was replaced. "
            "Read the application again and use the window handle it returns.",
            "stale_target",
        )
    if current and evidence.membership is not Knowledge.YES:
        raise local_failure(
            "the fixed Window is not confirmed in the current application directory",
            "observation_incomplete",
        )


def retain_fixed_failure(instance: InstanceState, selection: WorkingWindow, error) -> None:
    """Retire or suspend just the exact fixed window named by native evidence."""
    if error.binding != selection.root:
        return
    identity = WindowIdentity(error.binding.root_window, error.binding.surface, error.binding.instance)
    if isinstance(error, FixedWindowInvalidated):
        instance.retire(identity)
    else:
        instance.unconfirm(identity)
    if instance.anchor is not None and instance.anchor.root == selection.root:
        instance.anchor = None


def display_selection(controller, instance, directory):
    """Choose an observation primary without granting a keyboard input target."""
    sources = {item["window"]: item for item in directory["surfaces"]}
    entries = {key: item for key, item in sources.items()
               if not transient_content(item) and content_host(item) not in sources}
    if not entries:
        # A menu-only/status-item application still has observable content.
        # Its heading remains a menu; choosing it does not promote a document.
        entries = {key: item for key, item in sources.items() if content_host(item) not in sources}
    working = {key: item for key, item in entries.items() if content_kind(item) != "application"}
    if working:
        entries = working
    classified = {key: item for key, item in entries.items() if content_kind(item) == "window"}
    if classified:
        entries = classified
    focused = display_host(sources, directory.get("focusedWindow"))
    if focused in entries:
        key = focused
    elif len(entries) == 1:
        key = next(iter(entries))
    else:
        roots = [key for key, item in entries.items() if item.get("parentState") == "none"]
        if len(roots) == 1 and all(ancestor(directory, key, roots[0]) for key in entries):
            # An attached panel does not turn its sole confirmed document family
            # into several independent App observation choices.
            key = roots[0]
        else:
            key = _retained_or_readable_window(instance, entries)
    if key is None:
        return None
    return controller.reader.select_working_window(directory["application"], instance.name, directory, key)


def _retained_or_readable_window(instance, entries):
    root = instance.anchor.root if instance.anchor is not None else None
    previous = entries.get(root.root_window) if root is not None else None
    readable = [key for key, item in entries.items() if item.get("node") is not None]
    if len(readable) == 1 and (previous is None or previous.get("node") is None):
        # A new readable form can replace a hidden launcher. The previous
        # display choice does not pin an App to the old root.
        return readable[0]
    if previous is not None:
        identity = WindowIdentity(root.root_window, root.surface, root.instance)
        if WindowIdentity.of(previous) == identity:
            return previous["window"]
    return None


def adopt(controller, ui, directory, selection=None):
    """Reconcile one application catalogue; a display selection is not its identity."""
    state = controller.state(ui)
    # pylint: disable-next=protected-access
    name = selection.name if selection is not None else state.name or ui._instance.name or str(state.selector)
    instance = controller.interfaces.windows.application(directory["session"], directory["application"], name)
    # pylint: disable-next=protected-access
    if ui._instance is not instance:
        # pylint: disable-next=protected-access
        ui._instance = instance
    aliases = controller.interfaces.windows.register_directory(directory, name)
    instance.windows = {int(ref): key for ref, key in aliases.items() if key in instance.members}
    state.running = RunningApplication(directory["application"], name, directory["session"])
    state.directory, state.refs, state.windows = directory, instance.refs, aliases
    # pylint: disable-next=protected-access
    if ui._anchor is None:
        state.selection = None
        controller.interfaces.windows.remember_application_selector(state.selector, instance)
        if selection is not None:
            instance.anchor = selection
    else:
        fixed = state.selection
        try:
            state.selection = controller.reader.select_working_window(
                # pylint: disable-next=protected-access
                directory["application"], name, directory, ui._anchor, previous=fixed
            )
        except (FixedWindowInvalidated, FixedWindowUnconfirmed) as error:
            if fixed is not None:
                retain_fixed_failure(instance, fixed, error)
            raise
        require_identity(
            # pylint: disable-next=protected-access
            ui, WindowIdentity(ui._anchor, state.selection.root.surface, state.selection.root.instance), current=True
        )
    for key, item in instance.members.items():
        identity = WindowIdentity.of(item)
        if instance.owner_identities.get(key) != identity:
            selected = controller.reader.select_working_window(directory["application"], name, directory, key)
            native_state = AppState(
                instance.selector,
                selection=selected,
                running=state.running,
                directory=directory,
                refs=instance.refs,
                windows=dict(aliases),
            )
            instance.owners[key] = SurfaceOwner(controller, native_state)
            instance.owner_identities[key] = identity
            instance.observed.discard(key)
        else:
            native_state = controller.state(instance.owners[key])
            native_state.directory, native_state.windows = directory, dict(aliases)
    return instance


async def sample_directory(controller, ui, *, accessibility=True, response_window=None):
    """Query without committing an optional probe as new input authority."""
    validate_session(controller, ui)
    state = controller.state(ui)
    # pylint: disable-next=protected-access
    instance = ui._instance
    running = state.running
    if running is None and instance.session is not None:
        running = RunningApplication(instance.selector, instance.name, instance.session)
    if running is None:
        raise local_failure("this UI has no observed application", "stale_target")
    profile = SurfaceReadProfile.RESPONSE if response_window is not None else SurfaceReadProfile.ACCESSIBILITY
    return await controller.reader.directory.scoped_surfaces(
        running.application,
        profile=profile if accessibility else SurfaceReadProfile.VISUAL,
        capabilities=controller.transport.capabilities,
        # pylint: disable-next=protected-access
        root_window=ui._anchor if accessibility and getattr(ui, "_strict_window", False) else response_window,
    )


async def refresh(controller, ui, *, accessibility=True, response_window=None):
    """Refresh facts within the retained scope without changing the delivered input context."""
    directory = await sample_directory(controller, ui, accessibility=accessibility, response_window=response_window)
    adopt(controller, ui, directory)
    validate_session(controller, ui)
    return directory


async def reconcile_lookup_source(controller, ui, owner, context, error, lookup_windows):
    """Reconcile one failed read-only name search, without retargeting any saved element."""
    # pylint: disable-next=protected-access
    instance = ui._instance
    failed = controller.state(owner).query_target
    if failed is None or failed.session != instance.session or instance.owners.get(failed.root_window) is not owner:
        return False
    proxy = isinstance(error, QueryRootUnavailable)
    if proxy and error.binding != failed:
        return False
    if error.effect != "none" or error.scope_cleanup is not None:
        return False
    # A failed AX proxy alone has no authority to retire a window. An App
    # lookup may recover a delivered primary; the fixed root stays fixed.
    # pylint: disable-next=protected-access
    anchor = ui._anchor
    refresh_proxy = proxy and (anchor is None or error.native_domain == "UIA" and failed.root_window == anchor)
    if refresh_proxy:
        controller.state(owner).query_target = None
        await refresh(controller, ui, accessibility=True)
        current = instance.members.get(failed.root_window)
        if current is not None and current.get("node") is not None and current["node"] != failed.node:
            same_surface = (current["instance"], current["surface"]) == (failed.instance, failed.surface)
            if same_surface and (anchor is not None or WindowIdentity.of(current) in lookup_windows):
                controller.state(owner).query_target = member_target(instance, current)
                return True
        return anchor is None

    # A transient child can close between the last observation and the first
    # query. Only an ended lifetime can remove that source from a unique-match
    # search. Missing catalogue entries and stale errors alone are insufficient.
    if (
        context not in instance.members or failed.root_window == context
        or not ancestor(instance.directory, failed.root_window, context)
    ):
        return False
    identity = WindowIdentity(failed.root_window, failed.surface, failed.instance)
    root = WindowIdentity.of(instance.members[context])
    await refresh(controller, ui, accessibility=True)
    evidence = instance.evidence.get(identity)
    current = instance.members.get(context)
    if evidence is None or evidence.lifetime is not WindowLifetime.RETIRED or current is None:
        return False
    if WindowIdentity.of(current) != root:
        return False
    # Include a newly observed AX descendant in the repeated search. It may
    # have a matching control of its own, even in a reused window slot.
    for key, item in allowed(ui).items():
        if key != context and item.get("node") is not None and ancestor(instance.directory, key, context):
            native = controller.state(instance.owners[key])
            if native.query_target is None or native.query_target.node is None:
                native.query_target = member_target(instance, item)
                native.query_scope_kind = "window"
                native.selection, native.observation = None, None
    return True


def _inconclusive_scope_refresh(error, root, platform):
    if not isinstance(error, ComputerUseError):
        return True  # The directory claim expired before it supplied a result.
    if error.effect != "none" or error.scope_cleanup is not None:
        return False
    if platform == "windows" and error.code in (
        "observation_unavailable", "unsupported_operation", "input_unavailable",
    ):
        return True
    if error.code != "observation_incomplete" and not isinstance(error, NativeRequestDeadline):
        return False
    return not isinstance(error, FixedWindowUnconfirmed) or error.binding == root


async def refresh_input_scope(controller, ui, *, root, accessibility, accepts_directory=None):
    """Refresh membership, allowing a retained native root to answer an inconclusive read."""
    try:
        return await refresh(controller, ui, accessibility=accessibility)
    except (ComputerUseError, NativeClaimDeadline) as error:
        if (
            root is None or controller.port.calls.retired
            or not _inconclusive_scope_refresh(error, root, getattr(controller.port, "platform", None))
        ):
            raise
        # The optional catalogue has its own claim. Recovery may consume only the
        # original operation's remaining time and must stay in the original session.
        budget = current_operation_budget()
        if budget is not None:
            budget.checkpoint()
        validate_session(controller, ui)
        directory = getattr(error, "directory", None) or instance_state(ui).directory
        if accepts_directory is not None and not accepts_directory(directory):
            raise
        return directory


async def refresh_element_scope(controller, ui, snapshots, primary, *, need_accessibility=False):
    """Refresh the scope of retained input nodes; native admission can verify exact same-window endpoints."""
    for snapshot in snapshots:
        controller.interfaces.validate_snapshot(ui, snapshot, allow_unknown=True)
    root = window_binding(primary)
    direct = all(
        window_binding(snapshot["binding"]) == root and retained_window_node(ui, snapshot) for snapshot in snapshots
    )
    directory = None
    if instance_state(ui).session is not None:
        directory = await refresh_input_scope(
            controller, ui, root=root if direct else None, accessibility=need_accessibility or not direct,
        )
    for snapshot in snapshots:
        controller.interfaces.validate_snapshot(
            ui, snapshot, allow_unknown=direct and retained_window_node(ui, snapshot)
        )
    return directory


async def resolve(controller, ui, view, *, lookup_installed=False, allow_startup=True, sampled=None):
    """Discover windows, select an observation primary, and retain exact targets."""
    validate_session(controller, ui)
    state = controller.state(ui)
    if isinstance(state.running, StartingApplication):
        return await observe_application(controller, ui, state.running, view)
    # pylint: disable-next=protected-access
    if state.running is not None or ui._instance.session is not None:
        if sampled is None:
            directory = await refresh(controller, ui, accessibility=view != "image")
        else:
            adopt(controller, ui, sampled)
            validate_session(controller, ui)
            directory = sampled
    else:
        # pylint: disable-next=protected-access
        selector = ui._instance.selector
        if controller.reader.pending_launch(selector) is not None:
            return await observe_application(controller, ui, selector, view, allow_launch=allow_startup)
        applications = await controller.reader.directory.applications(selector=selector)
        application, lookup = select_or_query_application(
            applications, selector, controller.transport.capabilities, lookup_installed=lookup_installed,
        )
        if lookup is not None:
            return await observe_application(
                controller, ui, selector, view, source_applications=applications, allow_launch=allow_startup,
            )
        if not application["isRunning"]:
            if not allow_startup:
                raise local_failure("The selected application is not running.", "input_unavailable")
            foreground = (
                lookup_installed and foreground_enabled(controller) and controller.transport.platform == "macos"
                and "nativeForegroundTreeV1" in controller.transport.capabilities
            )
            return await observe_application(
                controller, ui, selector, view, source_applications=applications, foreground=foreground,
            )
        state.running = RunningApplication(application["id"], application["displayName"], applications["session"])
        directory = await refresh(controller, ui, accessibility=view != "image")
    # pylint: disable-next=protected-access
    if ui._anchor is None:
        # pylint: disable-next=protected-access
        ui._instance.anchor = display_selection(controller, ui._instance, directory)
    return directory, None


async def observe_application(
    controller, ui, selector, view, *, source_applications=None, allow_launch=True, foreground=False,
):
    """Collect and adopt the current application scope, retaining any startup receipt."""
    state = controller.state(ui)

    def remember(scope):
        state.running = (
            scope
            if isinstance(scope, RunningApplication)
            else RunningApplication(scope.application, scope.name, scope.root.session)
        )

    platform = getattr(getattr(controller.reader, "port", None), "platform", None) or getattr(
        getattr(controller, "port", None), "platform", None
    )
    try:
        if platform == "windows":
            # UIA reads each HWND strictly. Launch and directory adoption are
            # enough here; member collection performs the one window read.
            prepared = await controller.reader.prepare_scope(
                selector, view=view, on_scope=remember, source_applications=source_applications,
                allow_launch=allow_launch, overview=False,
            )
            observed_directory, observed_selection, observed = prepared.directory, prepared.selection, prepared.launch
        else:
            # Startup can identify a window before the enclosing foreground read
            # raises it. Keep the launch receipt and collect its contents once.
            observed = await controller.reader.read(
                selector, view=view, overview=False, on_scope=remember, source_applications=source_applications,
                allow_launch=allow_launch, **({"foreground_launch": True} if foreground else {}),
            )
            observed_directory, observed_selection = observed.directory, observed.selection
            if isinstance(observed, PreparedWindow):
                observed = observed.launch
    except WindowSelectionRequired as choices:
        state.running = RunningApplication(choices.application, choices.display_name, choices.directory["session"])
        adopt(controller, ui, choices.directory)
        # pylint: disable-next=protected-access
        ui._instance.anchor = display_selection(controller, ui._instance, choices.directory)
        return choices.directory, choices.launch
    adopt(controller, ui, observed_directory, observed_selection)
    # pylint: disable-next=protected-access
    ui._instance.anchor = display_selection(controller, ui._instance, observed_directory)
    return observed_directory, observed


def allowed(ui):
    """Application catalogue, or one fixed Window and confirmed descendants."""
    # pylint: disable-next=protected-access
    instance = ui._instance
    if getattr(ui, "_strict_window", False):
        # pylint: disable-next=protected-access
        item = instance.members.get(ui._anchor)
        # pylint: disable-next=protected-access
        return {ui._anchor: item} if item is not None else {}
    return {
        key: item
        for key, item in instance.members.items()
        # pylint: disable-next=protected-access
        if ui._anchor is None or interaction_contains(instance.directory, key, ui._anchor)
    }
