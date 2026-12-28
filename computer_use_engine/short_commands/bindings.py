# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Use the SDK's typed capture identities, independent of the rendered language and diff."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import datetime
from math import isfinite

from computer_use.client.computer import App
from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.application_reopen import has_working_window
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayTree
from computer_use.interaction.read.presentation.headers import InterfaceHeader
from computer_use.session.observation import observation_document, observation_presentation
from computer_use.session.observation_data import observation_data

from .protocol import Target


@dataclass(frozen=True)
class Scope:
    name: str
    app: App
    window: int | None = None
    app_id: int | None = field(default=None, compare=False)

    @property
    def label(self):
        return self.name if self.window is None else f"@w{self.window}"


def _parts(observation):
    presentation = observation_presentation(observation)
    document = presentation.document if presentation is not None else observation_document(observation)
    return getattr(document, "parts", ())


def element_binding(element):
    """Use the SDK's retained target identity, never a newly resolved element number."""
    # The short-command adapter needs the native binding to match a snapshot.
    # Keep that SDK-internal dependency here, off the public Target API.
    return element.target._binding  # pylint: disable=protected-access


def element_platform(element):
    """Select keyboard semantics from the bound session, not the host driving it."""
    controller = getattr(element, "_controller", None)
    return getattr(getattr(controller, "transport", None), "platform", None)


@dataclass
class ControlHints:
    """Native facts omitted by the compact renderer, scoped to published control IDs."""

    window_buttons: dict[int, str] = field(default_factory=dict)
    stepper_buttons: dict[int, str] = field(default_factory=dict)
    local_times: dict[int, str] = field(default_factory=dict)
    selector_labels: dict[int, tuple[int, str]] = field(default_factory=dict)
    same_row: dict[int, tuple[int, str]] = field(default_factory=dict)


def _local_time(snapshot, token, text):
    node = snapshot.capture.node_view(token, ("control_value", "states")) or {}
    value = (node.get("control_value") or {}).get("value")
    if (node.get("states") or {}).get("protected") or not isinstance(value, dict):
        return None
    # Preserve the source value and only translate an instant already shown in the tree.
    stamp = value.get("datetime")
    if not isinstance(stamp, str) or not stamp or stamp not in text:
        return None
    try:
        instant = datetime.fromisoformat(stamp)
        return instant.astimezone().isoformat(sep=" ") if instant.tzinfo is not None else None
    except (ValueError, OverflowError, OSError):
        return None


def _control_hint(hints, snapshot, token, ref, text, node):
    role, detail = node.get("role"), node.get("role_detail")
    if role == "button" and detail in ("close", "minimize", "zoom", "fullscreen"):
        hints.window_buttons[ref] = detail
        return
    if role not in ("button", "unknown") or snapshot.capture.backend != "macos":
        return
    node = snapshot.capture.node_view(token, ("supplements",)) or {}
    facts = {item["key"]: item["value"] for item in node.get("supplements") or ()}
    arrows = {"AXIncrementArrow": "increment", "AXDecrementArrow": "decrement"}
    if role == "button" and (direction := arrows.get(facts.get("provider.role_detail"))):
        hints.stepper_buttons[ref] = direction
    elif (
        role == "unknown"
        and facts.get("provider.role") == "AXDateTimeArea"
        and (local := _local_time(snapshot, token, text))
    ):
        hints.local_times[ref] = local


def _row_bounds(node):
    bounds = (node.get("geometry") or {}).get("bounds") or {}
    if not bounds.get("valid") or not bounds.get("space"):
        return None
    for key in ("x", "y", "width", "height"):
        number = bounds.get(key)
        if type(number) not in (float, int) or not isfinite(number):
            return None
    return bounds if bounds["width"] > 0 and bounds["height"] > 0 else None


