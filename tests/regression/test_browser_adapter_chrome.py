# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Opt-in browser integration. All pages are synthetic; no visible windows or real credentials."""

import asyncio
from io import BytesIO
from pathlib import Path

import pytest
from computer_use_browser import BrowserAdapter
from computer_use_browser.chrome import chrome_binary
from PIL import Image

URL = "https://example.test/card"
HTML = """<!doctype html><title>Cards</title>
<input type="hidden" id="hidden" value="fake-hidden">
<input aria-label="Gift"><input id="secret" type="password" value="fake-private">
<input type="number" name="pin" aria-label="Code" value="1234">
<input type="number" name="shopping-quantity" aria-label="Quantity" value="1">
<button disabled>Unavailable</button><button onclick="out.textContent='Saved'">Save</button>
<span>Save</span><output id="out"></output><canvas></canvas>
<script>
Object.defineProperty(document, 'visibilityState', {get: () => 'visible'});
document.hasFocus = () => true;
</script>"""


async def _check_number_fields(call, page):
    # A semantic lookup and a CSS lookup must agree with the numbered-ref path.
    code = {"by": "role", "role": "spinbutton", "name": "Code"}
    selector = {"by": "selector", "query": "input[name=pin]"}
    seen = await call("locate", target=selector)
    denied = await call("type", target=code, text="4567")
    assert seen["value"]["value"] is None
    assert denied["reason"] == "requires_user_input" and denied["dispatch"] == "notDispatched"
    assert await page.locator(selector["query"]).input_value() == "1234"
    assert (await call("waitFor", target=code))["value"]["value"] is None

    quantity = {"by": "role", "role": "spinbutton", "name": "Quantity"}
    assert (await call("type", target=quantity, text="2"))["dispatch"] == "dispatched"
    assert (await call("locate", target=quantity))["value"]["value"] == "2"


async def _exercise():
    adapter = BrowserAdapter()
    await adapter.start(headless=True)
    managed = adapter._managed
    try:

        async def call(kind, **kwargs):
            return await adapter.perform({"kind": kind, **kwargs}, 8_000)

        async def fulfill(route):
            await route.fulfill(content_type="text/html", body=HTML)

        page = adapter._tab.page
        await page.context.route(URL, fulfill)
        original = (await call("navigate", url=URL))["value"]
        assert original["pid"] == managed.process.pid
        target = {"by": "role", "role": "textbox", "name": "Gift"}
        assert (await call("type", target=target, text="For Lin"))["dispatch"] == "dispatched"
        assert (await call("locate", target=target))["value"]["value"] == "For Lin"
        assert (await call("waitFor", target=target))["status"] == "ok"
        snapshot = (await call("snapshot"))["value"]["text"]
        assert "Gift" in snapshot
        assert "fake-private" not in snapshot
        for field in ("#secret", "#hidden"):
            assert (await call("locate", target={"by": "selector", "query": field}))["value"]["value"] is None
        denied = await call("type", target={"by": "selector", "query": "#secret"}, text="test")
        assert denied["reason"] == "requires_user_input" and denied["dispatch"] == "notDispatched"
        await _check_number_fields(call, page)
        missing = await call("click", target={"by": "text", "query": "color"})
        assert missing["status"] == "unavailable" and missing["reason"] == "no_dom"
        ambiguity = await call("click", target={"by": "text", "query": "Save"})
        assert ambiguity["status"] == "error" and ambiguity["reason"] == "target_not_unique"
        disabled = await call("click", target={"by": "text", "query": "Unavailable"})
        assert disabled["status"] == "error" and disabled["reason"] == "target_disabled"

        def cancel():
            raise asyncio.CancelledError

        blocked = await adapter.perform({"kind": "type", "target": target, "text": "Wrong"}, 8000, checkpoint=cancel)
        assert blocked["reason"] == "cancelled" and blocked["dispatch"] == "notDispatched"
        assert (await call("locate", target=target))["value"]["value"] == "For Lin"
        saved = await call("click", target={"by": "role", "role": "button", "name": "Save"})
        assert saved["dispatch"] == "dispatched"
        assert (await call("locate", target={"by": "selector", "query": "#out"}))["value"]["text"] == "Saved"

        secondary = (await call("newPage", url=URL))["value"]
        assert secondary["targetId"] != original["targetId"]
        assert secondary["contextId"] == original["contextId"]
        assert len((await call("tabs"))["value"]) == 2
        await page.bring_to_front()  # Site code lies about focus on the now hidden secondary page.
        focus = await adapter.identity()
        assert not focus["focused"] and not focus["visible"]
        assert focus["targetId"] == secondary["targetId"]
        with Image.open(BytesIO(await adapter.viewport_png())) as viewport:
            assert viewport.size == (focus["viewport"]["width"], focus["viewport"]["height"])
        assert await adapter.identity() == focus
        assert (await call("switch", targetId=original["targetId"]))["status"] == "ok"
        assert (await call("locate", target=target))["value"]["value"] == "For Lin"
        await page.reload()
        fresh = await adapter.identity()
        assert fresh["targetId"] == original["targetId"] and fresh["documentId"] != original["documentId"]
        stale = await call("type", target=target, text="Wrong", documentId=original["documentId"])
        assert stale["reason"] == "document_changed" and stale["dispatch"] == "notDispatched"
        assert (await call("snapshot", documentId=original["documentId"]))["reason"] == "document_changed"
        assert (await call("snapshot", documentId=fresh["documentId"]))["status"] == "ok"

        port = Path(managed._profile.name, "DevToolsActivePort").read_text().splitlines()[0]
        borrowed = BrowserAdapter()
        await borrowed.start(headless=True, endpoint=f"http://127.0.0.1:{port}", target_id=secondary["targetId"])
        try:
            assert (await borrowed.identity())["targetId"] == secondary["targetId"]
            assert (await borrowed.perform({"kind": "closePage"}, 5000))["dispatch"] == "notDispatched"
        finally:
            await borrowed.close()
        assert (await call("switch", targetId=secondary["targetId"]))["status"] == "ok"
        assert (await call("closePage"))["value"]["targetId"] == original["targetId"]
        assert (await call("closePage"))["status"] == "error"
    finally:
        await adapter.close()
    assert managed.process.returncode is not None
    assert not Path(managed._profile.name).exists()


def test_isolated_headless_session_and_explicit_attach():
    pytest.importorskip("playwright.async_api")
    try:
        chrome_binary(None)
    except FileNotFoundError:
        pytest.skip("requires Chrome or Chromium")
    asyncio.run(_exercise())
