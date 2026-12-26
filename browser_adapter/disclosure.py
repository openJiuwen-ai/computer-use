# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Readiness evidence for scripted disclosures, scoped to a single document."""

import asyncio

from .protocols import Rejected

# Only script-only links with explicit disclosure semantics. No inference from
# link text, URL of the shop, focus, animations or overall network activity.
DISCLOSURE = r"""el => {
    if (!el.matches('a[href]')) return null;
    if (!/^javascript:\s*(?:void\s*\(\s*0\s*\))?\s*;?\s*$/i.test(el.getAttribute("href"))) return null;
    if (!el.matches('[aria-expanded],[data-role="collapsible"],[data-toggle="collapse"],[data-bs-toggle="collapse"]'))
        return null;
    const parent = el.parentElement;
    const id = el.getAttribute("aria-controls");
    const panel = id ? el.getRootNode().getElementById(id) : parent?.nextElementSibling;
    const visible = panel ? panel.checkVisibility({visibilityProperty:true}) : null;
    const state = [el.getAttribute("aria-expanded"),parent?.getAttribute("aria-expanded"),visible];
    return {state, loading: document.readyState !== "complete", inline: el.hasAttribute("onclick")};
}"""


async def _has_handler(tab, object_id, node, inline):
    # The action object belongs to an isolated world. Include the page world,
    # but count only click listeners on this exact node, never its children.
    info = await tab.session.send(
        "DOMDebugger.getEventListeners", {"objectId": object_id, "depth": 1, "pierce": True}
    )
    count = sum(
        entry["type"] == "click" and entry.get("backendNodeId") == node for entry in info["listeners"]
    )
    # An inline handler alone may be telemetry installed by the HTML parser.
    return count > int(inline)


async def wait_for_disclosure(tab, object_id, key, initial, attempt, probe):
    """Wait before any press. A new listener is a hint, never proof of expansion."""
    if tab.last_disclosure == (key, initial["state"]):
        raise Rejected("no_progress")
    current = initial
    while current["loading"]:
        if attempt.dispatch != "notDispatched":
            raise Rejected("page_not_ready")
        if await _has_handler(tab, object_id, key[1], current["inline"]):
            break
        if attempt.remaining() <= 600:
            raise Rejected("page_not_ready")
        await asyncio.sleep(0.25)
        current = await probe()
        if not current or current["state"] != initial["state"]:
            raise Rejected("target_changed")
