# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A Windows accessibility proxy and the original Win32 window have separate lifetimes."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from compat_application_fixtures import directory, ref, setup, surface
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.scope import window_scope
from computer_use.native.scopes import QueryRootUnavailable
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
