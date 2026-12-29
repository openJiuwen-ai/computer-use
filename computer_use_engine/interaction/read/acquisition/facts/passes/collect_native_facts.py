# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Collect native facts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computer_use.interaction.read.acquisition.facts import tree_cache
from computer_use.interaction.read.acquisition.facts.model import QUERY, CollectedFacts, FactProfile
from computer_use.native.queries import reading_foreground_tree, reading_write_result
from computer_use.pipeline import Contract, Pass
from computer_use.session.operations import current_operation_budget

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from computer_use.interaction.read.acquisition.reader import NativeReader
    from computer_use.pipeline.core import Control


def create(*, reader: NativeReader) -> Callable[[FactProfile, Control], Awaitable[CollectedFacts]]:
    def reusable(plan: FactProfile, target) -> tree_cache.CacheKey | None:
        """Identify a cache candidate using directory evidence or a window subscription."""
        request = plan.scope.request
        if not tree_cache.enabled() or reading_write_result.get():
            return None
        if request.children_page is not None or request.relation_page is not None or request.strict_window:
            return None
        if target.instance is None or target.surface is None or target.node is None:
            return None
        stamp = tree_cache.generation()
        epoch = tree_cache.window_epoch()
        desktop = None
        if epoch is None:
            return None
        if stamp is None:
            if "nativeReadEvents" not in reader.port.capabilities or request.scope_kind != "window":
                return None
            if request.settle_result_rows or request.text_page:
                return None
            if tree_cache.desktop_epoch() is not None and reader.port.platform == "windows":
                # Both a pre-opened window lease and a lease directly on its
                # root belong to the same uninterrupted desktop input epoch.
                if not plan.options.get("visible_only") or "nativeReadChangePollV1" not in reader.port.capabilities:
                    return None
                if request.node is not None or request.fields is not None:
                    return None
                desktop = tree_cache.desktop_epoch()
            elif request.read.target.node is not None:
                return None
            stamp = {"session": target.session}
        elif (
            not all(stamp.get(k) for k in ("session", "token", "incarnation"))
            or stamp["session"] != getattr(target, "session", stamp["session"])
        ):
            return None
        # App generations alone miss viewport changes. A Windows desktop lease
        # also checks the native subscription within the current input epoch.
        if reading_foreground_tree.get() and desktop is None:
            return None
        return tree_cache.CacheKey(
            session=stamp["session"],
            token=stamp.get("token"),
            incarnation=stamp.get("incarnation"),
            write_epoch=epoch,
            desktop=desktop,
            application=stamp.get("application"),
            instance=target.instance,
            root_window=target.root_window,
            surface=target.surface,
            node=target.node,
            fields=tuple(plan.fields),
            max_nodes=request.max_nodes,
            max_depth=plan.max_depth,
            scope_kind=request.scope_kind,
            options=repr(sorted(plan.options.items())),
        )

    async def collect(plan: FactProfile, control: Control) -> CollectedFacts:
        """Read the planned fields and graph scope under the active native lease and collection
        limits.
        """
        read, target = plan.scope.request.read, plan.scope.target
        timeout_ms = read.remaining()
        query_remaining = plan.scope.request.query_remaining
        if query_remaining is not None:
            timeout_ms = min(timeout_ms, query_remaining())
        options = plan.options
        if (
            plan.scope.request.settle_result_rows and reader.port.platform == "macos"
            and "nativeResultRowSettling" in reader.port.capabilities
        ):
            budget = current_operation_budget()
            target_left = budget.target_available_ms() if budget is not None else 0
            if budget is not None and target_left > 0:
                # Keep the normal collection timeout. The driver uses this separate
                # allowance only for a proven recent edit of this window.
                hard_left = budget.available_ms()
                settling_ms = min(1850, target_left + 850, timeout_ms)
                if hard_left is not None:
                    settling_ms = min(settling_ms, hard_left)
                if settling_ms > 0:
                    options = {**options, "settle_result_rows_ms": settling_ms}
        # Waiting for freshly written result rows to settle is a post-write read: the settled
        # rows are exactly what distinguishes it from a plain window walk, so it must neither
        # reuse a retained batch nor retain its own.
        key = None if options is not plan.options else reusable(plan, target)
        # A re-read whose earlier capture was explicitly invalidated must not replay the batch
        # that evidence has already contradicted, yet what it collects now replaces it.
        if key is not None:
            retained = await tree_cache.lookup_verified(key, plan, reader.port, timeout_ms)
            if retained is not None:
                return tree_cache.record_batch(key, retained, reused=True)
            if key.token is None:
                timeout_ms = min(read.remaining(), query_remaining()) if query_remaining else read.remaining()
        reply = await reader.port.nodes(
            read.token,
            target,
            plan.fields,
            plan.scope.request.max_nodes,
            plan.max_depth,
            timeout_ms,
            scope_kind=plan.scope.request.scope_kind,
            **options,
        )
        facts = CollectedFacts(plan, reply)
        # A batch that stopped early for a temporary reason is delivered now but never retained:
        # its missing nodes would otherwise persist for the rest of the generation.
        if key is not None and tree_cache.retainable(facts):
            tree_cache.store(key, facts)
        return tree_cache.record_batch(key, facts)

    return collect


stage = Pass.factory(
    name="collect_native_facts",
    factory=create,
    contract=Contract(FactProfile, CollectedFacts, QUERY),
)
