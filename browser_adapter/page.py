# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Per-document evidence for a single Chromium target, independent of native handles."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import uuid4

from .protocols import Attempt
from .refs import AXRefs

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
        self.refs = AXRefs()
        self.observing = False
        self.prefetch = None
        self.observation_context = None
        self.observation_world = "computer-use-state-" + uuid4().hex
        self.last_disclosure = None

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

    async def window(self) -> dict:
        from playwright.async_api import Error

        try:
            return await self.session.send("Browser.getWindowForTarget")
        except Error:
            return {}

    async def identity(self, pid: int | None) -> dict:
        info = await self.session.send("Target.getTargetInfo")
        target = _target(info["targetInfo"])
        frame = await self.frame()
        window = await self.window()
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

    async def navigate(self, url: str, attempt: Attempt):
        timeout = attempt.begin_write()
        await self.page.goto(url, timeout=timeout, wait_until="domcontentloaded")
        attempt.dispatch = "dispatched"

    async def viewport_png(self) -> bytes:
        """Capture the current viewport at CSS resolution without activating the tab."""
        return await self.page.screenshot(type="png", scale="css")

    async def _cancel_prefetch(self):
        current, self.prefetch = self.prefetch, None
        if current:
            await current.close(self)

    async def stop_observing(self):
        from . import changes
        from .protocols import Rejected

        await self._cancel_prefetch()
        if self.observing:
            try:
                await changes.feed(self, await self.frame(), "stop")
            except (*changes.PROBE_ERRORS, Rejected):
                pass
            self.observing = False

    async def snapshot(self, *, cursor=None, after=None, focus=None, watch=None, query=None) -> dict:
        """Return accessible names and roles without exporting password/form values."""
        from . import changes, records
        from .prefetch import Prefetch, bind
        from .protocols import Rejected

        info = _target((await self.session.send("Target.getTargetInfo"))["targetInfo"])
        if self.prefetch:
            different_focus = watch != "read" and tuple(focus or ()) != self.prefetch.keys
            if watch in ("prefetch", "stop") or different_focus:
                await self._cancel_prefetch()
        if not watch and not focus:
            return await self.refs.snapshot(self, info, cursor=cursor, after=after)
        if info["targetId"] != self.target_id:
            raise Rejected("target_changed")
        frame = await self.frame()
        extra = {}
        if watch == "prefetch":
            self.refs.validate_focus(frame, focus, after)
            if self.refs.small_page:
                raise Rejected("small_page")
        if watch or self.prefetch:
            mode = "start" if watch in ("prefetch", "records") else watch or "read"
            summary = await changes.feed(self, frame, mode)
            self.observing = summary["active"]
            if watch == "records":
                return {**info, **await records.snapshot(self, frame, after, query)}
            extra["domChanges"] = summary
            if watch in ("read", "stop", "prefetch"):
                if (await self.frame()).get("loaderId") != frame.get("loaderId"):
                    raise Rejected("document_changed")
                if watch == "prefetch":
                    if not summary["active"]:
                        raise Rejected("observer_unavailable")
                    summary["focusRevision"] = await bind(self, focus)
                    self.prefetch = Prefetch(self, focus, summary["focusRevision"])
                return {**info, **extra, "documentId": frame["loaderId"]}
        cached = None
        if self.prefetch:
            cached = self.prefetch.consume(self.refs, focus, after, summary.get("focusRevision"))
        result = await self.refs.focus(self, info, frame, focus, after, cached) if focus else None
        if self.prefetch:
            reason = self.prefetch.record(result)
            if reason:
                extra["prefetchMiss"] = reason
        if result is None:
            await self._cancel_prefetch()
            result = await self.refs.snapshot(self, info, cursor=cursor, after=None if focus else after)
            if focus:
                result["scope"] = "full"
        if result["documentId"] != frame["loaderId"]:
            raise Rejected("document_changed")
        return {**result, **extra}

    async def detach(self) -> None:
        if not self.page.is_closed():
            await self.stop_observing()
            await self.session.detach()
