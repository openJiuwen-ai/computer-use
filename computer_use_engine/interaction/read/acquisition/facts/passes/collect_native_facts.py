# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Collect native facts."""

from __future__ import annotations

from typing import TYPE_CHECKING

from computer_use.interaction.read.acquisition.facts.model import QUERY, CollectedFacts, FactProfile
from computer_use.pipeline import Contract, Pass
from computer_use.session.operations import current_operation_budget

if TYPE_CHECKING:
    from typing import Awaitable, Callable

    from computer_use.interaction.read.acquisition.reader import NativeReader
    from computer_use.pipeline.core import Control


def create(*, reader: NativeReader) -> Callable[[FactProfile, Control], Awaitable[CollectedFacts]]:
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
        return CollectedFacts(plan, reply)

    return collect


stage = Pass.factory(
    name="collect_native_facts",
    factory=create,
    contract=Contract(FactProfile, CollectedFacts, QUERY),
)
