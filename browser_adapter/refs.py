# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Short-lived references to Chromium controls in one bound main document."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from hashlib import sha256
from uuid import uuid4

from .controls import interact_node
from .protocols import Attempt, Rejected, check_document

_LIMIT = 24000
_CONTROLS = frozenset(
    [
        "button",
        "link",
        "checkbox",
        "radio",
        "switch",
        "textbox",
        "searchbox",
        "combobox",
        "spinbutton",
        "slider",
        "option",
        "listbox",
        "menuitem",
        "menuitemradio",
        "menuitemcheckbox",
        "tab",
        "treeitem",
        "DisclosureTriangle",
        "togglebutton",
    ]
)
_STATES = ("disabled", "readonly", "required", "checked", "pressed", "expanded", "selected")


def _role(node):
    return node.get("role", {}).get("value")


def normalize_ax_name(text: str) -> str:
    """Compare the same exact name shown in snapshots, including multi-line labels."""
    return " ".join(text.split())


def _name(node):
    return normalize_ax_name(node.get("name", {}).get("value", ""))


def _properties(node):
    return {p["name"]: p["value"].get("value") for p in node.get("properties", ())}


def _states(props):
    for name in _STATES:
        value = props.get(name)
        if value in (True, "true"):
            yield f"[{name}]"
        elif value == "mixed":
            yield f"[{name}=mixed]"
        elif value in (False, "false") and name in ("checked", "pressed", "expanded", "selected"):
            yield f"[{name}=false]"


@dataclass(frozen=True)
class _Control:
    node: int
    role: str
    name: str
    scope: tuple
    editor: bool
    click_state: tuple = field(compare=False)
    url: str | None = field(compare=False, repr=False)


def _control(node, by_id):
    # Include the named group to distinguish e.g. two "Choose" buttons after
    # the site reuses their DOM nodes to display a different list of records.
    parent = by_id.get(node.get("parentId"))
    scope = []
    while parent:
        role = _role(parent)
        if role == "RootWebArea":
            break
        if not parent.get("ignored") and (_name(parent) or role in ("row", "group", "listitem")):
            scope.append((parent.get("backendDOMNodeId"), role, _name(parent)))
        parent = by_id.get(parent.get("parentId"))
    props = _properties(node)
    click_state = tuple(props.get(k) for k in ("checked", "pressed", "expanded", "selected"))
    editor = _role(node) == "generic" and bool(props.get("editable"))
    return _Control(
        node["backendDOMNodeId"], _role(node), _name(node), tuple(scope), editor, click_state, props.get("url")
    )


def is_canvas_ref(value):
    return isinstance(value, str) and re.fullmatch(r"canvas-[0-9a-f]{12}", value) is not None


def _unlabelled(node):
    return node.get("ignored") and {r["name"] for r in node.get("ignoredReasons", ())} == {"uninteresting"}


async def _discover_canvases(tab, nodes):
    """Unlabelled HTML canvases can be present as 'uninteresting' nodes, never expose hidden subtrees."""
    if not any(_unlabelled(n) or _role(n) in {"application", "image"} for n in nodes):
        return set()
    send = tab.session.send
    found = set()
    try:
        document = (await send("DOM.getDocument", {"depth": 0}))["root"]
        ids = (await send("DOM.querySelectorAll", {"nodeId": document["nodeId"], "selector": "canvas"}))["nodeIds"]
        # Bound the additional discovery work on sites with large banks of charts.
        for node in ids[:24]:
            item = (await send("DOM.describeNode", {"nodeId": node}))["node"]
            if item.get("nodeName") == "CANVAS":
                found.add(item["backendNodeId"])
    except Rejected:
        raise
    except Exception:  # noqa: BLE001 - the optional DOM survey must not discard a usable AX snapshot.
        return set()
    return found


@dataclass(frozen=True)
class _Cursor:
    offset: int
    prefix: bytes
    text_offset: int = 0
    token: str = field(default_factory=lambda: uuid4().hex)


