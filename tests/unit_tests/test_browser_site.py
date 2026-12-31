# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Scoped control is opt-in and independent from read-only search URL grants."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from computer_use.browser.schema import input_schema
from computer_use_browser.access import BrowserAccess
from computer_use_browser.backends.cdp.reading import ReadingDriver, _ReadingTab
from computer_use_browser.backends.cdp.site_evidence import _result_document, enrich
from computer_use_browser.controls import _release_node, _submission_key
from computer_use_browser.protocols import Rejected

HOME = "https://www.one.example/"


def site(**extra):
    return BrowserAccess(pages=(HOME,), interactive=True, site_domain="one.example", **extra)


def test_home_only_and_no_template_grant():
    for options in ({"search": True}, {"link_paths": ("/entry/",)}, {"card_template": "{id}"}):
        with pytest.raises(ValueError):
            site(**options)
    with pytest.raises(ValueError):
        BrowserAccess(pages=(HOME + "results",), interactive=True, site_domain="one.example")
    access = site()
    access.allow({"kind": "navigate", "url": HOME})
    with pytest.raises(Rejected):
        access.allow({"kind": "navigate", "url": HOME + "results?q=1"})
    with pytest.raises(Rejected):
        BrowserAccess(pages=(HOME,)).allow({"kind": "click"})
    schema = input_schema(
        headless=False, access=access
    )
    assert schema["properties"]["url"]["enum"] == [HOME]
    assert set(schema["properties"]["kind"]["enum"]) == {"click", "type", "navigate", "snapshot", "tabs", "switch"}


@pytest.mark.parametrize("url", [
    "http://www.one.example/", "https://one.example.evil.test/", "https://x@one.example/",
    "https://one.example:4000/", "https://two.example/", "file:///tmp/a", "https://badone.example/",
])
def test_landing_filters(url):
    access = site()
    assert access.landing("https://two.one.example/p?secret=foo#anchor") == "https://two.one.example/p"
    with pytest.raises(Rejected, match="page_left_scope"):
        access.landing(url)


def test_site_interaction_only_by_approved_controls():
    access = site()
    target = {"by": "ref", "ref": "e1", "snapshotId": "abc"}
    access.allow({"kind": "type", "target": target, "text": "gift"})
    access.allow({"kind": "click", "target": {"by": "text", "query": "Next"}})
    for action in (
        {"kind": "type", "target": target, "text": "gift\n"},
        {"kind": "type", "target": {"by": "text", "query": "name"}, "text": "a"},
        {"kind": "click", "target": {"by": "selector", "query": "a"}},
        {"kind": "click", "target": target, "_picker": "check"},
        {"kind": "newPage", "url": HOME},
    ):
        with pytest.raises(Rejected):
            access.allow(action)


def test_duplicate_submit_across_documents_not_new_selection():
    tab = SimpleNamespace(typed_digest=b"first")
    first = _submission_key(tab, "filter 1")
    tab.last_submission = (first, "previous-document")
    with pytest.raises(Rejected, match="unchanged_form_submission"):
        _submission_key(tab, "filter 1")
    assert _submission_key(tab, None) is None
    assert _submission_key(tab, "filter 2") != first
    tab.typed_digest = b"changed"
    assert _submission_key(tab, "filter 1") != first


def test_evidence_tracks_destinations_without_query_or_other_tabs():
    async def run():
        def form(action):
            return {"result": {"value": {"forms": [{"name": "Go", "action": HOME + action + "?secret=abc"}]}}}

        context = {"executionContextId": 1}
        session = SimpleNamespace(
            session_id="ours", connection=SimpleNamespace(popup_urls={"ours": HOME + "new?secret=abc"}),
            send=AsyncMock(side_effect=[context, form("search"), context, form("explore")]),
        )
        tab = SimpleNamespace(
            session=session, access=site(), frame=AsyncMock(return_value={"loaderId": "1", "id": "f"}),
            refs=SimpleNamespace(links=lambda: [("e1", HOME + "thing?secret"), ("e2", "https://unapproved.test")]),
        )
        await enrich(tab, {"documentId": "1"})
        snapshot = {"documentId": "1", "text": "  [e1] link\n  StaticText New offer\n  [e3] button\n  [e4] button Buy"}
        await enrich(tab, snapshot)
        assert "unnamed link (read-only) " + HOME + "thing" in snapshot["text"]
        assert "[e1]" not in snapshot["text"]
        assert "[e3]" not in snapshot["text"] and "[e4] button Buy" in snapshot["text"]
        assert list(snapshot).index("requestedPopupPath") < list(snapshot).index("text")
        assert snapshot["forms"] == [
            {"button": "Go", "destination": HOME + "explore", "previousDestination": HOME + "search"}
        ]
        assert snapshot["linkPaths"] == [{"ref": "e1", "path": HOME + "thing"}]
        assert snapshot["requestedPopupPath"] == HOME + "new"
        assert "secret" not in str(snapshot)

    asyncio.run(run())


