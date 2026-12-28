"""Application startup preserves an exact installation across public observations."""

import asyncio
import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.client.computer import App, computer_for_controller
from computer_use.client.factory import session_controller
from computer_use.errors import ComputerUseError
from computer_use.interaction.query.instances.scope import resolve
from computer_use.interaction.read.acquisition.directory.service import NativeDirectory
from computer_use.interaction.read.accessibility.frame import NativeReadCapture
from computer_use.interaction.write.pipeline import WritePipeline
from computer_use.native.contracts import Binding, Cleanup, OpenedOperation
from computer_use.native.lifecycle import CallLifecycle
from computer_use.native.query.directory import applications_query, select_application
from computer_use.protocol.directory import decode_directory
from computer_use.protocol.execution import decode_inspect_query
from computer_use.session import operations
from compat_application_fixtures import directory as application_directory, surface as window
from compat_read_fixtures import children, element, snapshot

PATH = "/outside/Fixture.app"
INSTALLATION = dict(id="installed", displayName="Fixture", isRunning=False, identifier="fixture.app", path=PATH)
RUNNING = {**INSTALLATION, "id": "application", "isRunning": True}


def applications(*entries, **extra):
    return dict(session="session", applications=list(entries), stopReasons=[], **extra)


def directory(*items, focused=None):
    return application_directory(*items, focus=focused, application="application")


class LaunchPort:
    def __init__(self):
        self.capabilities = {"nativeCapture", "nativeApplicationRoots", "nativeApplicationPath"}
        self.connection = SimpleNamespace(
            session="session", session_identity=(1, "session"), platform="macos", capabilities=self.capabilities
        )
        self.calls = CallLifecycle(self)
        self.connect = AsyncMock(return_value=Binding("session", None, None, None))

    async def begin_read(self, target, timeout):
        self.calls.check_begin("read", "read", target)
        return OpenedOperation("read", target)

    async def finish(self, _token):
        return Cleanup.COMPLETE

    async def nodes(self, _token, target, _fields, _max_nodes, _max_depth, _timeout, **options):
        root = element(target.node, "AXWindow", "Open")
        root["properties"].append(children(["search"]))
        search = element("search", "AXTextField", "Search")
        tree = snapshot(target, nodes=[root, search], scope=options["scope_kind"])
        return NativeReadCapture(tree.capture)


def port():
    return LaunchPort()


def test_cold_absolute_selector_uses_exact_native_lookup():
    native = port()
    capabilities = native.connection.capabilities
    native.connection.capabilities = ()

    async def connect(_):
        native.connection.capabilities = capabilities
        return Binding("session", None, None, None)

    native.connect = connect
    native.directory = AsyncMock(return_value=applications(INSTALLATION, path=PATH))

    result = asyncio.run(NativeDirectory(native).applications(selector=PATH))

    assert result["applications"] == [INSTALLATION]
    assert native.directory.await_args.args[2] == {"kind": "applications", "path": PATH}


def test_absolute_startup_uses_the_installation_from_the_first_lookup(monkeypatch):
    controller = session_controller(port())
    choices = directory(window("one"), window("two"))
    controller.reader.directory.applications = AsyncMock(return_value=applications(INSTALLATION, path=PATH))

    # If the path (e.g. a symlink) changed after discovery, only the original
    # installation identity may reach the native launch unit.
    async def collect(read, query, **_):
        if query["kind"] == "surfaces":
            return choices
        return applications({**INSTALLATION, "id": "replacement"}, path=PATH)

    controller.reader.directory.collect = AsyncMock(side_effect=collect)
    controller.reader._startup_directory = AsyncMock(return_value=(RUNNING, choices))
    dispatch = AsyncMock(return_value=dict(dispatch="dispatched", detail="Started.", application=RUNNING))
    monkeypatch.setattr(WritePipeline, "run_in_call", dispatch)

    app = App(controller, {"selector": PATH}, _internal=True)
    result, _ = asyncio.run(resolve(controller, app, "tree"))

    assert result is choices
    assert dispatch.await_args.args[1].application == "installed"
    controller.reader.directory.applications.assert_awaited_once_with(selector=PATH)
    assert all(call.args[1]["kind"] != "applications" for call in controller.reader.directory.collect.await_args_list)


