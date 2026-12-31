# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Let a hidden tab finish a confirmed dialog exit without pressing its control again."""

import asyncio
from time import monotonic

from ...protocols import Rejected
from .pixels import _settle

# Runs in the same isolated world as the final point check. Weak keys cannot retain
# detached controls. Keep identity within that world, never in the model's reply.
REMEMBER_DIALOG = """el => {
    if (document.visibilityState !== "hidden" || !el.matches('button,[role="button"],input[type="button"]'))
        return false;
    const d = el.closest('dialog[open],[role="dialog"],[role="alertdialog"]');
    if (!d || d.getAnimations().length || el.closest('a[href]')) return false;
    globalThis.__cuaDialog = new WeakMap([[el, d]]);
    return true;
}"""

_PENDING = """function(start) {
    const d = globalThis.__cuaDialog?.get(this);
    if (!d?.isConnected || d.ownerDocument !== document || this.ownerDocument !== document) return false;
    // After a confirmed fade, the framework may need another frame to remove a
    // transparent overlay. Opacity alone cannot prove it no longer intercepts clicks.
    if (!start) return d.checkVisibility({visibilityProperty:true});
    if (document.visibilityState !== "hidden" || !d.contains(this)) return false;
    return d.getAnimations().some(a => {
        const fx = a.effect;
        if (fx?.target !== d || a.playState !== "running" || a.playbackRate <= 0 ||
            !Number.isFinite(fx.getComputedTiming().endTime)) return false;
        const frames = fx.getKeyframes();
        return frames.length >= 2 && Number(frames[0].opacity) > 0 && Number(frames.at(-1).opacity) === 0;
    });
}"""

_FOCUS = "Emulation.setFocusEmulationEnabled"
_RESTORE_SECONDS = 0.5


def _check(tab, attempt):
    if attempt.checkpoint:
        attempt.checkpoint()
    tab.access.check()


async def _pending(tab, handle, document, attempt, start):
    _check(tab, attempt)
    # A scoped frame read checks the approved site, browser context and original target.
    if (await tab.frame()).get("loaderId") != document:
        return False
    _check(tab, attempt)
    reply = await tab.session.send("Runtime.callFunctionOn", {
        "objectId": handle, "functionDeclaration": _PENDING,
        "arguments": [{"value": start}], "returnByValue": True,
    })
    _check(tab, attempt)
    return "exceptionDetails" not in reply and reply.get("result", {}).get("value") is True


async def _restore(tab, attempt):
    attempt.cleanup = "unknown"
    try:
        async with asyncio.timeout(_RESTORE_SECONDS):
            await tab.session.send(_FOCUS, {"enabled": False})
    except (RuntimeError, TimeoutError, Rejected):
        return
    attempt.cleanup = "complete"


async def settle_dialog(tab, handle, document, attempt):
    """Post-dispatch aid only. Stale, foreground, and unverified dialogs are left untouched."""
    if not document or not getattr(getattr(tab, "access", None), "interactive", False):
        return
    budget = min(2.0, attempt.deadline - monotonic() - _RESTORE_SECONDS)
    if attempt.dispatch != "dispatched" or attempt.cleanup != "complete" or budget < 0.15:
        return
    requested = False
    try:
        async with asyncio.timeout(budget):
            # Give the click handler a chance to commit a transition, then require
            # a new fade-out on the exact dialog. Never activate the tab or window.
            await asyncio.sleep(0.05)
            if not await _pending(tab, handle, document, attempt, True):
                return
            requested = True
            await tab.session.send(_FOCUS, {"enabled": True})
            while True:
                _check(tab, attempt)
                await asyncio.sleep(0.08)
                if not await _pending(tab, handle, document, attempt, False):
                    return
    except Rejected as error:
        if str(error) in ("page_user_intervened", "cancelled", "timeout"):
            raise
    except (RuntimeError, TimeoutError):
        # This optional observation cannot turn an acknowledged press into an unsent action.
        return
    finally:
        if requested:
            # Use the paired-input cleanup grace even if the host cancels a second time.
            cleanup = asyncio.create_task(_restore(tab, attempt))
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError:
                await _settle(cleanup)
                raise
