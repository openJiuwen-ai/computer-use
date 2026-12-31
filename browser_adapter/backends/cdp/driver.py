# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Chromium driver using a single, directly attached, local DevTools socket."""

from __future__ import annotations

import asyncio
import base64
from io import BytesIO

from PIL import Image

from ...chrome import ManagedChrome, check_endpoint
from ...page import BoundPage, _target
from ...protocols import Attempt, Rejected, check_document, check_url
from ..base import ChromiumDriver
from .borrowed import PageGrant, check_grant
from .locator import interact
from .transport import Connection, Session


class _Tab(BoundPage):
    grant: PageGrant | None = None

    async def bind_grant(self, expected_document, expected_origin):
        info = (await self.session.send("Target.getTargetInfo"))["targetInfo"]
        self.grant = PageGrant.capture(info, await self.frame(), self.target_id, expected_document, expected_origin)
        await self.frame()

    async def frame(self):
        if not self.grant:
            return await super().frame()
        info = (await self.session.send("Target.getTargetInfo"))["targetInfo"]
        frame = await super().frame()
        self.grant.verify(info, frame)
        return frame

    @classmethod
    async def attach(cls, browser: Connection, target_id: str) -> _Tab:
        attached = await browser.send("Target.attachToTarget", {"targetId": target_id, "flatten": True})
        return cls(None, Session(browser, attached["sessionId"]), target_id)

    async def detach(self):
        await self.stop_observing()
        await self.session.detach()

    async def window(self) -> dict:
        try:
            return await self.session.send("Browser.getWindowForTarget")
        except RuntimeError:
            # Some Chrome surfaces have no native window, but still support page input.
            return {}

    async def viewport_png(self) -> bytes:
        viewport = (await self.identity(None))["viewport"]
        width, height, scale = viewport["width"], viewport["height"], viewport["devicePixelRatio"]
        capture = await self.session.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
        png = base64.b64decode(capture["data"])
        with Image.open(BytesIO(png)) as view:
            if view.size == (width, height):
                return png
            if abs(view.width - width * scale) > 1 or abs(view.height - height * scale) > 1:
                raise Rejected("viewport_size_mismatch")
            result = BytesIO()
            view.resize((width, height), Image.Resampling.BOX).save(result, format="PNG")
            return result.getvalue()

    async def navigate(self, url: str, attempt: Attempt):
        attempt.begin_write()
        result = await self.session.send("Page.navigate", {"url": url})
        attempt.dispatch = "dispatched"
        if result.get("errorText") or result.get("isDownload"):
            raise Rejected("navigation_failed")
        # Acknowledging Page.navigate is not evidence that the new document has loaded.
        # Same-document navigations omit loaderId and keep the old execution context.
        loader = result.get("loaderId")
        while loader:
            attempt.remaining()
            frame = await self.frame()
            if frame["loaderId"] == loader:
                world = await self.session.send(
                    "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": "computer-use-observation"}
                )
                state = await self.session.send(
                    "Runtime.evaluate", {"contextId": world["executionContextId"], "expression": "document.readyState"}
                )
                if state["result"].get("value") in ("interactive", "complete"):
                    if (await self.frame())["loaderId"] != loader:
                        raise Rejected("document_changed")
                    return
            await asyncio.sleep(0.025)