@pytest.mark.parametrize("effect", ["possible", "none"])
def test_observation_rechecks_an_uncertain_launch_without_repeating_it(monkeypatch, effect):
    controller = session_controller(port())
    choices = directory(window("one"), window("two"))

    async def collect(read, query, **_):
        if query["kind"] == "surfaces":
            assert query["application"] == "application"
            return choices
        if query.get("installation") == "installed":
            return applications(*running, installation="installed")
        return applications(INSTALLATION)

    running = []
    controller.reader.directory.applications = AsyncMock(return_value=applications(INSTALLATION))
    controller.reader.directory.collect = AsyncMock(side_effect=collect)
    refused = ComputerUseError(
        dict(code="execution_failed", target="application", effect=effect, detail="launch failed")
    )
    dispatch = AsyncMock(side_effect=refused)
    monkeypatch.setattr(WritePipeline, "run_in_call", dispatch)

    async def observe_twice():
        first = App(controller, {"selector": "Fixture"}, _internal=True)
        with pytest.raises(ComputerUseError) as initial:
            await resolve(controller, first, "tree")
        assert initial.value is refused
        # The next observation may use a newly constructed SDK wrapper.
        later = App(controller, {"selector": "Fixture"}, _internal=True)
        with pytest.raises(ComputerUseError) as pending:
            await resolve(controller, later, "tree")
        assert pending.value.code == ("observation_incomplete" if effect == "possible" else "execution_failed")
        assert dispatch.await_count == (1 if effect == "possible" else 2)
        if effect == "possible":
            running.append(RUNNING)
            recovered, _ = await resolve(controller, later, "tree")
            assert recovered is choices
            assert controller.state(later).application == "application"
            dispatch.assert_awaited_once()

    asyncio.run(observe_twice())


@pytest.mark.parametrize("evidence", ["exact", "partial", "omitted", "other", "collision", "old-driver"])
def test_fresh_text_app_after_positive_process_end_preserves_old_handles(monkeypatch, evidence, native_read):
    monkeypatch.setattr(operations, "_guard", None)
    native = port()
    if evidence != "old-driver":
        native.connection.capabilities.add("nativeApplicationLifetime")
    controller = session_controller(native)
    old = {**RUNNING, "id": "instance:original"}
    new = {**RUNNING, "id": "instance:replacement"}
    peer = {**RUNNING, "id": "instance:peer"}
    phase = "initial"
    current = directory(window("A"), focused="A")
    queries = []

    async def catalogue(_token, _target, query, _timeout):
        queries.append(query)
        if query["kind"] == "applications":
            if phase == "initial":
                rows = applications(old)
            elif phase == "ended" and evidence == "collision" and not query.get("includeEnded"):
                rows = applications(new, peer)
            else:
                rows = applications(INSTALLATION if phase == "ended" else new)
            if query.get("includeEnded"):
                rows["endedApplications"] = (
                    [peer["id"]] if evidence == "other"
                    else [] if evidence == "omitted"
                    else [old["id"]]
                )
                if evidence == "partial":
                    rows["stopReasons"] = ["An unrelated installation scan was incomplete"]
            return decode_directory({
                "kind": "applications", "platform": "macos", "observed": current["observed"], **rows,
            })
        if query["kind"] == "roots":
            return {"kind": "roots", "session": "session", "platform": "macos", "application": query["application"],
                    "roots": [], "stopReasons": [], "observed": current["observed"]}
        assert query["kind"] == "surfaces"
        if phase != "initial" and query["application"] == old["id"]:
            raise ComputerUseError({
                "code": "stale_target", "target": "application", "effect": "none", "detail": "application instance expired",
            })
        return {**current, "application": query["application"]}

    async def launch(_intent, target, *_args, **_options):
        nonlocal phase
        assert phase == "ended" and target.application == INSTALLATION["id"]
        phase = "relaunched"
        return {"dispatch": "dispatched", "detail": "Started.", "application": new}

    native.directory = catalogue
    controller.reader._startup_directory = AsyncMock(
        return_value=(new, {**current, "application": new["id"]})
    )
    dispatch = AsyncMock(side_effect=launch)
    monkeypatch.setattr(WritePipeline, "run_in_call", dispatch)
    with computer_for_controller(controller) as computer:
        original = computer.app("Fixture")
        observed = original.read()
        assert "Search" in observed.text
        ref = int(re.search(r"(\d+) (?:text field|text-field) .*Search", observed.text)[1])
        original_element = original.element(ref)
        old_window = next(iter(original._instance.windows))

        phase = "ended"
        assert not computer.list_apps()[0].is_running
        assert queries[-1].get("includeEnded", False) == (evidence != "old-driver")
        with pytest.raises(ComputerUseError, match="expired"):
            original.read()

        replacement = computer.app("Fixture")
        if evidence in ("omitted", "other", "old-driver"):
            assert replacement is original
            dispatch.assert_not_awaited()
            return
        assert replacement is not original
        if evidence == "collision":
            with pytest.raises(ComputerUseError) as rejected:
                replacement.read()
            assert rejected.value.code == "ambiguous_target"
            dispatch.assert_not_awaited()
            return

        assert "Search" in replacement.read().text
        assert controller.state(replacement).application == new["id"]
        assert controller.interfaces.windows.application_for_selector("session", "Fixture") is replacement._instance
        dispatch.assert_awaited_once()
        previous = len(queries)
        for action in (original.read, original_element.click, lambda: original.read(window=old_window)):
            with pytest.raises(ComputerUseError) as rejected:
                action()
            assert rejected.value.code == "stale_target"
        assert len(queries) == previous
        assert controller.state(original).application == old["id"]


