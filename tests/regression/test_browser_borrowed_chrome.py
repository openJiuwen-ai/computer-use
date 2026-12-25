# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""A logged-in tab can outlive the SDK without granting access to other tabs or the next document."""

import asyncio
import threading
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from computer_use.browser import BrowserSession
from computer_use_browser.backends.cdp.borrowed import PageGrant
from computer_use_browser.backends.cdp.driver import DirectDriver
from computer_use_browser.backends.cdp.transport import Connection
from computer_use_browser.protocols import Rejected

from .test_direct_driver_chrome import DRAFT, local_url  # noqa: F401


@pytest.mark.parametrize(
    ("document", "origin"),
    [
        (None, "https://shop.example"),
        ("D", None),
        (" ", "https://shop.example"),
        ("D", "https://other.example@shop.example"),
        ("D", "https://shop.example/path"),
        ("D", "file:///shop"),
    ],
)
def test_invalid_grant_is_rejected_before_connecting(document, origin):
    with pytest.raises(Rejected):
        asyncio.run(
            DirectDriver().start(
                headless=True,
                endpoint="http://127.0.0.1:1",
                target_id="T",
                expected_document=document,
                expected_origin=origin,
            )
        )


def test_grant_pins_origin_port_context_frame_and_target():
    url = "https://shop.example/search?q=blue"
    info = {"type": "page", "targetId": "T", "browserContextId": "C", "url": url}
    frame = {"id": "F", "loaderId": "D", "url": url, "securityOrigin": "https://shop.example"}
    grant = PageGrant.capture(info, frame, "T", "D", "https://shop.example:443")
    grant.verify(info, {**frame, "url": url + "#results"})
    for field, value in [("targetId", "X"), ("browserContextId", "X"), ("subtype", "prerender")]:
        with pytest.raises(Rejected):
            grant.verify({**info, field: value}, frame)
    for field, value in [("id", "X"), ("loaderId", "X"), ("securityOrigin", "https://shop.example:444")]:
        with pytest.raises(Rejected):
            grant.verify(info, {**frame, field: value})


def _grant(owner, page, origin):
    port = Path(owner._managed._profile.name, "DevToolsActivePort").read_text().splitlines()[0]
    return {
        "headless": True,
        "endpoint": f"http://127.0.0.1:{port}",
        "target_id": page["targetId"],
        "expected_document": page["documentId"],
        "expected_origin": origin,
    }


async def _call(driver, kind, **params):
    receipt = await driver.perform({"kind": kind, **params}, 30000)
    assert receipt["status"] == "ok", receipt.get("reason")
    return receipt["value"]


def test_only_host_selected_document_is_visible_and_never_owned(
    local_url, monkeypatch, browser_executable  # noqa: F811
):
    async def exercise():
        owner, guest = DirectDriver(), DirectDriver()
        await owner.start(headless=True, executable=browser_executable)
        try:
            first = await _call(owner, "navigate", url=local_url)
            grant = _grant(owner, first, local_url)
            second = await _call(owner, "newPage", url=local_url)
            assert first["url"] == second["url"] and first["title"] == second["title"]
            send = Connection.send

            async def strict(connection, method, *args, **kwargs):
                if connection != owner._browser:
                    assert method not in {"Target.getTargets", "Target.activateTarget", "Target.closeTarget"}
                return await send(connection, method, *args, **kwargs)

            monkeypatch.setattr(Connection, "send", strict)
            with pytest.raises(Rejected, match="document_changed"):
                await guest.start(**{**grant, "target_id": second["targetId"]})
            # Only the owner may select a tab. Background pages can be suspended by Chrome.
            await _call(owner, "switch", targetId=first["targetId"])
            with pytest.raises(Rejected, match="origin_changed"):
                await guest.start(**{**grant, "expected_origin": "https://shop.example"})
            await guest.start(**grant)
            for action in (
                {"kind": "tabs"},
                {"kind": "switch", "targetId": second["targetId"]},
                {"kind": "closePage"},
                {"kind": "newPage"},
                {"kind": "navigate", "url": local_url},
                {"kind": "snapshot", "targetId": second["targetId"]},
            ):
                denied = await guest.perform(action, 5000)
                assert denied["status"] == "error" and denied["dispatch"] == "notDispatched"
                assert denied["reason"] in {"tab_scope_restricted", "no_owned_return_page", "target_changed"}
                assert "value" not in denied
            assert (await _call(guest, "snapshot"))["documentId"] == first["documentId"]
            await _call(guest, "type", target=DRAFT, text="original only")
            await _call(owner, "switch", targetId=second["targetId"])
            assert (await _call(owner, "locate", target=DRAFT))["value"] == "old"
            await guest.close()
            assert len(await _call(owner, "tabs")) == 2
            await _call(owner, "switch", targetId=first["targetId"])
            assert (await _call(owner, "locate", target=DRAFT))["value"] == "original only"
        finally:
            await guest.close()
            await owner.close()

    asyncio.run(exercise())


