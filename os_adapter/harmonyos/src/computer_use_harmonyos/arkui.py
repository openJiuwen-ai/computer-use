# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Short, window-scoped ArkUI queries. UITest remains the source for other UI frameworks."""

import hashlib
import json
import re
import zlib
from dataclasses import replace
from uuid import uuid4

from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError

from .elements import Layout, _choices, _node

WMS = "hidumper -s WindowManagerService -a"
_IDENTITIES = re.compile(
    rb"\n[ |]*ID: (-?\d+)\n[ |]*Depth: \d+\n[ |]*InstanceId: -?\d+\n[ |]*AccessibilityId: (-?\d+)(?=\n)"
)
_WINDOW = re.compile(rb"(?m)^WinId: (\d+)\nPid: (\d+)$")
_UNSUPPORTED = {"Web", "UIExtensionComponent", "EmbeddedComponent", "XComponent"}


def query(screen, option):
    return f"{WMS} '-w {screen.window} {option}'"


def _content(data, screen):
    header, sep, content = data.partition(b" UINodeCount:")
    match = _WINDOW.search(header)
    if match and (match[1].decode() != screen.window or match[2].decode() != screen.pid):
        raise local_failure("ArkUI window changed during observation", "stale_target", screen.bundle)
    if not sep or not match or b"isPrivacyMode: true" in header:
        raise ValueError
    return content.split(b"\n", 1)[-1]


def _identities(data):
    # The compact inspector exposes accessibility IDs. The compressed render tree
    # supplies the independent native node ID (UITest's -e uniqueId). Extract only
    # that join, never publish the debug dump or its application values.
    stream = zlib.decompressobj()
    rendered = stream.decompress(data, 24 << 20)
    if not stream.eof:
        raise ValueError
    result = {}
    for uid, aid in _IDENTITIES.findall(rendered):
        if aid in result and result[aid] != uid:
            raise ValueError
        result[aid] = uid
    if not result:
        raise ValueError
    return {int(aid): uid.decode() for aid, uid in result.items()}


def _focus(root):
    result = {}
    pending = [root]
    while pending:
        for kind, child in pending.pop().items():
            if isinstance(child, dict) and "id" in child:
                result[str(child["id"])] = ("*)" in kind, child.get("Enabled", True))
                pending.append(child)
    return result


def _intersect(a, b):
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])


def _walk(key, item, screen, ids, focus, index=(), container=""):
    aid = item["ID"]
    kind = key.removesuffix(f"_{aid}")
    if kind in _UNSUPPORTED or item.get("childTree", -1) >= 0:
        raise ValueError
    x, y = item["left"], item["top"]
    native = (x, y, x + item["width"], y + item["height"])
    rect = _intersect(native, screen.rect)
    # Navigation can keep an outgoing page in the inspector with visible=true.
    # Its accessibility IDs are absent from the current native render tree.
    has_area = rect[0] < rect[2] and rect[1] < rect[3]
    if aid in ids and item["visible"] and has_area:
        uid = ids[aid]
        focused, enabled = focus.get(uid, (False, True))
        attrs = {
            "type": kind,
            "key": item.get("compid"),
            "text": item.get("text"),
            "hint": item.get("hint"),
            "description": item.get("accessibilityText"),
            "accessibilityId": str(aid),
            "uniqueId": uid,
            "nativeBounds": native,
            "hostWindowId": screen.window,
            "focused": focused,
            "enabled": enabled,
            "longClickable": item.get("longclickable"),
            **{k: item[k] for k in ("clickable", "scrollable", "checked", "checkable")},
        }
        node = _node(index, rect, attrs, container)
        yield node
        if node.role in ("listItem", "gridItem"):
            container = node.token
    for n, (name, child) in enumerate(item.items()):
        if isinstance(child, dict):
            yield from _walk(name, child, screen, ids, focus, (*index, n), container)


