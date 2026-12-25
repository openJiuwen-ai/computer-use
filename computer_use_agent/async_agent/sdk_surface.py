"""Desktop chat observation via the public computer_use API only.

The SDK renders its tree and the geometry of that *same* capture separately.
Never look an element up in a later live tree to resolve an action.
"""

from __future__ import annotations

import json
import math
import re
import threading
import time
from dataclasses import dataclass
from functools import cached_property

from .common import pack
from .sdk import (
    ScopeError,
    Target,
    View,
    foreground_connection,
)

_FOREGROUND = re.compile(r'^Foreground: ("(?:[^"\\]|\\.)*"); computer\.app\((\d+)\)$', re.MULTILINE)
_FIELD = re.compile(r'^\t"([\w.]+)": (.+)$', re.MULTILINE)
_WINDOW_HEADER = re.compile(r"^(?:Window|[\w -]+ source) ([0-9]+):.*; window=\1(?: |$)", re.MULTILINE)
_METADATA = "Captured interface metadata: "
_ROLES = {
    "static_text": "StaticText",
    "text_input": "TextField",
    "text_field": "TextField",
    "text_area": "TextArea",
    "check_box": "CheckBox",
    "checkbox": "CheckBox",
    "popup_button": "PopUpButton",
    "toolbar": "ToolBar",
    "combobox": "ComboBox",
    "web_area": "WebArea",
}


def _details(observation, element=None):
    """Page retained data only. No additional system read or live element lookup."""
    page = observation.read_details(element=element, length=4096)
    parts = [page.text]
    marker = "\n" if element is None else '\n\t"supplements['
    while page.next:
        if element is None:
            if marker in "".join(parts).partition(_METADATA)[2] or _METADATA not in parts[0]:
                break
        elif any(s in parts[-1] for s in (marker, "\nNative read issues", "\nNative relations")):
            break
        page = observation.read_details(cursor=page.next, length=16384)
        parts.append(page.text)
    return "".join(parts)


def metadata(observation):
    line = _details(observation).partition(_METADATA)[2].partition("\n")[0]
    if not line:
        raise ScopeError("The SDK did not return a window directory for this observation")
    return json.loads(line)


def _element(observation, ref):
    doc = _details(observation, ref)
    source = doc.partition("\nSource: ")[2].partition("\n")[0]
    if not source:
        return {}
    scope = json.loads(source).get("scope", [])
    fields = {"window": scope[2] if len(scope) >= 3 else None}
    for key, raw in _FIELD.findall(doc):
        try:
            fields[key] = json.loads(raw)
        except json.JSONDecodeError:
            # The last page may end inside an unrelated field.
            continue
    return fields


def _bounds(fields):
    box = fields.get("geometry.bounds") or {}
    if box.get("space") != "macos:screen" or box.get("valid") is False:
        return None
    values = [box.get(k) for k in ("x", "y", "width", "height")]
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
        return None
    x, y, w, h = map(round, values)
    return [x, y, w, h] if w > 0 and h > 0 else None


@dataclass(frozen=True, kw_only=True)
class SDKView(View):
    """The SDK text is the observation. Only pointer resolution uses retained details."""

    capture: object
    refs: tuple[int, ...]
    window_refs: tuple[int, ...] = ()
    timing_ms: dict | None = None
    visual_targets: tuple = ()

    def by_ref(self, ref):
        try:
            fields = _element(self.capture, ref)
        except Exception as exc:
            raise ValueError(f"SDK element {ref}: {exc}") from exc
        rect = _bounds(fields)
        if not rect:
            raise ValueError(f"SDK element {ref} has no screen bounds in this observation")
        role = fields.get("role", "unknown")
        names = (fields.get(k) for k in ("name", "description", "control_value.value"))
        return Target(
            ref,
            _ROLES.get(role, role.title().replace("_", "")),
            tuple(dict.fromkeys(str(v) for v in names if v is not None and v != "")),
            tuple(rect),
            fields.get("states.enabled") is not False,
            bool(fields.get("states.focused")),
            bool(fields.get("states.selected")),
            (),
        )

    @cached_property
    def labelled(self):
        # Only a label lookup needs a scan. Numeric clicks use the SDK index directly.
        items = []
        for ref in self.refs:
            try:
                items.append(self.by_ref(ref))
            except ValueError:
                continue
        return items

    def by_label(self, label):
        if re.fullmatch(r"ref\s*:\s*\d+", label, re.IGNORECASE):
            return []
        matches = [t for t in self.labelled if label in t.label]
        if not matches and label.strip().isdecimal():
            # A quoted number denotes text. Falling back to that index would
            # silently change which element the model addressed.
            raise ValueError(f"no located SDK element with exact label {label!r}")
        return matches


