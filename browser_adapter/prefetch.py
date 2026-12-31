# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Coalesce DOM bursts into one latest, uncommitted control observation."""

import asyncio
from collections import Counter
from contextlib import suppress
from time import monotonic

from . import changes, dom_view
from .protocols import Rejected

_MIN_INTERVAL = 0.15


async def bind(tab, keys):
    """Bind only validated control identities in the same isolated main document."""
    handles = []
    send = tab.session.send
    try:
        for key in keys:
            reply = await send("DOM.resolveNode", {
                "backendNodeId": await dom_view.backend_id(tab, tab.refs.node_id(key)),
                "executionContextId": tab.observation_context,
            })
            handles.append(reply["object"]["objectId"])
        result = await send("Runtime.callFunctionOn", {
            "objectId": handles[0],
            "functionDeclaration": "function(...nodes){return globalThis.__cuDomFeed?.bind(nodes)}",
            "arguments": [{"objectId": item} for item in handles],
            "returnByValue": True,
        })
        revision = result.get("result", {}).get("value")
        if not isinstance(revision, int):
            raise Rejected("observer_unavailable")
        return revision
    except changes.PROBE_ERRORS as exc:
        raise Rejected("stale_ref") from exc
    finally:
        for item in handles:
            with suppress(*changes.PROBE_ERRORS):
                await send("Runtime.releaseObject", {"objectId": item})


class Prefetch:
    def __init__(self, tab, keys, revision):
        self.keys = tuple(keys)
        self.owner = tab.refs
        self.context = tab.observation_context
        self.latest = None
        self.stats = Counter()
        self.state = "waiting"
        self.miss = None
        self.task = asyncio.create_task(self._run(tab, revision), name="DOM control prefetch")

    async def close(self, tab):
        self.latest = None
        self.task.cancel()
        with suppress(asyncio.CancelledError):
            await self.task
        with suppress(*changes.PROBE_ERRORS, Rejected):
            async with asyncio.timeout(0.15):
                await changes.evaluate(tab, self.context, "globalThis.__cuDomFeed?.bind([])")

    async def _next(self, tab, revision):
        return await changes.wait_dom(tab, self.context, f"globalThis.__cuDomFeed?.next({int(revision)})")

    async def _run(self, tab, revision):
        deadline = 0.0
        try:
            while True:
                # The feed retains the latest revision while the reader cools down.
                delay = deadline - monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
                revision = await self._next(tab, revision)
                if revision is None or self.owner is not tab.refs or self.context != tab.observation_context:
                    self.state = "observer_stopped"
                    self.latest = None
                    return
                self.latest = None
                self.state = "in_progress"
                deadline = monotonic() + _MIN_INTERVAL
                token = self.owner.snapshot_id
                epoch = changes.tree_cache.window_epoch()
                async with asyncio.timeout(0.15):
                    # Background reads run outside the foreground driver's grant guard.
                    if getattr(tab, "grant", None):
                        await tab.frame()
                    view = await self.owner.focused_rows(tab, self.keys)
                    if getattr(tab, "grant", None):
                        await tab.frame()
                if view is not None and token == self.owner.snapshot_id:
                    self.latest = (revision, token, epoch, monotonic(), view)
                    self.state = "ready"
                else:
                    self.state = "empty_view" if view is None else "snapshot_changed"
        except (*changes.PROBE_ERRORS, Rejected):
            self.state = "observer_error"
            self.latest = None

    def consume(self, owner, keys, after, revision):
        latest, self.latest = self.latest, None
        self.miss = self._reason(owner, keys, after, revision, latest)
        if latest:
            self.state = "waiting"
        return None if self.miss else latest[-1]

    def _reason(self, owner, keys, after, revision, latest):
        if self.owner is not owner or self.keys != tuple(keys):
            return "scope_changed"
        if not latest:
            return self.state
        version, token, epoch, stamp, _ = latest
        if version != revision:
            return "revision_changed"
        if token != after:
            return "snapshot_changed"
        if epoch is not changes.tree_cache.window_epoch():
            return "epoch_changed"
        if monotonic() - stamp >= 5 * changes.tree_cache.window_lifetime():
            return "expired"
        return None

    def record(self, result):
        if result and result.get("prefetched"):
            self.stats["hit"] += 1
            return None
        reason = self.miss or ("full_fallback" if result is None else "view_changed")
        self.stats[reason] += 1
        return reason