def _row_items(capture, tokens, relation, edges, captions=None):
    fields = ("name", "geometry", "states", "relations")
    if relation == "labels":
        fields += ("control_value",)
    items = {}
    for token in tokens:
        node = capture.node_view(token, fields) or {}
        link = (node.get("relations") or {}).get(relation) or {}
        targets = link.get("targets") or ()
        for peer in targets:
            edges[token].add(peer)
            edges[peer].add(token)
        # A single sampled title can be just one member of a longer relation.
        if link.get("unavailable_positions") or (link.get("total") or 0) > len(targets):
            continue
        states = node.get("states") or {}
        if (
            states.get("offscreen")
            or states.get("protected")
            or any(states.get(k) is False for k in ("visible", "showing"))
        ):
            continue
        if relation == "labelled_by" and node.get("name"):
            continue
        if captions is not None:
            caption = short_label(node.get("name") or (node.get("control_value") or {}).get("value"))
            if not caption:
                continue
            captions[token] = caption
        items[token] = _row_bounds(node)
    return items


def _selector_hints(hints, capture, selectors, labels):
    """Only pair published IDs in one window. A provider edge always outranks geometry."""
    if not selectors or not labels or capture.scope_kind != "window":
        return
    edges = defaultdict(set)
    buttons = _row_items(capture, selectors, "labelled_by", edges)
    if not buttons:
        return
    captions = {}
    titles = _row_items(capture, labels, "labels", edges, captions)

    # Compare only labels whose vertical center lies inside this control.
    linked = set(edges)
    rows = sorted((b["y"] + b["height"] / 2, t) for t, b in titles.items() if b and t not in linked)
    centers = [y for y, _ in rows]
    for token, box in buttons.items():
        if not box or token in linked:
            continue
        center = box["y"] + box["height"] / 2
        start, end = bisect_left(centers, box["y"]), bisect_right(centers, box["y"] + box["height"])
        for y, label in rows[start:end]:
            left = titles[label]
            gap = box["x"] - left["x"] - left["width"]
            if box["space"] == left["space"] and abs(y - center) <= left["height"] / 2 and 0 <= gap <= box["height"]:
                edges[token].add(label)
                edges[label].add(token)
    for token in buttons:
        if len(edges[token]) != 1:
            continue
        label = next(iter(edges[token]))
        if label in titles and len(edges[label]) == 1:
            pairs = hints.selector_labels if token in linked else hints.same_row
            pairs[selectors[token]] = labels[label], captions[label]


def control_hints(observation, text):
    """Use only the delivered capture. Reading additional properties from the app can move focus."""
    hints = ControlHints()
    for part in _parts(observation):
        if not isinstance(part, DisplayTree):
            continue
        snapshot = getattr(part.prepared, "snapshot", None)
        if snapshot is None:
            continue
        selectors, labels = {}, {}
        for ref in part.prepared.refs:
            token = snapshot.refs.get(str(ref))
            if token is None:
                continue
            node = snapshot.capture.node_view(token, ("role", "role_detail")) or {}
            role = node.get("role")
            if role in {"popup_button", "menu_button", "combo_box"}:
                selectors[token] = int(ref)
            elif role == "static_text":
                labels[token] = int(ref)
            elif role in {"button", "unknown"}:
                _control_hint(hints, snapshot, token, int(ref), text, node)
        _selector_hints(hints, snapshot.capture, selectors, labels)
    return hints


def target_snapshot(observation, target, *, published=False):
    """Find this native binding in a fresh capture, independent of the rendered ID or label."""
    identity = target.session, target.instance, target.root_window, target.surface
    for part in _parts(observation):
        if not isinstance(part, DisplayTree):
            continue
        snapshot = getattr(part.prepared, "snapshot", None)
        if snapshot is None or snapshot.session != target.session or target.node not in snapshot.aliases:
            continue
        if published and snapshot.aliases[target.node] not in part.prepared.refs:
            continue
        if snapshot.surface is not None and target.surface is not None and snapshot.surface != target.surface:
            continue
        if not any(a != b for a, b in zip(identity, part.scope, strict=False) if a is not None and b is not None):
            return snapshot
    return None


def short_label(value):
    """Keep short, single-line labels intact. Never abbreviate one choice into another."""
    if isinstance(value, str) and 0 < len(value) <= 80 and len(value.splitlines()) == 1:
        return value.strip() or None
    return None


