# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Main-document matching for the direct backend. Query values are always CDP arguments."""

import asyncio

from ...controls import interact_node
from ...dom_view import match_role
from ...protocols import Attempt, Rejected, check_document
from ...refs import is_canvas_ref, normalize_ax_name

# Search the page and open shadow roots from an isolated world. For exact text,
# return the smallest matching element, not every ancestor with the same text.
_FIND = r"""function(by, query) {
    const matches = [];
    const normalize = value => value.trim().replace(/\s+/g, " ");
    function collect(root) {
        const all = root.querySelectorAll("*");
        if (by === "selector") {
            for (const item of root.querySelectorAll(query)) matches.push(item);
        } else if (by === "intent") {
            for (const item of root.querySelectorAll("[aria-label]")) {
                if (item.getAttribute("aria-label") === query) matches.push(item);
            }
        } else {
            const text = normalize(query);
            for (let i = all.length - 1; i >= 0; --i) {
                const item = all[i];
                if (item.matches("script,style,head,head *,html,body,noscript,template")) continue;
                if (normalize(item.textContent) === text && !matches.some(child => item.contains(child)))
                    matches.push(item);
                if (matches.length > 1) return;
            }
        }
        for (const item of all) {
            if (matches.length > 1) return;
            if (item.shadowRoot) collect(item.shadowRoot);
        }
    }
    collect(document);
    if (matches.length > 1) return "ambiguous";
    return matches[0] || null;
}"""


async def _dom_node(tab, by: str, query: str) -> dict:
    world = await tab.session.send(
        "Page.createIsolatedWorld", {"frameId": (await tab.frame())["id"], "worldName": "computer-use-observation"}
    )
    result = await tab.session.send(
        "Runtime.callFunctionOn",
        {
            "executionContextId": world["executionContextId"],
            "functionDeclaration": _FIND,
            "arguments": [{"value": by}, {"value": query}],
        },
    )
    if result.get("exceptionDetails"):
        raise Rejected("invalid_target")
    obj = result["result"]
    if obj.get("value") == "ambiguous":
        raise Rejected("region_not_unique" if by == "intent" else "target_not_unique")
    if "objectId" not in obj:
        raise Rejected("region_not_found" if by == "intent" else "no_dom")
    handle = {"objectId": obj["objectId"]}
    try:
        return (await tab.session.send("DOM.describeNode", handle))["node"]
    finally:
        await tab.session.send("Runtime.releaseObject", handle)


def _matches_control(node, role, name):
    if node.get("role", {}).get("value") != role:
        return False
    return name is None or normalize_ax_name(node.get("name", {}).get("value", "")) == name


async def _resolve(tab, target: dict) -> int:
    by, query = target.get("by"), target.get("query")
    if by in ("selector", "text") and isinstance(query, str) and query.strip():
        if by == "selector" and ">>" in query:
            raise Rejected("invalid_target")
        return (await _dom_node(tab, by, query))["backendNodeId"]
    scope = None
    if by == "intent" and all(isinstance(v, str) and v.strip() for v in (target.get("within"), query)):
        if is_canvas_ref(target["within"]):
            region = await tab.refs.canvas(tab, target["within"])
            scope = {"backendNodeId": region["backendDOMNodeId"], "nodeName": "CANVAS"}
        else:
            scope = await _dom_node(tab, by, target["within"])
        nodes = (
            await tab.session.send(
                "Accessibility.queryAXTree",
                {
                    "backendNodeId": scope["backendNodeId"],
                    "role": "button",
                    "accessibleName": query,
                },
            )
        )["nodes"]
    elif by == "role" and target.get("role"):
        name = target.get("name", query)
        if name is not None:
            if not isinstance(name, str) or (name and not name.strip()):
                raise Rejected("invalid_target")
            name = normalize_ax_name(name)
        match = await match_role(tab, target["role"], name)
        if match is not None:
            return match
        tree = (await tab.session.send("Accessibility.getFullAXTree"))["nodes"]
        nodes = [node for node in tree if _matches_control(node, target["role"], name)]
    else:
        raise Rejected("invalid_target")
    if not nodes:
        if scope and scope["nodeName"] != "CANVAS":
            raise Rejected("no_canvas")
        raise Rejected("no_dom")
    if len(nodes) != 1:
        raise Rejected("target_not_unique")
    node = nodes[0]
    if node.get("ignored") or not node.get("backendDOMNodeId"):
        raise Rejected("target_not_visible")
    return node["backendDOMNodeId"]


# A one-shot wakeup in an isolated world, with no DOM attributes or text crossing the bridge.
# Shadow trees, layout and property-only updates still need a periodic native lookup.
_WAKE = """new Promise(resolve => {
    if (document.hidden) return resolve(false);
    const finish = changed => {
        observer.disconnect();
        clearTimeout(timer);
        resolve(changed);
    };
    const observer = new MutationObserver(() => finish(true));
    const timer = setTimeout(() => finish(false), 50);
    observer.observe(document, {subtree:true, childList:true, attributes:true, characterData:true});
})"""


async def _wait_for_change(tab, frame, attempt):
    loop = asyncio.get_running_loop()
    start = loop.time()
    interval = min(0.05, attempt.remaining() / 1000)

    async def observe():
        world = await tab.session.send(
            "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": "computer-use-observation"}
        )
        reply = await tab.session.send(
            "Runtime.evaluate",
            {"contextId": world["executionContextId"], "expression": _WAKE,
             "awaitPromise": True, "returnByValue": True},
        )
        return reply.get("result", {}).get("value") is True

    try:
        if await asyncio.wait_for(observe(), interval):
            interval = min(interval, 0.01)  # Bound retries on continuously changing pages.
    except (TimeoutError, RuntimeError, KeyError):
        pass
    await asyncio.sleep(max(0, interval - (loop.time() - start)))


async def interact(tab, action: dict, attempt: Attempt):
    kind = action["kind"]
    if kind == "inspectImage":
        return await tab.refs.interact(tab, action, attempt)
    if kind not in {"locate", "waitFor", "click", "type"}:
        raise Rejected("unsupported_action")
    target = action["target"]
    intent = target.get("by") == "intent"
    if intent and kind != "click":
        raise Rejected("invalid_target")
    if "within" in target and not intent:
        raise Rejected("invalid_target")
    if target.get("by") == "ref":
        return await tab.refs.interact(tab, action, attempt)
    document = (await tab.frame())["loaderId"]
    check_document(action, document)

    async def verify():
        try:
            current = await _resolve(tab, target)
        except Rejected as error:
            # Never silently widen a previously matched target to a visual fallback.
            if str(error) == "no_dom":
                raise Rejected("target_changed") from error
            raise
        if (await tab.frame())["loaderId"] != document:
            raise Rejected("document_changed")
        if current != node:
            raise Rejected("target_changed")

    while True:
        attempt.remaining()
        frame = await tab.frame()
        if frame["loaderId"] != document:
            raise Rejected("document_changed")
        try:
            node = await _resolve(tab, target)
            return await interact_node(tab, action, attempt, node, verify=verify)
        except Rejected as error:
            if kind != "waitFor" or str(error) not in {"no_dom", "target_not_visible", "target_changed"}:
                raise
            await _wait_for_change(tab, frame, attempt)
