# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A Windows accessibility proxy and the original Win32 window have separate lifetimes."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from compat_application_fixtures import directory, ref, setup, surface
from computer_use import App
from computer_use.client.host import set_observation_handler
from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.scope import window_scope
from computer_use.interaction.read.views.publication import publish
from computer_use.native.scopes import QueryRootUnavailable
from computer_use.protocol.png import PNG
from computer_use.session.interfaces import LookupContext, WindowIdentity
from computer_use.session.lookup_continuation import current_lookup_continuation, lookup_continuation_scope
from computer_use.session.operations import current_operation_budget, operation_budget


def windows_lookup(*, exact=True, change="proxy"):
    original, peer = surface("a"), surface("b")
    controller, app = setup(original, peer)
    controller.port.connection.platform = "windows"
    if exact:
        app._window_title = "same title"
    scope = window_scope(controller, app, ref(app, "a"))
    updated = {**original, "node": "new-proxy"}
    if change == "different":
        updated = {**updated, "surface": "another-surface", "instance": "another-instance"}
    if change == "same":
        updated = original
    if change == "inaccessible":
        updated = surface("a", accessible=False)
    if change == "ended":
        updated = None
    catalog = directory(*([updated, peer] if updated else [peer]), focus="b")
    catalog["platform"] = "windows"
    refresh = controller.reader.directory.scoped_surfaces = AsyncMock(return_value=catalog)
    controller.engine.execute = AsyncMock()
    calls = []

    async def lookup(request, control):
        root = controller._query_root(request.owner)
        calls.append((root, current_operation_budget(), control))
        assert request.timeout_ms == 0
        if len(calls) == 1 or change == "twice":
            failed = replace(root, node="unrelated") if change == "other" else root
            raise QueryRootUnavailable(failed, native_domain="UIA", native_code=None)
        return {"binding": replace(root, node="text-box")}

    controller.interfaces.lookup = SimpleNamespace(arun=AsyncMock(side_effect=lookup))
    return controller, scope, calls, refresh


@pytest.mark.parametrize("exact", [True, False])
def test_fixed_windows_name_reacquires_only_its_original_uia_root(exact):
    controller, scope, calls, refresh = windows_lookup(exact=exact)
    window = scope.identity
    control = object()
    entry = {"binding": replace(scope._window_identity, node="previous-element")}
    scope._instance.refs["1"] = entry

    async def resolve():
        with operation_budget() as budget:
            result = await controller.interfaces.element(scope, [{"identifier": "first"}], 0, control)
            assert result["binding"] == replace(calls[0][0], node="text-box")
            assert calls == [
                (calls[0][0], budget, control),
                (replace(calls[0][0], node="new-proxy"), budget, control),
            ]
            assert await controller.interfaces.element(scope, 1, 0, control) is entry

    asyncio.run(resolve())
    assert entry["binding"].node == "previous-element" and window == scope.identity
    refresh.assert_awaited_once()
    assert refresh.await_args.kwargs["root_window"] == ("a" if exact else None)
    controller.engine.execute.assert_not_awaited()


@pytest.mark.parametrize("change", ["same", "different", "inaccessible", "ended", "other", "twice"])
def test_missing_uia_proxy_cannot_retarget_or_refresh_twice(change):
    controller, scope, calls, refresh = windows_lookup(change=change)
    with pytest.raises(ComputerUseError) as error:
        asyncio.run(controller.interfaces.element(scope, "Filter", 0, None))
    assert error.value.effect == "none"
    assert all(root.root_window == "a" and root.surface == "surface:a" for root, _, _ in calls)
    assert len(calls) == (2 if change == "twice" else 1)
    assert refresh.await_count == (0 if change == "other" else 1)
    controller.engine.execute.assert_not_awaited()


@pytest.mark.parametrize("change", ["ready", "different", "inaccessible"])
def test_name_after_partial_windows_read_can_acquire_the_exact_missing_root(change):
    controller, app = setup(surface("a", accessible=False), surface("b"))
    controller.port.connection.platform = "windows"
    instance = app._instance
    instance.directory["platform"] = "windows"
    window = WindowIdentity.of(instance.members["a"])
    instance.lookup_context = LookupContext(window)
    current = surface("a", scope="other" if change == "different" else "a", accessible=change != "inaccessible")
    catalog = directory(current, surface("b"), focus="b")
    catalog["platform"] = "windows"
    refresh = controller.reader.directory.scoped_surfaces = AsyncMock(return_value=catalog)

    async def lookup(request, control):
        root = controller._query_root(request.owner)
        assert (root.root_window, root.surface, root.node) == ("a", "surface:a", "node:a")
        return {"binding": replace(root, node="file-actions")}

    controller.interfaces.lookup = SimpleNamespace(arun=AsyncMock(side_effect=lookup))
    attempt = controller.interfaces.element(app, "File actions", 0, None)
    if change == "ready":
        assert asyncio.run(attempt)["binding"].node == "file-actions"
        controller.interfaces.lookup.arun.assert_awaited_once()
    else:
        with pytest.raises(ComputerUseError) as error:
            asyncio.run(attempt)
        assert error.value.effect == "none"
        controller.interfaces.lookup.arun.assert_not_awaited()
    refresh.assert_awaited_once()
    assert instance.input_context is None and instance.delivered_lookup_windows == set()