def _published_label(observation, element):
    """Read the bound control in the last delivered tree, never the post-action screen."""
    target = element_binding(element)
    snapshot = target_snapshot(observation, target, published=True)
    if snapshot is None:
        return None
    fields = ("role", "role_detail", "states", "name", "description", "control_value")
    node = snapshot.capture.node_view(target.node, fields) or {}
    role = node.get("role")
    states = node.get("states") or {}
    if states.get("protected") or "password" in (role, node.get("role_detail")):
        return None
    # An editor's contents, selection and help text are not its label. List rows
    # and static labels, on the other hand, can expose their caption as a value.
    candidates = [node.get("name")]
    if not states.get("editable") and role in ("static_text", "list_item", "menu_item", "option", "radio_button"):
        candidates.extend(((node.get("control_value") or {}).get("value"), node.get("description")))
    elif role in ("button", "check_box", "link", "tab"):
        candidates.append(node.get("description"))
    for candidate in candidates:
        if (label := short_label(candidate)) and label in observation.text:
            return label
    return None


def desktop_app_row(part):
    """Use typed arguments of the desktop directory, never digits in its rendered names."""
    if isinstance(part, DisplayText) and part.kind == "template" and len(part.values) == 4:
        pattern, ref, name, _ = part.values
        if "computer.app({0})" in pattern and isinstance(ref, int):
            return ref, name
    return None


def tree_windows(observation):
    """Return one delivered app's window addresses, never parent links, supplements or body mentions."""
    header = None
    headings = set()
    for part in _parts(observation):
        if not isinstance(part, DisplayText):
            continue
        if part.kind == "interface_header":
            if header is not None or not isinstance(part.values[0], InterfaceHeader):
                return None, ()
            header = part.values[0]
        elif part.kind == "member_heading":
            member = part.values[0]
            headings.add((member.ref, member.native_window))
    if header is None or header.directory.get("strictWindow"):
        return None, ()
    counts = Counter(item.ref for item in header.windows)
    # A single expanded window is identified inline. Multiple bodies have separate headings.
    single = len(header.scoped) == 1
    members = []
    for item in header.windows:
        if item.content_kind != "window" or item.content_host is not None or counts[item.ref] != 1:
            continue
        if not item.in_scope and (item.expanded or item.source_target is not None):
            continue
        if item.expanded and not single and (item.ref, item.native_window) not in headings:
            continue
        members.append(item)
    return header, members


