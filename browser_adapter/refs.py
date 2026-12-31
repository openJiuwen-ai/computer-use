# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Short-lived references to Chromium controls in one bound main document."""

from __future__ import annotations

import json
import re
from collections import OrderedDict
from dataclasses import dataclass, field, replace
from hashlib import sha256
from uuid import uuid4

from . import changes, dom_view, overlay, subtree
from .controls import IS_PROTECTED_FIELD, interact_node
from .protocols import Attempt, Rejected, check_document

_LIMIT = 24000
_MAX_REF_NUMBERS = 4096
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
    node: int | str
    role: str
    name: str
    scope: tuple
    editor: bool
    click_state: tuple = field(compare=False)
    url: str | None = field(compare=False, repr=False)
    dismissal: tuple[int, str] | None = None


def _control(node, by_id):
    # Include the named group to distinguish e.g. two "Choose" buttons after
    # the site reuses their DOM nodes to display a different list of records.
    parent = by_id.get(node.get("parentId"))
    scope = []
    if "domContainer" in node:
        scope.extend((node["domContainer"], node.get("parentId")))
        parent = None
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


_FIELD_VALUE = """function() {
    if (!this.isConnected || this.ownerDocument !== document || (isProtectedField)(this)) return null;
    if (this instanceof HTMLSelectElement) return this.selectedOptions[0]?.label ?? null;
    if (this instanceof HTMLInputElement || this instanceof HTMLTextAreaElement)
        return this.value;
    return this.isContentEditable ? this.innerText : null;
}""".replace("isProtectedField", IS_PROTECTED_FIELD)


class _Fields:
    """Confirm normal field values on their exact backend nodes in the snapshot's document."""

    def __init__(self, tab, frame):
        self.send = tab.session.send
        self.frame = frame.get("id")
        self.world = None

    async def label(self, backend_id):
        if not self.frame:
            return ""
        try:
            if self.world is None:
                world = await self.send(
                    "Page.createIsolatedWorld", {"frameId": self.frame, "worldName": "computer-use-observation"}
                )
                self.world = world["executionContextId"]
            node = await self.send("DOM.resolveNode", {"backendNodeId": backend_id, "executionContextId": self.world})
            handle = {"objectId": node["object"]["objectId"]}
            try:
                result = await self.send(
                    "Runtime.callFunctionOn",
                    {**handle, "functionDeclaration": _FIELD_VALUE, "returnByValue": True},
                )
            finally:
                await self.send("Runtime.releaseObject", handle)
        except (KeyError, RuntimeError):
            # A detached or inaccessible field must never fall back to unclassified AX text.
            return ""
        value = result["result"].get("value")
        if not isinstance(value, str) or not value or "exceptionDetails" in result:
            return ""
        # Keep user text on one line and prevent it from forging reference/state tokens.
        text = json.dumps(value[:512], ensure_ascii=False).replace("[", r"\u005b").replace("]", r"\u005d")
        return f" [value={text}]" + (" [valueTruncated]" if len(value) > 512 else "")


class _RefNumbers:
    """Bounded document-local names. Evicted numbers are never assigned to another node."""

    def __init__(self):
        self._recent: OrderedDict[tuple[int | str, str], str] = OrderedDict()
        self._next = {"e": 1, "i": 1}

    def number(self, backend_id: int | str, role: str) -> str:
        key = (backend_id, role)
        if key in self._recent:
            self._recent.move_to_end(key)
            return self._recent[key]
        prefix = "i" if role == "image" else "e"
        ref = f"{prefix}{self._next[prefix]}"
        self._next[prefix] += 1
        self._recent[key] = ref
        if len(self._recent) > _MAX_REF_NUMBERS:
            self._recent.popitem(last=False)
        return ref


async def _project(nodes, regions, surfaces, last_canvas, cursor, fields, numbers):
    """Revalidate the consumed prefix and first unread row, allowing new items at the end."""
    by_id = {n["nodeId"]: n for n in nodes if "nodeId" in n}
    prefix = sha256()
    refs, lines = {}, []
    field_count = 0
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
        ref = numbers.number(backend_id, role) if numbered else None
        label = f"[{ref}] " if numbered else ""
        title = "  " * min(depth, 32) + label + role
        if editor:
            title += " [editable]"
        suffix = "".join(" " + state for state in states)
        # Only probe fields on the page we will return. Bound the CDP calls for large forms.
        field = editor or role in ("textbox", "searchbox", "combobox", "spinbutton")
        if field and backend_id and node.get("value", {}).get("value") not in (None, ""):
            if field_count >= 32:
                return "\n".join(lines), refs, _Cursor(index, prefix.digest())
            suffix += await fields.label(backend_id)
            field_count += 1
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
                "expression": changes.appearance_probe("getComputedStyle(document.documentElement).colorScheme"),
                "returnByValue": True,
            },
        )
        return changes.appearance_fields(result["result"].get("value")) or {}
    except (KeyError, RuntimeError, Rejected):
        return {}  # Missing CSS evidence does not establish a theme.


