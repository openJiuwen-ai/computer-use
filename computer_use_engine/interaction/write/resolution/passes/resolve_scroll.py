# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Resolve scroll."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from computer_use.interaction.write.model import ResolutionFrame
from computer_use.interaction.write.resolution.checks import parts
from computer_use.interaction.write.resolution.scroll import PageRouteUnavailable, ScrollPointerQuery, ScrollQuery
from computer_use.native.contracts import ScrollActuator
from computer_use.pipeline import Contract, Effect, Pass

if TYPE_CHECKING:
    from typing import Awaitable, Callable

    from computer_use.native.port import NativePort
from computer_use.pipeline.core import Control


def create(*, native: NativePort) -> Callable[[ResolutionFrame, Control], Awaitable[ResolutionFrame]]:
    async def resolve_scroll(frame: ResolutionFrame, _: object) -> ResolutionFrame:
        """Resolve element scrolling to a page button or wheel region.

        Try the native page route while it remains eligible, then use a supported
        wheel route when needed. Attach the selected actuator and its fact dependencies
        to the inspection scope.
        """
        intent, target, operation, remaining = parts(frame)
        capabilities = getattr(native, "capabilities", ())
        selected = None
        failed_page = next(
            (route for route in frame.request.history.unavailable if route.unit == "native_scroll"), None
        )
        if not intent.global_input and "nativeScroll" in capabilities and failed_page is None:
            query: ScrollQuery | ScrollPointerQuery = ScrollQuery(native, operation, target, remaining)
            try:
                selected = await query.resolve(intent.parameters)
            except PageRouteUnavailable:
                if "nativeElementScroll" not in capabilities:
                    raise
        if selected is None and "nativeElementScroll" in capabilities:
            query = ScrollPointerQuery(native, operation, target, remaining)
            failed_actuator = failed_page.actuator if failed_page is not None and failed_page.target == target else None
            expected_region = failed_actuator.region if isinstance(failed_actuator, ScrollActuator) else None
            selected = await query.resolve(frame.request.memory.scroll_member, expected_region=expected_region)
        return (
            replace(frame, scope={**frame.scope, "actuator": selected, "basis": query.basis})
            if selected is not None
            else frame
        )

    return resolve_scroll


stage = Pass.factory(
    name="ScrollTargetPipeline",
    factory=create,
    contract=Contract(
        ResolutionFrame,
        ResolutionFrame,
        {Effect.QUERY},
        requires=("pinned original target", "active native lease"),
        failures=("query", "target boundary"),
    ),
)