@pytest.mark.parametrize("count", [1, 2])
def test_tool_can_query_one_returned_window_before_mcp_delivers_its_partial_read(count):
    controller, app = setup(surface("a", accessible=False), surface("b", accessible=False))
    controller.port.connection.platform = "windows"
    instance = app._instance
    instance.directory["platform"] = "windows"
    visible = tuple(WindowIdentity.of(instance.members[k]) for k in ("a", "b")[:count])
    image = PNG(b"test")
    app._image = SimpleNamespace(identities=visible, png=image)
    app._context = None
    set_observation_handler(lambda _event: None)
    try:
        with lookup_continuation_scope():
            publish(controller, app, "UIA unavailable", image, directory=instance.directory, partial=True)
            scope = current_lookup_continuation(instance)
            if count == 1:
                assert scope is not None and scope.context.window == visible[0]
            else:
                assert scope is None
            assert instance.input_context is None and instance.delivered_image is None
            assert not instance.delivered_lookup_windows and not instance.delivered_observation_generation
    finally:
        set_observation_handler(None)


@pytest.mark.parametrize("matches", [("a",), ("b",), ("a", "b"), ()])
def test_first_windows_app_name_searches_the_running_application_without_an_extra_read(matches):
    controller, app = setup()
    controller.port.connection.platform = "windows"
    catalog = directory(surface("a"), surface("b"), focus="b")
    catalog["platform"] = "windows"
    refresh = controller.reader.directory.scoped_surfaces = AsyncMock(return_value=catalog)
    roots = []

    async def lookup(request, control):
        root = controller._query_root(request.owner)
        roots.append(root.root_window)
        if root.root_window not in matches:
            raise local_failure("no match here", "element_not_found")
        return {"binding": replace(root, node="file-actions")}

    controller.interfaces.lookup = SimpleNamespace(arun=AsyncMock(side_effect=lookup))
    attempt = controller.interfaces.element(app, [{"identifier": "File"}], 0, None)
    if len(matches) == 1:
        assert asyncio.run(attempt)["binding"].root_window == matches[0]
    else:
        with pytest.raises(ComputerUseError) as error:
            asyncio.run(attempt)
        assert error.value.code == ("ambiguous_target" if matches else "element_not_found")
    assert sorted(roots) == ["a", "b"]
    refresh.assert_awaited_once()
    assert app._instance.lookup_context is None and app._instance.input_context is None
    assert not app._instance.delivered_lookup_windows


def test_first_integer_does_not_discover_or_rebind_unseen_elements():
    controller, app = setup()
    controller.port.connection.platform = "windows"
    refresh = controller.reader.directory.scoped_surfaces = AsyncMock()
    with pytest.raises(ComputerUseError) as error:
        asyncio.run(controller.interfaces.element(app, 812, 0, None))
    assert error.value.code == "stale_target"
    refresh.assert_not_awaited()


def test_first_windows_name_can_recover_a_busy_root_without_searching_a_new_peer():
    controller, app = setup(surface("a", accessible=False))
    controller.port.connection.platform = "windows"
    busy = directory(surface("a", accessible=False), partial=True)
    ready = directory(surface("a"), surface("b"), focus="b")
    for item in (busy, ready):
        item["platform"] = "windows"
    refresh = controller.reader.directory.scoped_surfaces = AsyncMock(side_effect=[busy, ready])

    async def lookup(request, control):
        root = controller._query_root(request.owner)
        assert root.root_window == "a"
        return {"binding": replace(root, node="file-actions")}

    controller.interfaces.lookup = SimpleNamespace(arun=AsyncMock(side_effect=lookup))
    assert asyncio.run(controller.interfaces.element(app, "File actions", 0, None))["binding"].node == "file-actions"
    controller.interfaces.lookup.arun.assert_awaited_once()
    assert refresh.await_count == 2


def test_cancelled_first_name_lookup_does_not_start_discovery():
    controller, app = setup()
    controller.port.connection.platform = "windows"
    refresh = controller.reader.directory.scoped_surfaces = AsyncMock(return_value=directory(surface("a")))
    control = SimpleNamespace(cancelled=lambda: True)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(controller.interfaces.element(app, "File actions", 0, control))
    refresh.assert_not_awaited()


def test_first_name_negotiates_the_platform_before_using_a_new_session(monkeypatch):
    from regression.test_windows_application_directory import directory as applications

    controller, _ = setup()
    app = App(controller, {"selector": "WindowsTerminal"}, _internal=True)
    connection = controller.port.connection
    connection.session = connection.platform = None

    async def connect(timeout_ms):
        assert timeout_ms > 0
        connection.platform = "windows"
        connection.session = "session"

    async def lookup(request, control):
        return {"binding": replace(controller._query_root(request.owner), node="target")}

    connector = AsyncMock(side_effect=connect)
    monkeypatch.setattr(controller.port, "connect", connector)
    catalog = directory(surface("a"), application="application:fixture")
    catalog["platform"] = "windows"
    controller.reader.directory.applications = AsyncMock(return_value=applications())
    controller.reader.directory.scoped_surfaces = AsyncMock(return_value=catalog)
    controller.interfaces.lookup = SimpleNamespace(arun=AsyncMock(side_effect=lookup))
    assert asyncio.run(controller.interfaces.element(app, "Terminal", 0, None))["binding"].node == "target"
    connector.assert_awaited_once()
