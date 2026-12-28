# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Verify tree batches are reused only inside one unchanged application generation."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.acquisition.facts.model import CollectedFacts
from computer_use.interaction.read.acquisition.facts.passes import collect_native_facts

KEY = ("session", "inc:1", "inc", "app", "win", "scope", "node", ("children",), 1000, None, "window", "()")


@pytest.fixture(autouse=True)
def clean_cache(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_TREE_CACHE", "1")
    tree_cache.clear()
    yield
    tree_cache.clear()


def test_reuse_requires_the_same_generation():
    tree_cache.store(KEY, CollectedFacts(profile="first", reply="capture"))

    reused = tree_cache.lookup(KEY, "second")

    assert reused is not None
    # The retained batch keeps its own reply; only the request profile is current.
    assert reused.reply == "capture"
    assert reused.profile == "second"


def test_another_generation_misses():
    tree_cache.store(KEY, CollectedFacts(profile="first", reply="capture"))
    other = ("session", "inc:2") + KEY[2:]

    assert tree_cache.lookup(other, "next") is None


def test_retained_batch_expires(monkeypatch):
    monkeypatch.setattr(tree_cache, "_TTL_S", -1.0)
    tree_cache.store(KEY, CollectedFacts(profile="first", reply="capture"))
    monkeypatch.setattr(tree_cache, "_TTL_S", 30.0)

    assert tree_cache.lookup(KEY, "next") is None


def test_switch_off_never_reuses(monkeypatch):
    tree_cache.store(KEY, CollectedFacts(profile="first", reply="capture"))
    monkeypatch.setenv("COMPUTER_USE_TREE_CACHE", "0")

    assert tree_cache.enabled() is False


def test_entry_count_is_bounded():
    for index in range(tree_cache._MAX_ENTRIES + 4):
        key = ("session", f"inc:{index}") + KEY[2:]
        tree_cache.store(key, CollectedFacts(profile=index, reply="capture"))

    assert tree_cache.stats()["entries"] <= tree_cache._MAX_ENTRIES


GENERATION = {"session": "session", "token": "inc:1", "incarnation": "inc"}


def profile(node="node", *, children_page=None, settle=False):
    """A whole-window profile whose only varying part is the node and the settle permission."""
    read = SimpleNamespace(token="tok", remaining=lambda: 5000)
    request = SimpleNamespace(
        read=read, children_page=children_page, relation_page=None, strict_window=False,
        max_nodes=1000, scope_kind="window", query_remaining=None, settle_result_rows=settle,
    )
    target = SimpleNamespace(instance="app", root_window="win", surface="scope", node=node)
    return SimpleNamespace(scope=SimpleNamespace(request=request, target=target),
                           fields=["children"], max_depth=None, options={})


def counting_reader(calls):
    async def nodes(*args, **kwargs):
        calls.append(kwargs)
        return f"capture-{len(calls)}"

    port = SimpleNamespace(platform="macos", capabilities={"nativeResultRowSettling"}, nodes=nodes)
    return SimpleNamespace(port=port)


def run_collect(plan, reader, generation=GENERATION):
    token = tree_cache.publish(generation)
    try:
        return asyncio.run(collect_native_facts.create(reader=reader)(plan, None))
    finally:
        tree_cache.release(token)


def test_a_window_walk_is_replayed_within_the_same_generation():
    calls = []
    run_collect(profile(), counting_reader(calls))
    reused = run_collect(profile(), counting_reader(calls))

    assert len(calls) == 1
    assert reused.reply == "capture-1"


def test_foreground_viewport_is_resampled_without_an_app_generation_change():
    from computer_use.native.queries import foreground_tree

    calls = []
    reader = counting_reader(calls)
    with foreground_tree():
        first = run_collect(profile(), reader)
        after_scroll = run_collect(profile(), reader)

    assert first.reply == "capture-1"
    assert after_scroll.reply == "capture-2"
    assert tree_cache.stats()["entries"] == 0


def test_another_node_inside_the_same_generation_is_collected_again():
    calls = []
    run_collect(profile("node"), counting_reader(calls))
    fresh = run_collect(profile("other-node"), counting_reader(calls))

    # Element identity is part of the key: a different node never replays this window's batch.
    assert len(calls) == 2
    assert fresh.reply == "capture-2"


def test_paged_read_is_never_reused():
    calls = []
    run_collect(profile(children_page="page:2"), counting_reader(calls))
    run_collect(profile(children_page="page:2"), counting_reader(calls))

    assert len(calls) == 2
    assert tree_cache.stats()["entries"] == 0


def test_settled_result_read_is_neither_reused_nor_retained(monkeypatch):
    budget = SimpleNamespace(target_available_ms=lambda: 1000, available_ms=lambda: 5000)
    monkeypatch.setattr(collect_native_facts, "current_operation_budget", lambda: budget)
    calls = []
    run_collect(profile(settle=True), counting_reader(calls))
    run_collect(profile(settle=True), counting_reader(calls))

    assert len(calls) == 2
    assert tree_cache.stats()["entries"] == 0


def capture_with(*issues):
    """A reply whose retained capture reports the driver's collection issues."""
    return SimpleNamespace(capture=SimpleNamespace(collection_issues=lambda: list(issues)))


def test_a_truncated_batch_is_delivered_but_never_retained():
    calls = []

    async def nodes(*args, **kwargs):
        calls.append(kwargs)
        return capture_with(("partial", "collection time budget exhausted")) if len(calls) == 1 else capture_with()

    port = SimpleNamespace(platform="macos", capabilities={"nativeResultRowSettling"}, nodes=nodes)
    first = run_collect(profile(), SimpleNamespace(port=port))
    assert first.reply is not None
    assert tree_cache.stats()["entries"] == 0

    # Same generation, same key: the second read must collect again instead of replaying the
    # batch that was missing nodes because its collection stopped early.
    second = run_collect(profile(), SimpleNamespace(port=port))

    assert len(calls) == 2
    assert second.reply is not first.reply
    assert tree_cache.stats()["entries"] == 1


def test_an_inherent_partial_relation_is_not_treated_as_transient():
    calls = []

    async def nodes(*args, **kwargs):
        calls.append(kwargs)
        return capture_with(("partial", "partial native relation: AXChildren"))

    reader = SimpleNamespace(port=SimpleNamespace(
        platform="macos", capabilities={"nativeResultRowSettling"}, nodes=nodes,
    ))
    run_collect(profile(), reader)
    reused = run_collect(profile(), reader)

    assert len(calls) == 1
    assert reused.reply.capture.collection_issues() == [("partial", "partial native relation: AXChildren")]


def test_write_invalidates_the_application_tree():
    tree_cache.store(KEY, CollectedFacts(profile="first", reply="capture"))
    written = SimpleNamespace(session="session", instance="app")

    assert tree_cache.forget_target(written) == 1

    # The same token is still current, yet nothing may be replayed for this application.
    assert tree_cache.lookup(KEY, "next") is None


def test_write_keeps_other_applications():
    other = ("session", "inc:1", "inc", "other-app") + KEY[4:]
    tree_cache.store(KEY, CollectedFacts(profile="first", reply="capture"))
    tree_cache.store(other, CollectedFacts(profile="second", reply="capture"))

    tree_cache.forget_target(SimpleNamespace(session="session", instance="app"))

    assert tree_cache.lookup(other, "next") is not None


def test_application_wide_target_without_instance_discards_nothing():
    tree_cache.store(KEY, CollectedFacts(profile="first", reply="capture"))

    assert tree_cache.forget_target(SimpleNamespace(session="session", application="app")) == 0


def test_the_dispatch_boundary_invalidates_the_tree_before_input():
    from computer_use.interaction.write.request.pipeline import ExecuteNativeWrite

    tree_cache.store(KEY, CollectedFacts(profile="first", reply="capture"))
    engine = SimpleNamespace(pipeline=None, execute=AsyncMock(return_value={"ok": True}))
    plan = SimpleNamespace(
        target=SimpleNamespace(session="session", instance="app"),
        remaining=None,
        close_recovery_root=None,
        native_intent=lambda: SimpleNamespace(kind="click"),
        request=SimpleNamespace(
            path=None, query_timeout_ms=None, forward_current=False, snapshot=None,
            owner=None, intent=SimpleNamespace(kind="click"),
        ),
    )

    asyncio.run(ExecuteNativeWrite(SimpleNamespace(engine=engine))._arun(plan, None))

    assert engine.execute.await_count == 1
    assert tree_cache.lookup(KEY, "next") is None


def test_an_invalidated_recollect_skips_the_contradicted_batch_and_replaces_it():
    calls = []
    reader = counting_reader(calls)
    run_collect(profile(), reader)
    assert tree_cache.stats()["entries"] == 1

    # The host was re-collected because its earlier capture was proven stale.
    forced = tree_cache.publish(GENERATION)
    try:
        with tree_cache.forced():
            fresh = run_collect(profile(), reader)
    finally:
        tree_cache.release(forced)

    assert len(calls) == 2
    assert fresh.reply == "capture-2"
    # The re-read's own result is what the next read may replay, not the contradicted one.
    assert run_collect(profile(), reader).reply == "capture-2"
    assert len(calls) == 2


def test_a_republished_generation_replaces_the_one_in_flight():
    token = tree_cache.publish(GENERATION)
    try:
        tree_cache.republish({"session": "session", "token": "inc:2", "incarnation": "inc"})
        assert tree_cache.generation()["token"] == "inc:2"
    finally:
        tree_cache.release(token)
    assert tree_cache.generation() is None
