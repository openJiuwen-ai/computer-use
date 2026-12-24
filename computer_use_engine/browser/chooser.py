# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""One web gesture, one associated Open panel, and a verified return. No file access."""

import asyncio
from time import monotonic
from typing import TYPE_CHECKING

from computer_use.native.open_panel import cancel_open_panel, observe_open_panel, prepare_open_panel

from .native import Blocked

if TYPE_CHECKING:
    from computer_use_browser.browser_driver import FileChooserDriver


def valid_check(action):
    if action.keys() - {"kind", "target", "targetId", "documentId", "actionId"}:
        return False
    target = action.get("target")
    if not isinstance(target, dict):
        return False
    if target.get("by") == "ref":
        return target.keys() == {"by", "ref", "snapshotId"}
    if target.get("by") == "role":
        return target.keys() == {"by", "role", "name"} and all(
            isinstance(target[k], str) and target[k].strip() for k in ("role", "name")
        )
    query = target.get("query")
    return (target.get("by") in ("text", "selector") and target.keys() == {"by", "query"}
            and isinstance(query, str) and bool(query.strip()))


def _same(before, current):
    keys = ("targetId", "contextId", "documentId", "pid", "windowId", "url")
    if current.get("visible") is not True:
        raise Blocked("tab_not_foreground")
    if not all(before.get(key) and before[key] == current.get(key) for key in keys):
        raise Blocked("page_changed")


async def _wait_open(controller, ticket, budget):
    deadline = min(budget.deadline, monotonic() + 8)
    while monotonic() < deadline:
        budget.checkpoint()
        state = await observe_open_panel(controller, ticket, budget.remaining())
        if state == "open":
            return
        if state != "pending":
            raise Blocked("unexpected_panel")
        await asyncio.sleep(0.08)
    raise Blocked("panel_not_observed")


async def _return_to_page(desktop, adapter, before, binding, budget):
    deadline = min(budget.deadline, monotonic() + 3)
    while monotonic() < deadline:
        budget.checkpoint()
        now = await adapter.identity()
        _same(before, now)
        if now.get("visible") and now.get("focused"):
            if await desktop.focused_window(now) != binding:
                raise Blocked("receiver_changed")
            _same(before, await adapter.identity())
            return
        await asyncio.sleep(0.08)
    raise Blocked("focus_not_restored")


async def check_chooser(desktop, adapter: "FileChooserDriver", action, receipt, budget):
    """Never expose the dialog, its children, or its native grant to an Agent."""
    before = await adapter.identity()
    for field in ("targetId", "documentId"):
        if action.get(field, before[field]) != before[field]:
            raise Blocked("page_changed")
    receipt.update(targetId=before["targetId"], documentId=before["documentId"])
    if not await adapter.has_empty_file_controls(before["documentId"]):
        raise Blocked("empty_file_control_required")
    steps = receipt["attempts"]
    controller = desktop.panel_controller
    binding = await desktop.focused_window(before)
    budget.checkpoint()
    ticket = await prepare_open_panel(controller, before["pid"], *binding[1:], budget.remaining())
    current = await adapter.identity()
    _same(before, current)
    if await desktop.focused_window(current) != binding:
        raise Blocked("receiver_changed")
    trigger = {"kind": "click", "target": action["target"], "targetId": before["targetId"],
               "documentId": before["documentId"], "_picker": "check"}
    step = {"route": "dom", "phase": "trigger", "dispatch": "unknown"}
    budget.checkpoint()
    steps.append(step)
    click = await adapter.perform(trigger, timeout_ms=budget.remaining(), checkpoint=budget.checkpoint)
    step.update(dispatch=click["dispatch"], reason=click.get("reason"))
    if click["status"] != "ok" or click["dispatch"] != "dispatched":
        raise Blocked(click.get("reason") or "trigger_not_confirmed")
    await _wait_open(controller, ticket, budget)
    receipt["panelObserved"] = True
    # Do not press if the initiating document or target changed while the panel was showing.
    _same(before, await adapter.identity())
    budget.checkpoint()
    cancel = {"route": "native", "phase": "cancelOpenPanel", "dispatch": "unknown"}
    steps.append(cancel)
    result = await cancel_open_panel(controller, ticket, budget.remaining())
    cancel.update(dispatch=result["dispatch"])
    if result["dispatch"] != "dispatched" or not result["closed"]:
        raise Blocked(result.get("reason") or "cancel_unconfirmed")
    receipt["panelClosed"] = True
    await _return_to_page(desktop, adapter, before, binding, budget)
    if not await adapter.has_empty_file_controls(before["documentId"]):
        raise Blocked("file_selection_unverified")
    final = await adapter.identity()
    _same(before, final)
    if final.get("focused") is not True or await desktop.focused_window(final) != binding:
        raise Blocked("receiver_changed")
    steps.append({"route": "dom", "phase": "verify", "dispatch": "notDispatched"})
    return dict(receipt, status="ok", value={"opened": True, "cancelled": True, "sameDocument": True,
                                              "sameWindow": True, "focusRestored": True, "filesSelected": 0})
