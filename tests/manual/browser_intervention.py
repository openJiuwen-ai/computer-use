# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Exercise task-local takeover from an independent input connection on disposable Chrome."""

import asyncio
from urllib.parse import urlsplit

from browser_access import pages, read, require, shop
from computer_use.browser import BrowserAccess, BrowserSession
from computer_use_browser.backends.cdp.transport import Connection
from computer_use_browser.chrome import ManagedChrome


async def intervene(socket, target):
    info = await socket.send("Target.attachToTarget", {"targetId": target, "flatten": True})
    for kind in ("mousePressed", "mouseReleased"):
        await socket.send("Input.dispatchMouseEvent", {
            "type": kind, "button": "left", "x": 4, "y": 4, "clickCount": 1,
        }, session=info["sessionId"])


async def run(socket, endpoint, origin):
    url = origin + "/catalog"
    grant = BrowserAccess(pages=(url, origin + "/cart"), endpoint=endpoint)
    with BrowserSession(backend="cdp", access=grant) as actor:
        session = actor.perform({"kind": "navigate", "url": url})
        require(session["status"] == "ok", str(session.get("reason")))
        target = session["value"]["targetId"]
        mismatch = actor.perform({"kind": "snapshot", "targetId": "foreign"})
        require(mismatch.get("reason") == "target_changed", "cross-tab snapshot accepted")
        require(actor.perform({"kind": "snapshot", "targetId": target})["status"] == "ok", "matching tab refused")
        tabs = (await socket.send("Target.getTargets"))["targetInfos"]
        blank = next(t["targetId"] for t in tabs if t["url"] == "about:blank")
        await intervene(socket, blank)
        require(actor.perform({"kind": "snapshot"})["status"] == "ok", "unrelated tab paused this task")
        await intervene(socket, target)
        for op in ({"kind": "navigate", "url": origin + "/cart"}, {"kind": "snapshot"}, {"kind": "tabs"}):
            result = actor.perform(op)
            require(result.get("reason") == "page_user_intervened", str((result["status"], result.get("reason"))))
            require(all(r["dispatch"] == "notDispatched" for r in result["attempts"]), "input repeated")
        info = (await socket.send("Target.getTargetInfo", {"targetId": target}))["targetInfo"]
        require(urlsplit(info["url"]).path == "/catalog", "page changed during pause")
        require(actor.resume_after_input(), "resume rejected")
        fresh = actor.perform({"kind": "snapshot"})
        require(fresh["status"] == "ok" and fresh["value"]["targetId"] == target, "resumed on different tab")
        require(not actor.resume_after_input(), "duplicate resume accepted")
    require(target in await pages(socket), "resume gave automatic tab cleanup permission")


async def close_after_input(socket, endpoint, origin, *, idle):
    """Retain the adopted tab only, even when close itself sees the first input signal."""
    catalog, cart = origin + "/catalog", origin + "/cart"
    initial = await pages(socket)
    grant = BrowserAccess(pages=(catalog, cart), endpoint=endpoint)
    with BrowserSession(backend="cdp", access=grant) as actor:
        adopted = read(actor, "navigate", url=catalog)["targetId"]
        untouched = read(actor, "newPage", url=cart)["targetId"]
        await intervene(socket, adopted)
        if not idle:
            result = actor.perform({"kind": "snapshot"})
            require(result.get("reason") == "page_user_intervened", "takeover not noticed before close")
    async with asyncio.timeout(3):
        while untouched in await pages(socket):
            await asyncio.sleep(0.05)
    require(await pages(socket) == {**initial, adopted: catalog}, f"incorrect cleanup after takeover (idle={idle})")


async def main():
    chrome = ManagedChrome()
    try:
        endpoint = await chrome.start(None, headless=True)
        socket = await Connection.open(endpoint, None)
        try:
            with shop() as server:
                origin = f"http://127.0.0.1:{server.server_port}"
                await close_after_input(socket, endpoint, origin, idle=True)
                await close_after_input(socket, endpoint, origin, idle=False)
                await run(socket, endpoint, origin)
        finally:
            await socket.close()
    finally:
        await chrome.close()


if __name__ == "__main__":
    asyncio.run(main())