async def _visible_nodes(device, screen, nodes):
    # A scrolled row's original center can be *outside* the list. Only ask
    # for a viewport's actual clip flag when a descendant crosses its edge.
    scrolls, clips, visible = [], {}, []
    changing_pages = set()
    for node in nodes:
        while scrolls and not scrolls[-1].contains(node):
            scrolls.pop()
        rect = node.rect
        for parent in scrolls:
            part = _intersect(rect, parent.rect)
            if part == rect:
                continue
            if parent.index not in clips:
                aid = int(parent.attrs["accessibilityId"])
                data = await device.shell("viewport", query(screen, f"-accessibility {aid}"))
                verify_component(data, screen, parent, False)
                (flag,) = re.findall(r"(?m)^[ |]*clip:\s*([01])\s*$", data)
                clips[parent.index] = flag == "1"
                # ArkUI can already expose the destination page at its
                # final coordinates while the compositor still animates
                # the outgoing one. A full-page viewport reports both
                # indices until it has committed the new selection.
                if clips[parent.index] and parent.attrs.get("type") == "Swiper":
                    indices = re.findall(r"(?m)^[ |]*(?:begin|end) index:\s*(\d+)\s*$", data)
                    if len(set(indices)) > 1:
                        changing_pages.add(parent.index)
            if clips[parent.index]:
                rect = part
        if node.flag("scrollable"):
            scrolls.append(node)
        if rect[0] < rect[2] and rect[1] < rect[3]:
            visible.append(node if rect == node.rect else replace(node, rect=rect))
    if changing_pages:
        pages = set()
        for child in visible:
            key = child.index[:-1]
            if key in changing_pages:
                pages.add((key, tuple(round(v) for v in child.rect)))
        return [replace(n, transition=True) if (n.index, n.rect) in pages else n for n in visible]
    return visible


async def inspect_layout(device, screen, *, previous=None, path=None, target=None):
    marker = ("CUA_" + uuid4().hex).encode()
    try:
        # A repeat lookup still reads the visible tree and native focus tree,
        # including IDs. Button animations can change the vsync counter alone.
        inspect = query(screen, "-inspector -json")
        focus = query(screen, "-focus -json")
        identities = query(screen, "-simplify")
        options = (inspect, focus) if previous else (inspect, focus, identities)
        data = await device.shell("inspect", f"; echo {marker.decode()}; ".join(options), binary=True)
        tree, state, *render = (_content(part, screen) for part in data.split(marker + b"\n"))
        stamp = hashlib.sha256(tree).digest(), hashlib.sha256(state).digest()
        focused = _focus(json.loads(state))
        if previous and previous.stamp == stamp:
            match = target or previous.find(path)
            if match and match.attrs.get("uniqueId") in focused:
                parent = previous.by_token.get(match.container)
                if not match.container or (parent and parent.attrs.get("uniqueId") in focused):
                    return previous
        if not render:
            render = [_content(await device.shell("inspectDetails", identities, binary=True), screen)]
        root = json.loads(tree)["root"]
        candidates = list(_walk("root", root, screen, _identities(render[0]), focused))
        # Out-of-lane choices cannot receive input even when they render
        # outside their parent. Project them before probing unknown clip flags.
        nodes = await _visible_nodes(device, screen, _choices(candidates))
        if len(nodes) > 1:
            return Layout(nodes, stamp=stamp)
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError, zlib.error):
        pass
    except ComputerUseError:
        if device.hdc.retired:
            raise
    return None


class MissingDetails(ComputerUseError):
    """The targeted ArkUI report lacks fields. The UITest component guard can still be used."""


def verify_component(data, screen, node, keyboard):
    """Check native identity and the one fact the pending input depends on, without comparing values."""
    expected = {
        "ID": str(node.attrs["accessibilityId"]),
        "component type": node.attrs["type"],
        "window id": screen.window,
        "bundle name": screen.bundle,
        "inspector key": node.identifier,
        "visible": "true",
        "enabled": "false" if node.disabled else "true",
    }
    if node.attrs.get("uniqueId") not in (None, ""):
        expected["UniqueID"] = str(node.attrs["uniqueId"])
    if node.slot:
        expected["text"] = node.text.strip()
    if keyboard:
        expected["focused"] = "true"
    else:
        bounds = node.attrs.get("nativeBounds", node.rect)
        expected.update(zip(("left", "top", "right", "bottom"), map(str, bounds), strict=True))
    actual = {}
    for line in data.splitlines():
        name, _, value = line.lstrip(" |").partition(":")
        if name in expected:
            if name in actual:
                break
            actual[name] = value.strip()
    else:
        if actual.keys() == expected.keys():
            if actual != expected:
                raise local_failure("HarmonyOS input receiver changed before dispatch", "stale_target", screen.bundle)
            return
    raise MissingDetails(
        {
            "code": "observation_incomplete",
            "effect": "none",
            "target": screen.bundle,
            "detail": "Incomplete ArkUI receiver",
        }
    )
