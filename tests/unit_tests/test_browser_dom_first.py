# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise the shared observation contract with synthesized isolated-world replies."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from computer_use_browser import dom_view
from computer_use_browser.page import BoundPage
from computer_use_browser.protocols import Rejected


def _page(*results):
    frame = {"url": "https://example.org/", "id": "main", "loaderId": "doc"}
    replies = iter(results)

    async def send(command, params=None):
        if command == "Target.getTargetInfo":
            return {"targetInfo": {"targetId": "A", "title": "Page", "url": frame["url"]}}
        if command == "Page.getFrameTree":
            return {"frameTree": {"frame": frame.copy()}}
        if command == "Page.createIsolatedWorld":
            return {"executionContextId": 5}
        assert command == "Runtime.evaluate", command
        assert params["contextId"] == 5
        return {"result": {"value": next(replies)}}

    return BoundPage(None, AsyncMock(send=AsyncMock(side_effect=send)), "A"), frame


def test_dom_delta_rotates_refs_and_verifies_only_stable_numbering(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_TREE_CACHE", "1")
    button = ["a", "button", "Confirm", {}, None, "container"]
    text = ["b", "StaticText", "Ready", {}, None, None]
    tab, _ = _page(
        {"active": True}, {"rows": [button, text]},
        {"edits": [[1, ["b", "StaticText", "Done", {}, None, None]]]},
        {"edits": [[0, ["c", *button[1:]]]]},
    )
    first = asyncio.run(tab.snapshot())
    changed = asyncio.run(tab.snapshot(after=first["snapshotId"]))
    assert changed["_verifiedBase"] == first["snapshotId"] != changed["snapshotId"]
    assert changed["text"] == "[e1] button Confirm\nStaticText Done"
    replaced = asyncio.run(tab.snapshot(after=changed["snapshotId"]))
    assert replaced["text"] == changed["text"] and "_verifiedBase" not in replaced


def test_dom_publication_rechecks_document(monkeypatch):
    tab, frame = _page()

    async def navigate(*args):
        frame["loaderId"] = "new"
        return [], {}, ("token", [], 5)

    monkeypatch.setattr(dom_view, "snapshot", navigate)
    with pytest.raises(Rejected, match="document_changed"):
        asyncio.run(tab.snapshot())
    assert tab.refs.snapshot_id is None


def test_dom_focus_rechecks_live_properties():
    item = ["a", "checkbox", "Accept", {"checked": False}, None, "container"]
    checked = [*item[:3], {"checked": True}, *item[4:]]
    tab, _ = _page({"active": True}, {"rows": [item]}, checked)
    first = asyncio.run(tab.snapshot())
    focused = asyncio.run(tab.snapshot(focus=["e1"], after=first["snapshotId"]))
    assert focused["scope"] == "controls"
    assert focused["text"] == "[e1] checkbox Accept [checked]"


def test_borrowed_page_does_not_implicitly_install_listener():
    tab, frame = _page()
    tab.grant = object()
    assert asyncio.run(dom_view.snapshot(tab, frame, None)) is None
    tab.session.send.assert_not_called()


def test_unchanged_dom_reuses_projection_and_rotates_page_cursor(monkeypatch):
    from computer_use_browser import refs

    monkeypatch.setenv("COMPUTER_USE_TREE_CACHE", "1")
    monkeypatch.setattr(refs, "_LIMIT", 32)
    rows = [[str(i), "button", "Press", {}, None, "container"] for i in range(6)]
    tab, _ = _page({"active": True}, {"rows": rows}, {"edits": []})
    first = asyncio.run(tab.snapshot())
    assert first["truncated"]
    monkeypatch.setattr(refs, "_project", lambda *args: pytest.fail("unnecessary repeated projection"))
    second = asyncio.run(tab.snapshot())
    assert second["text"] == first["text"]
    assert second["snapshotId"] != first["snapshotId"]
    assert second["nextCursor"] != first["nextCursor"]
    with pytest.raises(Rejected, match="stale_cursor"):
        asyncio.run(tab.snapshot(cursor=first["nextCursor"]))


def test_local_ax_supplement_preserves_dom_keys_and_drops_values(monkeypatch):
    tab, _ = _page()
    monkeypatch.setattr(dom_view, "backend_id", AsyncMock(return_value=42))
    tab.session.send = AsyncMock(return_value={"nodes": [{
        "backendDOMNodeId": 42, "role": {"value": "textbox"}, "name": {"value": "Account"},
        "value": {"value": "secret"}, "properties": [{"name": "value", "value": {"value": "secret"}}],
    }]})
    raw = ["key", "__localAX", "", {}, "section", "box"]
    result = asyncio.run(dom_view._supplement(tab, raw))
    assert result == ["key", "textbox", "Account", {}, "section", "box"]
    tab.session.send.assert_awaited_once_with(
        "Accessibility.getPartialAXTree", {"backendNodeId": 42, "fetchRelatives": False}
    )


def test_mixed_snapshot_budget_and_revision_guard(monkeypatch):
    tab, _ = _page(2, 2)
    tab.observation_context = 5
    leaf = ["x", "__localAX", "", {}, None, "box"]
    supplement = AsyncMock(return_value=["x", "button", "Pay", {}, None, "box"])
    monkeypatch.setattr(dom_view, "_supplement", supplement)
    assert asyncio.run(dom_view._complete(tab, [leaf] * 9, 1)) is None
    supplement.assert_not_awaited()
    assert asyncio.run(dom_view._complete(tab, [leaf], 1)) is None
    supplement.assert_awaited_once()
    assert asyncio.run(dom_view._complete(tab, [leaf], 2)) == [supplement.return_value]


def test_browser_lease_outlasts_a_turn_but_expires(monkeypatch):
    from computer_use_browser import changes

    tab, frame = _page(True)
    monkeypatch.setattr(changes, "monotonic", lambda: 10)
    watch = asyncio.run(changes.arm(tab, frame))
    monkeypatch.setattr(changes, "monotonic", lambda: 12.1)
    assert watch.valid()
    monkeypatch.setattr(changes, "monotonic", lambda: 161)
    assert not watch.valid()
