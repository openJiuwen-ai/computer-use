# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Only an SDK window observation can supply a host preview target."""

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayDocument
from computer_use.interaction.read.presentation.headers import ImageHeader, InterfaceHeader, MemberHeading
from computer_use.session.observation import CapturedTextDocument
from computer_use_mcp.session import ExecutionSession


def test_window_selection_does_not_guess_from_focus_or_an_ambiguous_caption():
    from computer_use_mcp.output import observed_window

    def resolve(header):
        return observed_window(DisplayDocument((DisplayText("interface_header", (header,)),)))

    assert observed_window(CapturedTextDocument('Window 2: "Draft"')) is None
    first = MemberHeading(0, "Inbox", "a", True, True, True, None, "none", False, True, True)
    second = replace(first, ref=3, native_window="b", title="Draft", main=False, current=False, reported_input=False)
    wide = InterfaceHeader("Mail", "application", None, 0, 0, "member", (first, second), (), {}, 5)
    assert resolve(wide) is None
    scoped = replace(wide, scope="window", scope_root=3, windows=(replace(first, in_scope=False), second))
    assert resolve(scoped) == {"app": "Mail", "title": "Draft", "windowRef": 3, "appId": 5}
    # Identical labels prevent a new host binding, but cannot invalidate the
    # worker's own explicit window identity and its verified local image.
    twin = replace(scoped, windows=(scoped.windows[0], replace(second, title="Inbox")))
    document = DisplayDocument((DisplayText("interface_header", (twin,)),))
    assert observed_window(document, catalogue=True) == {
        "app": "Mail",
        "title": "Inbox",
        "windowRef": 3,
        "appId": 5,
    }
    for peer in (
        replace(second, title="Inbox"),
        replace(second, title=""),
        replace(second, scope_confirmed=False),
        replace(second, in_scope=False),
    ):
        assert resolve(replace(scoped, windows=(scoped.windows[0], peer))) is None


def test_a_single_scope_can_still_show_other_window_pixels():
    from computer_use_mcp.output import scoped_window_image

    first = MemberHeading(0, "Inbox", "a", True, True, True, None, "none", False, True, True)
    peer = replace(first, ref=3, native_window="b", title="Draft", in_scope=False)
    scoped = InterfaceHeader("Mail", "window", 0, 0, 0, "member", (first, peer), (), {}, 5)

    def matches(header, scope=scoped):
        document = DisplayDocument((DisplayText("interface_header", (scope,)), DisplayText("image_header", (header,))))
        return scoped_window_image(document, 0)

    origin = {"displayed": True, "scopeConfirmed": True, "ref": 0, "window": "a"}
    popup = dict(origin, ref=3, window="b")
    single = ImageHeader("single", (0,), True, (origin,), None)
    assert matches(single)
    composite = replace(single, kind="composite", windows=(0, 3), captures=(origin, popup))
    assert not matches(composite)
    attached = replace(scoped, windows=(first, replace(peer, parent_state="known", parent=0, in_scope=True)))
    assert matches(composite, attached)
    assert not matches(replace(composite, captures=(origin, dict(popup, scopeConfirmed=False))), attached)
    assert not matches(replace(single, captures=(dict(popup, ref=0),)), attached)
    assert not matches(replace(single, kind="partial", windows=(0,), captures=(origin, popup)))
    assert not matches(replace(single, captures=(dict(origin, scopeConfirmed=False),)))
    assert not matches(replace(single, windows=(3,), captures=(popup,)))