def sdk_view(observation, meta, start, *, timing=None):
    """Record the entire tree, including whitespace, even when geometry is missing."""
    windows = meta.get("windows", [])
    current = next((w for w in windows if w.get("current")), None)
    current = current or (windows[0] if len(windows) == 1 else {})
    text = observation.text
    # This index is for optional label addressing only. It never selects text
    # for the model or assigns new element numbers.
    refs = tuple(
        dict.fromkeys(
            int(n)
            for n in re.findall(
                r"(?:^[ \t]*| \| )(?:[^\W\d_][\w -]*: )?(\d+) (?=\S)",
                text,
                re.MULTILINE,
            )
        )
    )
    window = ()
    for ref in refs:
        try:
            fields = _element(observation, ref)
        except Exception:  # noqa: BLE001 - retained details may be unavailable
            fields = {}
        if fields.get("role") not in ("window", "dialog"):
            continue
        native = current.get("native_window")
        if native is not None and fields.get("window") != native:
            continue
        if box := _bounds(fields):
            window = (*box, (meta.get("application_ref"), current.get("ref")))
        break
    data = {
        "app": meta.get("application", ""),
        "title": current.get("title", ""),
        "tree": text,
    }
    published = {int(n) for n in _WINDOW_HEADER.findall(text)}
    encoded = pack(data)
    us = (time.perf_counter_ns() - start) // 1000
    return SDKView(
        encoded,
        {},
        window,
        us / 1000,
        us,
        len(refs),
        True,
        capture=observation,
        refs=refs,
        window_refs=tuple(w["ref"] for w in windows if w.get("ref") in published),
        timing_ms=timing,
    )


