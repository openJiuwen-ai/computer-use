# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Window subscriptions must validate cached graphs before every reuse."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.errors import ComputerUseError
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.acquisition.facts.model import (
    CollectedFacts,
    FactProfile,
    FactReadRequest,
    FactScope,
)
from computer_use.interaction.read.acquisition.facts.passes import collect_native_facts
from computer_use.native.contracts import Binding
from computer_use.native.lifecycle import OperationLease
from computer_use.native.queries import foreground_tree, write_result_observation

ROOT = Binding("session", "app", "window", "surface", "root")


def capture(token="subscription:1", issues=()):
    return SimpleNamespace(
        capture=SimpleNamespace(
            session=ROOT.session,
            surface=ROOT.surface,
            change_token=token,
            roots=[ROOT.node],
            collection_issues=lambda: issues,
        )
    )


def plan(target=ROOT, **kwargs):
    lease = OperationLease("lease", replace(target, node=None), lambda: 5000)
    request = FactReadRequest(lease, node=target.node, scope_kind="window", **kwargs)
    return FactProfile(FactScope(request, target), ["Name"], 40, {"strict_window": True})


@pytest.fixture(params=["windows", "linux", "other"])
def port(monkeypatch, request):
    tree_cache.clear()
    monkeypatch.setenv("COMPUTER_USE_TREE_CACHE", "1")
    wait = AsyncMock(return_value={"reason": "timeout", "events": []})
    yield SimpleNamespace(
        platform=request.param,
        capabilities={"nativeReadEvents"},
        nodes=AsyncMock(side_effect=lambda *args, **kw: capture()),
        wait_for_change=wait,
    )
    tree_cache.clear()


def collect(port, profile=None):
    read = collect_native_facts.create(reader=SimpleNamespace(port=port))
    return asyncio.run(read(profile or plan(), None))


def test_same_window_validates_subscription_without_recollecting(port):
    first = collect(port)
    second = collect(port)
    assert isinstance(second, CollectedFacts) and second.reply is first.reply
    assert second.profile is not first.profile
    port.nodes.assert_awaited_once()
    port.wait_for_change.assert_awaited_once_with("lease", ROOT, "subscription:1", 1, 100)


@pytest.mark.parametrize(
    "reason,events",
    [
        ("event", ["property"]),
        ("event", ["structure"]),
        ("event", ["focus"]),
        ("event", ["selection"]),
        ("event", ["text"]),
        ("unavailable", []),
        ("timeout", ["property"]),
    ],
)
def test_invalidation_requires_new_graph_and_rebases(port, reason, events):
    port.nodes.side_effect = [capture(), capture("subscription:2")]
    first = collect(port)
    port.wait_for_change.return_value = {"reason": reason, "events": events}
    second = collect(port)
    assert second.reply is not first.reply
    port.wait_for_change.return_value = {"reason": "timeout", "events": []}
    assert collect(port).reply is second.reply
    assert port.wait_for_change.await_args.args[2] == "subscription:2"


def test_cold_subscription_and_bad_capture_cannot_seed_cache(port):
    port.nodes.side_effect = [capture(None), capture(issues=[("partial", "budget exhausted")]), capture()]
    for _ in range(3):
        collect(port)
    port.wait_for_change.assert_not_awaited()
    assert port.nodes.await_count == 3


def test_cache_bound_to_profile_window_and_session(port):
    collect(port)
    collect(port, plan(max_nodes=15))
    for field in ("session", "surface", "root_window", "instance", "node"):
        collect(port, plan(replace(ROOT, **{field: "different"})))
    port.wait_for_change.assert_not_awaited()
    assert port.nodes.await_count == 7


def test_write_and_forced_read_never_replay(port):
    collect(port)
    with write_result_observation():
        collect(port)
    with tree_cache.forced():
        collect(port)
    tree_cache.forget_target(ROOT)
    collect(port)
    assert port.nodes.await_count == 4
    port.wait_for_change.assert_not_awaited()


