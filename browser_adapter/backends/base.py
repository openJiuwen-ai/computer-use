# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Shared Chromium attempts, including the single write boundary and cleanup receipt."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from time import monotonic

from ..browser_driver import WebFrame
from ..chrome import ManagedChrome
from ..page import BoundPage
from ..protocols import Attempt, Rejected, check_document, check_url
from .cdp import region


class ChromiumDriver:
    def __init__(self):
        self._browser = None
        self._managed: ManagedChrome | None = None
        self._tab: BoundPage | None = None
        self._pid: int | None = None

    @staticmethod
    def _errors():
        return (RuntimeError,), (TimeoutError,)

    def _session_lost(self) -> bool:
        return self._tab is None

    def _bound(self) -> BoundPage:
        if self._session_lost():
            raise Rejected("session_lost")
        return self._tab

    async def close(self) -> None:
        """Disconnect from the bound browser. Only terminate a private Chrome."""
        self._tab = self._pid = None
        self._openers.clear()
        browser, self._browser = self._browser, None
        managed, self._managed = self._managed, None
        try:
            await self._disconnect(browser)
        finally:
            if managed is not None:
                await managed.close()

    async def identity(self) -> dict:
        return await self._bound().identity(self._pid)

    async def viewport_png(self) -> bytes:
        """Capture only the bound document for comparison with a native window."""
        return await self._bound().viewport_png()

    async def perform(self, action: dict, timeout_ms: int, *, checkpoint: Callable[[], None] | None = None) -> dict:
        return await self._attempt(lambda attempt: self._execute(action, attempt), timeout_ms, checkpoint)

    async def _execute(self, action: dict, attempt: Attempt):
        """Validate the live target once before routing to page or backend operations."""
        tab = self._bound()
        kind = action["kind"]
        grant = getattr(tab, "grant", None)
        if grant:
            grant.allow(action)
            await tab.frame()  # Recheck the granted document and origin, even without documentId.
        if kind == "switch":
            await self._switch(tab, action["targetId"], attempt)
            return await self.identity()
        if action.get("targetId", tab.target_id) != tab.target_id:
            raise Rejected("target_changed")
        if kind == "tabs":
            return await self._pages()
        # Element operations check their document during resolution and again before input.
        if not grant and action.get("documentId") and kind in {"snapshot", "navigate", "newPage", "closePage"}:
            check_document(action, (await tab.frame())["loaderId"])
        if kind == "snapshot":
            return await self._snapshot(tab, action)
        if kind == "closePage":
            await self._close_page(tab, attempt)
            return await self.identity()
        if kind in {"navigate", "newPage"}:
            url = action.get("url")
            if url is not None or kind == "navigate":
                check_url(url)
            if kind == "newPage":
                await self._new_page(tab, attempt)
                tab = self._bound()
            if url is not None:
                await tab.navigate(url, attempt)
            return await self.identity()
        if kind == "inspectImage" or (action.get("target") or {}).get("by") == "ref":
            return await tab.refs.interact(tab, action, attempt)
        return await self._interact(tab, action, attempt)

    @staticmethod
    async def _snapshot(tab, action):
        snapshot = await tab.snapshot(cursor=action.get("cursor"))
        check_document(action, snapshot["documentId"])
        return snapshot

    async def observe_region(self, name: str, original: dict) -> WebFrame:
        return await region.observe(self._bound(), name, original, self.identity, prepare=True)

    async def click_region(self, frame, x, y, timeout_ms, *, checkpoint):
        return await self._attempt(
            lambda attempt: region.dispatch(self._bound(), frame, x, y, self.identity, attempt),
            timeout_ms,
            checkpoint,
        )

    async def _attempt(self, operation, timeout_ms, checkpoint):
        driver_errors, driver_timeouts = self._errors()

        attempt = Attempt(monotonic() + timeout_ms / 1000, checkpoint=checkpoint)
        try:
            async with asyncio.timeout(timeout_ms / 1000):
                attempt.remaining()
                value = await operation(attempt)
        except asyncio.CancelledError as exc:
            exc.dispatch = attempt.dispatch
            exc.cleanup = attempt.cleanup
            raise
        except Rejected as exc:
            reason = str(exc)
            result = {"status": "unavailable" if reason == "no_dom" else "error", "reason": reason}
            if exc.obstruction:
                result["obstruction"] = exc.obstruction
        except driver_timeouts:
            reason = "actionability_timeout" if attempt.dispatch == "notDispatched" else "timeout"
            result = {"status": "error", "reason": reason}
        except (KeyError, ValueError, TypeError, AttributeError):
            result = {"status": "error", "reason": "invalid_action"}
        except driver_errors:
            lost = self._session_lost()
            result = {"status": "error", "reason": "session_lost" if lost else "browser_error"}
        else:
            result = {"status": "ok", "value": value}
        if attempt.cleanup:
            result["cleanup"] = attempt.cleanup
        return {**result, "dispatch": attempt.dispatch, "targetId": self._tab.target_id if self._tab else None}
