# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run with python tests/manual/browser_access.py after installing .[cdp].

A loopback shop and a disposable headless browser stand in for a signed-in user.
The observer uses a separate CDP connection. No external endpoint is accepted.
"""

from __future__ import annotations

import asyncio
import sys
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch
from urllib.parse import urljoin

from computer_use.browser import BrowserAccess, BrowserSession
from computer_use_browser.backends.cdp.transport import Connection
from computer_use_browser.chrome import ManagedChrome
from websockets.protocol import State


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Shop(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.add(self.path)
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/private")
            self.end_headers()
            return
        signed_in = self.headers.get("Cookie") == "demo=1"
        if self.path == "/catalog" and not signed_in:
            body = '<textarea id="draft">private draft</textarea>'
        elif self.path == "/catalog":
            # Long enough to issue a real snapshot cursor.
            body = "".join(f"<button>Product {n} {'detail ' * 12}</button>" for n in range(400))
        elif self.path == "/find?keyword=toy" and signed_in:
            body = (
                '<div data-sku="123"><div title="Blue Bear">Blue Bear</div></div>'
                '<div data-sku="456" hidden><div title="Hidden Bear">Hidden Bear</div></div>'
                '<div data-sku="789" style="opacity:0"><div title="Invisible Bear">Invisible Bear</div></div>'
                '<div data-sku="../"><div title="Wrong Bear">Wrong Bear</div></div>'
            )
        elif self.path == "/cart" and signed_in:
            body = '<h1>Amber mug</h1><button onclick="this.textContent=\'Changed\'">Buy</button>'
        else:
            body = "<h1>Unapproved content</h1>"
        self.send_response(200)
        if not signed_in and self.path == "/catalog":
            self.send_header("Set-Cookie", "demo=1; HttpOnly; Path=/")
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        # Refresh can close the previous response while the fixture is writing it.
        with suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(("<title>Store</title>" + body).encode())

    def log_message(self, *args):
        pass


@contextmanager
def shop():
    with ThreadingHTTPServer(("127.0.0.1", 0), Shop) as server:
        server.requests = set()
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def read(session, kind, **fields):
    receipt = session.perform({"kind": kind, **fields})
    require(receipt["status"] == "ok", f"{kind} failed: {receipt.get('reason')}")
    return receipt["value"]


def denied(session, kind, expected=None, **fields):
    receipt = session.perform({"kind": kind, **fields})
    require(receipt["status"] in {"blocked", "error"}, f"{kind} was not refused")
    require("value" not in receipt and "Unapproved content" not in str(receipt), "page data leaked")
    require(expected is None or receipt["reason"] == expected, f"{kind} rejected for the wrong reason")
    sys.stdout.write(f"{kind}: {receipt['reason']}\n")


async def pages(observer):
    targets = (await observer.send("Target.getTargets"))["targetInfos"]
    return {t["targetId"]: t["url"] for t in targets if t["type"] == "page"}


async def check_draft(observer, target):
    attached = await observer.send("Target.attachToTarget", {"targetId": target, "flatten": True})
    try:
        async with asyncio.timeout(5):
            while True:
                reply = await observer.send("Runtime.evaluate", {
                    "expression": "document.getElementById('draft')?.value",
                }, session=attached["sessionId"])
                if reply["result"].get("value") == "private draft":
                    return
                await asyncio.sleep(0.05)
    finally:
        await observer.send("Target.detachFromTarget", {"sessionId": attached["sessionId"]})


async def refresh(observer, current):
    """A real document replacement in the task tab, without another user approval."""
    target = current["targetId"]
    attached = await observer.send("Target.attachToTarget", {"targetId": target, "flatten": True})
    session = attached["sessionId"]
    try:
        await observer.send("Page.reload", session=session)
        async with asyncio.timeout(8):
            while True:
                frame = (await observer.send("Page.getFrameTree", session=session))["frameTree"]["frame"]
                if frame["loaderId"] != current["documentId"]:
                    return
                await asyncio.sleep(0.05)
    finally:
        await observer.send("Target.detachFromTarget", {"sessionId": session})


async def check_late_navigation(observer, session, target, cart):
    """An approved page can leave scope after its successful navigation receipt."""
    url = urljoin(cart, "/private?fake=1")
    attached = await observer.send("Target.attachToTarget", {"targetId": target, "flatten": True})
    channel = attached["sessionId"]
    try:
        await observer.send("Page.navigate", {"url": url}, session=channel)
        async with asyncio.timeout(8):
            while True:
                frame = (await observer.send("Page.getFrameTree", session=channel))["frameTree"]["frame"]
                if frame["url"] == url:
                    state = await observer.send("Runtime.evaluate", {
                        "expression": "document.readyState === 'complete' && document.body.innerText.trim()",
                    }, session=channel)
                    if state["result"].get("value") == "Unapproved content":
                        break
                await asyncio.sleep(0.05)
        denied(session, "snapshot", expected="page_left_scope")
    finally:
        await observer.send("Target.detachFromTarget", {"sessionId": channel})


async def check_pages(observer, grant, catalog, cart, decoy):
    with BrowserSession(backend="cdp", access=grant) as session:
        read(session, "navigate", url=catalog)
        first = read(session, "snapshot")
        require("Product 0" in first["text"], "signed-in catalog not visible")
        require("Product" in read(session, "snapshot", cursor=first["nextCursor"])["text"], "paging failed")
        old = read(session, "snapshot")
        read(session, "navigate", url=cart)
        denied(session, "snapshot", expected="document_changed", cursor=old["nextCursor"])
        current = read(session, "snapshot")
        require(old["targetId"] == current["targetId"], "unexpected tab replacement")
        require(old["documentId"] != current["documentId"], "stale document")
        await refresh(observer, current)
        denied(session, "snapshot", expected="document_changed", documentId=current["documentId"])
        reloaded = read(session, "snapshot")
        require(reloaded["documentId"] != current["documentId"] and "Amber mug" in reloaded["text"],
                "a fresh observation must bind the new approved document")
        buy = {"by": "role", "role": "button", "name": "Buy"}
        denied(session, "click", expected="read_only_access", target=buy)
        read(session, "newPage", url=catalog)
        second = read(session, "snapshot")
        owned = {current["targetId"], second["targetId"]}
        require(len(owned) == 2 and decoy not in owned, "user tab reused")
        require({t["targetId"] for t in read(session, "tabs")} == owned, "unexpected tab list")
        actual = await pages(observer)
        require(actual[current["targetId"]] == cart and actual[second["targetId"]] == catalog, "wrong pages")
        denied(session, "switch", expected="target_not_found", targetId=decoy)
        read(session, "switch", targetId=current["targetId"])
        text = read(session, "snapshot")["text"]
        require("Amber mug" in text and "button Buy" in text, "cart lost or modified")
        await check_late_navigation(observer, session, current["targetId"], cart)


def check_lifetime(endpoint, catalog, grant):
    try:
        with BrowserSession(backend="cdp", access=grant):
            raise RuntimeError("consumed grant was reusable")
    except ValueError as error:
        require(str(error) in {"access_revoked", "access_consumed"}, "unexpected grant error")
        sys.stdout.write("second session refused\n")
    fresh = BrowserAccess(pages=(catalog,), endpoint=endpoint, ttl_seconds=300)
    with BrowserSession(backend="cdp", access=fresh) as session:
        read(session, "navigate", url=catalog)
        fresh.revoke()
        denied(session, "snapshot", expected="access_revoked")


async def exercise(observer, endpoint, server):
    origin = f"http://127.0.0.1:{server.server_port}"
    catalog, cart = origin + "/catalog", origin + "/cart"
    decoy = (await observer.send("Target.createTarget", {"url": catalog}))["targetId"]
    await check_draft(observer, decoy)
    initial = await pages(observer)
    require("about:blank" in initial.values(), "missing original blank tab")
    grant = BrowserAccess(pages=(catalog, cart), endpoint=endpoint, ttl_seconds=300)
    await check_pages(observer, grant, catalog, cart, decoy)
    check_lifetime(endpoint, catalog, grant)
    search = origin + "/find?keyword=toy"
    cards = BrowserAccess(
        pages=(search,), endpoint=endpoint, search=True, link_origins=("https://item.example",),
        card_template="https://item.example/{id}.html",
    )
    with BrowserSession(backend="cdp", access=cards) as session:
        read(session, "navigate", url=search)
        results = read(session, "snapshot")
        require(results["links"] == [
            {"url": "https://item.example/123.html", "title": "Blue Bear", "source": "card_id"},
        ], "unexpected links on signed-in cards without anchors")
        denied(session, "navigate", expected="page_not_approved", url=results["links"][0]["url"])
        sys.stdout.write("PASS: signed-in numeric cards without anchors, excluding hidden and malformed items\n")
    jump = origin + "/redirect"
    redirect = BrowserAccess(pages=(jump,), endpoint=endpoint, ttl_seconds=300)
    with BrowserSession(backend="cdp", access=redirect) as session:
        denied(session, "navigate", expected="page_not_approved", url=origin + "/private")
        require("/private" not in server.requests, "unapproved navigation was sent")
        # Chrome followed the HTTP redirect before the SDK could reject the destination.
        result = session.perform({"kind": "navigate", "url": jump})
        require("/redirect" in server.requests and "/private" in server.requests, "redirect never exercised")
        require(result["status"] == "unknown" and result.get("writesBlocked"), "redirect not contained")
        require(result["reason"] == "page_not_approved" and "value" not in result, "redirect exposed data")
        sys.stdout.write("redirect: page_not_approved after dispatch, writes blocked\n")
        denied(session, "snapshot", expected="navigation_required")
    async with asyncio.timeout(5):
        while await pages(observer) != initial:
            await asyncio.sleep(0.05)
    await check_draft(observer, decoy)


async def main():
    chrome = ManagedChrome()
    connections = []
    open_connection = Connection.open

    async def track(*args, **kwargs):
        connection = await open_connection(*args, **kwargs)
        connections.append(connection)
        return connection

    try:
        endpoint = await chrome.start(None, headless=True)
        observer = await open_connection(endpoint, None)
        try:
            with shop() as server, patch.object(Connection, "open", side_effect=track):
                await exercise(observer, endpoint, server)
            require(connections and all(c.socket.state == State.CLOSED for c in connections), "CDP leak")
        finally:
            await observer.close()
    finally:
        await chrome.close()
    sys.stdout.write("PASS: scoped pages, draft, redirects, read-only actions, grant lifetime and cleanup\n")


if __name__ == "__main__":
    asyncio.run(main())