def _rows(nodes, by_id, surfaces):
    """Only public AX rows participate in paging, never descendants of editors."""
    stack = [(n, 0) for n in reversed(nodes) if n.get("parentId") not in by_id]
    while stack:
        node, depth = stack.pop()
        role, name, props = _role(node), _name(node), _properties(node)
        known_canvas = node.get("backendDOMNodeId") in surfaces
        anonymous_canvas = known_canvas and _unlabelled(node)
        # Map and photo tools commonly override the default AX role.
        if anonymous_canvas or known_canvas and role in {"application", "image"}:
            role = "Canvas"
        # Chromium exposes unlabelled contenteditable hosts as generic. Stop at
        # the editor below so editable descendants never become separate refs.
        editor = role == "generic" and bool(props.get("editable"))
        visible = not node.get("ignored") or anonymous_canvas
        semantic = editor or role not in (None, "none", "generic", "InlineTextBox")
        meaningful = name or role not in ("paragraph", "LineBreak")
        if visible and semantic and meaningful:
            yield node, depth, role, name, props, editor
            depth += 1
        # Blink also exposes a field's current value via its descendant StaticText.
        if props.get("editable") or role in ("textbox", "searchbox"):
            continue
        stack.extend((by_id[i], depth) for i in reversed(node.get("childIds", ())) if i in by_id)


def _project(nodes, regions, surfaces, last_canvas, cursor):
    """Revalidate the consumed prefix and first unread row, allowing new items at the end."""
    by_id = {n["nodeId"]: n for n in nodes if "nodeId" in n}
    prefix = sha256()
    refs, lines = {}, []
    images = 0
    remaining = _LIMIT
    for index, (node, depth, role, name, props, editor) in enumerate(_rows(nodes, by_id, surfaces)):
        backend_id = node.get("backendDOMNodeId")
        states = tuple(_states(props))
        # AX IDs can change across reads. Tie repeated labels to their actual DOM nodes.
        identity = (depth, backend_id, role, name, editor, states, props.get("url"))
        prefix.update(repr(identity).encode())
        text_offset = 0
        if cursor:
            if index < cursor.offset:
                continue
            if prefix.digest() != cursor.prefix:
                raise Rejected("stale_cursor")
            text_offset = cursor.text_offset
            name = name[text_offset:]
            cursor = None

        # Named images are observation-only and have a separate namespace.
        photo = role == "image" and bool(name)
        numbered = (role in _CONTROLS or editor or photo) and backend_id
        if numbered and photo:
            images += 1
        ref = f"i{images}" if photo else f"e{len(refs) - images + 1}"
        label = f"[{ref}] " if numbered else ""
        title = "  " * min(depth, 32) + label + role
        if editor:
            title += " [editable]"
        suffix = "".join(" " + state for state in states)
        key = None
        if role == "Canvas" and backend_id:
            key = "canvas-" + uuid4().hex[:12]
            suffix += f" [within={key}]"
            if backend_id == last_canvas:
                suffix += " [last-canvas-input]"
        line = title + (" " + name if name else "") + suffix
        if len(line) > remaining:
            if lines:
                return "\n".join(lines), refs, _Cursor(index, prefix.digest())
            if role == "StaticText":
                count = remaining - len(title) - len(suffix) - 1
                if count > 0:
                    chunk = title + " " + name[:count] + suffix
                    return chunk, refs, _Cursor(index, prefix.digest(), text_offset + count)
            # A single oversized name must not block all following controls. Keep
            # its reference, role and states, matching the full name on dispatch.
            line = line[: remaining - len(suffix) - 1] + "…" + suffix
        if numbered:
            refs[ref] = _control(node, by_id)
        if key:
            regions[key] = (_control(node, by_id), node.get("parentId"))
        lines.append(line)
        remaining -= len(line) + 1
    if cursor:
        raise Rejected("stale_cursor")
    return "\n".join(lines), refs, None


async def _appearance(tab, frame):
    """Expose the root CSS scheme on web pages without exporting attributes or page script."""
    if not frame.get("url", "").startswith(("https://", "http://")):
        return {}
    try:
        world = await tab.session.send(
            "Page.createIsolatedWorld", {"frameId": frame["id"], "worldName": "computer-use-observation"}
        )
        result = await tab.session.send(
            "Runtime.evaluate",
            {
                "contextId": world["executionContextId"],
                "expression": "getComputedStyle(document.documentElement).colorScheme",
                "returnByValue": True,
            },
        )
        value = result["result"].get("value")
        if value in ("normal", "light", "dark", "only light", "only dark", "light dark", "dark light"):
            return {"rootColorScheme": value}
    except (KeyError, RuntimeError, Rejected):
        return {}  # Missing CSS evidence does not establish a theme.
    return {}