def test_reload_at_reply_boundary_invalidates_observation_and_pixel_continuation(local_url, monkeypatch):  # noqa: F811
    async def exercise():
        owner, guest = DirectDriver(), DirectDriver()
        await owner.start(headless=True)
        try:
            first = await _call(owner, "navigate", url=local_url)
            await guest.start(**_grant(owner, first, local_url))
            frame = await guest.observe_region("Palette", await guest.identity())
            original_snapshot = guest._tab.snapshot

            async def reload_during_read(**kwargs):
                await original_snapshot(**kwargs)
                await _call(owner, "navigate", url=local_url)
                return {"text": "forbidden", "documentId": first["documentId"]}

            monkeypatch.setattr(guest._tab, "snapshot", reload_during_read)
            denied = await guest.perform({"kind": "snapshot"}, 15000)
            assert denied["reason"] == "document_changed" and "value" not in denied
            for operation in (
                guest.identity,
                guest.viewport_png,
                lambda: guest.observe_region("Palette", frame.identity),
            ):
                with pytest.raises(Rejected, match="document_changed"):
                    await operation()
            receipt = await guest.click_region(frame, 10, 10, 5000, checkpoint=None)
            assert receipt["reason"] == "document_changed" and receipt["dispatch"] == "notDispatched"
            denied = await guest.perform({"kind": "type", "target": DRAFT, "text": "wrong"}, 5000)
            assert denied["reason"] == "document_changed" and denied["dispatch"] == "notDispatched"
            assert (await _call(owner, "locate", target=DRAFT))["value"] == "old"
        finally:
            await guest.close()
            await owner.close()

    asyncio.run(exercise())


def test_changed_document_after_write(local_url, monkeypatch):  # noqa: F811
    """A write may already have taken effect. Never convert that fact into a retryable miss."""

    async def exercise():
        owner, guest = DirectDriver(), DirectDriver()
        await owner.start(headless=True)
        try:
            first = await _call(owner, "navigate", url=local_url)
            await guest.start(**_grant(owner, first, local_url))
            execute = guest._execute

            async def leave_after_write(action, attempt):
                await execute(action, attempt)
                assert attempt.dispatch == "dispatched"
                await _call(owner, "navigate", url=local_url)
                return {"text": "not approved"}

            monkeypatch.setattr(guest, "_execute", leave_after_write)
            result = await guest.perform({"kind": "type", "target": DRAFT, "text": "approved"}, 30000)
            assert result["reason"] == "document_changed" and "value" not in result
            assert result["dispatch"] == "dispatched"
            assert (await _call(owner, "locate", target=DRAFT))["value"] == "old"
        finally:
            await guest.close()
            await owner.close()

    asyncio.run(exercise())


def test_cancelling_a_pending_connection_never_reconnects_or_dispatches(monkeypatch):
    cancel = threading.Event()

    async def wait_for_consent(*_args):
        cancel.set()
        await asyncio.sleep(5)

    opening = AsyncMock(side_effect=wait_for_consent)
    monkeypatch.setattr(Connection, "open", opening)
    with BrowserSession(backend="cdp", native=False, endpoint="ws://127.0.0.1:9222/devtools/browser",
                        target_id="tab", expected_document="doc", expected_origin="https://shop.test") as sdk:
        result = sdk.perform({"kind": "click", "target": DRAFT}, cancel=cancel, timeout_ms=3000)
    assert result["status"] == "cancelled" and not result["attempts"]
    opening.assert_awaited_once()