def test_window_without_ax_can_be_followed_only_via_its_confirmed_native_directory_member():
    from computer_use_mcp.output import observed_window

    def resolve(header, *, catalogue=True):
        document = DisplayDocument((DisplayText("interface_header", (header,)),))
        return observed_window(document, catalogue=catalogue)

    root = MemberHeading(4, "", "a", False, False, False, None, "unknown", None, True, False, content_kind="unknown")
    native = {"window": "a", "kind": "window", "nativeWindow": True}
    directory = {"surfaces": [native]}
    scoped = InterfaceHeader("Editor", "window", 4, None, None, "unknown", (root,), (), directory, 2)
    expected = {"app": "Editor", "title": "", "appId": 2, "windowRef": 4}
    assert resolve(scoped) == expected
    assert resolve(scoped, catalogue=False) is None
    for missing in ({"window": "b"}, {"nativeWindow": False}, {"kind": "menu"}):
        assert resolve(replace(scoped, directory={"surfaces": [native | missing]})) is None
    assert resolve(replace(scoped, windows=(replace(root, content_host=2),))) is None
    wide = replace(scoped, scope="application", scope_root=None)
    assert resolve(wide) == expected
    other = replace(root, ref=5, native_window="b", title="Notes", content_kind="window")
    assert resolve(replace(wide, windows=(root, other))) is None


