# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Publish the same visible native node identities used for lookup and dispatch."""

import asyncio
import time
from collections import OrderedDict
from itertools import count

from computer_use.diagnostics import local_failure
from computer_use.native.contracts import Binding


def names(item):
    return tuple(dict.fromkeys(item[key] for key in ("label", "text", "hint", "identifier") if item.get(key)))


def matches(item, segment):
    return (
        ("role" not in segment or segment["role"] == item["role"])
        and ("name" not in segment or segment["name"] in names(item))
        and ("identifier" not in segment or segment["identifier"] == item.get("identifier"))
    )


def _below(item, parents, by_id):
    # Native traversal reports the closest visible parent, including anonymous groups.
    parent = item.get("parent")
    while parent in by_id:
        if parent in parents:
            return True
        parent = by_id[parent].get("parent")
    return False


class Elements:
    def __init__(self, foreground):
        self.foreground = foreground
        self.device = foreground.device
        self._refs = OrderedDict()
        self._ids = {}
        self._next = count(1)

    def remember(self, screen, item):
        key = Binding(self.device.session, screen.window, screen.window, screen.package, item["id"])
        if key in self._ids:
            ref = self._ids[key]
            self._refs.move_to_end(ref)
        else:
            ref = self._ids[key] = next(self._next)
            self._refs[ref] = key
            if len(self._refs) > 4096:
                del self._ids[self._refs.popitem(last=False)[1]]
        return {"binding": key, "source": {"ref": ref}}

    def retained(self, ref):
        if ref not in self._refs:
            raise local_failure("Unknown or expired Android element reference", "stale_target")
        return {"binding": self._refs[ref], "source": {"ref": ref}}

    def describe(self, screen, items, full):
        rows = []
        for item in items:
            role = item["role"]
            labels = names(item)
            if not full:
                container = role in ("group", "other")
                if item.get("identifier") and (len(labels) > 1 or container):
                    labels = tuple(v for v in labels if v != item["identifier"])
                if not labels and container and not item.get("clickable"):
                    continue
            ref = self.remember(screen, item)["source"]["ref"]
            flags = ["disabled"] if not item.get("enabled", True) else []
            flags += [k for k in ("focused", "selected", "checked", "scrollable") if item.get(k)]
            if item.get("clickable") and role not in ("button", "link"):
                flags.append("clickable")
            if item.get("checkable") and not item.get("checked"):
                flags.append("unchecked")
            if item.get("state"):
                flags.append(repr(item["state"]))
            geometry = [str(tuple(item["rect"]))] if full or not labels else []
            rows.append(" ".join([f"[{ref}]", role, *flags, *map(repr, labels), *geometry]))
        if not rows and items and not full:
            return self.describe(screen, items, True)
        if not rows:
            raise local_failure("No visible Android accessibility nodes", "observation_incomplete", screen.package)
        return "\n".join(rows)

    async def find(self, scope, path, timeout_ms):
        deadline = time.monotonic() + timeout_ms / 1000
        while True:
            screen, reply = await self.foreground.run("observe", scope, view="tree")
            items = reply["nodes"]
            by_id = {item["id"]: item for item in items}
            parents = None
            for segment in path:
                parents = {
                    item["id"]
                    for item in items
                    if matches(item, segment) and (parents is None or _below(item, parents, by_id))
                }
                if not parents:
                    break
            if len(parents) == 1:
                return self.remember(screen, by_id[parents.pop()])
            if parents:
                raise local_failure(
                    "Multiple visible matches. Specify a path or element reference.", "ambiguous_target"
                )
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise local_failure(f"No visible element matches {path!r}", "element_not_found", screen.package)
            await asyncio.sleep(min(remaining, 0.1))