def test_no_subscription_support_or_disabled_cache(port, monkeypatch):
    port.capabilities.clear()
    collect(port)
    collect(port)
    port.capabilities.add("nativeReadEvents")
    monkeypatch.setenv("COMPUTER_USE_TREE_CACHE", "0")
    collect(port)
    collect(port)
    assert port.nodes.await_count == 4
    port.wait_for_change.assert_not_awaited()


def test_inflight_probe_cannot_survive_a_write_on_another_connection(port):
    first = collect(port)

    async def dispatch(*args):
        tree_cache.forget_target(replace(ROOT, session="writer"))
        return {"reason": "timeout", "events": []}

    port.wait_for_change.side_effect = dispatch
    assert collect(port).reply is not first.reply
    assert port.nodes.await_count == 2
    assert tree_cache.stats()["entries"] == 0


def test_ttl_is_not_extended_by_reuse(port, monkeypatch):
    now = 0.0
    monkeypatch.setattr(tree_cache, "time", SimpleNamespace(monotonic=lambda: now))
    first = collect(port)
    now = 0.75
    assert collect(port).reply is first.reply
    now = 1.25
    assert collect(port).reply is not first.reply
    port.wait_for_change.assert_awaited_once()


def test_explicit_element_reads_and_short_budgets_never_probe(port):
    first = collect(port)
    profile = plan()
    request = profile.scope.request
    for lease in (replace(request.read, target=ROOT), replace(request.read, remaining=lambda: 50)):
        changed = replace(profile.scope, request=replace(request, read=lease))
        assert collect(port, replace(profile, scope=changed)).reply is not first.reply
    port.wait_for_change.assert_not_awaited()


@pytest.mark.parametrize("port", ["windows"], indirect=True)
@pytest.mark.parametrize("root_lease", [True, False])
def test_desktop_window_root_checks_subscription_in_one_input_epoch(port, root_lease):
    profile = plan()
    request = profile.scope.request
    request = replace(request, read=replace(request.read, target=ROOT) if root_lease else request.read, node=None)
    scope = replace(profile.scope, request=request)
    visible = FactProfile(scope, ["Name"], 40, {"visible_only": True, "strict_window": True})
    epoch = object()
    # Older drivers do not observe all the state needed for a desktop poll.
    with tree_cache.desktop_observation(epoch):
        assert collect(port, visible).reply is not collect(port, visible).reply
    port.capabilities.add("nativeReadChangePollV1")
    with tree_cache.desktop_observation(epoch) as initial:
        first = collect(port, visible)
        assert not initial.verified
        assert initial.sampled_at is not None
        assert tree_cache.desktop_candidate(epoch)
        assert not tree_cache.desktop_candidate(object())
    with tree_cache.desktop_observation(epoch) as live:
        tree_cache.record_batch(None, first)
        assert live.sampled_at is not None and not live.verified
    with foreground_tree(), tree_cache.desktop_observation(epoch) as sample:
        assert collect(port, visible).reply is first.reply
        assert sample.verified
        assert sample.sampled_at is None
        port.wait_for_change.assert_awaited_once_with("lease", ROOT, "subscription:1", 0, 100)
        # An element detail or a non-foreground read is not a window sample.
        detail = replace(scope, request=replace(request, scope_kind=None))
        for other in (replace(visible, scope=detail), replace(visible, options={})):
            assert collect(port, other).reply is not collect(port, other).reply
        assert not sample.verified
    with tree_cache.desktop_observation(epoch) as invalidated:
        port.wait_for_change.return_value = {"reason": "event", "events": ["selection"]}
        changed = collect(port, visible)
        assert changed.reply is not first.reply
        assert not invalidated.verified
        assert invalidated.sampled_at is not None
        collect(port, visible)
        assert invalidated.sampled_at is None
        port.wait_for_change.return_value = {"reason": "timeout", "events": []}
    with tree_cache.desktop_observation(object()):
        assert collect(port, visible).reply is not changed.reply
        assert tree_cache.stats()["entries"] == 1
        assert not tree_cache.desktop_candidate(epoch)
    if root_lease:
        assert collect(port, visible).reply is not collect(port, visible).reply


