# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Pagination across a live AX tree without a browser dependency."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from computer_use_browser import refs
from computer_use_browser.page import BoundPage
from computer_use_browser.protocols import Rejected


def _row(index, name, role="button", **extra):
    return {
        "nodeId": str(index),
        "backendDOMNodeId": index,
        "role": {"value": role},
        "name": {"value": name},
        **extra,
    }


def _tab(nodes):
    frame = {"loaderId": "doc", "id": "main"}

    async def send(command):
        return {
            "Target.getTargetInfo": {"targetInfo": {"targetId": "tab", "title": "Shop", "url": "about:blank"}},
            "Page.getFrameTree": {"frameTree": {"frame": dict(frame)}},
            "Accessibility.getFullAXTree": {"nodes": nodes},
        }[command]

    return BoundPage(None, AsyncMock(send=send), "tab"), frame


def test_reaches_every_control_and_only_publishes_current_references(monkeypatch):
    monkeypatch.setattr(refs, "_LIMIT", 75)
    nodes = [
        _row(1, "Choose"),
        _row(2, "x" * 100, properties=[{"name": "disabled", "value": {"value": True}}]),
        _row(3, "Field", "textbox", childIds=["4"]),
        _row(4, "private-value", "StaticText", parentId="3"),
        _row(5, "Photo", "image"),
        _row(6, "Picker", "Canvas"),
        _row(7, "Last"),
    ]
    tab, _ = _tab(nodes)
    view = asyncio.run(tab.snapshot())
    ids, seen, pages = set(), [], []
    for _ in nodes:
        assert view["snapshotId"] not in ids
        ids.add(view["snapshotId"])
        assert "private-value" not in str(view)
        assert 0 < len(view["text"]) <= 75
        pages.append(view["text"])
        for key, ref in tab.refs._refs.items():
            assert f"[{key}] " in view["text"]
            seen.append(ref.node)
        for key in tab.refs._regions:
            assert f"[within={key}]" in view["text"]
        if not view["truncated"]:
            assert "nextCursor" not in view
            break
        view = asyncio.run(tab.snapshot(cursor=view["nextCursor"]))
    assert seen == [1, 2, 3, 5, 7]
    assert "[disabled]" in pages[1]
    assert "Canvas Picker [within=canvas-" in "".join(pages)
    assert "Last" in pages[-1]


@pytest.mark.parametrize("change", ["rename", "reorder", "replace", "removed", "refresh", "frame", "restart"])
def test_ambiguous_position_must_restart(monkeypatch, change):
    monkeypatch.setattr(refs, "_LIMIT", 25)
    rows = [_row(i, "Choose") for i in range(1, 4)]
    tab, frame = _tab(rows)
    first = asyncio.run(tab.snapshot())
    cursor = first["nextCursor"]
    if change == "rename":
        rows[0]["name"]["value"] = "Changed"
    elif change == "reorder":
        rows.reverse()
    elif change == "replace":
        rows[1] = _row(10, "Choose")
    elif change == "removed":
        rows.pop()
        rows.pop()
    elif change == "refresh":
        frame["loaderId"] = "new"
    elif change == "frame":
        frame["id"] = "new"
    else:
        asyncio.run(tab.snapshot())
    with pytest.raises(Rejected, match="stale_cursor|document_changed"):
        asyncio.run(tab.snapshot(cursor=cursor))


def test_cursor_is_one_use_and_local_but_a_growing_tail_is_readable(monkeypatch):
    monkeypatch.setattr(refs, "_LIMIT", 25)
    rows = [_row(1, "One"), _row(2, "Two")]
    tab, _ = _tab(rows)
    other, _ = _tab(rows)
    cursor = asyncio.run(tab.snapshot())["nextCursor"]
    asyncio.run(other.snapshot())
    with pytest.raises(Rejected, match="stale_cursor"):
        asyncio.run(other.snapshot(cursor=cursor))
    rows.append(_row(3, "Three"))
    second = asyncio.run(tab.snapshot(cursor=cursor))
    assert "Two" in second["text"]
    with pytest.raises(Rejected, match="stale_cursor"):
        asyncio.run(tab.snapshot(cursor=cursor))
    last = asyncio.run(tab.snapshot(cursor=second["nextCursor"]))
    assert "Three" in last["text"]
    assert not last["truncated"]


def test_a_long_text_block_does_not_hide_the_end_of_the_description(monkeypatch):
    monkeypatch.setattr(refs, "_LIMIT", 70)
    text = "A" * 175 + "last clause"
    tab, _ = _tab([_row(1, text, "StaticText"), _row(2, "Details")])
    view = asyncio.run(tab.snapshot())
    chunks = []
    for _ in range(6):
        assert len(view["text"]) <= 70
        chunks.extend(
            line.removeprefix("StaticText ") for line in view["text"].splitlines() if line.startswith("StaticText ")
        )
        if not view["truncated"]:
            break
        view = asyncio.run(tab.snapshot(cursor=view["nextCursor"]))
    assert "".join(chunks) == text
    assert "[e1] button Details" in view["text"]


def test_delta_only_with_same_document_and_numbered_nodes():
    nodes = [_row(i, f"Choice {i}") for i in range(1, 21)]
    tab, frame = _tab(nodes)

    async def run():
        first = await tab.snapshot()
        second = await tab.snapshot(after=first["snapshotId"])
        assert second["_verifiedBase"] == first["snapshotId"]
        assert second["snapshotId"] != first["snapshotId"]
        nodes[0]["backendDOMNodeId"] = 100
        third = await tab.snapshot(after=second["snapshotId"])
        assert "_verifiedBase" not in third
        frame["loaderId"] = "new"
        fourth = await tab.snapshot(after=third["snapshotId"])
        assert "_verifiedBase" not in fourth

    asyncio.run(run())
