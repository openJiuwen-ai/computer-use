# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""The optional browser extra must not be needed for the engine's regular tests."""

import asyncio
import errno
from time import monotonic
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from computer_use_browser import BrowserAdapter
from computer_use_browser.backends.cdp.driver import DirectDriver
from computer_use_browser.backends.playwright.actions import interact
from computer_use_browser.page import BoundPage
from computer_use_browser.protocols import Attempt, Rejected, check_url


@pytest.mark.parametrize(
    "endpoint,target_id",
    [
        ("http://127.0.0.1:9333", None),
        ("ws://example.com:9222", "A"),
        ("http://127.0.0.1:9333@localhost:9222", "A"),
        ("http://localhost", "A"),
    ],
)
def test_invalid_attach_does_not_start_playwright(endpoint, target_id):
    with pytest.raises(ValueError, match="local CDP"):
        asyncio.run(BrowserAdapter().start(headless=True, endpoint=endpoint, target_id=target_id))


@pytest.mark.parametrize("url", ["file:///private", "javascript:void(0)", "data:text/plain,hi", "https://x:y@host"])
def test_navigation_rejects_script_files_and_credentials(url):
    with pytest.raises(Rejected, match="invalid_url"):
        check_url(url)


def _fixture():
    element = AsyncMock()
    element.count.return_value = 1
    element.is_visible.return_value = True
    element.is_enabled.return_value = True
    tab = SimpleNamespace(
        page=SimpleNamespace(get_by_role=Mock(return_value=element)),
        frame=AsyncMock(return_value={"loaderId": "same"}),
    )
    action = {"kind": "click", "target": {"by": "role", "role": "button", "name": "Send"}}
    return tab, element, action, Attempt(monotonic() + 2)


@pytest.mark.parametrize("count,reason", [(0, "no_dom"), (2, "target_not_unique")])
def test_only_missing_locators_are_eligible_for_an_alternative(count, reason):
    tab, element, action, attempt = _fixture()
    element.count.return_value = count
    with pytest.raises(Rejected, match=reason):
        asyncio.run(interact(tab, action, attempt))
    element.click.assert_not_awaited()
    assert attempt.dispatch == "notDispatched"


def test_navigation_during_trial_never_delivers_the_real_click():
    tab, element, action, attempt = _fixture()
    tab.frame.side_effect = [{"loaderId": "first"}, {"loaderId": "replacement"}]
    with pytest.raises(Rejected, match="document_changed"):
        asyncio.run(interact(tab, action, attempt))
    assert element.click.await_count == 1 and element.click.await_args.kwargs["trial"]
    assert attempt.dispatch == "notDispatched"


def test_trial_uses_the_remaining_budget_even_if_over_1500_ms():
    tab, element, action, _ = _fixture()
    asyncio.run(interact(tab, action, Attempt(monotonic() + 6)))
    first, last = element.click.await_args_list
    assert first.kwargs["trial"] and 1500 < first.kwargs["timeout"] <= 6000
    assert 0 < last.kwargs["timeout"] <= first.kwargs["timeout"]


@pytest.mark.parametrize("kind", ["snapshot", "click", "locate", "waitFor"])
def test_stale_document_rejected_before_use(kind):
    tab, element, action, attempt = _fixture()
    tab.target_id = "A"
    tab.page.is_closed = Mock(return_value=False)
    tab.snapshot = AsyncMock(return_value={"documentId": "same"})
    adapter = BrowserAdapter()
    adapter._tab = tab
    with pytest.raises(Rejected, match="document_changed"):
        asyncio.run(adapter._execute({**action, "kind": kind, "documentId": "stale"}, attempt))
    element.click.assert_not_awaited()
    assert attempt.dispatch == "notDispatched"


@pytest.mark.parametrize("previous", ["notDispatched", "dispatched"])
def test_cancel_checkpoint_keeps_prior_dispatch(previous):
    tab, element, action, attempt = _fixture()
    attempt.dispatch = previous
    attempt.checkpoint = Mock(side_effect=asyncio.CancelledError())
    with pytest.raises(Rejected, match="cancelled"):
        asyncio.run(interact(tab, action, attempt))
    assert element.click.await_count == 1 and element.click.await_args.kwargs["trial"]
    assert attempt.dispatch == previous


def test_timeout_after_trial_is_not_proof_of_non_dispatch():
    tab, element, action, attempt = _fixture()
    element.click.side_effect = [None, TimeoutError()]
    with pytest.raises(TimeoutError):
        asyncio.run(interact(tab, action, attempt))
    assert element.click.await_count == 2
    assert element.click.await_args_list[0].kwargs["trial"]
    assert "trial" not in element.click.await_args_list[1].kwargs
    assert attempt.dispatch == "unknown"


def test_cancel_during_dispatch_is_not_an_ordinary_web_failure():
    tab, element, action, attempt = _fixture()
    element.click.side_effect = [None, asyncio.CancelledError()]
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(interact(tab, action, attempt))
    assert attempt.dispatch == "unknown"


def test_empty_budget_is_not_a_playwright_infinite_timeout():
    attempt = Attempt(monotonic())
    with pytest.raises(TimeoutError):
        attempt.begin_write()
    assert attempt.dispatch == "notDispatched"


