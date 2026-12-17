# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A dismissed ancillary window cannot poison a fresh lookup in its parent."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from compat_application_fixtures import directory, ref, setup, surface
from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.agent.scope import window_scope
from computer_use.interaction.query.instances.scope import member_target
from computer_use.interaction.read.views.window_parts import WindowPart, remember
from computer_use.native.scopes import QueryRootUnavailable
from computer_use.session.interfaces import WindowIdentity, WindowLifetime
from computer_use.session.operations import current_operation_budget, operation_budget


def context(*, parent_first=False):
    main, child = surface("a"), surface("child", parent="a")
    items = (main, child) if parent_first else (child, main)
    controller, app = setup(*items, surface("b"))
    fixed = window_scope(controller, app, ref(app, "a"))
    for item in items:
        remember(controller, fixed, WindowPart(member_target(app._instance, item)))
    return controller, app, fixed, main, child


@pytest.mark.parametrize("parent_first", [True, False])
@pytest.mark.parametrize("invalid_proxy", [True, False])
def test_fresh_lookup_discards_partial_matches_and_retries_only_the_surviving_scope(parent_first, invalid_proxy):
    controller, app, fixed, main, child = context(parent_first=parent_first)
    original = fixed.identity
    prior = app._instance.input_context
    attempts, budgets = [], []

    async def refresh(*_args):
        budgets.append(current_operation_budget())
        return directory(main, surface("b"), ended=[child], focus="b")

    async def lookup(request, control):
        assert control is outer and request.timeout_ms == 0
        budgets.append(current_operation_budget())
        root = controller._query_root(request.owner)
        attempts.append(root.root_window)
        if root.root_window == "child":
            if invalid_proxy:
                raise QueryRootUnavailable(root, native_domain="AXError", native_code=-25202)
            raise local_failure("native window no longer exists", "stale_target")
        return {"binding": replace(root, node="current" if "child" in attempts else "before-dismissal")}

    outer = object()
    controller.reader.directory._query = AsyncMock(side_effect=refresh)
    controller.interfaces.lookup = SimpleNamespace(arun=AsyncMock(side_effect=lookup))
    controller.engine.execute = AsyncMock()

    async def run():
        with operation_budget() as budget:
            snapshot = await controller.interfaces.element(fixed, "Destination", 0, outer, fresh=True)
            assert all(item is budget for item in budgets)
        return snapshot

    received = asyncio.run(run())
    assert received["binding"] == replace(member_target(app._instance, main), node="current")
    assert attempts == (["a", "child", "a"] if parent_first else ["child", "a"])
    assert fixed.identity == original and app._instance.input_context == prior
    assert app._instance.evidence[WindowIdentity.of(child)].lifetime is WindowLifetime.RETIRED
    controller.reader.directory._query.assert_awaited_once()
    controller.engine.execute.assert_not_awaited()


@pytest.mark.parametrize("mode", ["retained", "not_seen", "partial", "selected", "replacement", "permission"])
def test_inconclusive_child_and_directly_selected_root_errors_do_not_authorize_guessing(mode):
    controller, app, fixed, main, child = context()
    if mode == "selected":
        fixed = window_scope(controller, app, ref(app, "child"))
    after = directory(main, child)
    if mode in ("not_seen", "partial"):
        after = directory(main, partial=mode == "partial")
    if mode == "replacement":
        after = directory(surface("a", scope="replacement"), ended=[child, main])
    controller.reader.directory._query = AsyncMock(return_value=after)
    error = local_failure("specific error", "permission_denied" if mode == "permission" else "stale_target")
    lookup = AsyncMock(side_effect=error)
    controller.interfaces.lookup = SimpleNamespace(arun=lookup)
    with pytest.raises(ComputerUseError) as caught:
        asyncio.run(controller.interfaces.element(fixed, "Destination", 0, None, fresh=True))
    if mode != "replacement":
        assert caught.value is error
    assert controller.reader.directory._query.await_count <= 1
    if mode in ("selected", "permission"):
        controller.reader.directory._query.assert_not_awaited()
    lookup.assert_awaited_once()


@pytest.mark.parametrize("scope", ["fixed", "app"])
def test_new_descendant_is_included_and_unchanged_sibling_keeps_its_observation(scope):
    from computer_use.session.interfaces import LookupContext

    main = surface("a")
    child = surface("child", parent="a")
    sibling = surface("keep", parent="a")
    controller, app = setup(child, main, sibling)
    fixed = window_scope(controller, app, ref(app, "a"))
    for item in (child, main, sibling):
        remember(controller, fixed, WindowPart(member_target(app._instance, item)))
    app._instance.lookup_context = LookupContext(WindowIdentity.of(main))
    original = controller.state(app._instance.owners["keep"])
    observation = original.observation = object()
    next_child = surface("new", parent="a")
    controller.reader.directory._query = AsyncMock(return_value=directory(main, sibling, next_child, ended=[child]))
    seen = []

    async def lookup(request, _control):
        root = controller._query_root(request.owner)
        seen.append(root.root_window)
        if root.root_window == "child":
            raise local_failure("native window closed", "stale_target")
        if root.root_window == "keep":
            raise local_failure("no match", "element_not_found")
        return {"binding": replace(root, node="destination")}

    controller.interfaces.lookup = SimpleNamespace(arun=AsyncMock(side_effect=lookup))
    with pytest.raises(ComputerUseError) as caught:
        asyncio.run(controller.interfaces.element(app if scope == "app" else fixed, "Destination", 0, None, fresh=True))
    assert caught.value.code == "ambiguous_target"
    assert seen == ["child", "a", "keep", "new"]
    assert original.observation is observation
    controller.reader.directory._query.assert_awaited_once()