class DirectDriver(ChromiumDriver):
    """Own a private Chrome or borrow one explicitly named local tab without taking ownership."""

    def __init__(self):
        self._browser: Connection | None = None
        self._managed: ManagedChrome | None = None
        self._openers: dict[str, str] = {}
        self._context_id: str | None = None

    async def start(
        self, *, headless: bool, executable=None, endpoint=None, target_id=None,
        expected_document=None, expected_origin=None, show_on_launch=False,
    ):
        if self._browser is not None:
            raise RuntimeError("Browser already started.")
        if show_on_launch and (endpoint or headless):
            raise ValueError("Only a new private headed Chrome can be shown on launch")
        check_grant(endpoint, expected_document, expected_origin)
        if endpoint is not None:
            check_endpoint(endpoint, target_id)
        elif target_id is not None:
            raise ValueError("A target_id requires a local CDP endpoint.")
        try:
            if endpoint is None:
                self._managed = ManagedChrome()
                endpoint = await self._managed.start(executable, headless)
            self._browser = await Connection.open(endpoint, target_id)
            try:
                processes = (await self._browser.send("SystemInfo.getProcessInfo"))["processInfo"]
                pids = [item["id"] for item in processes if item["type"] == "browser"]
                self._pid = pids[0] if len(pids) == 1 else None
            except RuntimeError:
                self._pid = None
            if self._managed and self._pid is not None and self._pid != self._managed.process.pid:
                raise RuntimeError("Chrome process identity mismatch.")
            if target_id:
                # This connection has no permission to discover unrelated tabs, even during bootstrap.
                self._tab = await _Tab.attach(self._browser, target_id)
                await self._tab.bind_grant(expected_document, expected_origin)
                self._context_id = self._tab.grant.context
                return
            matches = [page for page in await self._pages() if page["url"] == "about:blank"]
            if len(matches) != 1:
                raise RuntimeError("Cannot uniquely identify the requested Chrome page.")
            self._context_id = matches[0]["contextId"]
            self._tab = await _Tab.attach(self._browser, matches[0]["targetId"])
            if show_on_launch:
                # Focus once at creation, while it still owns exactly one blank page.
                # Never refocus an existing session to satisfy a later guard.
                await self._tab.session.send("Page.bringToFront")
        except BaseException:
            await self.close()
            raise

    async def close(self):
        self._tab = None
        self._pid = None
        self._context_id = None
        self._openers.clear()
        browser, self._browser = self._browser, None
        managed, self._managed = self._managed, None
        try:
            if browser is not None:
                await browser.close()
        finally:
            if managed is not None:
                await managed.close()

    def _session_lost(self) -> bool:
        return not self._browser or self._browser.lost or self._tab is None

    def _is_session_page(self, info):
        if info["type"] != "page" or info.get("subtype"):
            return False
        return self._tab is None or info.get("browserContextId") == self._context_id

    async def _guard(self, operation, *, preflight=True):
        """Do not return text or pixels captured across a document change."""
        tab = self._bound()
        if not tab.grant:
            return await operation()
        if preflight:
            await tab.frame()
        try:
            value = await operation()
        except Rejected as exc:
            if str(exc) == "no_dom":
                # Only a miss on the granted page can authorize visual continuation.
                await tab.frame()
            raise
        await tab.frame()
        return value

    async def _attempt(self, operation, timeout_ms, checkpoint):
        # Keep verification inside the original deadline and retain any actual dispatch.
        # _execute checks grants after rejecting forbidden methods locally. For a
        # continuation, region.dispatch starts with a verified identity read.
        async def guarded(attempt):
            return await self._guard(lambda: operation(attempt), preflight=False)

        return await super()._attempt(guarded, timeout_ms, checkpoint)

    async def identity(self):
        return await self._guard(super().identity)

    async def viewport_png(self):
        return await self._guard(super().viewport_png)

    async def observe_region(self, name, original):
        observe = super().observe_region
        return await self._guard(lambda: observe(name, original))

    async def has_empty_file_controls(self, document_id):
        """Confirm a local picker is possible and empty without returning file metadata."""
        tab = self._bound()
        frame = await tab.frame()
        check_document({"documentId": document_id}, frame["loaderId"])
        world = await tab.session.send(
            "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": "computer-use-observation"}
        )
        result = await tab.session.send("Runtime.evaluate", {
            "contextId": world["executionContextId"],
            "expression": """(() => {
                const fields = Array.from(document.querySelectorAll('input[type=file i]'));
                return fields.some(el => !el.disabled) && fields.every(el => el.files?.length === 0);
            })()""",
            "returnByValue": True,
        })
        return (await tab.frame())["loaderId"] == document_id and result["result"].get("value") is True

    async def _pages(self):
        targets = (await self._browser.send("Target.getTargets"))["targetInfos"]
        return [_target(info) for info in targets if self._is_session_page(info)]

    async def _select(self, target_id: str, attempt: Attempt, *, closed=False):
        previous = self._bound()
        current = await _Tab.attach(self._browser, target_id)
        try:
            attempt.begin_write()
            await self._browser.send("Target.activateTarget", {"targetId": target_id})
        except BaseException:
            await current.detach()
            raise
        attempt.dispatch = "dispatched"
        self._tab = current
        if not closed:
            await previous.detach()

    async def _execute(self, action: dict, attempt: Attempt):
        tab = self._bound()
        kind = action["kind"]
        if tab.grant:
            tab.grant.allow(action)
            await tab.frame()
        if kind == "switch":
            if not any(page["targetId"] == action["targetId"] for page in await self._pages()):
                raise Rejected("target_not_found")
            await self._select(action["targetId"], attempt)
            return await self.identity()
        if action.get("targetId", tab.target_id) != tab.target_id:
            raise Rejected("target_changed")
        if kind == "tabs":
            return await self._pages()
        if action.get("documentId"):
            check_document(action, (await tab.frame())["loaderId"])
        if kind == "snapshot":
            snapshot = await tab.snapshot(cursor=action.get("cursor"))
            check_document(action, snapshot["documentId"])
            return snapshot
        if kind == "closePage":
            opener = self._openers.get(tab.target_id)
            if not opener or not any(page["targetId"] == opener for page in await self._pages()):
                raise Rejected("no_owned_return_page")
            attempt.begin_write()
            await self._browser.send("Target.closeTarget", {"targetId": tab.target_id})
            attempt.dispatch = "dispatched"
            del self._openers[tab.target_id]
            await self._select(opener, attempt, closed=True)
            return await self.identity()
        if kind in {"navigate", "newPage"}:
            url = action.get("url")
            if url is not None or kind == "navigate":
                check_url(url)
            if kind == "newPage":
                params = {"url": "about:blank"}
                if self._context_id:
                    params["browserContextId"] = self._context_id
                attempt.begin_write()
                target = (await self._browser.send("Target.createTarget", params))["targetId"]
                attempt.dispatch = "dispatched"
                self._openers[target] = tab.target_id
                await self._select(target, attempt)
                tab = self._bound()
            if url is not None:
                await tab.navigate(url, attempt)
            return await self.identity()
        return await interact(tab, action, attempt)
