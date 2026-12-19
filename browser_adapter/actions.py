# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Playwright locator operations. Only the engine decides whether another route may run."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from playwright.async_api import Locator, Page

    from .page import BoundPage


class Rejected(ValueError):
    """The action was rejected before the requested write."""


@dataclass
class Attempt:
    deadline: float
    dispatch: str = "notDispatched"
    checkpoint: Callable[[], None] | None = None

    def remaining(self) -> int:
        ms = int((self.deadline - monotonic()) * 1000)
        if ms <= 0:
            raise TimeoutError
        return ms

    def begin_write(self) -> int:
        if self.checkpoint is not None:
            try:
                self.checkpoint()
            except asyncio.CancelledError as exc:
                raise Rejected("cancelled") from exc
            except TimeoutError as exc:
                raise Rejected("timeout") from exc
        remaining = self.remaining()
        # An exception after this point is never evidence of non-dispatch.
        self.dispatch = "partial" if self.dispatch == "dispatched" else "unknown"
        return remaining


def check_url(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None:
        raise Rejected("invalid_url")


def check_document(action: dict, current: str) -> None:
    if action.get("documentId") and action["documentId"] != current:
        raise Rejected("document_changed")


def locator(page: Page, target: dict) -> Locator:
    by, query = target.get("by"), target.get("query")
    if by == "role" and target.get("role"):
        return page.get_by_role(target["role"], name=target.get("name", query), exact=True)
    if by == "text" and query:
        return page.get_by_text(query, exact=True)
    if by == "selector" and query and ">>" not in query:
        return page.locator("css=" + query)
    raise Rejected("invalid_target")


async def resolve(page: Page, target: dict, attempt: Attempt, *, wait: bool = False) -> Locator:
    element = locator(page, target)
    if wait:
        await element.wait_for(state="visible", timeout=attempt.remaining())
    count = await element.count()
    if count == 0:
        raise Rejected("no_dom")
    if count > 1:
        raise Rejected("target_not_unique")
    return element


async def describe(element: Locator, attempt: Attempt) -> dict:
    data = await element.evaluate(
        """element => {
            const protectedField = element.type === "password" || element.type === "file"
                || /one-time-code|password|cc-|tel/.test(element.autocomplete || "")
                || element.type === "tel" || element.type === "hidden";
            return {
                text: protectedField ? "" : (element.innerText || "").slice(0, 8192),
                value: protectedField ? null : (element.value ?? null)
            };
        }""",
        timeout=attempt.remaining(),
    )
    data["bounds"] = await element.bounding_box(timeout=attempt.remaining())
    return data


async def preflight(element: Locator, attempt: Attempt) -> None:
    if not await element.is_visible():
        raise Rejected("target_not_visible")
    if not await element.is_enabled(timeout=attempt.remaining()):
        raise Rejected("target_disabled")


async def interact(tab: BoundPage, action: dict, attempt: Attempt) -> dict | None:
    kind = action["kind"]
    if kind not in {"locate", "waitFor", "click", "type", "drag"}:
        raise Rejected("unsupported_action")
    original = (await tab.frame())["loaderId"]
    check_document(action, original)
    element = await resolve(tab.page, action["target"], attempt, wait=kind == "waitFor")
    if kind in {"locate", "waitFor"}:
        value = await describe(element, attempt)
        if action.get("documentId"):
            check_document(action, (await tab.frame())["loaderId"])
        return value
    await preflight(element, attempt)
    if kind == "drag":
        destination = await resolve(tab.page, action["to"], attempt)
        await preflight(destination, attempt)
        await element.drag_to(destination, trial=True, timeout=attempt.remaining())
    elif kind == "click":
        await element.click(trial=True, timeout=attempt.remaining())
    elif kind == "type":
        if not isinstance(action.get("text"), str):
            raise Rejected("invalid_text")
        if await element.evaluate(
            """el => ["password", "file"].includes(el.type)
                || /one-time-code|password|cc-/.test(el.autocomplete || "")""",
            timeout=attempt.remaining(),
        ):
            raise Rejected("requires_user_input")
        if not await element.is_editable(timeout=attempt.remaining()):
            raise Rejected("target_not_editable")
    if original != (await tab.frame())["loaderId"]:
        raise Rejected("document_changed")
    if kind == "click":
        await element.click(timeout=attempt.begin_write())
    elif kind == "type":
        await element.fill(action["text"], timeout=attempt.begin_write())
    else:
        await element.drag_to(destination, timeout=attempt.begin_write())
    attempt.dispatch = "dispatched"
    return None
