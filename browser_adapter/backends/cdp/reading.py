# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read approved pages in task-owned tabs without enumerating the user's browser."""

from __future__ import annotations

import asyncio
from hashlib import sha256
from time import monotonic, time

from ...access import BrowserAccess
from ...chrome import ManagedChrome
from ...page import BoundPage
from ...protocols import Attempt, Rejected, check_document
from ..base import ChromiumDriver
from .borrowed import PageGrant
from .desktop_input import ClickTicket, matches, proof, single_click
from .driver import _Tab
from .locator import interact
from .reading_evidence import result_links, watch_input
from .site_evidence import enrich, popup_path
from .transport import Connection


def _empty_tree(snapshot):
    lines = snapshot["text"].strip().splitlines()
    return not lines or len(lines) == 1 and lines[0].startswith("RootWebArea")


class _ReadingTab(_Tab):
    access: BrowserAccess
    pending_replacement: str | None = None

    async def _approved_pair(self):
        info = (await self.session.send("Target.getTargetInfo"))["targetInfo"]
        frame = await BoundPage.frame(self)
        try:
            self.access.landing(info["url"])
            self.access.landing(frame["url"])
        except Rejected as error:
            if str(error) in ("invalid_access_page", "page_not_approved"):
                # A delayed redirect is not an ordinary stale snapshot. Do not disclose its destination.
                raise Rejected("page_left_scope") from None
            raise
        return info, frame

    async def frame(self):
        if self.grant:
            info, frame = await self._approved_pair()
            self.grant.verify(info, frame)
        else:
            frame = await BoundPage.frame(self)
            if frame["url"] != "about:blank":
                self.access.landing(frame["url"])
        return frame

    async def _wait_links(self, document, attempt):
        until = monotonic() + 6
        while True:
            if self.session.connection.intervened:
                raise Rejected("page_user_intervened")
            matches = await result_links(self, self.access, document)
            if matches or monotonic() >= until or attempt.remaining() < 1200:
                return
            await asyncio.sleep(0.3)

    async def observe(self, action, attempt):
        """A new observation can follow a reload. Never transplant an old cursor or document ID."""
        if not self.grant:
            raise Rejected("navigation_required")
        fresh = "cursor" not in action and "documentId" not in action
        # A fresh navigation can return a title-only AX tree while the new document is loading.
        tries = 6 if fresh and self.access.interactive else 2
        for retry in range(tries):
            attempt.remaining()
            try:
                if fresh:
                    await self._renew()
                current = await self.describe()
                check_document(action, current["documentId"])
                if fresh and self.access.search and self.access.link_origins:
                    await self._wait_links(current["documentId"], attempt)
                snapshot = await self.snapshot(cursor=action.get("cursor"))
                snapshot["url"] = self.access.landing(snapshot["url"])
                if current != await self.describe() or any(snapshot[key] != current[key] for key in current):
                    raise Rejected("document_changed")
                if self.access.link_origins:
                    snapshot["links"] = await result_links(self, self.access, current["documentId"])
                    if current != await self.describe():
                        raise Rejected("document_changed")
                if self.access.interactive:
                    if fresh and _empty_tree(snapshot):
                        if retry + 1 < tries and attempt.remaining() > 650:
                            await asyncio.sleep(0.25)
                            continue
                        snapshot["readiness"] = "no_page_content_yet"
                    await enrich(self, snapshot)
                    if current != await self.describe():
                        raise Rejected("document_changed")
                if fresh and getattr(self, "pending_replacement", None):
                    if self.pending_replacement == current["documentId"] or snapshot.get("readiness"):
                        snapshot["inputBlocked"] = "Awaiting proof of navigation. Do not repeat the click."
                    else:
                        self.pending_replacement = None
                snapshot.pop("contextId", None)
                return snapshot
            except Rejected as error:
                if retry + 1 >= tries or not fresh or str(error) != "document_changed":
                    raise
                # Only an observation may be repeated, inside the original budget.
                await asyncio.sleep(0.05)

    async def replaced_document(self, old):
        if not self.grant or self.grant.document != old:
            return False
        info, frame = await self._approved_pair()
        current = PageGrant.capture(info, frame, self.target_id, None, None)
        return (
            info["url"] == frame["url"] and current.context == self.grant.context
            and current.frame == self.grant.frame and current.document != old
        )

    async def _renew(self):
        info, frame = await self._approved_pair()
        if info["url"] != frame["url"]:
            raise Rejected("document_changed")
        candidate = PageGrant.capture(info, frame, self.target_id, None, None)
        if candidate.context != self.grant.context or candidate.frame != self.grant.frame:
            raise Rejected("context_changed")
        self.grant = candidate

    async def describe(self):
        if not self.grant:
            raise Rejected("navigation_required")
        frame = await self.frame()
        return {"targetId": self.target_id, "documentId": frame["loaderId"], "url": self.access.landing(frame["url"])}