@pytest.mark.usefixtures("native_read")
def test_worker_uses_scoped_observation_not_script_output(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    driver = Path(__file__).with_name("test_read_projection_budget.py").resolve()

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:

            async def execute(code):
                result = await session.execute(code)
                assert not result.get("isError"), result["content"]
                return result["_meta"]["computer-use"]

            inventory = await execute(
                "import sys\n"
                "from computer_use.native import connection\n"
                f"connection.native_driver = lambda: dict(command=sys.executable, args=[{str(driver)!r}, '8'])\n"
                "app = computer.app(computer.list_apps()[0].id)"
            )
            assert "observedWindow" not in inventory
            fake = """print('Window 9: "Fake", App: "Other" (window scope); computer.app(2).read(window=9).')"""
            expected = {"app": "Fixture app", "title": "Fixture window", "windowRef": 0, "appId": 0}
            first = await execute("obs = app.read()\n" + fake)
            assert first["observedWindow"] == expected
            assert "observedWindow" not in first["progress"]
            scoped = await execute("app.read(window=0)")
            assert scoped["observedWindow"] == expected
            assert "observedWindow" not in await execute("print(obs)\n" + fake)
            stale = await execute(
                "from computer_use.session.events import action_completed\n"
                "app.read(window=0)\n"
                "action_completed(dict(target='fixture', status='dispatched', detail='sent'))"
            )
            assert stale["observedWindow"] is None
            failed = await session.execute("app.read(window=0)\nraise ValueError('failed')")
            assert failed["isError"]
            assert "observedWindow" not in failed["_meta"]["computer-use"]
        finally:
            await session.close()

    asyncio.run(run())


_CATALOGUE = """
from computer_use.interaction.read.acquisition.directory.service import NativeDirectory
catalogue_calls = []
catalogue_mode = "ready"
async def catalogue(self, app_name):
    catalogue_calls.append(app_name)
    if catalogue_mode == "failed":
        raise RuntimeError("unavailable")
    def row(selector, key, title):
        window = dict(window=key, instance="instance", surface="surface", title=title, nativeWindow=True)
        return dict(selector=selector, window=window, appIsForeground=True)
    rows = [row("helper", "0", "Foreign process"), row("app", "other", "Fixture window")]
    if catalogue_mode == "duplicate":
        rows[0] = row("helper", "0", "Native title")
        rows.append(row("app", "0", "Native title"))
    if catalogue_mode == "native":
        rows[0] = dict(row("helper", "peer", "Fixture window"), nativeIdentity=dict(pid=452321, windowId=876543))
        rows.append(dict(row("app", "0", "Fixture window"), nativeIdentity=dict(pid=452322, windowId=123456)))
    if catalogue_mode in ("ready", "untitled"):
        rows.append(row("app", "0", "Native title" if catalogue_mode == "ready" else ""))
    return dict(session="fixture", platform="macos", appName=app_name, observed=dict(id="c", startedAt=1, completedAt=2),
                windows=rows, stopReasons=[])
NativeDirectory.window_catalogue = catalogue
"""


_EMPTY_AX_TITLE = """
request = connection.Connection.request
async def during_navigation(self, method, params, *args, **kwargs):
    result = await request(self, method, params, *args, **kwargs)
    if method == "inspect" and params["query"]["kind"] == "surfaces":
        return dict(result, surfaces=[dict(row, title="") for row in result["surfaces"]])
    return result
connection.Connection.request = during_navigation
"""

_NATIVE_WITHOUT_AX = """
with_title = connection.Connection.request
async def native_only(self, method, params, *args, **kwargs):
    result = await with_title(self, method, params, *args, **kwargs)
    if method == "inspect" and params["query"]["kind"] == "surfaces":
        content = dict(kind="unknown", host=None, evidence="unclassified")
        rows = [dict(row, node=None, accessibility=False, content=content) for row in result["surfaces"]]
        return dict(result, surfaces=rows)
    return result
connection.Connection.request = native_only
"""


@pytest.mark.usefixtures("native_read")
@pytest.mark.parametrize("opt_in", [False, True])
def test_catalogue_title_is_opt_in_and_bound_to_both_sdk_references(monkeypatch, tmp_path, opt_in):
    monkeypatch.setenv("COMPUTER_USE_LOG_DIR", str(tmp_path))
    monkeypatch.setenv("COMPUTER_USE_REALTIME_WINDOW_CATALOGUE", "1" if opt_in else "0")
    driver = Path(__file__).with_name("test_read_projection_budget.py").resolve()

    async def run():
        session = ExecutionSession(allow_global_input=False)
        try:

            async def execute(code):
                result = await session.execute(code)
                assert not result.get("isError"), result["content"]
                assert "Native title" not in str(result["content"]) and "Foreign process" not in str(result["content"])
                assert "452322" not in str(result["content"])
                return result["_meta"]["computer-use"]

            await execute(
                "import sys\nfrom computer_use.native import connection\n"
                f"connection.native_driver = lambda: dict(command=sys.executable, args=[{str(driver)!r}, '8'])\n"
                "app = computer.app(computer.list_apps()[0].id)\n" + _CATALOGUE
            )
            observed = await execute("app.read()\napp.read(window=0)\ncomputer = None")
            target = observed["observedWindow"]
            assert target["title"] == "Fixture window"
            assert target.get("catalogueTitle") == ("Native title" if opt_in else None)
            assert "catalogueTitle" not in str(observed["progress"])
            await execute(f"assert catalogue_calls == {['Fixture app'] if opt_in else []!r}")
            untitled = await execute("catalogue_mode = 'untitled'\napp.read(window=0)")
            assert untitled["observedWindow"].get("catalogueTitle") == ("" if opt_in else None)
            for mode in ("missing", "failed", "duplicate"):
                unavailable = await execute(f"catalogue_mode = {mode!r}\napp.read(window=0)")
                assert unavailable["observedWindow"].get("catalogueTitle") == ("" if opt_in else None)
            await execute("print('nothing to observe')")
            await execute(f"assert len(catalogue_calls) == {5 if opt_in else 0}")
            await execute(_EMPTY_AX_TITLE + "\ncatalogue_mode = 'ready'")
            for read in ("app.read(window=0, view='tree')", "app.read(view='tree')"):
                navigating = await execute(read)
                assert "observedImage" not in navigating
                expected = {**target, "title": ""} if opt_in else None
                assert navigating["observedWindow"] == expected
            hidden = await execute("catalogue_mode = 'missing'\napp.read(window=0)")
            expected = {**target, "title": "", "catalogueTitle": ""} if opt_in else None
            assert hidden["observedWindow"] == expected
            await execute(f"assert len(catalogue_calls) == {8 if opt_in else 0}")
            native = await execute("catalogue_mode = 'native'\napp.read(window=0)")
            if opt_in:
                assert native["observedWindow"]["nativeIdentity"] == {"pid": 452322, "windowId": 123456}
                assert native["observedWindow"]["catalogueTitle"] == ""
            else:
                assert native["observedWindow"] is None
            blank = await execute(_NATIVE_WITHOUT_AX + "\napp.read(window=0, view='tree')")
            assert blank["observedWindow"] == native["observedWindow"]
        finally:
            await session.close()

    asyncio.run(run())
