# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Playwright actions. Only the engine decides whether another route may run."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...controls import IS_PROTECTED_FIELD, matched_value
from ...protocols import Attempt, Rejected, check_document
from ...refs import is_canvas_ref
from ..cdp.locator import interact as interact_cdp
from .locator import describe, preflight, resolve

if TYPE_CHECKING:
    from ...page import BoundPage


async def interact(tab: BoundPage, action: dict, attempt: Attempt) -> dict | None:
    kind = action["kind"]
    if kind not in {"locate", "waitFor", "click", "type", "drag"}:
        raise Rejected("unsupported_action")
    target = action["target"]
    if kind == "type" and action.get("entry") == "keys":
        return await interact_cdp(tab, action, attempt)
    if target.get("by") == "intent" and is_canvas_ref(target.get("within")):
        return await interact_cdp(tab, action, attempt)
    if target.get("by") == "intent":
        if kind != "click" or not all(
            isinstance(target.get(k), str) and target[k].strip() for k in ("within", "query")
        ):
            raise Rejected("invalid_target")
    elif "within" in target:
        raise Rejected("invalid_target")
    if kind == "drag" and ("within" in action["to"] or action["to"].get("by") in {"intent", "ref"}):
        raise Rejected("invalid_target")
    original = (await tab.frame())["loaderId"]
    check_document(action, original)
    element = await resolve(tab.page, action["target"], attempt, wait=kind == "waitFor")
    if kind in {"locate", "waitFor"}:
        value = await describe(element, attempt)
        if action.get("documentId"):
            check_document(action, (await tab.frame())["loaderId"])
        return value
    await preflight(element, attempt)
    already_set = False
    if kind == "drag":
        destination = await resolve(tab.page, action["to"], attempt)
        await preflight(destination, attempt)
        await element.drag_to(destination, trial=True, timeout=attempt.remaining())
    elif kind == "click":
        await element.click(trial=True, timeout=attempt.remaining())
    elif kind == "type":
        if not isinstance(action.get("text"), str):
            raise Rejected("invalid_text")
        if not await element.is_editable(timeout=attempt.remaining()):
            raise Rejected("target_not_editable")
        state = await element.evaluate(
            """(el, text) => {
                if ((isProtectedField)(el)) return "protected";
                return (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement)
                    && text !== "" && el.value === text ? "matched" : "pending";
            }""".replace("isProtectedField", IS_PROTECTED_FIELD),
            action["text"],
            timeout=attempt.remaining(),
        )
        if state == "protected":
            raise Rejected("requires_user_input")
        already_set = state == "matched"
    if original != (await tab.frame())["loaderId"]:
        raise Rejected("document_changed")
    if kind == "click":
        await element.click(timeout=attempt.begin_write())
    elif kind == "type":
        if already_set:
            return matched_value()
        await element.fill(action["text"], timeout=attempt.begin_write())
    else:
        await element.drag_to(destination, timeout=attempt.begin_write())
    attempt.dispatch = "dispatched"
    return None