def test_directory_generation_takes_precedence_over_window_capability(port):
    reset = tree_cache.publish({"session": ROOT.session, "incarnation": "app", "token": "app:1"})
    try:
        first = collect(port)
        assert collect(port).reply is first.reply
        tree_cache.republish({"session": ROOT.session, "incarnation": "app", "token": "app:2"})
        assert collect(port).reply is not first.reply
    finally:
        tree_cache.release(reset)
    port.wait_for_change.assert_not_awaited()


@pytest.mark.parametrize("platform", ["windows", "linux"])
def test_window_token_crosses_wire_before_cache_reuse(native_read, platform):
    from computer_use.interaction.read.acquisition.reader import NativeReader
    from computer_use.native.contracts import HostPolicy
    from computer_use.native.transport import ConnectionPort
    from test_read_rust_transport import ReplyConnection, _observation

    async def run():
        raw = _observation(platform)
        raw["read"]["details"].append(["change_token", {"nativeType": "CFString", "data": "window:42"}])
        connection = ReplyConnection({"result": raw}, platform=platform)
        connection._hello["capabilities"] += ("nativeReadEvents",)
        port = ConnectionPort(connection, HostPolicy())
        port._operations["operation"] = (connection.session_identity, None)
        target = Binding("session", "app", "window", "surface", node="root")
        lease = OperationLease("operation", Binding("session", "app", "window", "surface"), lambda: 5000)
        request = FactReadRequest(lease, node="root", scope_kind="window")
        plan = FactProfile(FactScope(request, target), ["Name" if platform == "windows" else "name"], 40, {})
        collect = collect_native_facts.create(reader=NativeReader(port))
        first = await collect(plan, None)
        assert first.reply.capture.change_token == "window:42"
        connection.payload = {
            "result": {
                "kind": "readChange",
                "session": "session",
                "surface": "surface",
                "after": "window:42",
                "reason": "timeout",
                "events": [],
                "elapsedMs": 1,
            }
        }
        again = await collect(plan, None)
        assert first.reply is again.reply
        assert [item["params"]["query"]["kind"] for item in connection.sent] == ["nodes", "readChange"]

    tree_cache.clear()
    try:
        asyncio.run(run())
    finally:
        tree_cache.clear()


@pytest.mark.parametrize("case", ["stable", "dialog", "title", "write", "event", "mixed", "race", "partial", "stale"])
def test_window_delivery_rechecks_inventory_and_cache(port, monkeypatch, case):
    from computer_use.interaction.read.delivery import repeat
    from computer_use.interaction.read.views import freshness, pipeline
    from test_observation_repeat_gate import FIRST, app, observation

    monkeypatch.setenv("COMPUTER_USE_TREE_FRESHNESS", "1")
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_GATE", "1")
    runtime = SimpleNamespace(transport=SimpleNamespace(session="session", capabilities=port.capabilities))
    instance = app()
    row = {"window": "window", "instance": "app", "surface": "surface", "node": "root", "title": "original"}
    directory = {
        "session": "session",
        "application": "directory-app",
        "surfaces": [row],
        "rootDiscoveryComplete": True,
        "stopReasons": [],
        "observed": 1,
    }
    request = SimpleNamespace(view="tree", full=False, explicit_window=False)
    monkeypatch.setattr(pipeline, "observation_data", lambda _: {"directory": directory})
    repeat._LAST.clear()
    with tree_cache.track_window():
        collect(port)
        if case == "mixed":
            collect(port)
        pipeline.InterfaceReadPipeline(runtime)._deliver_text(instance, request, observation(FIRST))
    directory["observed"] = 2
    if case == "dialog":
        directory["surfaces"].append(dict(row, window="dialog"))
    if case == "title":
        row["title"] = "new"
    if case == "write":
        tree_cache.forget_target(ROOT)
    if case == "partial":
        directory["rootDiscoveryComplete"] = False

    async def wait(controller, sampled, *, delay_ms):
        assert sampled["target"] == ROOT and sampled["token"] == "subscription:1"
        assert delay_ms == 1
        if case == "stale":
            raise ComputerUseError({"code": "stale_target", "effect": "none", "target": None, "detail": "closed"})
        if case == "race":
            tree_cache.clear()
        return freshness.Freshness(case == "event", "event" if case == "event" else "timeout")

    monkeypatch.setattr(freshness, "await_changes", wait)
    assert asyncio.run(repeat.replay(runtime, instance, "tree", full=False)) is None
    result = asyncio.run(repeat.replay(runtime, instance, "tree", full=False, directory=directory))
    assert isinstance(result, freshness.UnchangedObservation) == (case == "stable")
    repeat._LAST.clear()


