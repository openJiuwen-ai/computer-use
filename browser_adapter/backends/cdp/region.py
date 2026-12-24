# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bind a visual choice to one visible canvas by name or snapshot reference in the main document."""

from io import BytesIO
from math import ceil, floor

from PIL import Image

from ...browser_driver import WebFrame
from ...protocols import Rejected
from ...refs import is_canvas_ref
from .pixels import click


def _check_view(identity, current):
    # PID, desktop focus and native window bounds are not viewport dependencies.
    for key in ("contextId", "targetId", "documentId", "url", "viewport", "layout"):
        if identity[key] != current[key]:
            raise Rejected("page_changed")
    viewport = current["layout"].get("visualViewport")
    if not viewport or viewport["scale"] != 1:
        raise Rejected("unsupported_viewport")
    if viewport["offsetLeft"] or viewport["offsetTop"]:
        raise Rejected("unsupported_viewport")


def _matches_region(node, name):
    if node.get("ignored") or node.get("name", {}).get("value") != name:
        return False
    return node.get("role", {}).get("value") in {"Canvas", "application", "image"}


async def _surface(tab, name: str):
    nodes = (await tab.session.send("Accessibility.getFullAXTree"))["nodes"]
    if is_canvas_ref(name):
        matches = [await tab.refs.canvas(tab, name, nodes)]
    else:
        matches = [node for node in nodes if _matches_region(node, name)]
    if len(matches) != 1:
        raise Rejected("region_not_unique" if matches else "no_canvas")
    canvas = matches[0]
    if any(p["name"] == "disabled" and p["value"]["value"] for p in canvas.get("properties", [])):
        raise Rejected("target_disabled")
    node = canvas["backendDOMNodeId"]
    await _check_receiver(tab, node, name)
    model = await tab.session.send("DOM.getBoxModel", {"backendNodeId": node})
    x1, y1, x2, y2, x3, y3, x4, y4 = model["model"]["content"]
    if (x1, x2, y1, y3) != (x4, x3, y2, y4):
        raise Rejected("unsupported_transform")
    return node, (ceil(x1), ceil(y1), floor(x3), floor(y3))


def _crop(box, size):
    left, top, right, bottom = box
    return max(0, left), max(0, top), min(size["width"], right), min(size["height"], bottom)


async def observe(tab, name, identity, get_identity, *, prepare=False) -> WebFrame:
    """Scroll only before first observation. Never repair or move a retained image."""
    _check_view(identity, await get_identity())
    size = identity["viewport"]
    node, box = await _surface(tab, name)
    if prepare and _crop(box, size) != box:
        await tab.session.send("DOM.scrollIntoViewIfNeeded", {"backendNodeId": node})
        updated = await get_identity()
        _check_view({**identity, "layout": updated["layout"]}, updated)
        identity = updated
        current_node, box = await _surface(tab, name)
        if node != current_node:
            raise Rejected("region_changed")
    crop = _crop(box, size)
    if crop[0] >= crop[2] or crop[1] >= crop[3]:
        raise Rejected("region_outside_viewport")
    png = await tab.viewport_png()
    _check_view(identity, await get_identity())
    if (node, box) != await _surface(tab, name):
        raise Rejected("region_changed")
    with Image.open(BytesIO(png)) as view:
        if view.size != (size["width"], size["height"]):
            raise Rejected("viewport_size_mismatch")
        output = BytesIO()
        view.crop(crop).save(output, format="PNG")
    return WebFrame(identity, name, node, crop, output.getvalue())


async def _check_receiver(tab, node, name, x=None, y=None):
    # In Chrome 159 DOM.getNodeForLocation and Input disagree after a scroll.
    # elementFromPoint shares Input's viewport origin. Do not trust site overrides.
    frame = await tab.frame()
    world = await tab.session.send(
        "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": "computer-use-observation"}
    )
    receiver = await tab.session.send(
        "DOM.resolveNode", {"backendNodeId": node, "executionContextId": world["executionContextId"]}
    )
    handle = {"objectId": receiver["object"]["objectId"]}
    try:
        check = await tab.session.send(
            "Runtime.callFunctionOn",
            {
                **handle,
                "functionDeclaration": """function(name, x, y) {
                    if (!(this instanceof HTMLCanvasElement) || !this.isConnected ||
                        (name !== null && this.getAttribute("aria-label") !== name))
                        return "region_changed";
                    if (this.closest('[inert], [aria-disabled="true"]')) return "target_disabled";
                    if (!this.checkVisibility({opacityProperty:true, visibilityProperty:true}))
                        return "target_not_visible";
                    if (x !== null) {
                        let hit = document.elementFromPoint(x,y);
                        while (hit && hit.shadowRoot) {
                            const inner = hit.shadowRoot.elementFromPoint(x,y);
                            if (!inner || inner === hit) break;
                            hit = inner;
                        }
                        if (this !== hit) return "point_obscured";
                    }
                    return "ok";
                }""",
                "arguments": [{"value": None if is_canvas_ref(name) else name}, {"value": x}, {"value": y}],
                "returnByValue": True,
            },
        )
        result = check["result"].get("value", "receiver_unknown")
        if result != "ok":
            raise Rejected(result)
    finally:
        await tab.session.send("Runtime.releaseObject", handle)


async def dispatch(tab, frame, x, y, get_identity, attempt) -> dict:
    left, top, right, bottom = frame.crop
    if type(x) is not int or type(y) is not int:
        raise Rejected("invalid_point")
    if not (0 <= x < right - left and 0 <= y < bottom - top):
        raise Rejected("invalid_point")
    current = await observe(tab, frame.region, frame.identity, get_identity)
    if (current.node, current.crop) != (frame.node, frame.crop):
        raise Rejected("region_changed")
    if current.png != frame.png:
        raise Rejected("region_pixels_changed")
    point = {"x": left + x, "y": top + y}
    await _check_receiver(tab, frame.node, frame.region, **point)
    result = await click(tab, point["x"], point["y"], attempt)
    # Observation hint only. Never use this marker to resolve a new input.
    tab.refs.last_canvas_input = (frame.identity["documentId"], frame.node)
    return result
