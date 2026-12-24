# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Shared execution of a selected native command within its existing call scope."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import TYPE_CHECKING

from computer_use.interaction.write.model import AttemptOutcome, RecordedStep
from computer_use.interaction.write.progress import failure
from computer_use.native.contracts import Dispatch

if TYPE_CHECKING:
    from computer_use.interaction.write.model import NativeInvocation
    from computer_use.interaction.write.progress import WriteRunState
    from computer_use.native.port import NativePort


async def send_native_unit(invocation: NativeInvocation, native: NativePort, state: WriteRunState) -> AttemptOutcome:
    """Execute one native command and pair its receipt with the resolved write."""
    plan, command = invocation.unit.plan, invocation.unit.command
    bound = plan.resolved.bound
    state.steps.append(RecordedStep(command))
    try:
        step = await native.execute(bound.operation, len(state.steps), command, invocation.budget)
    except BaseException as error:
        if isinstance(error, asyncio.CancelledError) and "_terminal_reply" in vars(error):
            step = vars(error).pop("_terminal_reply")
            if step is not None:
                return AttemptOutcome(plan.resolved, command, step, interruption=error)
            error.input_failure = failure(
                "cancelled",
                plan.resolved.target.facts.target_label,
                "Input interrupted without a valid terminal receipt. Check the target before sending more input.",
                Dispatch.UNKNOWN,
                state.preparation,
            )
        state.steps[-1] = replace(state.steps[-1], failure_effect=getattr(error, "effect", "possible"))
        raise
    return AttemptOutcome(plan.resolved, command, step)