def test_sdk_window_replay_resolves_before_waiting(port, monkeypatch):
    from contextlib import asynccontextmanager, nullcontext

    from computer_use.interaction.read.delivery import repeat
    from computer_use.interaction.read.views import freshness, pipeline
    from test_observation_repeat_gate import FIRST, app, observation

    monkeypatch.setenv("COMPUTER_USE_TREE_FRESHNESS", "1")
    monkeypatch.setenv("COMPUTER_USE_DELIVERY_GATE", "1")
    repeat._LAST.clear()
    transport = SimpleNamespace(session="session", platform=port.platform, capabilities=port.capabilities)
    runtime = SimpleNamespace(transport=transport, port=port)
    reader = pipeline.InterfaceReadPipeline(runtime)
    instance = app()
    ui = SimpleNamespace(_instance=instance)
    row = {"window": "window", "instance": "app", "surface": "surface", "node": "root"}
    directory = {
        "session": "session",
        "application": "directory-app",
        "platform": port.platform,
        "surfaces": [row],
        "rootDiscoveryComplete": True,
        "stopReasons": [],
    }
    resolve = AsyncMock(return_value=(directory, None))
    monkeypatch.setattr(pipeline, "resolve", resolve)
    monkeypatch.setattr(pipeline, "observation_data", lambda _: {"directory": directory})

    @asynccontextmanager
    async def operation(target, remaining):
        assert resolve.await_count == 2
        yield OperationLease("lease", target, remaining)

    port.calls = SimpleNamespace(claim=lambda ms: nullcontext(lambda: ms), operation=operation)

    async def collect_resolved(*args, **kwargs):
        read = collect_native_facts.create(reader=SimpleNamespace(port=port))
        await read(plan(), None)
        request = SimpleNamespace(view="tree", full=False, explicit_window=False)
        return reader._deliver_text(instance, request, observation(FIRST))

    monkeypatch.setattr(reader, "collect_resolved", collect_resolved)
    asyncio.run(reader.run(ui, "tree", False, None))
    result = asyncio.run(reader.run(ui, "tree", False, None))
    assert isinstance(result, freshness.UnchangedObservation)
    assert result.retained_token == "subscription:1"
    port.nodes.assert_awaited_once()
    port.wait_for_change.assert_awaited_once()
    repeat._LAST.clear()


def test_discard_only_invalidates_the_requested_surface(port):
    other = replace(ROOT, surface="second")
    second = capture()
    second.capture.surface = other.surface
    port.nodes.side_effect = [capture(), second, capture()]
    first = collect(port)
    sibling = collect(port, plan(other))

    assert tree_cache.discard(ROOT.instance, session=ROOT.session, surface=ROOT.surface) == 1
    assert collect(port, plan(other)).reply is sibling.reply
    assert collect(port).reply is not first.reply
    assert port.nodes.await_count == 3


def test_missing_write_epoch_disables_reuse(port, monkeypatch):
    monkeypatch.setattr(tree_cache, "window_epoch", lambda: None)
    collect(port)
    collect(port)
    assert port.nodes.await_count == 2
    assert tree_cache.stats()["entries"] == 0


def test_write_from_another_connection_invalidates_application(port):
    token = tree_cache.publish({"session": "session", "token": "inc:1", "incarnation": "inc"})
    try:
        first = collect(port)
        assert collect(port).reply is first.reply
        tree_cache.forget_target(replace(ROOT, session="writer", instance="other"))
        assert collect(port).reply is not first.reply
    finally:
        tree_cache.release(token)


def test_probe_skipped_near_expiry(port, monkeypatch):
    clock = [10.0]
    monkeypatch.setattr(tree_cache, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    collect(port)
    clock[0] += 0.9999
    collect(port)
    port.wait_for_change.assert_not_awaited()
    assert port.nodes.await_count == 2
