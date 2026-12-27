# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Use the SDK's typed capture identities, independent of the rendered language and diff."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from computer_use.client.computer import App
from computer_use.diagnostics import local_failure
from computer_use.errors import ComputerUseError
from computer_use.interaction.application_reopen import has_working_window
from computer_use.interaction.read.presentation.content import DisplayText
from computer_use.interaction.read.presentation.document import DisplayTree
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


def window_button_roles(observation):
    """Recover window chrome subroles omitted by the compact renderer for published buttons."""
    roles = {}
    for part in _parts(observation):
        if not isinstance(part, DisplayTree):
            continue
        snapshot = getattr(part.prepared, "snapshot", None)
        if snapshot is None:
            continue
        for ref in part.prepared.refs:
            token = snapshot.refs.get(str(ref))
            if token is None:
                continue
            node = snapshot.capture.node_view(token, ("role", "role_detail")) or {}
            detail = node.get("role_detail")
            if node.get("role") == "button" and detail in ("close", "minimize", "zoom", "fullscreen"):
                roles[int(ref)] = detail
    return roles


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

    def tree(self, observation):
        controls = set()
        for part in _parts(observation):
            if isinstance(part, DisplayTree):
                controls.update(map(int, part.prepared.refs))
        self.controls = controls
        self.kind, self.ids = "ref", self.controls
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

    def resolve(self, command):
        ref = command.target.value
        if ref not in self.ids:
            source = "catalogue" if self.kind in ("app", "window") else "request"
            raise local_failure(f"Number {ref} was not in the latest view. Use a displayed ID.", "stale_target", source)
        target = Target(self.kind, ref)
        if self.kind != "ref":
            if command.op not in ("open", "read") or command.save is not None:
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
