# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read-only, viewport-bounded observation of a single AX-referenced HTML image."""

import asyncio
from io import BytesIO
from time import monotonic

from PIL import Image

from ...controls import _check_prepare
from ...protocols import Attempt, Rejected

# The isolated world retains the original element and source URL locally. Never
# fetch a URL, evaluate site-provided code or return a source URL to the caller.
_PROBE = """function() {
    const img = this;
    const ready = () => img.complete && img.naturalWidth && img.naturalHeight && img.currentSrc &&
        !(img.naturalWidth === 1 && img.naturalHeight === 1 && (img.width > 1 || img.height > 1));
    const source = () => [img.currentSrc, img.src, img.naturalWidth, img.naturalHeight];
    // A normal image may already be downloading while currentSrc and
    // naturalWidth are still empty. Keep the explicit URL inside this world.
    // Responsive pictures and lazy placeholders can switch candidates.
    const simple = () => img.loading !== "lazy" && !img.srcset && !img.closest("picture") &&
        img.getAttribute("src")?.trim();
    const pending = img instanceof HTMLImageElement && !img.complete && simple() ? img.src : null;
    let original = ready() ? source() : null, prepared = false;
    return function() {
        if (!img.isConnected || img.ownerDocument !== document) return {reason:"stale_ref"};
        if (!(img instanceof HTMLImageElement)) return {reason:"unsupported_image"};
        if (pending && (!simple() || img.src !== pending || (img.currentSrc && img.currentSrc !== pending)))
            return {reason:"image_changed"};
        if (pending && img.complete && !img.naturalWidth) return {reason:"image_not_loaded"};
        const rect = img.getBoundingClientRect();
        if (!prepared && (rect.left < 0 || rect.top < 0 || rect.right > innerWidth ||
                          rect.bottom > innerHeight || !rect.width || !rect.height)) {
            prepared = true;
            img.scrollIntoView({block:"center", inline:"center", behavior:"instant"});
            return {loading:true};
        }
        prepared = true;
        if (!ready()) {
            if (original) return {reason:"image_changed"};
            return {loading:true, lazy:img.loading === "lazy", pending:!!pending && !img.complete};
        }
        if (!img.checkVisibility({opacityProperty:true, visibilityProperty:true}))
            return {reason:"image_obscured"};
        const {left, top, right, bottom} = rect;
        const current = source();
        if (original && original.some((value, i) => value !== current[i])) return {reason:"image_changed"};
        let l = Math.max(0, Math.ceil(left)), t = Math.max(0, Math.ceil(top));
        let r = Math.min(innerWidth, Math.floor(right)), b = Math.min(innerHeight, Math.floor(bottom));
        // An image can extend beyond the thumbnail link that clips it.
        // Exclude those pixels, then run the same hit tests on what remains.
        for (let p = img.parentElement; p && p !== document.body; p = p.parentElement) {
            const style = getComputedStyle(p);
            if (style.display === "inline" || style.display === "contents") continue;
            const box = p.getBoundingClientRect();
            if (style.overflowX !== "visible") {
                const x = box.left + p.clientLeft;
                l = Math.max(l, Math.ceil(x));
                r = Math.min(r, Math.floor(x + p.clientWidth));
            }
            if (style.overflowY !== "visible") {
                const y = box.top + p.clientTop;
                t = Math.max(t, Math.ceil(y));
                b = Math.min(b, Math.floor(y + p.clientHeight));
            }
        }
        // A narrow strip of an adjacent slide does not show the requested product.
        if (l >= r || t >= b || (r-l)*2 < Math.min(innerWidth,rect.width) ||
            (b-t)*2 < Math.min(innerHeight,rect.height)) return {reason:"image_outside_viewport"};
        // A sticky header can cover the top of a photo taller than the
        // viewport. Only expose the visible band containing its center.
        // Sampled hit-testing is an occlusion heuristic, not a pixel mask.
        const hitsRow = y => [0.01,0.25,0.5,0.75,0.99].every(u => {
            const x = l + (r-l)*u;
            let hit = document.elementFromPoint(x,y);
            while (hit && hit.shadowRoot) {
                const next = hit.shadowRoot.elementFromPoint(x,y);
                if (!next || next === hit) break;
                hit = next;
            }
            return hit === img;
        });
        const mid = Math.floor((t+b)/2);
        if (!hitsRow(mid)) return {reason:"image_obscured"};
        const step = Math.max(1,Math.ceil((b-t)/32));
        let y1 = mid, y2 = mid;
        while (y1 > t && hitsRow(Math.max(t,y1-step))) y1 = Math.max(t,y1-step);
        while (y2 < b-1 && hitsRow(Math.min(b-1,y2+step))) y2 = Math.min(b-1,y2+step);
        if ((y2-y1+1)*2 < b-t) return {reason:"image_obscured"};
        original = current;
        return {crop:[l,y1,r,y2+1], rect:[left,top,right,bottom],
            clipped:y1 !== Math.ceil(top) || y2+1 !== Math.floor(bottom) ||
                    l !== Math.ceil(left) || r !== Math.floor(right)};
    };
}"""