class AXRefs:
    """Owned by one BoundPage. New snapshots and tab bindings retire old numbers."""

    def __init__(self):
        self._snapshot = None
        self._cursor: _Cursor | None = None
        self._frame = None
        self.last_canvas_input: tuple[str, int] | None = None
        self._refs: dict[str, _Control] = {}
        self._regions: dict[str, tuple[_Control, str | None]] = {}

    async def snapshot(self, tab, info: dict, *, cursor: str | None = None) -> dict:
        if info["targetId"] != tab.target_id:
            raise Rejected("target_changed")
        resume = self._cursor if cursor is not None else None
        if cursor is not None and (not resume or cursor != resume.token):
            raise Rejected("stale_cursor")
        frame = await tab.frame()
        if resume and any(frame.get(k) != self._frame.get(k) for k in ("loaderId", "id")):
            raise Rejected("document_changed")
        nodes = (await tab.session.send("Accessibility.getFullAXTree"))["nodes"]
        surfaces = await _discover_canvases(tab, nodes)
        appearance = await _appearance(tab, frame)
        current = await tab.frame()
        if any(frame.get(k) != current.get(k) for k in ("loaderId", "id")):
            raise Rejected("document_changed")
        # Retire old numbers even if the list was rearranged and cannot be resumed.
        self._snapshot = self._cursor = None
        self._refs, self._regions = {}, {}
        if self.last_canvas_input and self.last_canvas_input[0] != frame.get("loaderId"):
            self.last_canvas_input = None
        last = self.last_canvas_input[1] if self.last_canvas_input else None
        text, self._refs, self._cursor = _project(nodes, self._regions, surfaces, last, resume)
        self._snapshot = uuid4().hex
        self._frame = frame
        return {
            **info,
            **appearance,
            "documentId": frame["loaderId"],
            "snapshotId": self._snapshot,
            "text": text,
            "truncated": self._cursor is not None,
            **({"nextCursor": self._cursor.token} if self._cursor else {}),
        }

    async def canvas(self, tab, token, nodes):
        stored = self._regions.get(token)
        if not stored:
            raise Rejected("stale_ref")
        ref, parent = stored
        frame = await tab.frame()
        if any(frame.get(k) != self._frame.get(k) for k in ("loaderId", "id")):
            raise Rejected("stale_ref")
        node = next((n for n in nodes if n.get("backendDOMNodeId") == ref.node), None)
        if node is None or node.get("parentId") != parent:
            raise Rejected("stale_ref")
        if node.get("ignored") and not _unlabelled(node):
            raise Rejected("stale_ref")
        if _control(node, {n["nodeId"]: n for n in nodes}) != ref:
            raise Rejected("stale_ref")
        return node

    async def interact(self, tab, action: dict, attempt: Attempt):
        target = action["target"]
        if action["kind"] not in {"click", "type", "locate", "waitFor", "inspectImage"}:
            raise Rejected("invalid_target")
        if target.get("by") != "ref" or set(target) != {"by", "snapshotId", "ref"}:
            raise Rejected("invalid_target")
        ref = self._refs.get(target["ref"])
        if ref is None or self._snapshot != target["snapshotId"]:
            raise Rejected("stale_ref")

        inspect = action["kind"] == "inspectImage"
        if inspect != (ref.role == "image"):
            raise Rejected("invalid_target")

        async def verify(*, before_scroll=False):
            frame = await tab.frame()
            check_document(action, frame["loaderId"])
            if self._frame["loaderId"] != frame["loaderId"] or self._frame["id"] != frame["id"]:
                raise Rejected("document_changed")
            if self._snapshot != target["snapshotId"]:
                raise Rejected("stale_ref")
            partial = await tab.session.send("Accessibility.getPartialAXTree", {"backendNodeId": ref.node})
            nodes = partial["nodes"]
            node = next((n for n in nodes if n.get("backendDOMNodeId") == ref.node and not n.get("ignored")), None)
            if node is None:
                raise Rejected("stale_ref")
            current = _control(node, {n["nodeId"]: n for n in nodes})
            # A click on a checkbox after the user toggles it would undo their
            # change. Reads still work, and edits may legitimately expand a menu.
            if current != ref:
                raise Rejected("stale_ref")
            if action["kind"] == "click" and (current.click_state != ref.click_state or current.url != ref.url):
                raise Rejected("stale_ref")
            # Carousels may reuse an image element and label. The image probe
            # takes over while scrolling, including a pending lazy load.
            if before_scroll and ref.url and current.url != ref.url:
                raise Rejected("stale_ref")
            if action["kind"] in ("click", "type") and _properties(node).get("disabled"):
                raise Rejected("target_disabled")

        if inspect:
            from .backends.cdp.photo import inspect_image

            return await inspect_image(tab, ref.node, attempt, verify)
        return await interact_node(tab, action, attempt, ref.node, verify=verify)
