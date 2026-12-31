# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Local browser refresh must preserve the snapshot and reference contracts."""

import asyncio
from time import monotonic
from unittest.mock import AsyncMock

import pytest
from test_browser_paging import _row, _tab

from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use_browser import refs


def control(on, node=1):
    return _row(node, "Receive updates", "checkbox", properties=[{"name": "checked", "value": {"value": on}}])


def _trace_refresh(tab, signal):
    original = tab.session.send
    calls = []

    async def send(command, params=None):
        calls.append(command)
        if command == "Page.createIsolatedWorld":
            return {"executionContextId": 1}
        if command == "Runtime.evaluate":
            if params["expression"].endswith(".take()"):
                return {"result": signal}
            return {"result": {"value": "normal" if ".clean()" in params["expression"] else True}}
        if command == "Accessibility.getPartialAXTree":
            assert params["objectId"] == "source"
            return {"nodes": [control(True)]}
        if command == "Runtime.releaseObject":
            return {}
        return await original(command)

    tab.session.send = send
    return calls


def test_single_verified_change_refreshes_state_and_rotates_refs(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_TREE_INCREMENTAL", "1")
    monkeypatch.setattr(refs.subtree, "MIN_NODES", 1)
    tab, frame = _tab([control(False)])
    calls = _trace_refresh(tab, {"objectId": "source"})

    async def run():
        old = await tab.snapshot()
        new = await tab.snapshot(after=old["snapshotId"])
        assert "[checked=false]" in old["text"] and "[checked]" in new["text"]
        assert old["snapshotId"] != new["snapshotId"]
        assert calls.count("Accessibility.getFullAXTree") == 1
        assert calls.count("Runtime.releaseObject") == 1
        with tree_cache.forced():
            await tab.snapshot()
        assert calls.count("Accessibility.getFullAXTree") == 2
        frame["loaderId"] = "different"
        await tab.snapshot()
        assert calls.count("Accessibility.getFullAXTree") == 3

    asyncio.run(run())


@pytest.mark.parametrize("nodes", [[], [control(True, 2)], [_row(1, "Other", "link")]])
def test_invalid_sources_fall_back(nodes):
    base = refs.subtree.capture([control(False)])
    assert asyncio.run(refs.subtree.merge(None, base, nodes)) is None


def test_cache_disabled_skips_observer(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_TREE_INCREMENTAL", "1")
    monkeypatch.setenv("COMPUTER_USE_TREE_CACHE", "0")
    arm = AsyncMock()
    monkeypatch.setattr(refs.changes, "arm", arm)
    tab, _ = _tab([control(False)])
    asyncio.run(tab.snapshot())
    arm.assert_not_awaited()


def test_late_change_discards_partial_result(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_TREE_INCREMENTAL", "1")
    monkeypatch.setattr(refs.subtree, "MIN_NODES", 1)
    watch = refs.changes.Watch(1, monotonic() + 1, tree_cache.window_epoch())
    monkeypatch.setattr(refs.changes, "arm", AsyncMock(return_value=watch))
    monkeypatch.setattr(refs.changes, "confirm", AsyncMock(side_effect=[{"rootColorScheme": "normal"}, None]))
    monkeypatch.setattr(refs.changes, "partial", AsyncMock(return_value=[[control(True)]]))
    tab, _ = _tab([control(False)])

    async def run():
        await tab.snapshot()
        assert "[checked=false]" in (await tab.snapshot())["text"]
        refs.changes.partial.assert_awaited_once()

    asyncio.run(run())


def test_cache_consumption_expiration_and_invalidation(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_TREE_INCREMENTAL", "1")
    owner = refs.AXRefs()
    epoch = tree_cache.window_epoch()
    tree_cache.retain_surface(owner, epoch, monotonic() - 1, "expired")
    assert tree_cache.take_surface(owner) is None
    tree_cache.retain_surface(owner, epoch, monotonic() + 1, "view")
    assert tree_cache.take_surface(owner) == "view"
    assert tree_cache.take_surface(owner) is None
    tree_cache.retain_surface(owner, epoch, monotonic() + 1, "old")
    tree_cache.clear()
    tree_cache.retain_surface(owner, epoch, monotonic() + 1, "late")
    assert tree_cache.take_surface(owner) is None


def test_list_replacement_fills_missing_children_and_prunes_removed_items():
    root = _row(1, "", "RootWebArea", childIds=["2"])
    empty = _row(2, "", "list", parentId="1")
    base = refs.subtree.capture([root, empty])
    listing = dict(empty, childIds=["3"])
    item = _row(3, "", "listitem", parentId="2", childIds=["4"])
    label = _row(4, "New", "StaticText", parentId="3")
    tab, _ = _tab([])
    tab.session.send = AsyncMock(return_value={"nodes": [item, label, listing, root]})
    added = asyncio.run(refs.subtree.merge(tab, base, [listing, item, root]))
    assert set(added) == {"1", "2", "3", "4"}
    assert asyncio.run(refs.subtree.merge(tab, added, [empty, root])) == base
    assert set(base) == {"1", "2"}
    other = dict(root, childIds=["2", "9"])
    assert asyncio.run(refs.subtree.merge(tab, base, [listing, item, other])) is None


def test_capture_omits_editor_values_and_rejects_broken_branches():
    field = _row(1, "Password", "textbox", childIds=["2"], value={"value": "private"})
    child = _row(2, "private", "StaticText", parentId="1")
    assert "private" not in repr(refs.subtree.capture([field, child]))
    assert refs.subtree.capture([_row(1, "", "list", childIds=["9"])]) is None


def test_verified_static_text_patch_respects_shared_policy(monkeypatch):
    from computer_use.browser.delivery import SnapshotDelivery

    old = "\n".join(f"  StaticText Row {i}" for i in range(24))
    value = {"targetId": "tab", "documentId": "doc", "text": old, "snapshotId": "a", "truncated": False}
    new = dict(value, text=old.replace("Row 12", "Updated"), snapshotId="b", _verifiedBase="a")
    delivery = SnapshotDelivery()
    for switch in ("1", "0"):
        monkeypatch.setenv("COMPUTER_USE_DELIVERY_PATCH", switch)
        delivery.present({}, value)
        result = delivery.present({"afterSnapshotId": "a"}, new)
        if switch == "1":
            assert result["delivery"] == "patch" and "13:   StaticText Updated" in result["text"]
        else:
            assert result["text"] == new["text"]


@pytest.mark.parametrize("ignored", [True, False])
def test_hidden_dialog_requires_evidence_for_reparented_node(ignored):
    root = _row(1, "", "RootWebArea", childIds=["2"])
    parent = _row(2, "", "generic", parentId="1", childIds=["3"])
    dialog = _row(3, "Information", "dialog", parentId="2")
    base = refs.subtree.capture([root, parent, dialog])
    new_parent = dict(parent, childIds=["4"])
    child = _row(4, "", "none", parentId="2", ignored=ignored)
    tab, _ = _tab([])
    tab.session.send = AsyncMock(side_effect=[{"nodes": [new_parent]}, {}, {"nodes": [child]}, {}])
    result = asyncio.run(refs.subtree._hidden(tab, base, dict(dialog, ignored=True)))
    if ignored:
        assert set(result) == {"1", "2", "4"}
    else:
        assert result is None
    tab.session.send.assert_awaited_with("Accessibility.disable")


def test_no_cross_session_or_stale_reuse(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_TREE_INCREMENTAL", "1")
    owner = refs.AXRefs()
    epoch = tree_cache.window_epoch()
    tree_cache.retain_surface(owner, epoch, monotonic() + 1, "snapshot")
    assert tree_cache.take_surface(refs.AXRefs()) is None
    tree_cache.forget_target(None)
    assert tree_cache.take_surface(owner) is None


def test_small_page_always_collects_and_skips_rearming(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_TREE_INCREMENTAL", "1")
    arm = AsyncMock(return_value=None)
    monkeypatch.setattr(refs.changes, "arm", arm)
    nodes = [control(False)]
    tab, _ = _tab(nodes)

    async def run():
        await tab.snapshot()
        nodes[0] = control(True)
        assert "[checked]" in (await tab.snapshot())["text"]
        assert tree_cache.take_surface(tab.refs) is None
        arm.assert_awaited_once()

    asyncio.run(run())


def test_paged_acquisition_refreshes_two_sources_without_delivery_patch(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_TREE_INCREMENTAL", "1")
    monkeypatch.setattr(refs, "_LIMIT", 160)
    count = refs.subtree.MIN_NODES
    root = _row(1, "", "RootWebArea", childIds=[str(i) for i in range(2, count + 1)])
    nodes = [root] + [_row(i, f"Row {i}", "StaticText", parentId="1") for i in range(2, count + 1)]
    tab, _ = _tab(nodes)
    watch = refs.changes.Watch(1, monotonic() + 1, tree_cache.window_epoch())
    monkeypatch.setattr(refs.changes, "arm", AsyncMock(return_value=watch))
    monkeypatch.setattr(refs.changes, "confirm", AsyncMock(return_value={"rootColorScheme": "normal"}))
    left = _row(2, "First change", "StaticText", parentId="1")
    right = _row(count, "Last change", "StaticText", parentId="1")
    monkeypatch.setattr(refs.changes, "partial", AsyncMock(return_value=[[left, root], [right, root]]))

    async def run():
        first = await tab.snapshot()
        assert first["truncated"]
        second = await tab.snapshot(after=first["snapshotId"])
        assert second["truncated"] and "_verifiedBase" not in second
        assert "First change" in second["text"]
        assert second["nextCursor"] != first["nextCursor"]
        retained = tree_cache.take_surface(tab.refs)
        assert retained[1][str(count)]["name"]["value"] == "Last change"

    asyncio.run(run())


def test_conflicting_batch_is_discarded_atomically(monkeypatch):
    root = _row(1, "", "RootWebArea", childIds=["2", "3"])
    a = _row(2, "A", "StaticText", parentId="1")
    b = _row(3, "B", "StaticText", parentId="1")
    base = refs.subtree.capture([root, a, b])
    batch = [[dict(a, name={"value": "changed"}), root], [b, dict(root, childIds=["3"])]]
    monkeypatch.setattr(refs.changes, "partial", AsyncMock(return_value=batch))
    assert asyncio.run(refs.subtree._refresh(None, None, base)) is None
    assert base["2"]["name"]["value"] == "A"


def test_focus_keeps_only_requested_controls_and_revalidates_state(monkeypatch):
    tab, _ = _tab([control(False), control(True, 2)])
    original = tab.session.send
    calls = []

    async def send(command, params=None):
        calls.append(command)
        if command == "Accessibility.getPartialAXTree":
            return {"nodes": [control(True)]}
        return await original(command)

    tab.session.send = send
    monkeypatch.setattr(refs.subtree, "MIN_NODES", 1)

    async def run():
        old = await tab.snapshot()
        view = await tab.snapshot(after=old["snapshotId"], focus=["e1"])
        assert view["scope"] == "controls" and view["text"].endswith("[checked]")
        assert list(tab.refs._refs) == ["e1"]
        assert view["snapshotId"] != old["snapshotId"]
        with pytest.raises(refs.Rejected, match="stale_ref"):
            await tab.snapshot(after=old["snapshotId"], focus=["e1"])
        assert calls.count("Accessibility.getFullAXTree") == 1

    asyncio.run(run())


def test_focus_replaced_node_falls_back(monkeypatch):
    tab, _ = _tab([control(False)])
    monkeypatch.setattr(refs.subtree, "MIN_NODES", 1)
    monkeypatch.setattr(refs, "_read_ref", AsyncMock(return_value=None))

    async def run():
        old = await tab.snapshot()
        new = await tab.snapshot(after=old["snapshotId"], focus=["e1"])
        assert new["scope"] == "full" and "_verifiedBase" not in new

    asyncio.run(run())


def test_feed_read_and_stop_do_not_recapture(monkeypatch):
    tab, _ = _tab([control(False)])
    feed = AsyncMock(side_effect=[{"active": True}, {"active": True, "revision": 3}, {"active": False}])
    monkeypatch.setattr(refs.changes, "feed", feed)

    async def run():
        first = await tab.snapshot(watch="start")
        tab.refs.snapshot = AsyncMock(side_effect=AssertionError("unexpected capture"))
        stats = await tab.snapshot(watch="read")
        assert stats["domChanges"]["revision"] == 3
        assert not (await tab.snapshot(watch="stop"))["domChanges"]["active"]
        assert tab.refs.snapshot_id == first["snapshotId"]

    asyncio.run(run())


@pytest.mark.parametrize("extra,valid", [
    ({"domWatch": "start"}, True),
    ({"domWatch": "read", "afterSnapshotId": "a" * 32}, False),
    ({"domWatch": "stop", "mode": "vision"}, False),
    ({"focusRefs": ["e1"]}, False),
    ({"focusRefs": ["e1", "e1"], "afterSnapshotId": "a" * 32}, False),
    ({"focusRefs": ["e2"], "afterSnapshotId": "a" * 32}, True),
])
def test_observation_wire_matches_sdk(extra, valid):
    from computer_use.browser.schema import _VALIDATOR
    from computer_use.browser.session import _valid_observation

    action = {"kind": "snapshot", **extra}
    assert _VALIDATOR.is_valid(action) is valid
    assert _valid_observation(action) is valid


def test_borrowed_session_offers_observation_without_navigation():
    from computer_use.browser.schema import input_schema
    from computer_use_mcp.browser import description

    fields = input_schema(headless=True, borrowed=True)["properties"]
    assert "domWatch" in fields and "focusRefs" in fields
    assert "domWatch" in description(headless=True, borrowed=True)
    assert set(fields["kind"]["enum"]).isdisjoint({"navigate", "tabs", "switch", "newPage", "closePage"})


def test_dom_wait_does_not_block_foreground_and_routes_replies():
    import json

    from computer_use_browser.backends.cdp.transport import Connection, Session

    async def run():
        sent, messages = asyncio.Queue(), asyncio.Queue()

        async def send(data):
            await sent.put(json.loads(data))

        conn = Connection(AsyncMock(send=send, recv=messages.get))
        tab = Session(conn, "main")
        pending = asyncio.create_task(tab.wait_for_dom({"awaitPromise": True}))
        first = await sent.get()
        foreground = asyncio.create_task(tab.send("Page.getFrameTree"))
        second = await sent.get()
        for req, value in [(second, 2), (first, 1)]:
            await messages.put(json.dumps({"id": req["id"], "sessionId": "main", "result": {"v": value}}))
        assert (await foreground)["v"] == 2
        assert (await pending)["v"] == 1
        assert not conn._pending

    asyncio.run(asyncio.wait_for(run(), 2))


def test_prefetch_version_and_token_are_required():
    from computer_use_browser.prefetch import Prefetch

    async def run():
        tab, _ = _tab([])
        worker = Prefetch(tab, ["e1", "e2"], 0)
        try:
            for token, revision, expected in [("old", 3, None), ("ok", 4, None), ("ok", 3, "view")]:
                worker.latest = (3, "ok", tree_cache.window_epoch(), monotonic(), "view")
                assert worker.consume(tab.refs, ["e1", "e2"], token, revision) == expected
                assert worker.consume(tab.refs, ["e1", "e2"], token, revision) is None
        finally:
            tab.session.send = AsyncMock(return_value={"result": {}})
            await worker.close(tab)

    asyncio.run(run())


def test_prefetch_requires_explicit_refs():
    from computer_use.browser.schema import _VALIDATOR
    from computer_use.browser.session import _valid_observation

    action = {"kind": "snapshot", "domWatch": "prefetch", "afterSnapshotId": "a" * 32}
    assert not _VALIDATOR.is_valid(action) and not _valid_observation(action)
    action["focusRefs"] = ["e2", "e4"]
    assert _VALIDATOR.is_valid(action) and _valid_observation(action)


def test_borrowed_observer_rechecks_document_before_installing():
    tab, frame = _tab([])
    tab.grant = object()
    tab.session.send = AsyncMock(return_value={"executionContextId": 7})
    tab.frame = AsyncMock(side_effect=refs.Rejected("document_changed"))
    with pytest.raises(refs.Rejected, match="document_changed"):
        asyncio.run(refs.changes.feed(tab, frame, "start"))
    assert [call.args[0] for call in tab.session.send.await_args_list] == ["Page.createIsolatedWorld"]


@pytest.mark.parametrize("before", [True, False])
def test_borrowed_prefetch_drops_revoked_grant(monkeypatch, before):
    from computer_use_browser.prefetch import Prefetch

    async def run():
        tab, frame = _tab([])
        tab.grant = object()
        denied = refs.Rejected("origin_changed")
        tab.frame = AsyncMock(side_effect=[denied] if before else [frame, denied])
        tab.refs.focused_rows = AsyncMock(return_value=("view", {}))
        monkeypatch.setattr(Prefetch, "_next", AsyncMock(return_value=1))
        worker = Prefetch(tab, ["e1", "e2"], 0)
        await asyncio.wait_for(worker.task, 1)
        assert worker.latest is None
        assert tab.refs.focused_rows.await_count == (0 if before else 1)

    asyncio.run(run())


def test_prefetch_keeps_reading_after_three_wakes(monkeypatch):
    from itertools import pairwise

    from computer_use_browser import prefetch

    async def run():
        tab, _ = _tab([])
        queue = asyncio.Queue()
        times = []
        done = asyncio.Event()

        async def wake(*args):
            return await queue.get()

        async def read(*args):
            times.append(monotonic())
            if len(times) == 5:
                done.set()
            return "view"

        monkeypatch.setattr(prefetch, "_MIN_INTERVAL", 0.02)
        monkeypatch.setattr(prefetch.Prefetch, "_next", wake)
        tab.refs.focused_rows = read
        keys = ["e1", "e2"]
        worker = prefetch.Prefetch(tab, keys, 0)
        try:
            for revision in range(1, 6):
                queue.put_nowait(revision)
            await asyncio.wait_for(done.wait(), 1)
            assert all(b - a >= 0.018 for a, b in pairwise(times))
            assert worker.consume(tab.refs, keys, tab.refs.snapshot_id, 5) == "view"
            worker.record({"prefetched": True})
            assert worker.consume(tab.refs, keys, tab.refs.snapshot_id, 5) is None
            assert worker.record({}) == "waiting"
            assert worker.stats == {"hit": 1, "waiting": 1}
        finally:
            tab.session.send = AsyncMock(return_value={"result": {}})
            await worker.close(tab)

    asyncio.run(run())


@pytest.mark.parametrize("signal", ["stable", None, "unrecognized"])
def test_static_reuse_requires_positive_evidence_and_rotates_refs(monkeypatch, signal):
    monkeypatch.setenv("COMPUTER_USE_TREE_INCREMENTAL", "1")
    monkeypatch.setattr(refs.subtree, "MIN_NODES", 1)
    tab, _ = _tab([control(False)])
    calls = _trace_refresh(tab, {"value": signal})

    async def run():
        first = await tab.snapshot()
        second = await tab.snapshot(after=first["snapshotId"])
        assert first["text"] == second["text"]
        assert first["snapshotId"] != second["snapshotId"]
        assert second["_verifiedBase"] == first["snapshotId"]
        assert calls.count("Accessibility.getFullAXTree") == (1 if signal == "stable" else 2)
        assert "Accessibility.getPartialAXTree" not in calls

    asyncio.run(run())
