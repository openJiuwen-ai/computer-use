# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read, locate and revalidate against the same UITest component tree."""

from __future__ import annotations

import hashlib
import json
import re
from collections import OrderedDict
from dataclasses import dataclass, replace
from itertools import count, pairwise

from computer_use.diagnostics import local_failure
from computer_use.mobile.motion import contains, intersect
from computer_use.mobile.observation import local_state
from computer_use.native.contracts import Binding

_BOUNDS = re.compile(r"\[(-?\d+),\s*(-?\d+)\]\[(-?\d+),\s*(-?\d+)\]")
_ROLES = {
    "text": "staticText",
    "span": "staticText",
    "textinput": "textField",
    "textarea": "textArea",
    "edittext": "textField",
    "input": "textField",
    "search": "searchField",
    "richeditor": "textArea",
    "checkbox": "checkBox",
    "toggle": "switch",
    "radio": "radioButton",
    "hyperlink": "link",
    "web": "webArea",
    "scroll": "scrollArea",
    "swiper": "scrollArea",
    "row": "group",
    "column": "group",
    "stack": "group",
    "flex": "group",
    "blank": "group",
    "root": "group",
    "page": "group",
    "form": "group",
    "relativecontainer": "group",
}
_LAYOUT_ROLES = {
    "group",
    "other",
    "divider",
    "mask",
    "maskBlur",
    "image",
    "symbolGlyph",
    "listItem",
    "gridItem",
    "navigation",
    "navigationContent",
    "navBar",
    "navBarContent",
    "navDestinationContent",
    "titleBar",
}


def _flag(value):
    return value is True or value == "true"


def _string(value):
    return str(value) if value is not None else ""


def bounds(value):
    match = _BOUNDS.fullmatch(value) if isinstance(value, str) else None
    if match:
        left, top, right, bottom = map(int, match.groups())
        if right > left and bottom > top:
            return left, top, right, bottom
    return None


@dataclass(frozen=True)
class Node:
    index: tuple[int, ...]
    rect: tuple[int, int, int, int]
    attrs: dict
    token: str | None
    role: str
    identifier: str
    container: str | None = None
    editor: Node | None = None
    slot: bool = False
    transition: bool = False

    def flag(self, name):
        if self.editor and name in ("focused", "scrollable", "longClickable") and self.editor.flag(name):
            return True
        return _flag(self.attrs.get(name))

    @property
    def disabled(self):
        return self.attrs.get("enabled") in ("false", False) or bool(self.editor and self.editor.disabled)

    @property
    def editable(self):
        return self.role in ("textField", "textArea", "searchField") or self.flag("editable")

    @property
    def text(self):
        if self.flag("password") or self.flag("isPassword"):
            return ""
        if self.editor:
            return self.editor.text
        return _string(self.attrs.get("text"))

    @property
    def names(self):
        values = [self.text, self.attrs.get("description"), self.attrs.get("hint"), self.identifier]
        if self.editor:
            values.extend([self.editor.attrs.get("hint"), self.editor.attrs.get("description")])
        return tuple(dict.fromkeys(v for v in values if isinstance(v, str) and v.strip()))

    def matches(self, segment):
        return (
            ("name" not in segment or segment["name"] in self.names)
            and ("role" not in segment or segment["role"] == self.role)
            and ("identifier" not in segment or segment["identifier"] == self.identifier)
        )

    def contains(self, other):
        return other.index[: len(self.index)] == self.index

    @property
    def center(self):
        left, top, right, bottom = self.rect
        return (left + right) // 2, (top + bottom) // 2


def _node(index, rect, attrs, container):
    raw = _string(attrs.get("type"))
    role = _ROLES.get(raw.lower(), raw[:1].lower() + raw[1:] if raw.isalnum() else "other")
    identifier = _string(attrs.get("key") or attrs.get("id"))
    identity = _string(attrs.get("accessibilityId")) or _string(attrs.get("hashcode"))
    unique = _string(attrs.get("uniqueId"))
    token = None
    if identity or unique not in ("", "-1", "0"):
        # Native ids, role and collection membership survive moves, editing, focus and value changes.
        key = (container, identity, unique, raw, identifier)
        token = hashlib.sha256(json.dumps(key).encode()).hexdigest()
    return Node(index, rect, attrs, token, role, identifier, container)


