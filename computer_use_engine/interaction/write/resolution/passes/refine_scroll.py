# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Refine scroll."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, cast

from computer_use.interaction.write.model import ResolutionFrame
from computer_use.interaction.write.resolution.checks import inspect_target, parts
from computer_use.interaction.write.resolution.scroll import ScrollPointerQuery
from computer_use.native.contracts import Knowledge, ScrollActuator, ScrollPointerActuator
from computer_use.pipeline import Contract, Effect, Pass

if TYPE_CHECKING:
    from typing import Awaitable, Callable

    from computer_use.native.port import NativePort
    from computer_use.pipeline.core import Control


def create(*, native: NativePort) -> Callable[[ResolutionFrame, Control], Awaitable[ResolutionFrame]]:
    async def refine_scroll(frame: ResolutionFrame, _: object) -> ResolutionFrame:
        """Refine an element-scroll route using the current wheel hit.

        Qualify a distinct hit inside the selected scrolling region even when
        its unqualified pointer route cannot prepare or dispatch. This read-only
        proof is what can establish that route's receiver, not an input attempt.
        """
        intent, target, operation, remaining = parts(frame)
        facts = cast("Facts", frame.facts)
        if intent.kind != "scroll":
            return frame

        async def inspect_wheel(hit: str | None, expected_region: str | None) -> ResolutionFrame:
            query = ScrollPointerQuery(native, operation, target, remaining)
            selected = await query.resolve(hit, expected_region=expected_region)
            if selected is None:
                return frame
            memory = replace(frame.request.memory, scroll_member=selected.node)
            current = await inspect_target(
                native, frame, within=memory.within, actuator=selected, basis=query.basis
            )
            return replace(
                frame,
                facts=current,
                scope={"within": memory.within, "actuator": selected, "basis": query.basis},
                request=replace(frame.request, memory=memory),
            )

        actuator = facts.actuator
        expected_region = None
        if (
            isinstance(actuator, ScrollActuator)
            and "nativeElementScroll" in getattr(native, "capabilities", ())
            and any(p.unit == "native_scroll" and p.supported == Knowledge.NO for p in facts.primitives)
        ):
            expected_region = actuator.region
            frame = await inspect_wheel(frame.request.memory.scroll_member, expected_region)
            facts = cast("Facts", frame.facts)
            actuator = facts.actuator

        if isinstance(actuator, ScrollPointerActuator) and facts.input.pointer_hit not in (None, actuator.node):
            if expected_region is None and any(
                route.unit == "native_scroll" and route.target == target and isinstance(route.actuator, ScrollActuator)
                for route in frame.request.history.unavailable
            ):
                expected_region = actuator.region
            return await inspect_wheel(facts.input.pointer_hit, expected_region)
        return frame

    return refine_scroll


stage = Pass.factory(
    name="ScrollPointerRefinementPipeline",
    factory=create,
    contract=Contract(
        ResolutionFrame,
        ResolutionFrame,
        {Effect.QUERY},
        requires=("pinned original target", "active native lease"),
        failures=("query", "target boundary"),
    ),
)
if TYPE_CHECKING:
    from computer_use.native.contracts import Facts
