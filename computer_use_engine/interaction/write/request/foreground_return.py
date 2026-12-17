# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Settle macOS foreground restitution without changing the original delivery or its read suffix."""

import asyncio

from computer_use.errors import ComputerUseError
from computer_use.identity import freeze_result
from computer_use.interaction.write.impact import actual_impact
from computer_use.session.events import action_completed


def merge_return(impact, delta):
    """Enrich the dispatched attempt; selection and earlier attempts are already final."""
    if not impact or not impact.get("attempts"):
        return impact
    *earlier, last = impact["attempts"]
    actual = last.get("actual") or {}
    observed = actual_impact(delta.impact) if delta else {}
    changed = (actual.get("foreground_changed", "unknown"), observed.get("foreground_changed", "unknown"))
    effects = list(actual.get("effects", ()))
    for effect in observed.get("effects", ()):
        if effect not in effects:
            effects.append(effect)
    omitted = actual.get("omitted_effects", 0) + observed.get("omitted_effects", 0) + max(0, len(effects) - 128)
    restored = observed.get("foreground_restoration", "unknown")
    prior_return = actual.get("foreground_restoration")
    if restored in ("notUsed", "notNeeded") and prior_return and prior_return not in ("notUsed", "notNeeded"):
        restored = prior_return
    complete = not omitted and actual.get("coverage") == observed.get("coverage") == "complete"
    final = {
        **actual,
        "coverage": "complete" if complete else "partial",
        "effects": tuple(effects[:128]),
        "foreground_changed": next(value for value in ("yes", "unknown", "no") if value in changed),
        "foreground_restoration": restored,
        "clipboard_restoration": actual.get("clipboard_restoration", "unknown"),
        "omitted_effects": omitted,
    }
    attempt = {**last, "actual": final, "cleanup": delta.cleanup.value if delta else "unknown"}
    if delta and delta.preparation:
        attempt["preparation"] = (*(last.get("preparation") or ()), *delta.preparation)
    return {**impact, "attempts": (*earlier, attempt)}


async def complete_return(owner, outcome, primary):
    """Always retire unconfirmed cleanup on the owning generation and preserve accepted input."""
    if owner.operation is None:
        return
    delta = None
    fault = None
    try:
        delta = await owner.finish()
        if delta.cleanup != "complete":
            raise RuntimeError("The driver could not confirm the foreground return")
    except (Exception, asyncio.CancelledError) as error:  # noqa: BLE001 - preserve the accepted action on cleanup loss
        fault = error
        if owner.session == owner.port.connection.session_identity:
            owner.port.calls.retired = True

    receipt = owner.receipt
    if receipt is None:
        accepted = getattr(primary, "action_receipt", None)
        if accepted is not None:
            receipt = dict(accepted)
    original_impact = receipt.get("impact") if receipt is not None else getattr(primary, "impact", None)
    impact = merge_return(original_impact, delta)
    failure = primary
    if fault is not None and failure is None:
        failure = fault if isinstance(fault, asyncio.CancelledError) else ComputerUseError({
            "code": "execution_unknown", "target": "foreground return", "effect": "possible",
            "detail": f"The original foreground return is unconfirmed: {fault}",
        }, cause=fault)
    if receipt is not None:
        receipt["impact"] = impact
        if fault is not None:
            receipt["scope_cleanup"] = "unknown"
        if failure is not None:
            failure.action_receipt = freeze_result(receipt)
        # Only the pending operation deferred its ordinary action event. Its
        # host gets this one receipt even if observation was cancelled.
        if owner.receipt is not None:
            # A batch can retain this exact receipt. Publishing a copy would
            # identify the same write as an earlier action when printed.
            try:
                action_completed(receipt)
            except Exception as display_error:
                if failure is None:
                    raise
                failure.add_note(str(display_error))
    if failure is not None:
        failure.impact = freeze_result(impact)
        if fault is not None:
            failure.scope_cleanup = "unknown"
            if fault is not failure:
                failure.add_note("Foreground return unconfirmed: " + str(fault))
        if outcome is not None:
            for name in ("observation", "observation_status", "observation_error", "window_lifecycle", "choices"):
                setattr(failure, name, getattr(outcome, name))
        if failure is not primary:
            raise failure