def _walk(root, window, index, container=""):
    attrs = root["attributes"]
    owner = _string(attrs.get("hostWindowId"))
    if owner and owner != window:
        return
    rect = bounds(attrs.get("bounds"))
    if rect and attrs.get("visible") not in (False, "false"):
        node = _node(index, rect, attrs, container)
        yield node
        if node.role in ("listItem", "gridItem"):
            container = node.token
    for number, child in enumerate(root.get("children") or ()):
        yield from _walk(child, window, (*index, number), container)


def _controls(nodes):
    # ArkUI Search owns focus while its direct SearchField exposes the value and hint.
    # Keep a single logical editor, without absorbing the independent cancel/search buttons.
    fields = {}
    for node in nodes:
        if node.attrs.get("type") == "SearchField":
            fields.setdefault(node.index[:-1], []).append(node)
    pairs = {}
    for node in nodes:
        children = fields.get(node.index, ())
        if node.attrs.get("type") == "Search" and node.token and len(children) == 1:
            pairs[node.index] = children[0]
    for node in nodes:
        if node.index in pairs:
            yield replace(node, editor=pairs[node.index])
        elif pairs.get(node.index[:-1]) is not node:
            yield node


def _choices(nodes):
    """Project repeated text choices into their lane, even when visual overflow isn't clipped.

    Only a run of adjacent, directly tappable text slots has a content-bound
    identity. Editable values, collection containers and ordinary labels can change.
    """
    lanes = {n.index: n for n in nodes if n.flag("scrollable")}
    groups = {}
    for item in nodes:
        lane = lanes.get(item.index[:-1])
        if lane and item.role == "staticText" and not item.editable:
            groups.setdefault(lane.index, []).append(item)
    slots = {}
    for key, siblings in groups.items():
        # A non-looping selector can have just two labels. It may also
        # reserve an empty cell on the side with no further choices.
        options = [item for item in siblings if item.text]
        taps = sum(n.flag("clickable") for n in options)
        if len(options) < 2 or not taps:
            continue
        if len(options) == taps == 2:
            continue
        rect = lanes[key].rect
        for axis in (0, 1):
            other = 1 - axis
            if any(n.rect[other::2] != rect[other::2] for n in siblings):
                continue
            ordered = sorted(siblings, key=lambda n, axis=axis: n.rect[axis])
            # During snap or rebound a selected row can overlap its neighbour
            # as its text changes size. Look for an ordered lane, not exact
            # equality of all the edges in a single animation frame.
            pairs = pairwise(ordered)
            if all(
                a.center[axis] < b.center[axis]
                and 2 * abs(a.rect[axis + 2] - b.rect[axis])
                <= min(a.rect[axis + 2] - a.rect[axis], b.rect[axis + 2] - b.rect[axis])
                for a, b in pairs
            ):
                slots.update((n.index, rect) for n in ordered)
                break
    for node in nodes:
        if node.index not in slots:
            yield node
            continue
        if not node.names:
            continue
        rect = intersect(slots[node.index], node.rect)
        if rect[2] > rect[0] and rect[3] > rect[1]:
            token = hashlib.sha256((node.token + node.text).encode()).hexdigest() if node.token else None
            yield replace(node, slot=True, token=token, rect=rect)