class ReadingDriver(ChromiumDriver):
    """A single socket and one attachment per owned task tab, never global tab discovery."""

    def __init__(self, access: BrowserAccess):
        super().__init__()
        self.access = access
        self._ticket = None
        self._browser: Connection | None = None
        self._tabs: dict[str, _ReadingTab] = {}
        self._context = None
        self._managed = None

    async def start(self):
        if self.access.existing:
            try:
                if self.access.extension:
                    from ...extension import open_extension

                    self._browser = await open_extension(self.access)
                else:
                    self._browser = await Connection.open(self.access.connection_url(), None, wait_for_permission=True)
            except (OSError, TimeoutError) as error:
                raise Rejected("extension_unavailable" if self.access.extension else "debugging_unavailable") from error
            return
        self._managed = ManagedChrome()
        try:
            binary = "msedge" if self.access.browser == "msedge" else None
            endpoint = await self._managed.start(binary, headless=False)
            self._browser = await Connection.open(endpoint, None)
        finally:
            if not self._browser:
                await self._managed.close()

    def _session_lost(self):
        return not self._browser or self._browser.lost

    async def close(self):
        browser, self._browser = self._browser, None
        if not browser:
            return
        managed, self._managed = self._managed, None
        tabs, self._tabs = self._tabs, {}
        self._tab = None
        try:
            if self.access.existing and not self.access.interactive:
                # Only fully attached task tabs have enough evidence for selective cleanup.
                for tab in tabs.values():
                    if browser.lost:
                        break
                    try:
                        async with asyncio.timeout(2):
                            await browser.close_untouched(tab.session.session_id, tab.target_id)
                    except (RuntimeError, Rejected, TimeoutError):
                        # Uncertain ownership or already closed. Never try a substitute ID.
                        continue
        finally:
            try:
                await browser.close()
            finally:
                if managed:
                    await managed.close()

    async def _create(self, attempt: Attempt):
        self.access.check()
        attempt.begin_write()
        params = {"url": "about:blank", "background": self.access.existing}
        created = await self._browser.send("Target.createTarget", params)
        target = created["targetId"]
        reuse = self.access.extension and created.get("reused") is True
        attempt.dispatch = "dispatched"
        tab = await _ReadingTab.attach(self._browser, target)
        tab.access = self.access
        await watch_input(tab)
        info = (await tab.session.send("Target.getTargetInfo"))["targetInfo"]
        context = info.get("browserContextId")
        if not context or self._context not in (None, context) or info["targetId"] != target:
            raise Rejected("context_changed")
        expected = self.access.pages[0] if reuse else "about:blank"
        if info["type"] != "page" or info.get("subtype") or info["url"] != expected:
            raise Rejected("target_changed")
        if reuse:
            await tab.bind_grant(None, None)
        self._context = context
        self._tab = self._tabs[target] = tab
        return tab

    async def identity(self):
        self.access.check()
        return await self._bound().describe()

    async def begin_desktop_input(self, code):
        self._ticket = None
        if not self.access.interactive or self._session_lost() or self._tab is None:
            return None
        intent = single_click(code, self.access.browser)
        if intent is None:
            return None
        self.access.check()
        tab = self._bound()
        page = await tab.describe()
        if self._browser.intervened:
            return None
        self._ticket = ClickTicket(
            tab.session.session_id, self._browser.input_epoch, page, round(time() * 1000), intent.target,
        )
        return self._ticket

    async def finish_desktop_input(self, ticket, raw):
        current, self._ticket = self._ticket, None
        if current is None or current is not ticket:
            return False
        if self._session_lost() or self._tab is None:
            return False
        self.access.check()
        tab = self._bound()
        packet = proof(raw, ticket, self.access.browser)
        if not await matches(tab, ticket, packet):
            return False
        self.access.check()
        # Do not rewind the monotonic epoch or revoke the user's tab ownership.
        self._browser.intervened.discard(ticket.session)
        self._browser.last_external_input = None
        return True

    async def input_sample(self):
        """Drain even while paused. An already-set flag cannot tell us about a second scroll."""
        self.access.check()
        if self._session_lost() or not self._browser.intervened or not self._tabs:
            return None
        for tab in self._tabs.values():
            await tab.describe()
        last = self._browser.last_external_input
        if last is None:
            return None
        return self._browser.input_epoch, monotonic() - last

    async def resume_quiet(self, epoch):
        sample = await self.input_sample()
        if sample is None or sample[0] != epoch or sample[1] < 5:
            return False
        self.access.check()
        self._browser.intervened.clear()
        return True

    async def resume_after_input(self) -> bool:
        self.access.check()
        if self._session_lost() or not self._browser.intervened:
            return False
        epoch = self._browser.input_epoch
        for tab in self._tabs.values():
            await tab.describe()
        if self._browser.input_epoch != epoch:
            return False
        self._browser.intervened.clear()
        return True

    def _check_input(self):
        if self._browser.intervened:
            raise Rejected("page_user_intervened")

    async def input_pending(self):
        """Drain events generated during model inference, before any input or switch of mechanism."""
        if self._session_lost():
            raise Rejected("session_lost")
        if self._tab and not self._browser.intervened:
            if self.access.extension:
                # Extension clients use a renderer round trip that returns no page data.
                await self._tab.session.send("Runtime.evaluate", {"expression": "void 0", "silent": True})
            else:
                await self._tab.session.send("Runtime.getIsolateId")
        return bool(self._browser.intervened)

    async def _execute(self, action, attempt):
        if self._session_lost():
            raise Rejected("session_lost")
        original = attempt.checkpoint

        def check():
            if original:
                original()
            self._check_input()

        # A user can take over while resolving a node, waiting for readiness or typing.
        # Check before begin_write, never block a mandatory mouse/key release.
        attempt.checkpoint = check
        try:
            if action["kind"] not in ("snapshot", "tabs", "switch"):
                await self.input_pending()
            self._check_input()
            result = await self._read(action, attempt)
        except (Rejected, RuntimeError):
            self._check_input()
            raise
        finally:
            attempt.checkpoint = original
        self._check_input()
        return result

    async def _read(self, action, attempt):
        self.access.allow(action)
        kind = action["kind"]
        if kind == "tabs":
            return [await tab.describe() for tab in self._tabs.values()]
        if kind == "switch":
            tab = self._tabs.get(action.get("targetId"))
            if not tab:
                raise Rejected("target_not_found")
            value = await tab.describe()
            check_document(action, value["documentId"])
            self._tab = tab  # Change the SDK selection, never the user's foreground tab.
            return value
        tab = self._tab
        if "targetId" in action and (not tab or action["targetId"] != tab.target_id):
            raise Rejected("target_changed")
        if kind == "snapshot":
            if not tab:
                raise Rejected("navigation_required")
            return await tab.observe(action, attempt)
        if self.access.interactive and tab and tab.pending_replacement:
            raise Rejected("awaiting_navigation_evidence")
        if self.access.interactive and kind in ("click", "type"):
            if not tab or not tab.grant:
                raise Rejected("navigation_required")
            self._browser.popup_urls[tab.session.session_id] = None
            # The site's action scope is narrower than ChromiumDriver._execute.
            # Preserve its reference routing without switching to a generic locator.
            operation = tab.refs.interact if action["target"]["by"] == "ref" else interact
            result = await operation(tab, {**action, "_picker": "deny"}, attempt)
            if kind == "click" and attempt.dispatch == "dispatched":
                path = popup_path(tab)
                if path:
                    return {**(result or {}), "requestedPopupPath": path, "observationRequired": True,
                            "guidance": "A new window was requested. Check the original page. "
                                        "The URL is evidence of the request only. Do not click again."}
            if tab.pending_replacement:
                return {"observationRequired": True,
                        "guidance": "Input dispatched. Check a new snapshot before writing."}
            if kind == "type" and attempt.dispatch == "dispatched":
                tab.typed_digest = sha256(action["text"].encode()).digest()
            return result
        if tab and not self.access.interactive:
            check_document(action, (await tab.describe())["documentId"])
        elif "documentId" in action:
            raise Rejected("document_changed")
        self._check_input()
        if not tab or kind == "newPage":
            tab = await self._create(attempt)
            if tab.grant:
                # The extension attached to the approved home. Never reload an existing draft.
                return await tab.describe()
        self.access.check()
        # Rebind only after a deliberate approved navigation. A failed redirect
        # leaves the tab unbound and cannot yield content to a later snapshot.
        self._check_input()
        tab.grant = None
        if self.access.interactive:
            # A deliberate return home clears the result notice but preserves the duplicate guard.
            tab.expect_result = False
            tab.result_document = None
            tab.prior_forms = (None, {})
            self._browser.popup_urls[tab.session.session_id] = None
        await tab.navigate(action["url"], attempt)
        await tab.bind_grant(None, None)
        if tab.grant.context != self._context:
            tab.grant = None
            raise Rejected("context_changed")
        return await tab.describe()
