# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One Playwright connection and explicitly selected live tab per engine session."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .backends.base import ChromiumDriver
from .backends.playwright.actions import interact
from .chrome import ManagedChrome, check_endpoint
from .page import BoundPage, browser_pid, target_for
from .protocols import Attempt, Rejected

if TYPE_CHECKING:
    from playwright.async_api import Browser, Page, Playwright


class BrowserAdapter(ChromiumDriver):
    _browser: Browser | None

    def __init__(self):
        super().__init__()
        self._driver: Playwright | None = None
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

    async def _disconnect(self, browser):
        driver, self._driver = self._driver, None
        try:
            if browser is not None:
                await browser.close()
        finally:
            if driver is not None:
                await driver.stop()

    @staticmethod
    def _errors():
        from playwright.async_api import Error
        from playwright.async_api import TimeoutError as PlaywrightTimeout

        return (RuntimeError, Error), (TimeoutError, PlaywrightTimeout)

    def _session_lost(self) -> bool:
        return (
            self._tab is None
            or self._tab.page.is_closed()
            or (self._browser is not None and not self._browser.is_connected())
        )

    _interact = staticmethod(interact)

    async def _pages(self):
        return [await target_for(page) for page in self._bound().page.context.pages]

    async def _switch(self, tab, target_id, attempt):
        for page in tab.page.context.pages:
            if (await target_for(page))["targetId"] == target_id:
                return await self._select(page, attempt)
        raise Rejected("target_not_found")

    async def _close_page(self, tab, attempt):
        opener = self._openers.get(tab.page)
        if opener is None or opener.is_closed():
            raise Rejected("no_owned_return_page")
        attempt.begin_write()
        await tab.page.close()
        attempt.dispatch = "dispatched"
        self._openers.pop(tab.page)
        return await self._select(opener, attempt)

    async def _new_page(self, tab, attempt):
        attempt.begin_write()
        page = await tab.page.context.new_page()
        self._openers[page] = tab.page
        attempt.dispatch = "dispatched"
        await self._select(page, attempt)

    async def _select(self, page: Page, attempt: Attempt) -> None:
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
