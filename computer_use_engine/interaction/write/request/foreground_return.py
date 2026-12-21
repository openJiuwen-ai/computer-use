# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Settle foreground evidence and restitution without changing the original delivery or its read suffix."""

import asyncio
from dataclasses import replace
from time import monotonic

from computer_use.diagnostics import diagnostic
from computer_use.errors import ComputerUseError
from computer_use.identity import freeze_result
from computer_use.interaction.query.instances.scope import sample_directory
from computer_use.interaction.read.views.changes import InputResponse, PostwriteChanges
from computer_use.interaction.write.impact import actual_impact
from computer_use.native.queries import write_result_observation
from computer_use.session.events import action_completed
from computer_use.session.operations import current_operation_budget


async def _toggle_progress(controller, related):
    """A checkbox can change without posting any AX event. Probe just that node.

    A second click may restore the initial value. Use the preceding sample
    of this same binding, without promoting the sample to an observation.
    """
    target = related.original
    tree = related.changes.before_tree
    if target.node is None or tree is None or tree.session != target.session:
        return None
    before = related.checked or (tree.capture.control_states(target.node) or {}).get("checked")
    if before not in ("on", "off"):
        return None
    allowance = min(100, current_operation_budget().target_available_ms() // 4)
    if allowance < 1:
        return None
    try:
        with write_result_observation():
            sample = await controller.reader.reader.read(
                target, max_nodes=1, max_depth=0, fields=["AXRole", "AXValue", "AXSubrole"], timeout_ms=allowance,
            )
    except (ComputerUseError, TimeoutError):
        return None
    if sample.session != target.session or sample.roots != (target.node,):
        return None
    after = (sample.capture.control_states(target.node) or {}).get("checked")
    return after if after in ("on", "off") and after != before else None


async def watch_foreground_return(controller, app, related):
    """Keep the original desktop evidence without acquiring an intermediate observation."""
    changes = related.changes
    if controller.port.platform == "windows" and "nativeVisualResponseV1" in controller.port.capabilities:
        # Each native write has already completed its input cleanup. Its
        # desktop sample remains live until the read or next input boundary.
        changes = changes or PostwriteChanges(None)
        return replace(related, changes=replace(changes, response=InputResponse.native_visual()))
    if changes is None or changes.baseline is None or "nativeAppChangeEvents" not in controller.port.capabilities:
        return None
    settling_started = monotonic()
    try:
        checked = await _toggle_progress(controller, related)
        events = ()
        if checked is None:
            events = await changes.watch_click(controller, settling_started=settling_started)
            if events is None:
                return None
            if isinstance(events, InputResponse):
                return replace(related, changes=replace(changes, response_watched=True, response=events))
        if checked is not None or events:
            # Even AXValueChanged can be the first symptom of a new window.
            # The workspace switch may arrive *after* the AX notification.
            directory = await sample_directory(controller, app)
            if related.new_surfaces(directory):
                await changes.wait(controller, directory, collection_ms=0, settling_started=settling_started)
    except Exception as error:  # noqa: BLE001 - retain the original click observation if the watcher is unavailable
        diagnostic({"kind": "foreground_observation_fallback", "reason": type(error).__name__})
        return None
    return replace(related, checked=checked, changes=replace(changes, response_watched=True))


def merge_return(impact, delta, *, separate_cleanup):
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
    if observed.get("observations"):
        final["observations"] = (
            *actual.get("observations", ()),
            *(item for item in observed["observations"] if item["stage"] == "finish"),
        )
    desktop = actual.get("desktop_changes") or {}
    later = observed.get("desktop_changes") or {}
    if desktop or later:
        final["desktop_changes"] = {
            key: next(state for state in ("yes", "unknown", "no")
                      if state in (desktop.get(key, "unknown"), later.get(key, "unknown")))
            for key in dict.fromkeys((*desktop, *later))
        }
    attempt = {**last, "actual": final}
    # A later desktop handoff cannot supersede a separate input cleanup.
    if not separate_cleanup:
        attempt["cleanup"] = delta.cleanup.value if delta else "unknown"
    if delta and delta.preparation:
        attempt["preparation"] = (*(last.get("preparation") or ()), *delta.preparation)
    return {**impact, "attempts": (*earlier, attempt)}


async def complete_return(owner, outcome, primary, *, published=False):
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
    impact = merge_return(original_impact, delta, separate_cleanup=owner.separate_cleanup)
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
        if owner.receipt is not None and not published:
            # A deferred read can retain this exact receipt. Publishing a copy would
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
    return delta
