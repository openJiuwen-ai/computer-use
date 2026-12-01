# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One fixed XTest train, with native final guards and owned-input release."""

from computer_use_linux.system.x11_pointer import PointerCallbacks


def dispatch_pointer_click(operation, plan, ledger, ctx, diagnostics):
    unit, contract = plan.unit, plan.contract
    desktop_target = contract["target"]["surface"] is None
    expected = None

    def freeze_points():
        nonlocal expected
        with diagnostics.stage("guardAndFreezePointer"):
            points, _, _ = unit.guard(operation, contract, ctx)
            expected = unit.captures.pointer_destination(contract["target"], points[0], ctx) if desktop_target else None
            return points

    def progress(phase, kind, detail, *, cleanup=False):
        if not cleanup and kind == unit.desktop.xlib.MotionNotify:
            if phase == "enter":
                ledger.preparation.append({
                    "kind": "pointerPreparation",
                    "scope": dict(contract["target"]),
                    "dispatch": "unknown",
                    "effect": "unknown",
                    "continuation": "observe",
                    "observations": ["XTEST pointer motion entered before the first press."],
                    "wait": "notNeeded",
                })
            else:
                ledger.preparation[-1].update(
                    dispatch="dispatched", effect="contextOnly", continuation="withinScope",
                    observations=["XTEST moved the pointer; the button has not been pressed."],
                )
            return
        if phase == "enter" and not cleanup:
            # From the first button call onward, even a lost reply prohibits replay.
            operation.dispatched = True
        ledger.event(phase, kind, detail, cleanup=cleanup)

    with diagnostics.stage("xtestSequenceAndOwnedRelease"):
        unit.desktop.pointer_sequence(
            "click",
            (),
            ctx,
            **unit.options(operation.intent),
            callbacks=PointerCallbacks(
                validate=lambda: unit.guard(operation, contract, ctx),
                event_progress=progress,
                freeze_points=freeze_points,
            ),
        )
        ledger.requested_complete = True
    with diagnostics.stage("postDispatchState"):
        ctx.check()
        if desktop_target:
            unit.captures.input_finished(contract["target"], ctx, expected=expected, pointer=True)


CONTRACT = {
    "input": ("operation", "plan", "ledger", "ctx", "diagnostics"),
    "output": "completed requested train",
    "effects": ("QUERY", "DISPATCH", "RESOURCE"),
    "borrows": ("operation", "plan", "ledger", "ctx", "diagnostics"),
    "writes": ("operation input journal", "owned pointer state"),
    "failure_boundary": "never replay; the sequencer releases owned input even after target loss",
}