async def _read_ref(tab, ref):
    if ref.dismissal:
        return (ref, {}) if await overlay.valid(tab, ref.dismissal) else None
    if isinstance(ref.node, str):
        node = await dom_view.lookup(tab, ref.node)
        return (_control(node, {}), _properties(node)) if node else None
    partial = await tab.session.send("Accessibility.getPartialAXTree", {"backendNodeId": ref.node})
    nodes = partial["nodes"]
    node = next((n for n in nodes if n.get("backendDOMNodeId") == ref.node and not n.get("ignored")), None)
    if node is None:
        return None
    return _control(node, {n["nodeId"]: n for n in nodes}), _properties(node)


class AXRefs:
    """Numbers describe a node within its document. Only the latest snapshot authorizes use."""

    def __init__(self):
        self._snapshot = None
        self._cursor: _Cursor | None = None
        self._frame = None
        self.small_page = False
        self._dom = None
        self._rendered = None
        self._numbers = _RefNumbers()
        self.last_canvas_input: tuple[str, int] | None = None
        self._refs: dict[str, _Control] = {}
        self._regions: dict[str, tuple[_Control, str | None]] = {}

    @property
    def snapshot_id(self):
        return self._snapshot

    def scene_token(self, snapshot):
        if self._dom and snapshot == self._snapshot and not self._cursor:
            return self._dom.token
        return None

    def node_id(self, key):
        return self._refs[key].node

    async def _probe(self, tab, frame):
        cache = changes.tree_cache.take_surface(self)
        if not changes.enabled() or (getattr(tab, "grant", None) and not tab.observing):
            return None, None
        same = self._frame and all(frame.get(k) == self._frame.get(k) for k in ("id", "loaderId", "url"))
        if same and self.small_page:
            return None, None
        try:
            if cache and same:
                local = await subtree.refresh(tab, cache[0], cache[1])
                if local:
                    return local, cache[0]
            return None, await changes.arm(tab, frame)
        except changes.PROBE_ERRORS:
            return None, None

    async def focused_rows(self, tab, keys):
        lines, refs = [], {}
        for key in keys:
            ref = self._refs[key]
            observed = await _read_ref(tab, ref)
            if not observed:
                return None
            current, props = observed
            if current != ref or current.url != ref.url or current.editor:
                return None
            label = f"[{key}] {current.role}" + (" " + current.name if current.name else "")
            lines.append(label + "".join(" " + state for state in _states(props)))
            refs[key] = current
        return "\n".join(lines), refs

    def validate_focus(self, frame, keys, after):
        if not after or after != self._snapshot:
            raise Rejected("stale_ref")
        if not keys or any(k not in self._refs for k in keys):
            raise Rejected("stale_ref")
        if any(not frame.get(k) or frame[k] != self._frame.get(k) for k in ("id", "loaderId")):
            raise Rejected("document_changed")

    async def focus(self, tab, info, frame, keys, after, cached=None):
        """Only replace the first pass. Always read fresh evidence before publication."""
        self.validate_focus(frame, keys, after)
        if self.small_page or changes.tree_cache.forced_generation():
            return None
        try:
            fresh = await self.focused_rows(tab, keys)
            hit = cached is not None and cached == fresh
            view = fresh
            if not view or len(view[0]) > _LIMIT:
                return None
            if not hit and len(keys) > 1 and view != await self.focused_rows(tab, keys):
                return None
        except changes.PROBE_ERRORS:
            return None
        current = await tab.frame()
        if any(current.get(k) != frame[k] for k in ("id", "loaderId")):
            raise Rejected("document_changed")
        changes.tree_cache.take_surface(self)
        self._snapshot, self._cursor = uuid4().hex, None
        self._regions = {}
        text, self._refs = view
        return {
            **info, **({"prefetched": True} if hit else {}),
            "documentId": frame["loaderId"], "snapshotId": self._snapshot,
            "scope": "controls", "text": text, "truncated": False,
        }

    async def snapshot(self, tab, info: dict, *, cursor: str | None = None, after: str | None = None) -> dict:
        if info["targetId"] != tab.target_id:
            raise Rejected("target_changed")
        resume = self._cursor if cursor is not None else None
        if cursor is not None and (not resume or cursor != resume.token):
            raise Rejected("stale_cursor")
        frame = await tab.frame()
        same = self._frame and all(frame.get(k) == self._frame.get(k) for k in ("id", "loaderId"))
        if resume and not same:
            raise Rejected("document_changed")
        dom = None
        if not resume or self._dom:
            dom = await dom_view.snapshot(tab, frame, self._dom if same else None)
        local = watch = None
        if dom:
            nodes, appearance, baseline = dom
            surfaces = set()
            self.small_page = False
            changes.tree_cache.take_surface(self)
        else:
            local, watch = await self._probe(tab, frame)
        if local:
            appearance = await changes.confirm(tab, watch)
            if not appearance:
                local = watch = None
        if not dom and not local:
            nodes = (await tab.session.send("Accessibility.getFullAXTree"))["nodes"]
            self.small_page = len(nodes) < subtree.MIN_NODES
            surfaces = await _discover_canvases(tab, nodes)
            appearance = await changes.confirm(tab, watch) if watch else None
            if not appearance:
                watch = None
                appearance = await _appearance(tab, frame)
        compare = (
            after is not None and after == self._snapshot and not self._cursor and not self._regions
            and all(frame.get(k) and frame[k] == self._frame.get(k) for k in ("loaderId", "id"))
        )
        previous = self._refs if compare else None
        # Retire old numbers even if the list was rearranged and cannot be resumed.
        reused = self._rendered if dom and self._dom and self._dom.nodes is nodes and not resume else None
        self._rendered = None
        self._dom = baseline if dom else None
        self._snapshot = self._cursor = None
        self._refs, self._regions = {}, {}
        if self.last_canvas_input and self.last_canvas_input[0] != frame.get("loaderId"):
            self.last_canvas_input = None
        last = self.last_canvas_input[1] if self.last_canvas_input else None
        if local:
            nodes, surfaces = list(local.values()), set()
        if reused:
            text, self._refs, cursor = reused
            self._cursor = replace(cursor, token=uuid4().hex) if cursor else None
        else:
            # DOM deltas keep compact snapshot-local numbers and verify the
            # complete mapping before publishing a delta. AX uses stable IDs.
            numbers = self._numbers if same and not dom else _RefNumbers()
            text, self._refs, self._cursor = await _project(
                nodes, self._regions, surfaces, last, resume, _Fields(tab, frame), numbers
            )
            self._numbers = numbers
        current = await tab.frame()
        if any(frame.get(k) != current.get(k) for k in ("loaderId", "id")):
            raise Rejected("document_changed")
        if dom and not resume and not self._regions:
            self._rendered = (text, self._refs, self._cursor)
        # Pagination limits what is delivered, not the complete acquisition retained here.
        if watch and not any((self.small_page, self._regions, surfaces)):
            index = local or subtree.capture(nodes)
            if index:
                changes.tree_cache.retain_surface(self, watch.epoch, watch.expires, (watch, index))
        self._snapshot = uuid4().hex
        self._frame = frame
        # State may change. A renumbered, replaced or retargeted control requires a complete view.
        verified = (
            previous is not None and self._cursor is None and not self._regions and not resume
            and self._refs == previous and all(ref.url == previous[k].url for k, ref in self._refs.items())
        )
        return {
            **({"_verifiedBase": after} if verified else {}),
            **info,
            **appearance,
            "documentId": frame["loaderId"],
            "snapshotId": self._snapshot,
            "text": text,
            "truncated": self._cursor is not None,
            **({"nextCursor": self._cursor.token} if self._cursor else {}),
        }

    def links(self):
        return [(key, item.url) for key, item in self._refs.items() if item.role == "link" and item.url]

    async def canvas(self, tab, token, nodes=None):
        stored = self._regions.get(token)
        if not stored:
            raise Rejected("stale_ref")
        ref, parent = stored
        frame = await tab.frame()
        if any(frame.get(k) != self._frame.get(k) for k in ("loaderId", "id")):
            raise Rejected("stale_ref")
        if isinstance(ref.node, str):
            current = await dom_view.lookup(tab, ref.node)
            if not current or _control(current, {}) != ref:
                raise Rejected("stale_ref")
            return {**current, "backendDOMNodeId": await dom_view.backend_id(tab, ref.node)}
        if nodes is None:
            nodes = (await tab.session.send("Accessibility.getFullAXTree"))["nodes"]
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

        unnamed = not ref.name and ref.role in {"link", "button", "togglebutton"}
        if action["kind"] == "click" and unnamed and getattr(getattr(tab, "access", None), "interactive", False):
            raise Rejected("unnamed_link" if ref.role == "link" else "unnamed_button")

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
            observed = await _read_ref(tab, ref)
            if observed is None:
                raise Rejected("stale_ref")
            current, props = observed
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
            if action["kind"] in ("click", "type") and props.get("disabled"):
                raise Rejected("target_disabled")

        node_id = await dom_view.backend_id(tab, ref.node)
        if inspect:
            from .backends.cdp.photo import inspect_image

            return await inspect_image(tab, node_id, attempt, verify)
        try:
            return await interact_node(tab, action, attempt, node_id, verify=verify)
        except Rejected as error:
            if error.point and action["kind"] == "click" and attempt.dispatch == "notDispatched":
                error.obstruction = await self._obstruction(tab, error.point)
            raise

    async def _obstruction(self, tab, point):
        try:
            found = await overlay.find(tab, self._frame, point)
            if not found:
                return None
            frame = await tab.frame()
            if any(frame.get(k) != self._frame[k] for k in ("id", "loaderId")):
                return None
        except (*changes.PROBE_ERRORS, Rejected):
            return None
        node, binding = found
        key = self._numbers.number(node, "dismissal")
        # Cached projections must never inherit an out-of-band reference.
        self._refs = {**self._refs, key: _Control(node, "button", "关闭", (), False, (), None, binding)}
        return {"snapshotId": self._snapshot, "ref": key, "role": "button", "name": "关闭", "inferred": True}