class PublishedNumbers:
    """The current unqualified address space and the app names attached to explicit IDs."""

    def __init__(self):
        self.apps = {}
        self.controls = set()
        self.kind = None
        self.ids = set()
        self._view = None

    def directory(self, apps):
        self._view = None
        self.apps.update(apps)
        self.kind, self.ids = "app", set(apps)

    def windows(self, refs):
        self._view = None
        self.kind, self.ids = "window", set(refs)

    def tree(self, observation, owner=None):
        controls = set()
        for part in _parts(observation):
            if isinstance(part, DisplayTree):
                controls.update(map(int, part.prepared.refs))
        self.controls = controls
        # A subtree has no window catalogue. An explicit app handle can be
        # delivered even when the app currently has no eligible windows.
        header, members = tree_windows(observation) if owner is not None else (None, ())
        if header is not None and header.application_ref is not None:
            app = header.application_ref
            if owner.app_id not in (None, app) or isinstance(owner.name, int) and owner.name != app:
                members = ()
            else:
                self.apps[app] = header.application
        unexpanded = {item.ref for item in members if item.in_scope and not item.expanded}
        self.kind, self.ids = "ref", controls | unexpanded if unexpanded else controls
        self._view = observation if self.controls else None

    def label(self, element):
        if self._view is None:
            return None
        try:
            return _published_label(self._view, element)
        except (ComputerUseError, RuntimeError, ValueError):
            # A missing caption must not veto an otherwise executable action.
            return None

    def desktop(self, observation, windows):
        self.controls = set()
        for part in _parts(observation):
            if isinstance(part, DisplayText) and part.kind == "desktop" and len(part.values) == 3:
                desktop, apps, _ = part.values
                for item in (desktop["frontmost"], *desktop["windows"]):
                    if item and item.get("selector") in apps:
                        self.apps[apps[item["selector"]]] = item.get("app") or item.get("name")
                self.windows(windows)
                return
        self.directory(dict(row for part in _parts(observation) if (row := desktop_app_row(part))))

    def app_name(self, ref):
        if ref not in self.apps:
            raise local_failure(f"Unknown application @{ref}. Use apps first.", "stale_target")
        return self.apps[ref]

    def check_control(self, ref):
        if self.kind in ("app", "window") and ref not in self.controls:
            prefix = "@" if self.kind == "app" else "@w"
            hint = f"Use open{prefix}{ref} or open {ref}." if ref in self.ids else "Read the controls first."
            raise local_failure(f"[{ref}] denotes a control. {hint}", "stale_target", "catalogue")

    def _target_kind(self, ref):
        if ref not in self.ids:
            return None
        return "window" if self.kind == "ref" and ref not in self.controls else self.kind

    def discard_window(self, ref):
        """A closed window cannot fall back to the current app. Preserve other number spaces."""
        if self._target_kind(ref) == "window":
            self.ids.discard(ref)

    def resolve(self, command):
        ref = command.target.value
        kind = self._target_kind(ref)
        if kind is None:
            source = "catalogue" if self.kind in ("app", "window") else "request"
            raise local_failure(f"Number {ref} was not in the latest view. Use a displayed ID.", "stale_target", source)
        target = Target(kind, ref)
        if kind != "ref":
            if command.op not in ("open", "read") or command.save is not None or command.scope is not None:
                raise local_failure(
                    f"This operation needs a control. Use open {ref} first.", "unsupported_operation", "catalogue"
                )
            if command.op == "read":
                return replace(command, scope=target, target=None)
        return replace(command, target=target)


def capture_scopes(observation, owner, computer, windows):
    """Remember the actual app for each published window and the desktop foreground, when known."""
    foreground = None
    for part in _parts(observation):
        if not isinstance(part, DisplayText):
            continue
        if part.kind == "interface_header" and owner is not None:
            for item in part.values[0].windows:
                windows[item.ref] = Scope(owner.name, owner.app, item.ref, owner.app_id)
        elif part.kind == "desktop" and len(part.values) == 3:
            desktop, apps, refs = part.values
            front = desktop["frontmost"]
            if front and front.get("selector") in apps:
                foreground = Scope(front["name"], computer.app(apps[front["selector"]]))
            if windows is None:
                return foreground
            for index, item in enumerate(desktop["windows"]):
                ref = refs.get(str(index))
                app = apps.get(item.get("selector"))
                if ref is not None and app is not None:
                    windows[ref] = Scope(item["app"], computer.app(app), ref, app)
    return foreground


def focused_element(scope, observation):
    """Resolve once, for operations that require a concrete receiver across multiple SDK calls."""
    refs = set()
    for part in getattr(observation_document(observation), "parts", ()):
        if isinstance(part, DisplayTree):
            snapshot = part.prepared.snapshot
            token = snapshot.capture.focused_element
            ref = snapshot.aliases.get(token)
            state = snapshot.capture.control_states(token) if token is not None else None
            if ref is not None and state and state.get("focused") is not False:
                refs.add(int(ref))
    if len(refs) != 1:
        raise local_failure('Cannot identify one focused control. Specify [ref] or ["name"].', "input_unavailable")
    return scope.app.element(refs.pop(), window=scope.window)


def windowless(observation):
    """Menu-only reads retain the native window directory without an interface header."""
    directory = (observation_data(observation) or {}).get("directory")
    if directory is None:
        for part in getattr(observation_document(observation), "parts", ()):
            if isinstance(part, DisplayText) and part.kind == "interface_header":
                directory = part.values[0].directory
                break
    return (
        directory is not None and directory.get("rootDiscoveryComplete") is True and not has_working_window(directory)
    )
