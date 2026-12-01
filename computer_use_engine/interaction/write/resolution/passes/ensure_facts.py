# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Ensure facts."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from computer_use.interaction.write.model import ResolutionFrame
from computer_use.interaction.write.resolution.checks import inspect_target
from computer_use.pipeline import Contract, Effect, Pass

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from computer_use.native.port import NativePort
    from computer_use.pipeline.core import Control


def create(*, native: NativePort) -> Callable[[ResolutionFrame, Control], Awaitable[ResolutionFrame]]:
    async def ensure_facts(frame: ResolutionFrame, _: object) -> ResolutionFrame:
        """Populate and validate the target's native input facts.

        Inspect the target when the selected resolver left facts pending. Validate its
        identity and input bounds, and return the frame with those facts attached.
        """
        if frame.facts is not None:
            return frame
        facts = await inspect_target(native, frame, **frame.scope)
        return replace(frame, facts=facts)

    return ensure_facts


stage = Pass.factory(
    name="inspect_target",
    factory=create,
    contract=Contract(
        ResolutionFrame,
        ResolutionFrame,
        {Effect.QUERY},
        requires=("pinned original target", "active native lease"),
        failures=("query", "target boundary"),
    ),
)