def test_ended_application_wire_never_conflicts_with_live_rows():
    old = {**RUNNING, "id": "instance:original"}
    current = directory()
    wire = {
        "kind": "applications", "platform": "macos", "observed": current["observed"],
        **applications(old, endedApplications=[old["id"]]),
    }
    with pytest.raises(ValueError, match="conflicting ended application lifetime"):
        decode_directory(wire)


@pytest.mark.parametrize("selector", ("fixture.app", "instance:my-session:19"))
def test_cold_running_selector_does_not_depend_on_a_complete_installation_catalogue(selector, monkeypatch):
    native = port()
    native.capabilities.add("nativeRunningApplicationHint")
    row = {**RUNNING, "id": "instance:my-session:19"}

    async def discover(_operation, _target, query, *_):
        if query == {"kind": "applications", "runningHint": selector}:
            return applications(row, runningHint=selector)
        return {**applications(row), "stopReasons": ["application catalogue time budget; installed entries may be missing"]}

    native.directory = AsyncMock(side_effect=discover)

    controller = session_controller(native)
    app = App(controller, {"selector": selector}, _internal=True)
    choices = directory(window("one"))
    monkeypatch.setattr("computer_use.interaction.query.instances.scope.refresh", AsyncMock(return_value=choices))
    monkeypatch.setattr("computer_use.interaction.query.instances.scope.display_selection", lambda *_: None)
    result, _ = asyncio.run(resolve(controller, app, "tree"))
    assert result is choices and controller.state(app).running.application == row["id"]
    assert native.directory.await_count == 1
    assert native.directory.await_args.args[2] == {"kind": "applications", "runningHint": selector}


def test_running_hint_never_selects_an_arbitrary_process_or_replaces_path_and_launch_queries():
    caps = {"nativeRunningApplicationHint", "nativeApplicationPath"}
    for selector in ("fixture.app", "instance:one:1", "Fixture"):
        query = {"kind": "applications", "runningHint": selector}
        assert applications_query(selector, capabilities=caps) == decode_inspect_query(query) == query
    assert applications_query("Fixture") == applications_query(capabilities=caps) == {"kind": "applications"}
    assert applications_query(PATH, capabilities=caps) == {"kind": "applications", "path": PATH}
    assert applications_query(PATH, capabilities={"nativeRunningApplicationHint"}) == {"kind": "applications"}
    assert applications_query(installation="id", capabilities=caps) == {"kind": "applications", "installation": "id"}
    observation = directory()["observed"]
    hint = "fixture.app"
    query = {"kind": "applications", "runningHint": hint}
    wire = dict(query, platform="macos", observed=observation, **applications(RUNNING, {**RUNNING, "id": "second"}))
    with pytest.raises(ComputerUseError) as exc:
        select_application(decode_directory(wire), hint)
    assert exc.value.code == "ambiguous_target"
    for other in ({"path": PATH}, {"includeEnded": True}, {"windowSummary": True}, {"launchSelector": "Fixture"}):
        with pytest.raises(ValueError):
            decode_inspect_query({**query, **other})
    for other in ({"platform": "windows"}, {"endedApplications": []}, {"path": PATH}, {"scope": "runningWindows"}):
        with pytest.raises(ValueError):
            decode_directory({**wire, **other})
    # A running app named Fixture cannot override an installed bundle with that exact identifier.
    collision = {**INSTALLATION, "identifier": "Fixture"}
    full = applications(RUNNING, collision, runningHint="Fixture")
    assert select_application(full, "Fixture") == collision
    with pytest.raises(ComputerUseError) as exc:
        select_application({**full, "stopReasons": ["not complete"]}, "Fixture")
    assert exc.value.code == "observation_incomplete"