def test_only_retry_observation_on_loading_and_do_not_replay_action(monkeypatch):
    async def run():
        identity = {"documentId": "doc", "url": HOME, "targetId": "tab"}
        tab = SimpleNamespace(
            access=site(), grant=True, _renew=AsyncMock(), describe=AsyncMock(return_value=identity),
            snapshot=AsyncMock(side_effect=[{**identity, "text": "RootWebArea Title"}, {**identity, "text": "button"}]),
        )
        monkeypatch.setattr("computer_use_browser.backends.cdp.reading.enrich", AsyncMock())
        value = await _ReadingTab.observe(tab, {"kind": "snapshot"}, SimpleNamespace(remaining=lambda: 3000))
        assert tab.snapshot.await_count == 2 and value["text"] == "button"

    asyncio.run(run())


def test_navigation_notice_is_limited_to_the_first_result_document():
    tab = SimpleNamespace(last_submission=("key", "first"), expect_result=True, result_document=None)
    assert not _result_document(tab, {"documentId": "first"})
    assert not _result_document(tab, {"documentId": "loading", "readiness": "no_page_content_yet"})
    assert _result_document(tab, {"documentId": "second"})
    assert _result_document(tab, {"documentId": "second"})
    assert not _result_document(tab, {"documentId": "third"})
    assert not _result_document(tab, {"documentId": "second"})


@pytest.mark.parametrize("status,cleanup,changed", [
    ("unknown", "complete", True), ("dispatched", "unknown", True),
    ("dispatched", "complete", False), ("dispatched", "complete", True),
])
def test_cleanup_only_ignores_missing_handle_on_proven_document_replacement(status, cleanup, changed):
    async def run():
        tab = SimpleNamespace(
            access=site(), session=SimpleNamespace(send=AsyncMock(side_effect=RuntimeError("old world"))),
            replaced_document=AsyncMock(return_value=changed),
        )
        attempt = SimpleNamespace(dispatch=status, cleanup=cleanup)
        if status == "dispatched" and cleanup == "complete" and changed:
            await _release_node(tab, "obj", attempt, "doc")
        else:
            with pytest.raises(RuntimeError):
                await _release_node(tab, "obj", attempt, "doc")
        tab.session.send.assert_awaited_once_with("Runtime.releaseObject", {"objectId": "obj"})

    asyncio.run(run())


def test_slow_disposal_requires_fresh_new_document_before_more_input(monkeypatch):
    async def run():
        access = site()
        tab = _ReadingTab(None, SimpleNamespace(send=AsyncMock(side_effect=TimeoutError)), "tab")
        tab.access, tab.grant = access, True
        attempt = SimpleNamespace(dispatch="dispatched", cleanup="complete", remaining=lambda: 2000)
        await _release_node(tab, "obj", attempt, "doc")
        assert tab.pending_replacement == "doc"
        driver = ReadingDriver(access)
        driver._tab = tab
        request = {"kind": "navigate", "url": HOME}
        with pytest.raises(Rejected, match="awaiting_navigation_evidence"):
            await driver._read(request, attempt)
        monkeypatch.setattr("computer_use_browser.backends.cdp.reading.enrich", AsyncMock())
        tab._renew = AsyncMock()
        for document in ("doc", "doc2"):
            identity = {"documentId": document, "url": HOME, "targetId": "tab"}
            tab.describe = AsyncMock(return_value=identity)
            tab.snapshot = AsyncMock(return_value={**identity, "text": "button"})
            result = await driver._read({"kind": "snapshot"}, attempt)
            assert bool(tab.pending_replacement) == ("inputBlocked" in result) == (document == "doc")
        tab.session.send.assert_awaited_once()

    asyncio.run(run())


@pytest.mark.parametrize("kind", ["type", "click"])
def test_site_actions_retain_bound_reference_and_picker_guard(kind):
    driver = ReadingDriver(site())
    driver._browser = SimpleNamespace(popup_urls={})
    tab = _ReadingTab(None, SimpleNamespace(session_id="a"), "tab")
    tab.grant = object()
    tab.frame = AsyncMock(return_value={"loaderId": "doc"})
    tab.refs.interact = AsyncMock(return_value={"verified": True})
    driver._tab = tab
    attempt = SimpleNamespace(dispatch="notDispatched", remaining=lambda: 2000)
    action = {"kind": kind, "target": {"by": "ref", "ref": "e1", "snapshotId": "abc"}}
    if kind == "type":
        action["text"] = "gift"
    result = asyncio.run(driver._read(action, attempt))
    assert result == {"verified": True}
    tab.refs.interact.assert_awaited_once_with(tab, {**action, "_picker": "deny"}, attempt)
