# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep XCTest identities, including for controls whose labels change."""

import asyncio
import json
import time
from collections import OrderedDict
from dataclasses import dataclass
from itertools import count

from computer_use.diagnostics import local_failure
from computer_use.mobile.observation import steady
from computer_use.native.contracts import Binding

ELEMENT = "element-6066-11e4-a52e-4f735466cecf"


@dataclass(frozen=True)
class ElementBinding(Binding):
    # UIKit can reuse both a cell and its controls for a different list record.
    cell: tuple[str, str] | None = None


def _contains(cell, rect):
    return all(
        cell[axis] <= rect[axis] and rect[axis] + rect[dim] <= cell[axis] + cell[dim]
        for axis, dim in (("x", "width"), ("y", "height"))
    )


def _index_cells(items):
    # WDA's name falls back to the mutable label. Only a distinct identifier gives
    # evidence of record identity. A frame suggests a parent, never a tap location.
    cells = [
        c for c in items if role(c) == "cell" and c.get("attribute/name") and c["attribute/name"] != c.get("label")
    ]
    if not cells:
        return
    for item in items:
        candidates = [item] if item in cells else [c for c in cells if _contains(c["rect"], item["rect"])]
        if len(candidates) == 1:
            cell = candidates[0]
            item["cell"] = (cell[ELEMENT], cell["attribute/name"])


def role(item):
    name = item["type"].removeprefix("XCUIElementType")
    return name[:1].lower() + name[1:]


def names(item):
    return tuple(
        dict.fromkeys(
            str(item[k])
            for k in ("label", "attribute/name", "attribute/placeholderValue", "attribute/value")
            if item.get(k) not in ("", None)
        )
    )


def matches(item, segment):
    return (
        ("role" not in segment or segment["role"] == role(item))
        and ("name" not in segment or segment["name"] in names(item))
        and ("identifier" not in segment or segment["identifier"] == item.get("attribute/name"))
    )


class Elements:
    def __init__(self, device):
        self.device = device
        self._refs = OrderedDict()
        self._ids = {}
        self._next = count(1)

    def _binding(self, screen, item):
        return ElementBinding(
            self.device.session, screen.pid, screen.bundle, screen.bundle, item[ELEMENT], cell=item.get("cell")
        )

    def remember(self, screen, item):
        key = self._binding(screen, item)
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
            raise local_failure("Unknown or expired iOS element reference", "stale_target")
        return {"binding": self._refs[ref], "source": {"ref": ref}}

    async def visible(self, parent=None, *, query="TRUEPREDICATE"):
        path = f"element/{parent}/elements" if parent else "elements"
        # A normal XCTest predicate becomes part of the retained element's
        # identity. Only our snapshot filter may inspect mutable labels/values.
        items = await self.device.request(path, {"using": "-ios predicate string", "value": query})
        visible = [item for item in items if item["displayed"]]
        _index_cells(visible)
        return visible

    async def check_cell(self, binding):
        if not isinstance(binding, ElementBinding) or not binding.cell:
            return
        cell, record = binding.cell
        current = await self.device.request(f"element/{cell}/attribute/name")
        if not current or current == record:
            return
        if binding.node == cell or any(it[ELEMENT] == binding.node for it in await self.visible(cell)):
            raise local_failure("The list cell was reused for a different item", "stale_target", binding.surface)

    async def _new_records(self, screen, items):
        # After UIKit finishes presenting a list, a cell can briefly expose
        # a visible child, hide it, then issue a new AX id for the actual
        # control. Settle these identities before handing any references out.
        records = {
            item["cell"]
            for item in items
            if item.get("cell") and item["cell"][0] != item[ELEMENT] and self._binding(screen, item) not in self._ids
        }
        if not records:
            return items, True

        def identities(sample, pending):
            return [(i[ELEMENT], i["rect"]) for i in sample if i.get("cell") in pending]

        return await steady(
            (records, time.monotonic() + 1.2), lambda: self.visible(query="cua:compact"), identities, quiet=0.25
        )

    async def describe(self, screen, *, full=False, parent=None, after_write=False, items=None):
        rows = []
        has_descendants = False
        query = "TRUEPREDICATE"
        if screen.snapshot_queries:
            query = "cua:after" if after_write else "cua:compact"
            if full or parent:
                query = "cua:full"
        if items is None:
            items = await self.visible(parent.node if parent else None, query=query)
            if query == "cua:after":
                items, stable = await self._new_records(screen, items)
                if not stable:
                    rows.append("List items may still be changing. This is the latest sample.")
        if parent:
            roots = [item for item in items if item[ELEMENT] == parent.node]
            if not roots:
                roots = [item for item in await self.visible(query=query) if item[ELEMENT] == parent.node]
            if not roots:
                raise local_failure("The original element is no longer visible", "stale_target")
            items = roots + [item for item in items if item[ELEMENT] != parent.node]
            # A scoped snapshot cannot see the enclosing row. Preserve its
            # verified binding unless a more specific nested cell was found.
            if parent.cell:
                for item in items:
                    item.setdefault("cell", parent.cell)
        for item in items:
            kind = role(item)
            labels = names(item)
            if not full and kind in ("window", "other", "application", "group") and not labels:
                continue
            if kind != "application":
                has_descendants = True
            ref = self.remember(screen, item)["source"]["ref"]
            flags = (" disabled" if not item["enabled"] else "") + (" selected" if item.get("selected") else "")
            rect = item["rect"]
            frame = tuple(rect[k] for k in ("x", "y", "width", "height"))
            geometry = f" {frame}" if full or not labels else ""
            rows.append(f"[{ref}] {kind}{flags} " + " ".join(map(repr, labels)) + geometry)
        return "\n".join(rows), has_descendants

    async def find(self, screen, path, timeout_ms):
        deadline = time.monotonic() + timeout_ms / 1000
        while True:
            parents = [None]
            for segment in path:
                found = {}
                query = (
                    "cua:" + json.dumps(dict(segment), ensure_ascii=False)
                    if screen.snapshot_queries
                    else "TRUEPREDICATE"
                )
                for parent in parents:
                    for item in await self.visible(parent, query=query):
                        if matches(item, segment):
                            found[item[ELEMENT]] = item
                parents = list(found)
                if not parents:
                    break
            if len(found) > 1 and "role" not in path[-1]:
                # SwiftUI exposes some controls twice, as a wrapper and a button.
                buttons = [item for item in found.values() if role(item) == "button"]
                if len(buttons) == 1 and all(
                    role(item) in ("button", "other")
                    and item["rect"] == buttons[0]["rect"]
                    and names(item) == names(buttons[0])
                    for item in found.values()
                ):
                    return self.remember(screen, buttons[0])
            if len(found) == 1:
                return self.remember(screen, next(iter(found.values())))
            if found:
                raise local_failure(
                    "Multiple visible matches. Specify a role or element reference.", "ambiguous_target"
                )
            if time.monotonic() >= deadline:
                raise local_failure(f"No visible element matches {path!r}", "element_not_found", screen.bundle)
            await asyncio.sleep(0.1)
