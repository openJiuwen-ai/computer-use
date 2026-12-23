# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Playwright target resolution. A region never widens to a whole-page search."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...protocols import Attempt, Rejected

if TYPE_CHECKING:
    from playwright.async_api import Locator, Page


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
    if target.get("by") == "intent":
        region = page.get_by_label(target["within"], exact=True)
        count = await region.count()
        if count != 1:
            raise Rejected("region_not_unique" if count else "region_not_found")
        element = region.get_by_role("button", name=target["query"], exact=True, include_hidden=True)
    else:
        element = locator(page, target)
    if wait:
        await element.wait_for(state="visible", timeout=attempt.remaining())
    count = await element.count()
    if count == 0:
        if target.get("by") == "intent" and await region.and_(page.locator("canvas")).count() != 1:
            raise Rejected("no_canvas")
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