@pytest.mark.parametrize("allow_startup", [True, False])
def test_original_installation_can_start_again_after_confirmed_process_exit(monkeypatch, allow_startup):
    controller = session_controller(port())
    choices = directory(window("one"), window("two"))
    controller.reader.directory.applications = AsyncMock(return_value=applications(INSTALLATION))
    wire = {
        "kind": "applications", "platform": "macos", "observed": choices["observed"],
        **applications(INSTALLATION, installation=INSTALLATION["id"]),
    }
    with pytest.raises(ValueError, match="invalid exact application scope"):
        decode_directory({**wire, "applications": [{**INSTALLATION, "id": "different"}]})
    ended = decode_directory(wire)

    async def collect(_read, query, **_):
        return choices if query["kind"] == "surfaces" else ended

    controller.reader.directory.collect = AsyncMock(side_effect=collect)
    controller.reader._startup_directory = AsyncMock(return_value=(RUNNING, choices))
    failure = ComputerUseError(
        {"code": "execution_failed", "target": "application", "effect": "possible", "detail": "lost"}
    )
    started = {"dispatch": "dispatched", "detail": "Started.", "application": RUNNING}
    dispatch = AsyncMock(side_effect=[failure, started])
    monkeypatch.setattr(WritePipeline, "run_in_call", dispatch)

    async def retry():
        with pytest.raises(ComputerUseError):
            await resolve(controller, App(controller, {"selector": PATH}, _internal=True), "tree")
        dispatch.assert_awaited_once()
        later = App(controller, {"selector": PATH}, _internal=True)
        if not allow_startup:
            with pytest.raises(ComputerUseError, match="launch is disabled"):
                await resolve(controller, later, "tree", allow_startup=False)
            dispatch.assert_awaited_once()
            return
        directory_after, _ = await resolve(controller, later, "tree")
        assert directory_after is choices
        assert [call.args[1].application for call in dispatch.await_args_list] == ["installed", "installed"]

    asyncio.run(retry())


def test_expired_installation_does_not_trap_future_lookup_or_rebind_old_handle(monkeypatch):
    controller = session_controller(port())
    choices = directory(window("one"), window("two"))
    controller.reader.directory.applications = AsyncMock(
        side_effect=[applications(INSTALLATION), applications(RUNNING)]
    )
    controller.reader.directory.scoped_surfaces = AsyncMock(return_value=choices)
    stale = ComputerUseError({"code": "stale_target", "target": "application", "effect": "none", "detail": "expired"})

    async def collect(_read, query, **_):
        if query.get("installation") == "installed":
            raise stale
        return choices

    controller.reader.directory.collect = AsyncMock(side_effect=collect)
    lost = ComputerUseError(
        {"code": "execution_failed", "target": "application", "effect": "possible", "detail": "lost"}
    )
    dispatch = AsyncMock(side_effect=lost)
    monkeypatch.setattr(WritePipeline, "run_in_call", dispatch)

    async def verify():
        with pytest.raises(ComputerUseError, match="lost"):
            await resolve(controller, App(controller, {"selector": PATH}, _internal=True), "tree")
        with pytest.raises(ComputerUseError, match="expired"):
            await resolve(controller, App(controller, {"selector": PATH}, _internal=True), "tree")
        current, _ = await resolve(controller, App(controller, {"selector": PATH}, _internal=True), "tree")
        assert current is choices
        dispatch.assert_awaited_once()

    asyncio.run(verify())


def test_foreground_startup_returns_the_window_and_receipt_before_collecting_the_tree(monkeypatch):
    native = port()
    native.capabilities.add("nativeForegroundTreeV1")
    controller = session_controller(native)
    controller.input_mode = "foreground"
    app = App(controller, {"selector": PATH}, _internal=True)
    choices = directory(window("one"))
    controller.reader.directory.applications = AsyncMock(
        return_value=applications(INSTALLATION, path=PATH, platform="macos"),
    )
    controller.reader._startup_directory = AsyncMock(return_value=(RUNNING, choices))
    dispatch = AsyncMock(return_value={"dispatch": "dispatched", "detail": "Started.", "application": RUNNING})
    monkeypatch.setattr(WritePipeline, "run_in_call", dispatch)
    native.nodes = AsyncMock(side_effect=AssertionError("window contents requested before foreground preparation"))
    result, receipt = asyncio.run(resolve(controller, app, "tree", lookup_installed=True))
    assert result is choices and receipt["detail"] == "Started."
    assert controller.state(app).running.application == RUNNING["id"]
    assert app._instance.anchor.root.root_window == "one"
    dispatch.assert_awaited_once()
    assert dispatch.await_args.args[0].activate_on_launch
    native.nodes.assert_not_awaited()
