"""Discover exact visible-window references without opening either app body."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.client.computer import computer_for_controller
from computer_use.client.factory import session_controller
from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.native.contracts import Binding
from computer_use.protocol.directory import decode_directory
from computer_use.protocol.execution import decode_inspect_query

from regression.test_compat_d34_read_contracts import directory, window
from regression.test_compat_observation_budget_delivery import Port

pytestmark = pytest.mark.usefixtures("native_read")


def surface(window_id, title):
    return {
        **window(window_id, title=title), "node": None, "parentState": "unknown",
        "modal": None, "nativeWindow": True, "accessibility": False,
    }


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("prime_directory", [False, True])
def test_public_window_catalogue_keeps_same_name_instances_and_scopes_the_next_read(reverse, prime_directory):
    native = Port(SimpleNamespace(now=100.0), expired_at="none")
    native.capabilities.add("nativeWindowCatalogue")
    native.connect = AsyncMock(return_value=Binding("session", None, None, None))
    controller = session_controller(native)
    owned = directory(window("owned"), window("sibling"), focused="sibling")
    peer = surface("peer", "")
    target = surface("owned", "project.mlt")
    calls = []
    rows = [
        {"selector": "instance:peer", "window": peer, "appIsForeground": False},
        {
            "selector": "instance:owned",
            "window": target,
            "appIsForeground": True,
            "nativeIdentity": {"pid": 410321, "windowId": 590212},
        },
    ]
    if reverse:
        rows.reverse()

    async def discover(_token, binding, query, _timeout):
        calls.append(query)
        if query == {"kind": "applications"}:
            return decode_directory({
                "kind": "applications", "platform": "macos", "session": "session",
                "observed": owned["observed"], "stopReasons": [],
                "applications": [
                    {"id": item["selector"], "displayName": "Fixture", "isRunning": True,
                     "path": None, "identifier": None}
                    for item in rows
                ],
            })
        if query == {"kind": "windowCatalogue", "appName": "Fixture"}:
            assert binding == Binding("session", None, None, None)
            return decode_directory({
                "kind": "windowCatalogue", "platform": "macos", "session": "session",
                "observed": owned["observed"], "appName": "Fixture",
                "stopReasons": [],
                "windows": rows,
            })
        assert query["kind"] == "surfaces"
        assert query["application"] == "instance:owned"
        return {**owned, "application": query["application"]}

    native.directory = discover
    controller.desktop_reader.read = AsyncMock(side_effect=AssertionError("must not capture desktop pixels"))
    with computer_for_controller(controller) as computer:
        apps = computer.list_apps() if prime_directory else None
        catalogue = computer.list_windows(app_name="Fixture")
        assert len(catalogue.windows) == 2 and catalogue.stop_reasons == ()
        if apps is not None:
            assert [row.app_id for row in catalogue.windows] == [app.id for app in apps]
        new = next(row for row in catalogue.windows if row.app_is_foreground)
        old = next(row for row in catalogue.windows if not row.app_is_foreground)
        from computer_use.session.window_catalogue import native_window_identity

        assert native_window_identity(new) == (410321, 590212)
        assert native_window_identity(old) is None
        assert "nativeIdentity" not in new and "410321" not in str(catalogue) and "590212" not in str(catalogue)
        assert old.app_id != new.app_id and old.window_ref != new.window_ref
        assert old.title is None and old.app_is_foreground is False
        assert new.title == "project.mlt" and new.app_is_foreground is True
        prefix = [{"kind": "applications"}] if prime_directory else []
        assert calls == [*prefix, {"kind": "windowCatalogue", "appName": "Fixture"}]
        assert not native.queries
        assert len(native.finished) == len(calls)
        app = computer.app(new.app_id)
        observation = app.read(window=new.window_ref)
        assert "Search" in observation.text
        heading = observation.text.splitlines()[0]
        assert f"computer.app({new.app_id}).read(window={new.window_ref})" in heading
        assert "instance:owned" not in heading
        assert "instance:owned" in observation.read_details().text
        assert native.queries and all(query[0].root_window == "owned" for query in native.queries)
        assert sum(query["kind"] == "applications" for query in calls) == int(prime_directory)
        current_directory = app._instance.directory
        current_members = dict(app._instance.members)
        assert set(current_members) == {"owned", "sibling"}
        assert computer.list_windows(app_name="Fixture").windows == catalogue.windows
        assert app._instance.directory is current_directory
        assert app._instance.members == current_members
        controller.desktop_reader.read.assert_not_awaited()


@pytest.mark.parametrize("platform", ["macos", "windows", "linux"])
def test_public_window_catalogue_reports_unsupported_without_any_metadata_route(platform):
    native = Port(SimpleNamespace(now=100.0), expired_at="none")
    native.connection.platform = platform
    if platform == "linux":
        native.capabilities.add("nativeWindowCatalogue")
    native.connect = AsyncMock(return_value=Binding("session", None, None, None))
    native.directory = AsyncMock()
    controller = session_controller(native)
    with computer_for_controller(controller) as computer:
        with pytest.raises(ComputerUseError) as failure:
            computer.list_windows(app_name="Fixture")
        assert failure.value.code == "unsupported_operation"
    native.directory.assert_not_awaited()
    assert not native.queries


@pytest.mark.parametrize("isolated", ["nativeReadIsolation", "nativeVisualSurfaceQuery"])
def test_windows_legacy_catalogue_joins_the_original_window_identities_without_a_tree(isolated):
    native = Port(SimpleNamespace(now=100.0), expired_at="none")
    native.connection.platform = "windows"
    native.capabilities.update({"nativeDirectory", isolated})
    native.connect = AsyncMock(return_value=Binding("session", None, None, None))
    controller = session_controller(native)
    leases, requests = set(), []

    async def lookup(operation, _binding, query, _timeout):
        leases.add(operation)
        requests.append(query)
        if query["kind"] == "applications":
            return decode_directory({
                "kind": "applications", "platform": "windows", "session": "session", "scope": "runningWindows",
                "observed": directory()["observed"], "stopReasons": ["missing unrelated metadata"],
                "applications": [
                    {"id": key, "displayName": "Editor", "aliases": ["Fixture" if key != "other" else "Peer"],
                     "isRunning": True, "path": None, "identifier": None,
                     "windows": [{"selector": "instance:" + key, "window": key}]}
                    for key in ("one", "other", "two")
                ],
            })
        key = query["application"]
        assert key != "other"
        profile = {"includeAccessibility": False} if isolated == "nativeReadIsolation" else {"profile": "visual"}
        assert query == {"kind": "surfaces", "application": key, **profile}
        owned = surface(key, "Same title")
        if key == "two":
            owned["instance"] = "replacement"
        return {**directory(owned, surface("other", "Same title")), "application": key, "platform": "windows"}

    native.directory = lookup
    with computer_for_controller(controller) as computer:
        catalogue = computer.list_windows(app_name="fixture")
        (row,) = catalogue.windows
        assert row.title == "Same title" and row.app_is_foreground is None
        assert controller.interfaces.application(row.app_id)["selector"] == "one"
        assert "missing unrelated metadata" in catalogue.stop_reasons
        assert any("nativeWindowCatalogue" in reason for reason in catalogue.stop_reasons)
        assert len(requests) == 3 and len(leases) == 1
        assert not native.queries


@pytest.mark.parametrize("mode, supported", [("default", True), ("foreground", False), ("foreground", True)])
def test_windows_metadata_catalogue_reuses_the_application_and_distinguishes_its_windows(mode, supported):
    native = Port(SimpleNamespace(now=100.0), expired_at="none")
    native.connection.platform = "windows"
    native.capabilities.add("nativeWindowCatalogue")
    if supported:
        native.capabilities.add("nativeForegroundWindowCatalogueV1")
    native.connect = AsyncMock(return_value=Binding("session", None, None, None))
    controller = session_controller(native)
    controller.input_mode = mode
    requested = mode == "foreground" and supported
    entries = [
        {"selector": "application:a", "window": {**surface(k, "same"), "instance": "instance:" + k},
         "appIsForeground": True}
        for k in ("first", "second")
    ]
    answer = {
        "kind": "windowCatalogue",
        "appName": "Fixture",
        "session": "session",
        "platform": "windows",
        "windows": entries,
        "observed": directory(window("first"))["observed"],
        "stopReasons": ["one inaccessible window"],
    }

    async def lookup(_operation, _binding, query, _timeout):
        expected = {"kind": "windowCatalogue", "appName": "Fixture"}
        if requested:
            expected["includeForegroundWindow"] = True
            entries[0]["windowIsForeground"] = False
            entries[1]["windowIsForeground"] = True
        assert decode_inspect_query(query) == expected
        return decode_directory(answer)

    native.directory = lookup
    with computer_for_controller(controller) as computer:
        catalogue = computer.list_windows(app_name="Fixture")
        a, b = catalogue.windows
        assert set(a) == set(b) == {"app_id", "window_ref", "title", "app_is_foreground"}
        if requested:
            from computer_use.session.window_catalogue import is_foreground_window

            assert not is_foreground_window(a) and is_foreground_window(b)
        assert a.app_id == b.app_id and a.window_ref != b.window_ref
        assert catalogue.stop_reasons == ("one inaccessible window",)
        assert not native.queries
    with pytest.raises(ValueError):
        decode_directory({**answer, "windows": [entries[0], entries[0]]})


def test_app_discovery_reports_owned_visible_windows_in_one_metadata_query():
    native = Port(SimpleNamespace(now=100.0), expired_at="none")
    native.capabilities.add("nativeApplicationWindowSummary")
    native.connect = AsyncMock(return_value=Binding("session", None, None, None))
    rows = [
        ("a", "Fixture", {"count": 0, "titles": []}),
        ("b", "Fixture", {"count": 3, "titles": ["Document", "Long\n" + "x" * 70]}),
        ("c", "Unknown", None),
    ]

    async def discover(_token, _binding, query, _timeout):
        assert query == {"kind": "applications", "windowSummary": True}
        return decode_directory({
            "kind": "applications", "platform": "macos", "session": "session",
            "observed": {"id": "catalogue", "startedAt": 0, "completedAt": 1}, "stopReasons": [],
            "applications": [
                dict(id=key, displayName=name, isRunning=True, path=None, identifier=None,
                     **({"windowSummary": summary} if summary is not None else {}))
                for key, name, summary in rows
            ],
        })

    native.directory = AsyncMock(side_effect=discover)
    with computer_for_controller(session_controller(native)) as computer:
        empty, owner, unknown = computer.list_apps()
        assert empty.id != owner.id
        assert (empty.visible_window_count, owner.visible_window_count, unknown.visible_window_count) == (0, 3, None)
        assert owner.window_titles == ("Document", "Long " + "x" * 58 + "…")
        assert "0 windows" in repr(empty) and "Document" in repr(owner)
        assert "0 windows" not in repr(unknown)
        native.directory.assert_awaited_once()
        assert not native.queries


@pytest.mark.parametrize("scenario", [
    "unique", "ambiguous", "hidden exact name", "incomplete directory", "application query fails",
    "localized query fails", "cleanup unconfirmed", "installed scan incomplete", "entry limit",
])
def test_public_window_catalogue_resolves_only_a_unique_running_bundle_alias(scenario):
    native = Port(SimpleNamespace(now=100.0), expired_at="none")
    native.capabilities.add("nativeWindowCatalogue")
    native.connect = AsyncMock(return_value=Binding("session", None, None, None))
    controller = session_controller(native)
    owned = directory(window("config"), window("sibling"), focused="sibling")
    matching = {
        "selector": "instance:owned", "window": surface("config", "app.ini"),
        "appIsForeground": False,
    }
    unrelated = {"selector": "instance:peer", "window": surface("peer", "Other.ini"), "appIsForeground": True}
    calls = []

    async def discover(_token, _binding, query, _timeout):
        calls.append(query)
        if query["kind"] == "windowCatalogue":
            name = query["appName"]
            if name == "文本编辑" and scenario == "localized query fails":
                raise local_failure("window discovery is incomplete", "observation_incomplete")
            return decode_directory({
                "kind": "windowCatalogue", "platform": "macos", "session": "session",
                "observed": owned["observed"], "appName": name, "stopReasons": [],
                "windows": [unrelated, matching] if name == "文本编辑" else [],
            })
        if query == {"kind": "applications"}:
            if scenario in {"application query fails", "cleanup unconfirmed"}:
                failure = local_failure("application discovery is incomplete", "observation_incomplete")
                if scenario == "cleanup unconfirmed":
                    failure.scope_cleanup = "unknown"
                raise failure
            return decode_directory({
                "kind": "applications", "platform": "macos", "session": "session",
                "observed": owned["observed"],
                "stopReasons": {
                    "incomplete directory": ["directory unavailable"],
                    "installed scan incomplete": ["application catalogue time budget; installed entries may be missing"],
                    "entry limit": ["application catalogue entry limit"],
                }.get(scenario, []),
                "applications": [
                    {
                        "id": "instance:owned", "displayName": "文本编辑", "isRunning": True,
                        "path": None, "identifier": None, "aliases": ["TextEdit"],
                    },
                    {
                        "id": "instance:peer", "displayName": "TextEdit" if scenario == "hidden exact name" else "文本编辑",
                        "isRunning": True, "path": None, "identifier": None,
                        "aliases": ["TextEdit"] if scenario == "ambiguous" else [],
                    },
                ],
            })
        assert query["kind"] == "surfaces" and query["application"] == "instance:owned"
        return {**owned, "application": query["application"]}

    native.directory = discover
    controller.desktop_reader.read = AsyncMock(side_effect=AssertionError("must not capture desktop pixels"))
    with computer_for_controller(controller) as computer:
        if scenario == "cleanup unconfirmed":
            with pytest.raises(ComputerUseError) as failure:
                computer.list_windows(app_name="TextEdit")
            assert failure.value.scope_cleanup == "unknown"
            return
        observed = computer.list_windows(app_name="TextEdit")
        assert calls[:2] == [{"kind": "windowCatalogue", "appName": "TextEdit"}, {"kind": "applications"}]
        assert not native.queries
        controller.desktop_reader.read.assert_not_awaited()
        if scenario not in ("unique", "installed scan incomplete"):
            assert observed.windows == () and len(calls) == (3 if scenario == "localized query fails" else 2)
            if scenario == "incomplete directory":
                assert observed.stop_reasons == ("directory unavailable",)
            if scenario == "entry limit":
                assert observed.stop_reasons == ("application catalogue entry limit",)
            return
        (result,) = observed.windows
        assert result.title == "app.ini" and result.app_is_foreground is False
        assert controller.interfaces.references.resolve(result.app_id, "session").display_name == "文本编辑"
        assert calls[2:] == [{"kind": "windowCatalogue", "appName": "文本编辑"}]
        assert "Search" in computer.app(result.app_id).read(window=result.window_ref).text
        assert native.queries and all(query[0].root_window == "config" for query in native.queries)


def test_public_window_catalogue_resolves_bound_session_launch_name_during_supplement_busy():
    from computer_use.native.scopes import RunningApplication

    native = Port(SimpleNamespace(now=100.0), expired_at="none")
    native.connection.platform = "windows"
    native.capabilities.add("nativeWindowCatalogue")
    native.connect = AsyncMock(return_value=Binding("session", None, None, None))
    controller = session_controller(native)
    owned = directory(window("main"), window("save_as"), focused="save_as")
    busy_note = "UIA desktop metadata supplement is still answering an earlier read; using native window discovery for this read."

    def win_surface(window_id, title):
        return {**surface(window_id, title), "instance": "instance:code"}

    rows = [
        {"selector": "application:code", "window": win_surface("save_as", "Save As"), "appIsForeground": False},
        {
            "selector": "application:code",
            "window": win_surface("main", "Untitled-1 - Visual Studio Code"),
            "appIsForeground": False,
        },
        {
            "selector": "application:other",
            "window": {**surface("other", "Other"), "instance": "instance:other"},
            "appIsForeground": True,
        },
    ]

    async def discover(_token, _binding, query, _timeout):
        assert query["kind"] == "windowCatalogue"
        name = query["appName"]
        return decode_directory({
            "kind": "windowCatalogue", "platform": "windows", "session": "session",
            "observed": owned["observed"], "appName": name, "stopReasons": [busy_note],
            "windows": rows if name == "Code" else [],
        })

    native.directory = discover
    with computer_for_controller(controller) as computer:
        app = computer.app("Visual Studio Code")
        controller.state(app).running = RunningApplication("application:code", "Code", "session")
        observed = computer.list_windows(app_name="Visual Studio Code")
        assert [w.title for w in observed.windows] == ["Save As", "Untitled-1 - Visual Studio Code"]