def test_snapshot_does_not_export_unclassified_ax_input_values():
    session = AsyncMock()
    frame = {"frameTree": {"frame": {"loaderId": "one"}}}
    session.send.side_effect = [
        {"targetInfo": {"targetId": "A", "title": "Form", "url": "https://example.com"}},
        frame,
        {"nodes": [{"role": {"value": "textbox"}, "name": {"value": "Field"}, "value": {"value": "private"}}]},
        frame,
    ]
    snapshot = asyncio.run(BoundPage(None, session, "A").snapshot())
    assert snapshot["text"] == "textbox Field"
    assert "private" not in repr(snapshot)


@pytest.mark.parametrize("backend", [BrowserAdapter, DirectDriver])
def test_stale_document_is_rejected_before_reading_accessibility_tree(backend):
    driver = backend()
    tab = SimpleNamespace(
        target_id="t",
        frame=AsyncMock(return_value={"loaderId": "new"}),
        snapshot=AsyncMock(return_value={"documentId": "new"}),
    )
    driver._bound = Mock(return_value=tab)
    with pytest.raises(Rejected, match="document_changed"):
        asyncio.run(driver._execute({"kind": "snapshot", "documentId": "old"}, Mock()))
    tab.snapshot.assert_not_awaited()


@pytest.mark.parametrize("kind", ["navigate", "newPage", "closePage"])
@pytest.mark.parametrize("backend", [BrowserAdapter, DirectDriver])
def test_stale_document_rejected_before_page_mutation(kind, backend):
    page = Mock()
    page.context.new_page = AsyncMock()
    page.goto = AsyncMock()
    page.close = AsyncMock()
    tab = SimpleNamespace(target_id="t", page=page, frame=AsyncMock(return_value={"loaderId": "new"}))
    driver = backend()
    driver._bound = Mock(return_value=tab)
    driver._openers[page] = Mock()
    driver._openers[page].is_closed.return_value = False
    attempt = Attempt(monotonic() + 2)
    action = {"kind": kind, "targetId": "t", "documentId": "old"}
    if kind == "navigate":
        action["url"] = "https://example.org/"
    with pytest.raises(Rejected, match="document_changed"):
        asyncio.run(driver._execute(action, attempt))
    page.goto.assert_not_awaited()
    page.close.assert_not_awaited()
    page.context.new_page.assert_not_awaited()
    assert attempt.dispatch == "notDispatched"


@pytest.mark.parametrize("backend", [BrowserAdapter, DirectDriver])
def test_snapshot_and_reference_use_same_page(backend):
    driver = backend()
    tab = SimpleNamespace(target_id="t", snapshot=AsyncMock(return_value={"documentId": "d"}), refs=AsyncMock())
    driver._bound = Mock(return_value=tab)
    driver._interact = AsyncMock()
    attempt = Attempt(monotonic() + 2)
    action = {"kind": "snapshot", "afterSnapshotId": "s", "focusRefs": ["e1"]}
    asyncio.run(driver._execute(action, attempt))
    tab.snapshot.assert_awaited_once_with(cursor=None, after="s", focus=["e1"])
    click = {"kind": "click", "target": {"by": "ref", "ref": "e1", "snapshotId": "next"}}
    asyncio.run(driver._execute(click, attempt))
    tab.refs.interact.assert_awaited_once_with(tab, click, attempt)
    driver._interact.assert_not_awaited()


@pytest.mark.parametrize("backend", [BrowserAdapter, DirectDriver])
def test_new_page_checks_url_before_opening_and_observes_only_final_page(backend):
    driver = backend()
    tab = SimpleNamespace(target_id="t")
    new = SimpleNamespace(navigate=AsyncMock())
    driver._bound = Mock(side_effect=[tab, tab, new])
    driver._new_page = AsyncMock()
    driver.identity = AsyncMock(return_value={"targetId": "new"})
    attempt = Attempt(monotonic() + 2)
    with pytest.raises(Rejected, match="invalid_url"):
        asyncio.run(driver._execute({"kind": "newPage", "url": "file:///private"}, attempt))
    driver._new_page.assert_not_awaited()
    action = {"kind": "newPage", "url": "https://example.org"}
    assert asyncio.run(driver._execute(action, attempt)) == {"targetId": "new"}
    new.navigate.assert_awaited_once_with(action["url"], attempt)
    driver.identity.assert_awaited_once()


@pytest.mark.parametrize("code", [errno.ENOTEMPTY, errno.EACCES])
def test_private_profile_cleanup_retries_only_concurrent_writes(code):
    from computer_use_browser.chrome import ManagedChrome

    chrome = ManagedChrome()
    chrome._profile = Mock()
    chrome._profile.cleanup.side_effect = [OSError(code, "profile"), None]
    if code == errno.ENOTEMPTY:
        asyncio.run(chrome.close())
        assert chrome._profile.cleanup.call_count == 2
    else:
        with pytest.raises(PermissionError):
            asyncio.run(chrome.close())
        chrome._profile.cleanup.assert_called_once()
