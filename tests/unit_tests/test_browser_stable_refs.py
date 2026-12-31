# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Same-document AX changes must not transfer an old number to a different control."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use_browser import refs
from computer_use_browser.protocols import Rejected


def _row(node, name, role="button"):
    return {"nodeId": str(node), "backendDOMNodeId": node, "role": {"value": role}, "name": {"value": name}}


def _page():
    return SimpleNamespace(
        target_id="tab",
        refs=refs.AXRefs(),
        frame=AsyncMock(return_value={"loaderId": "doc", "id": "main"}),
        session=SimpleNamespace(send=AsyncMock()),
    )


def _read(page, *rows, cursor=None):
    page.session.send.return_value = {"nodes": rows}
    return asyncio.run(page.refs.snapshot(page, {"targetId": page.target_id}, cursor=cursor))


def _reject(page, view, ref):
    action = {"kind": "click", "target": {"by": "ref", "snapshotId": view["snapshotId"], "ref": ref}}
    with pytest.raises(Rejected, match="stale_ref"):
        asyncio.run(page.refs.interact(page, action, None))


def test_inserted_slider_cannot_take_over_a_submit_ref():
    page = _page()
    menu, submit = _row(17, "Menu"), _row(34, "Search")
    before = _read(page, menu, submit)
    assert "[e2] button Search" in before["text"]
    expanded = _read(page, menu, _row(55, "Count", "slider"), {**submit, "nodeId": "new-ax-id"})
    assert expanded["text"].splitlines() == ["[e1] button Menu", "[e3] slider Count", "[e2] button Search"]
    _reject(page, before, "e2")
    closed = _read(page, submit, menu)
    assert closed["text"].splitlines() == ["[e2] button Search", "[e1] button Menu"]
    _reject(page, closed, "e3")


def test_backend_replacement_and_role_changes_require_distinct_refs_even_if_names_match():
    page = _page()
    _read(page, _row(42, "Choose"), _row(53, "Photo", "image"))
    view = _read(page, _row(44, "Choose"), _row(42, "Choose", "radio"), _row(68, "Photo", "image"))
    assert view["text"].splitlines() == ["[e2] button Choose", "[e3] radio Choose", "[i2] image Photo"]
    _reject(page, view, "e1")


def test_paging_keeps_distinct_numbers_and_exposes_only_current_rows(monkeypatch):
    monkeypatch.setattr(refs, "_LIMIT", 20)
    page = _page()
    rows = [_row(91, "One"), _row(83, "Two")]
    first = _read(page, *rows)
    second = _read(page, *rows, cursor=first["nextCursor"])
    assert second["text"] == "[e2] button Two"
    _reject(page, second, "e1")
    assert _read(page, *rows)["text"] == first["text"]


@pytest.mark.parametrize("changed", ["id", "loaderId"])
def test_frame_or_document_transition_starts_a_new_namespace(changed):
    page = _page()
    view = _read(page, _row(123, "First"))
    page.frame.return_value = {**page.frame.return_value, changed: "new"}
    assert _read(page, _row(456, "Other"))["text"] == "[e1] button Other"
    _reject(page, view, "e1")


def test_eviction_never_recycles_numbers(monkeypatch):
    monkeypatch.setattr(refs, "_MAX_REF_NUMBERS", 2)
    page = _page()
    _read(page, _row(1, "First"), _row(2, "Second"))
    _read(page, _row(1, "First"), _row(3, "Third"))
    assert _read(page, _row(1, "First"), _row(2, "Second"))["text"].splitlines() == [
        "[e1] button First",
        "[e4] button Second",
    ]


@pytest.mark.parametrize("role", ["button", "togglebutton", "link"])
def test_site_cannot_click_anonymous_control_next_to_an_unrelated_title(role):
    page = _page()
    page.access = SimpleNamespace(interactive=True)
    view = _read(page, _row(1, "", role), _row(2, "A nearby title", "StaticText"))
    action = {"kind": "click", "target": {"by": "ref", "snapshotId": view["snapshotId"], "ref": "e1"}}
    page.session.send.reset_mock()
    with pytest.raises(Rejected, match="unnamed_link|unnamed_button"):
        asyncio.run(page.refs.interact(page, action, None))
    page.session.send.assert_not_called()