class SDKReader:
    """Use foreground AX for the selected window or the current desktop app."""

    bound_image = False
    prefer_diff = False
    window_lookup = False

    def __init__(self, scope, owner, title):
        self.scope, self.owner, self.title = scope, owner, title
        # Foreground App.read can activate a target. Desktop reads resolve
        # the foreground app on each sample, including after a switch.
        self.computer = foreground_connection()
        self.lock = threading.RLock()
        self.bound = None
        self.front = None
        # Count SDK requests at entry, including a preview or an unfinished
        # read at teardown. read_details accesses the retained capture only.
        self.reads = {"tree": 0, "image": 0}
        self.box = None
        self.in_selection = False
        self.input_binding = None
        self.selection = None

    def _choose(self, computer=None):
        choices = (computer or self.computer).list_windows(app_name=self.owner).windows
        found = [w for w in choices if w.title == self.title]
        if len(found) != 1:
            raise ScopeError(f"Expected one exact window, found {len(found)}")
        return found[0]

    def bind_inputs(self, computer):
        # Window refs are local to one SDK connection. Select the same unique
        # title once on the input worker, then use that ref even after renames.
        self.input_binding = (computer, self._choose(computer))

    def start(self):
        if self.owner and self.title:
            window = self._choose()
            if self.scope == "window":
                self.bound = window
            self.computer.show_window(window=window.window_ref)
            self.front = (self.owner, window.app_id)

    def _find_front_window(self):
        """Resolve the public SDK app ID without capturing the entire display."""
        from computer_use import ComputerUseError

        try:
            apps = self.computer.list_apps()
        except ComputerUseError:
            return None
        for app in apps:
            if not app.is_running or not app.visible_window_count:
                continue
            try:
                windows = self.computer.list_windows(app_name=app.display_name).windows
            except ComputerUseError:
                # Ambiguous aliases and apps that exited need not stop lookup.
                continue
            if any(w.app_is_foreground and w.app_id == app.id for w in windows):
                return app.display_name, app.id
        return None

    def _foreground(self):
        if self.front:
            from computer_use import ComputerUseError

            name, ref = self.front
            try:
                windows = self.computer.list_windows(app_name=name).windows
            except ComputerUseError:
                # The previous foreground app may already have exited.
                windows = ()
            if any(w.app_id == ref and w.app_is_foreground for w in windows):
                return self.front
        if self.window_lookup:
            found = self._find_front_window()
            if found:
                self.front = found
                return found
        # Tree-only desktop reads list apps, without identifying foreground.
        # Keep the catalogue and pixels local. Only the foreground selector is used.
        self.reads["image"] += 1
        caption = self.computer.read(view="image", visual="never").text
        found = _FOREGROUND.search(caption)
        if not found:
            raise ScopeError("SDK did not report a foreground application")
        self.front = (json.loads(found[1]), int(found[2]))
        return self.front

    def _observe(self, timing=None):
        start = time.perf_counter_ns()
        if self.scope == "window":
            if self.bound is None:
                self.bound = self._choose()
            app_id, ref = self.bound.app_id, self.bound.window_ref
        else:
            _, app_id = self._foreground()
            ref = None
        app = self.computer.app(app_id)
        self.reads["tree"] += 1
        before = time.perf_counter_ns()
        obs = app.read(window=ref, view="tree", full=not self.prefer_diff, visual="never")
        if timing is not None:
            timing.update(
                locate=round((before - start) / 1e6, 3),
                appRead=round((time.perf_counter_ns() - before) / 1e6, 3),
            )
        return obs, ref

    def read(self):
        start = time.perf_counter_ns()
        with self.lock:
            timing = {}
            obs, _ = self._observe(timing)
            before = time.perf_counter_ns()
            try:
                meta = metadata(obs)
            except (ScopeError, ValueError, LookupError):
                meta = {}
            parsed = time.perf_counter_ns()
            view = sdk_view(obs, meta, start, timing=timing)
            timing.update(
                metadata=round((parsed - before) / 1e6, 3),
                index=round((time.perf_counter_ns() - parsed) / 1e6, 3),
            )
            self.box = view.window[:4]
            self.in_selection = meta.get("input_state") == "member"
            self.selection = (self.box, self.in_selection)
            return view

    def selected(self, point=None):
        if self.input_binding:
            # Read one complete published selection. Never take the full tree
            # lock on the input worker. Still check foreground on each input.
            return self._selected(point, *self.input_binding, self.selection)
        with self.lock:
            return self._selected(point, self.computer, self.bound, (self.box, self.in_selection))

    def _selected(self, point, computer, bound, selection):
        if not bound or not selection or not selection[1]:
            return False
        if not selection[0] and (point is not None or not self.bound_image):
            return False
        if point is not None:
            x, y, w, h = selection[0]
            if not (x <= point[0] < x + w and y <= point[1] < y + h):
                return False
        windows = computer.list_windows(app_name=self.owner).windows
        return any(
            w.window_ref == bound.window_ref and w.app_id == bound.app_id and w.app_is_foreground for w in windows
        )

    def focus(self):
        with self.lock:
            if not self.bound:
                self.bound = self._choose()
            return self.computer.show_window(window=self.bound.window_ref)

    def close(self):
        self.computer.close()