async def _read(session, handle):
    response = await session.send(
        "Runtime.callFunctionOn",
        {**handle, "functionDeclaration": "function() { return this(); }", "returnByValue": True},
    )
    state = response["result"].get("value")
    if not state or "exceptionDetails" in response:
        raise Rejected("receiver_unknown")
    if state.get("reason"):
        raise Rejected(state["reason"])
    return state


async def _check_center(session, node, crop, layout):
    # elementFromPoint ignores painted overlays with pointer-events:none.
    # Unlike the viewport crop, DOM.getNodeForLocation takes document CSS pixels.
    left, top, right, bottom = crop
    hit = await session.send(
        "DOM.getNodeForLocation",
        {
            "x": int((left + right) / 2 + layout["scrollX"]),
            "y": int((top + bottom) / 2 + layout["scrollY"]),
            "ignorePointerEventsNone": True,
        },
    )
    if hit.get("backendNodeId") != node:
        raise Rejected("image_obscured")


async def inspect_image(tab, node: int, attempt: Attempt, verify) -> dict:
    """Permit initial scrolling and bounded lazy loading, then require stable evidence."""
    # region imports the AX reference registry, which calls this observer.
    from .region import _check_view

    _check_prepare(attempt)
    await verify(before_scroll=True)
    initial = await tab.identity(None)
    _check_view(initial, initial)
    frame = await tab.frame()
    world = await tab.session.send(
        "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": "computer-use-observation"}
    )
    receiver = await tab.session.send(
        "DOM.resolveNode", {"backendNodeId": node, "executionContextId": world["executionContextId"]}
    )
    image = {"objectId": receiver["object"]["objectId"]}
    try:
        response = await tab.session.send("Runtime.callFunctionOn", {**image, "functionDeclaration": _PROBE})
        if "exceptionDetails" in response or "objectId" not in response["result"]:
            raise Rejected("receiver_unknown")
        handle = {"objectId": response["result"]["objectId"]}
    finally:
        await tab.session.send("Runtime.releaseObject", image)
    try:
        start = monotonic()
        deadline = min(start + 2.0, attempt.deadline)
        previous = None
        while True:
            _check_prepare(attempt)
            state = await _read(tab.session, handle)
            if state.get("pending"):
                # One absolute limit for the original download. Neither a poll
                # nor a changing layout can renew the caller's budget.
                deadline = min(start + 8.0, attempt.deadline)
            elif state.get("lazy"):
                deadline = min(start + 6.0, attempt.deadline)
            # A sticky header may animate after scrolling. Wait for a stable
            # visible band on the same node before capturing the first frame.
            if not state.get("loading") and state == previous:
                break
            if monotonic() >= deadline:
                raise Rejected("image_not_loaded" if state.get("loading") else "image_changed")
            previous = state
            await asyncio.sleep(0.12)
        identity = await tab.identity(None)
        _check_view({**initial, "layout": identity["layout"]}, identity)
        await verify()
        await _check_center(tab.session, node, state["crop"], identity["layout"])
        _check_prepare(attempt)
        png = await tab.viewport_png()
        _check_view(identity, await tab.identity(None))
        if await _read(tab.session, handle) != state:
            raise Rejected("image_changed")
        await _check_center(tab.session, node, state["crop"], identity["layout"])
        await verify()
        _check_prepare(attempt)
    finally:
        await tab.session.send("Runtime.releaseObject", handle)

    viewport = identity["viewport"]
    with Image.open(BytesIO(png)) as view:
        if view.size != (viewport["width"], viewport["height"]):
            raise Rejected("viewport_size_mismatch")
        crop = view.crop(state["crop"])
        output = BytesIO()
        crop.save(output, format="PNG")
    return {
        "png": output.getvalue(),
        "imageSize": {"width": crop.width, "height": crop.height},
        "clipped": state["clipped"],
        "documentId": identity["documentId"],
    }
