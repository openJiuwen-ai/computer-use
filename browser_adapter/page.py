# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Per-document evidence for a single Chromium target, independent of native handles."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.async_api import Browser, CDPSession, Page


# A site's own JavaScript can override document.hasFocus or visibilityState. Read
# the browser implementations in a CDP isolated world, without mutating the DOM.
_PAGE_STATE = """(() => {
    const v = window.visualViewport;
    return {
        visible: document.visibilityState === "visible",
        focused: document.hasFocus(),
        viewport: {width: innerWidth, height: innerHeight, devicePixelRatio},
        layout: {scrollX, scrollY, visualViewport: v && {
            offsetLeft: v.offsetLeft, offsetTop: v.offsetTop,
            width: v.width, height: v.height, scale: v.scale
        }}
    };
})()"""


async def browser_pid(browser: Browser) -> int | None:
    """A missing process identity disables native matching, not DOM actions."""
    from playwright.async_api import Error

    session = await browser.new_browser_cdp_session()
    try:
        data = await session.send("SystemInfo.getProcessInfo")
        pids = [item["id"] for item in data["processInfo"] if item["type"] == "browser"]
        return pids[0] if len(pids) == 1 else None
    except Error:
        return None
    finally:
        await session.detach()


def _target(info: dict) -> dict:
    return {
        "targetId": info["targetId"],
        "contextId": info.get("browserContextId"),
        "title": info["title"],
        "url": info["url"],
    }


async def target_for(page: Page) -> dict:
    session = await page.context.new_cdp_session(page)
    try:
        return _target((await session.send("Target.getTargetInfo"))["targetInfo"])
    finally:
        await session.detach()


class BoundPage:
    """A retained Page is the authority. Never reconstruct one from its URL or title."""

    def __init__(self, page: Page, session: CDPSession, target_id: str):
        self.page = page
        self.session = session
        self.target_id = target_id

    @classmethod
    async def bind(cls, page: Page) -> BoundPage:
        session = await page.context.new_cdp_session(page)
        try:
            info = (await session.send("Target.getTargetInfo"))["targetInfo"]
            return cls(page, session, info["targetId"])
        except BaseException:
            await session.detach()
            raise

    async def frame(self) -> dict:
        return (await self.session.send("Page.getFrameTree"))["frameTree"]["frame"]

    async def identity(self, pid: int | None) -> dict:
        from playwright.async_api import Error

        info = await self.session.send("Target.getTargetInfo")
        target = _target(info["targetInfo"])
        frame = await self.frame()
        try:
            window = await self.session.send("Browser.getWindowForTarget")
        except Error:
            window = {}
        world = await self.session.send(
            "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": "computer-use-observation"}
        )
        state = await self.session.send(
            "Runtime.evaluate",
            {"contextId": world["executionContextId"], "expression": _PAGE_STATE, "returnByValue": True},
        )
        if target["targetId"] != self.target_id or frame["loaderId"] != (await self.frame())["loaderId"]:
            raise RuntimeError("Page changed while observing its identity.")
        return {
            **target,
            **state["result"]["value"],
            "documentId": frame["loaderId"],
            "pid": pid,
            "windowId": window.get("windowId"),
            "bounds": window.get("bounds"),
        }

    async def viewport_png(self) -> bytes:
        """Capture the current viewport at CSS resolution without activating the tab."""
        return await self.page.screenshot(type="png", scale="css")

    async def snapshot(self) -> dict:
        """Return accessible names and roles without exporting password/form values."""
        info = _target((await self.session.send("Target.getTargetInfo"))["targetInfo"])
        document = (await self.frame())["loaderId"]
        nodes = (await self.session.send("Accessibility.getFullAXTree"))["nodes"]
        if document != (await self.frame())["loaderId"]:
            raise RuntimeError("Document changed during snapshot.")
        lines = []
        for node in nodes:
            role = node.get("role", {}).get("value")
            if node.get("ignored") or role in (None, "none", "generic", "InlineTextBox"):
                continue
            name = node.get("name", {}).get("value", "")
            if not name and role in ("paragraph", "LineBreak"):
                continue
            lines.append(f"{role} {name}".strip())
        text = "\n".join(lines)
        return {**info, "documentId": document, "text": text[:24000], "truncated": len(text) > 24000}

    async def detach(self) -> None:
        if not self.page.is_closed():
            await self.session.detach()
