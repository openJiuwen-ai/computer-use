# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One Playwright connection and explicitly selected live tab per engine session."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from time import monotonic
from typing import TYPE_CHECKING

from .actions import Attempt, Rejected, check_document, check_url, interact
from .chrome import ManagedChrome, check_endpoint
from .page import BoundPage, browser_pid, target_for

if TYPE_CHECKING:
    from playwright.async_api import Browser, Page, Playwright


class BrowserAdapter:
    def __init__(self):
        self._driver: Playwright | None = None
        self._browser: Browser | None = None
        self._managed: ManagedChrome | None = None
        self._tab: BoundPage | None = None
        self._pid: int | None = None
        self._openers: dict[Page, Page] = {}

    async def start(
        self,
        *,
        headless: bool,
        executable: str | None = None,
        endpoint: str | None = None,
        target_id: str | None = None,
    ) -> None:
        if self._driver is not None:
            raise RuntimeError("Browser already started.")
        if endpoint is not None:
            check_endpoint(endpoint, target_id)
        elif target_id is not None:
            raise ValueError("A target_id requires a local CDP endpoint.")

        from playwright.async_api import async_playwright

        self._driver = await async_playwright().start()
        try:
            if endpoint is None:
                self._managed = ManagedChrome()
                endpoint = await self._managed.start(executable, headless)
            # The ordinary Playwright launch emulates focus: two tabs can BOTH
            # report visible and focused. Keep Chrome's real visibility state.
            self._browser = await self._driver.chromium.connect_over_cdp(endpoint, no_defaults=True)
            self._pid = await browser_pid(self._browser)
            if self._managed is not None and self._pid is not None and self._pid != self._managed.process.pid:
                raise RuntimeError("Chrome process identity mismatch.")
            pages = [page for context in self._browser.contexts for page in context.pages]
            if self._managed is not None:
                candidates = [page for page in pages if page.url == "about:blank"]
            else:
                candidates = [page for page in pages if (await target_for(page))["targetId"] == target_id]
            if len(candidates) != 1:
                raise RuntimeError("Cannot uniquely identify the requested Chrome page.")
            self._tab = await BoundPage.bind(candidates[0])
        except BaseException:
            await self.close()
            raise

    async def close(self) -> None:
        """Closing a CDP client disconnects it. Only our private process is terminated."""
        self._tab = None
        self._openers.clear()
        browser, self._browser = self._browser, None
        driver, self._driver = self._driver, None
        managed, self._managed = self._managed, None
        try:
            if browser is not None:
                await browser.close()
        finally:
            try:
                if driver is not None:
                    await driver.stop()
            finally:
                if managed is not None:
                    await managed.close()

    def _bound(self) -> BoundPage:
        if self._tab is None or self._tab.page.is_closed():
            raise Rejected("session_lost")
        return self._tab

    async def identity(self) -> dict:
        return await self._bound().identity(self._pid)

    async def viewport_png(self) -> bytes:
        """Capture only the bound document for comparison with a native window."""
        return await self._bound().viewport_png()

    async def perform(self, action: dict, timeout_ms: int, *, checkpoint: Callable[[], None] | None = None) -> dict:
        from playwright.async_api import Error
        from playwright.async_api import TimeoutError as PlaywrightTimeout

        attempt = Attempt(monotonic() + timeout_ms / 1000, checkpoint=checkpoint)
        try:
            async with asyncio.timeout(timeout_ms / 1000):
                attempt.remaining()
                value = await self._execute(action, attempt)
        except asyncio.CancelledError as exc:
            exc.dispatch = attempt.dispatch
            raise
        except Rejected as exc:
            reason = str(exc)
            result = {"status": "unavailable" if reason == "no_dom" else "error", "reason": reason}
        except (TimeoutError, PlaywrightTimeout):
            reason = "actionability_timeout" if attempt.dispatch == "notDispatched" else "timeout"
            result = {"status": "error", "reason": reason}
        except (KeyError, ValueError, TypeError, AttributeError):
            result = {"status": "error", "reason": "invalid_action"}
        except (Error, RuntimeError):
            lost = not self._browser or not self._browser.is_connected() or not self._tab or self._tab.page.is_closed()
            result = {"status": "error", "reason": "session_lost" if lost else "browser_error"}
        else:
            result = {"status": "ok", "value": value}
        return {**result, "dispatch": attempt.dispatch, "targetId": self._tab.target_id if self._tab else None}

    async def _execute(self, action: dict, attempt: Attempt):
        tab = self._bound()
        kind = action["kind"]
        if kind == "switch":
            target_id = action["targetId"]
            for page in tab.page.context.pages:
                if (await target_for(page))["targetId"] == target_id:
                    return await self._select(page, attempt)
            raise Rejected("target_not_found")
        if action.get("targetId", tab.target_id) != tab.target_id:
            raise Rejected("target_changed")
        if kind == "tabs":
            return [await target_for(page) for page in tab.page.context.pages]
        if kind == "snapshot":
            snapshot = await tab.snapshot()
            check_document(action, snapshot["documentId"])
            return snapshot
        if kind == "closePage":
            opener = self._openers.get(tab.page)
            if opener is None or opener.is_closed():
                raise Rejected("no_owned_return_page")
            attempt.begin_write()
            await tab.page.close()
            attempt.dispatch = "dispatched"
            self._openers.pop(tab.page)
            return await self._select(opener, attempt)
        if kind in {"newPage", "navigate"}:
            url = action.get("url")
            if url is not None or kind == "navigate":
                check_url(url)
            if kind == "newPage":
                attempt.begin_write()
                page = await tab.page.context.new_page()
                self._openers[page] = tab.page
                attempt.dispatch = "dispatched"
                await self._select(page, attempt)
                tab = self._bound()
            if url is not None:
                timeout = attempt.begin_write()
                await tab.page.goto(url, timeout=timeout, wait_until="domcontentloaded")
                attempt.dispatch = "dispatched"
            return await self.identity()
        return await interact(tab, action, attempt)

    async def _select(self, page: Page, attempt: Attempt) -> dict:
        previous = self._tab
        tab = await BoundPage.bind(page)
        try:
            attempt.begin_write()
            await page.bring_to_front()
        except BaseException:
            await tab.detach()
            raise
        attempt.dispatch = "dispatched"
        self._tab = tab
        await previous.detach()
        return await self.identity()