class Layout:
    def __init__(self, nodes, *, stamp=None):
        self.inspected = stamp is not None
        self.stamp = stamp
        self.nodes = tuple(_controls(nodes))
        self.by_token = {}
        for node in self.nodes:
            if node.token:
                self.by_token[node.token] = None if node.token in self.by_token else node

    @classmethod
    def parse(cls, data, screen):
        try:
            root = json.loads(data)
            if isinstance(root, list):
                windows = root
            elif root["attributes"].get("hostWindowId") or root["attributes"].get("bundleName"):
                windows = [root]
            else:
                windows = root["children"]
            nodes = []
            for number, window in enumerate(windows):
                attrs = window["attributes"]
                if _string(attrs.get("hostWindowId")) != screen.window:
                    continue
                if attrs.get("bundleName") and attrs["bundleName"] != screen.bundle:
                    raise local_failure("UITest returned a different foreground application", "stale_target")
                nodes.extend(_walk(window, screen.window, (number,)))
        except (ValueError, TypeError, AttributeError, KeyError, RecursionError):
            raise local_failure("Invalid HarmonyOS component tree", "observation_incomplete") from None
        if not nodes:
            raise local_failure(
                "No components in the focused HarmonyOS window", "observation_incomplete", screen.bundle
            )
        return cls(list(_choices(nodes)))

    def motion_state(self, points):
        if any(n.transition and any(contains(n.rect, p) for p in points) for n in self.nodes):
            return None
        return local_state(
            points,
            [(n.rect, n.flag("scrollable"), (n.text, n.flag("selected"), n.flag("checked"))) for n in self.nodes],
        )

    def resolve(self, token):
        node = self.by_token.get(token)
        if not node:
            raise local_failure("The original HarmonyOS component is no longer unique and visible", "stale_target")
        return node

    def find(self, path):
        matches = [item for item in self.nodes if item.matches(path[0])]
        for part in path[1:]:
            parents = {item.index for item in matches}
            matches = [
                item
                for item in self.nodes
                if item.matches(part) and any(item.index[:n] in parents for n in range(1, len(item.index)))
            ]
        if len(matches) > 1:
            raise local_failure("Several visible components match. Use a path or number.", "ambiguous_target")
        if matches and self.by_token.get(matches[0].token) is None:
            raise local_failure("Component lacks a unique identity. Use an image point.", "ambiguous_target")
        return matches[0] if matches else None

    def focused(self):
        # ArkUI may mark both the focus scope and a nested input as focused.
        focused = [item for item in self.nodes if item.flag("focused")]
        leaves = [item for item in focused if not any(item is not n and item.contains(n) for n in focused)]
        if len(leaves) == 1:
            return leaves[0]
        return None


class Elements:
    def __init__(self, device):
        self.device = device
        self._refs = OrderedDict()
        self._ids = {}
        self._next = count(1)

    def remember(self, screen, node):
        key = Binding(self.device.session, screen.pid, screen.window, screen.bundle, node.token)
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
            raise local_failure("Unknown or expired HarmonyOS element reference", "stale_target")
        return {"binding": self._refs[ref], "source": {"ref": ref}}

    def describe(self, screen, layout, full, parent=None):
        root = layout.resolve(parent.node) if parent else None
        receiver = layout.focused()
        rows = []
        for item in layout.nodes:
            if root and not root.contains(item):
                continue
            labels = item.names
            flags = [k for k in ("checked", "selected", "scrollable", "clickable", "longClickable") if item.flag(k)]
            show_focus = full or receiver is None or receiver is item
            if show_focus and item.flag("focused"):
                flags.insert(0, "focused")
            if item.disabled:
                flags.append("disabled")
            if item.flag("checkable") and not item.flag("checked"):
                flags.append("unchecked")
            if not full:
                layout_only = item.role in _LAYOUT_ROLES and not flags
                if item.identifier and (len(labels) > 1 or layout_only):
                    labels = tuple(label for label in labels if label != item.identifier)
                empty_text = not flags and item.role == "staticText"
                if not labels and (layout_only or empty_text):
                    continue
            parts = []
            if layout.by_token.get(item.token) is item:
                ref = self.remember(screen, item)["source"]["ref"]
                parts.append(f"[{ref}]")
            parts.extend([item.role, *flags, *map(repr, labels)])
            if full or not labels:
                left, top, right, bottom = item.rect
                parts.append(str((left, top, right - left, bottom - top)))
            rows.append(" ".join(parts))
        return "\n".join(rows) if rows else self.describe(screen, layout, True, parent)
