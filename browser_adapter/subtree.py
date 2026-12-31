# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Bounded replacement of a batch of connected AX branches. Do not retain input values."""

from __future__ import annotations

import asyncio

from . import changes

MIN_NODES = 512
_MAX_NODES = 8192
_MAX_BRANCH = 96
_FIELDS = {"editable", "url", "disabled", "readonly", "required", "checked", "pressed", "expanded", "selected"}


def _slice(node):
    role = node.get("role", {}).get("value")
    props = {p["name"]: p["value"].get("value") for p in node.get("properties", ()) if p["name"] in _FIELDS}
    leaf = role in ("StaticText", "textbox", "searchbox") or props.get("editable")
    return {
        "nodeId": node["nodeId"],
        "parentId": node.get("parentId"),
        "backendDOMNodeId": node.get("backendDOMNodeId"),
        "ignored": node.get("ignored", False),
        "role": {"value": role},
        "name": {"value": node.get("name", {}).get("value", "")},
        "properties": [{"name": key, "value": {"value": val}} for key, val in props.items()],
        "childIds": [] if leaf else node.get("childIds", []),
    }


def _reachable(index, root):
    stack = [(root, None)]
    kept = {}
    while stack:
        key, parent = stack.pop()
        node = index.get(key)
        if not node or key in kept or node.get("parentId") != parent:
            return None
        kept[key] = node
        stack.extend((child, key) for child in node["childIds"])
    return kept


def capture(nodes):
    if not nodes or len(nodes) > _MAX_NODES:
        return None
    roots = [n["nodeId"] for n in nodes if not n.get("parentId")]
    if len(roots) != 1:
        return None
    index = {n["nodeId"]: _slice(n) for n in nodes}
    return _reachable(index, roots[0])


async def _branch(tab, source, incoming):
    """Complete missing descendants in one subtree query, never one call per item."""
    fresh = {}
    stack = [source]
    queried = False
    while stack:
        node = stack.pop()
        key = node["nodeId"]
        if key in fresh or len(fresh) >= _MAX_BRANCH:
            return None
        fresh[key] = node
        children = node["childIds"]
        if any(child not in incoming for child in children):
            if queried:
                return None
            queried = True
            reply = await tab.session.send("Accessibility.queryAXTree", {"backendNodeId": source["backendDOMNodeId"]})
            if len(reply["nodes"]) > _MAX_BRANCH * 2:
                return None
            extra = {n["nodeId"]: _slice(n) for n in reply["nodes"]}
            overlap = incoming.keys() & extra.keys()
            if source != extra.get(source["nodeId"]) or any(incoming[k] != extra[k] for k in overlap):
                return None
            incoming.update(extra)
        for child in children:
            if child not in incoming or incoming[child]["parentId"] != key:
                return None
            stack.append(incoming[child])
    return fresh


async def merge(tab, base, rows):
    """Require an unchanged path to the same root, allowing ancestor names to change."""
    if not rows or not base:
        return None
    incoming = {n["nodeId"]: _slice(n) for n in rows}
    key = rows[0]["nodeId"]
    source = incoming[key]
    if key not in base or not source["backendDOMNodeId"] or source["role"]["value"] == "RootWebArea":
        return None
    updated = base.copy()
    seen = set()
    while key:
        if key in seen or key not in base or key not in incoming:
            return None
        seen.add(key)
        old, new = base[key], incoming[key]
        if any(old[k] != new[k] for k in ("backendDOMNodeId", "parentId", "role", "ignored")):
            return None
        if new is not source and new["childIds"] != old["childIds"]:
            return None
        updated[key] = new
        root = key
        key = new["parentId"]
    fresh = await _branch(tab, source, incoming)
    if not fresh:
        return None
    updated.update(fresh)
    return _reachable(updated, root)


async def _hidden(tab, base, source):
    """Ignore a detached AX placeholder only after independently checking its parent."""
    old = base.get(source.get("nodeId"))
    if not old or old["backendDOMNodeId"] != source.get("backendDOMNodeId"):
        return None
    parent = base.get(old["parentId"])
    if not parent or not parent["backendDOMNodeId"] or parent["role"]["value"] == "RootWebArea":
        return None
    reply = await tab.session.send("Accessibility.getPartialAXTree", {"backendNodeId": parent["backendDOMNodeId"]})
    rows = reply["nodes"]
    expected = [i for i in parent["childIds"] if i != old["nodeId"]]
    if not rows or rows[0]["nodeId"] != parent["nodeId"]:
        return None
    refreshed = _slice(rows[0])
    if {**refreshed, "childIds": expected} != {**parent, "childIds": expected}:
        return None
    updated = base.copy()
    updated[parent["nodeId"]] = refreshed
    if refreshed["childIds"] != expected and not await _placeholders(tab, updated, refreshed, expected):
        return None
    return _reachable(updated, next(iter(base)))


async def _placeholders(tab, updated, parent, expected):
    """Blink may promote hidden descendants. Require the complete ignored forest."""
    if len(parent["childIds"]) > _MAX_BRANCH:
        return False
    send = tab.session.send
    await send("Accessibility.enable")
    try:
        reply = await send("Accessibility.getChildAXNodes", {"id": parent["nodeId"]})
    finally:
        await send("Accessibility.disable")
    if len(reply["nodes"]) > _MAX_BRANCH:
        return False
    others = []
    for raw in reply["nodes"]:
        node = _slice(raw)
        key = node["nodeId"]
        if key in expected:
            if node != updated[key]:
                return False
            others.append(key)
        elif not node["ignored"]:
            return False
        updated[key] = node
    return others == expected and all(key in updated for key in parent["childIds"])


async def _refresh(tab, watch, base):
    batches = await changes.partial(tab, watch)
    if batches is changes.STABLE:
        # The caller confirms the probe again before publishing or renewing the cache.
        return base
    if not batches or not all(batches):
        return None
    updated = base
    evidence = {}
    for rows in batches:
        for row in rows:
            key = row["nodeId"]
            node = _slice(row)
            if key in evidence and evidence[key] != node:
                return None
            evidence[key] = node
        source = rows[0]
        if source.get("ignored") and not base.get(source["nodeId"], {}).get("ignored"):
            updated = await _hidden(tab, updated, source)
        else:
            updated = await merge(tab, updated, rows)
        if not updated:
            return None
    return updated if len(updated) <= _MAX_NODES else None


async def refresh(tab, watch, base):
    if not watch.valid():
        return None
    cache = changes.tree_cache
    allowance = cache.probe_timeout(watch.expires, int(cache.window_lifetime() * 1000))
    if not allowance:
        return None
    return await asyncio.wait_for(_refresh(tab, watch, base), allowance / 1000)
