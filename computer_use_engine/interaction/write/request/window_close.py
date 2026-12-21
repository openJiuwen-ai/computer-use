# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Refresh a replaced close control for the same requested window once."""

import asyncio

from computer_use.errors import ComputerUseError
from computer_use.identity import freeze_result
from computer_use.native.query.window_close import close_control


def _can_refresh(error):
    # pylint: disable-next=protected-access
    if not error._window_close_control_replaced or error.effect != "none" or error.impact is None:
        return False
    if error.scope_cleanup is not None or error.action_receipt is not None:
        return False
    for attempt in error.impact["attempts"]:
        actual = attempt["actual"]
        if attempt["dispatch"] != "notDispatched" or attempt["cleanup"] != "complete" or attempt["preparation"]:
            return False
        if actual is None or actual["coverage"] != "complete" or actual["omitted_effects"]:
            return False
        if (
            actual["foreground_changed"] == "yes"
            or actual["clipboard_restoration"] != "notUsed"
            or any((effect["state"] != "notInvoked" for effect in actual["effects"]))
        ):
            return False
    return True


def _combine_impact(first, last):
    if last is None:
        return first
    decisions = list(first.get("decisions", ()))
    for decision in last.get("decisions", ()):
        if decision.get("attempt") is not None:
            decision = {**decision, "attempt": len(first["attempts"]) + decision["attempt"]}
        decisions.append(decision)
    return {**last, "attempts": (*first["attempts"], *last["attempts"]), "decisions": tuple(decisions)}


async def execute_window_close(plan, native, dispatch):
    """Keep the public window fixed when its first, effect-free control expires."""
    try:
        return await dispatch(plan.target)
    except ComputerUseError as first:
        if not _can_refresh(first) or native.calls.retired:
            raise
        # WriteWithObservation still owns the enclosing native deadline. The
        # old leaf's write lease has already finished before this read begins.
        try:
            async with native.calls.open(plan.close_recovery_root, 30000) as lease:
                replacement = await close_control(native, lease.token, plan.close_recovery_root, lease.remaining)
            if replacement != plan.target:
                receipt = await dispatch(replacement)
                receipt["impact"] = _combine_impact(first.impact, receipt.get("impact"))
                return receipt
        except (ComputerUseError, asyncio.CancelledError) as error:
            error.impact = freeze_result(_combine_impact(first.impact, getattr(error, "impact", None)))
            accepted = getattr(error, "action_receipt", None)
            if accepted is not None:
                error.action_receipt = freeze_result({**accepted, "impact": error.impact})
            raise
        raise
