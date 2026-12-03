# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

import asyncio
from collections import OrderedDict
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from computer_use.native.contracts import Binding
from computer_use.session.interfaces import WindowIdentity
from computer_use.session.observed_lookup import (
    captured_lookup_scopes,
    publish_lookup_scopes,
    remember_lookup_result,
    resolve_observed,
)

TARGET = Binding("session", "app", "window", "surface", "root")


@pytest.mark.parametrize("live_name_lookup", [False, True])
def test_supplemented_window_can_require_live_names_without_losing_numeric_refs(live_name_lookup):
    old = {"binding": replace(TARGET, node="old-match")}
    branch = replace(TARGET, node="branch")
    added = {"binding": replace(branch, node="new-match")}
    sibling = replace(TARGET, root_window="other", surface="other-surface", node="other-root")
    other = {"binding": replace(sibling, node="other-match")}
    state = SimpleNamespace(refs={"1": old, "2": added, "3": other}, lookup_captures=set(),
                            lookup_observations=OrderedDict(), lookup_results=OrderedDict())

    def tree(ref, token):
        capture = SimpleNamespace(resolve_observed=Mock(return_value=("matched", token, None)))
        return SimpleNamespace(backend="macos", capture=capture, refs={ref: token})

    broad_tree = tree("1", "old-match")
    branch_tree = tree("2", "new-match")
    sibling_tree = tree("3", "other-match")
    main_owner, sibling_owner = object(), object()
    scopes = {main_owner: SimpleNamespace(query_target=TARGET), sibling_owner: SimpleNamespace(query_target=sibling)}
    controller = SimpleNamespace(state=scopes.__getitem__)
    path = ({"name": "Same name"},)

    def remaining():
        return 500

    publish_lookup_scopes(state, captured_lookup_scopes(state, ((TARGET, broad_tree),), (broad_tree.capture,), 1, ()))
    remember_lookup_result(controller, state, (main_owner,), path, old)
    assert asyncio.run(resolve_observed(controller, state, (main_owner,), path, remaining)) is old

    trees = ((TARGET, broad_tree), (branch, branch_tree), (sibling, sibling_tree))
    options = {"live_name_windows": {WindowIdentity(TARGET.root_window, TARGET.surface, TARGET.instance)}}
    publish_lookup_scopes(state, captured_lookup_scopes(
        state, trees, tuple(snapshot.capture for _, snapshot in trees), 2, (), **(options if live_name_lookup else {}),
    ))
    assert not state.lookup_results
    assert asyncio.run(resolve_observed(controller, state, (main_owner,), path, remaining)) is (
        None if live_name_lookup else old
    )
    assert broad_tree.capture.resolve_observed.call_count == (0 if live_name_lookup else 1)
    branch_tree.capture.resolve_observed.assert_not_called()
    assert asyncio.run(resolve_observed(controller, state, (sibling_owner,), path, remaining)) is other
    assert state.refs == {"1": old, "2": added, "3": other}
