# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Resolve a labelled option within the original control's current accessible list."""

from dataclasses import replace

from computer_use.diagnostics import local_failure
from computer_use.interaction.read.views.presentations import CONTENTS, OPENERS

from .bindings import element_binding, target_snapshot

_FIELDS = ("name", "description", "role", "control_value", "relations", "states", "geometry")
_ITEMS = {"menu_item", "list_item", "option", "row", "cell", "radio_button", "static_text", "text", "button"}


def _state(node, key):
    return (node.get("states") or {}).get(key)


def _visible(node):
    return _state(node, "visible") is not False and _state(node, "showing") is not False


def _related(node, kind="children"):
    return ((node.get("relations") or {}).get(kind) or {}).get("targets") or ()


def _labels(node):
    values = node.get("name"), node.get("description"), (node.get("control_value") or {}).get("value")
    return tuple(dict.fromkeys(v.strip() for v in values if isinstance(v, str) and v.strip()))


def _bounds(node):
    bounds = (node.get("geometry") or {}).get("bounds") or {}
    if bounds.get("valid") is False:
        return None
    x, y, w, h = (bounds.get(key) for key in ("x", "y", "width", "height"))
    if None in (x, y, w, h) or w <= 0 or h <= 0:
        return None
    return x, y, w, h


def _adjacent(field, button):
    """Both controls must share a row, with the opener right beside the displayed value."""
    a, b = _bounds(field), _bounds(button)
    if not a or not b:
        return False
    if button.get("role") not in OPENERS | {"button"} or not _visible(button):
        return False
    x, y, width, height = a
    left, top, w, h = b
    return y <= top + h / 2 <= y + height and min(abs(x + width - left), abs(left + w - x)) <= height


def _aligned(field, button, menu):
    """A detached popup should span this control and open immediately above or below it."""
    bounds = _bounds(menu)
    if not bounds:
        return False
    x, y, w, h = _bounds(field)
    bx, _, bw, _ = _bounds(button)
    left, top, width, height = bounds
    gap = max(top - y - h, y - top - height)
    return -h / 2 <= gap <= h and abs(left - min(x, bx)) <= h and abs(left + width - max(x + w, bx + bw)) <= h


class OptionList:
    """Facts from one private read, never a window-wide search by option text."""

    def __init__(self, observation, element, previous_click):
        # The receiver may have been addressed by name or [] and need not retain its old alias.
        self.target = element_binding(element)
        self.snapshot = target_snapshot(observation, self.target)
        if self.snapshot is None:
            raise local_failure("The requested control is missing from the current tree.", "stale_target")
        control = self._node(self.target.node)
        role = control.get("role")
        # A menu button can expose its list immediately while still ignoring the
        # next press. Count from the opener dispatch, never from a later read.
        self.settle_ms = 620 if role == "menu_button" else 250
        self.pending = previous_click is not None and previous_click.matches_binding(self.target)
        roots = [self.target.node] if role in CONTENTS else self._lists(control)
        disabled_field = role == "text_field" and _state(control, "enabled") is False
        if not roots and disabled_field and previous_click is not None:
            roots = self._adjacent_lists(control, previous_click)
        if len(roots) > 1:
            raise local_failure(
                "Several lists are associated with this control. Select a list by ID.", "ambiguous_target"
            )
        self._root = roots[0] if roots else None
        self._control_labels = _labels(control)
        self.can_open = (
            not roots
            and not self.pending
            and role in OPENERS
            and _visible(control)
            and _state(control, "enabled") is not False
            and _state(control, "expanded") in (None, "collapsed")
        )
        self.current = None
        if self.can_open and (role == "popup_button" or _state(control, "editable") is False):
            self.current = (control.get("control_value") or {}).get("value")
        self.items = list(self._items(roots))
        if not self.items and not self.can_open and not self.pending:
            raise local_failure("No visible options are associated with this control.", "observation_incomplete")

    def _node(self, token):
        return self.snapshot.capture.node_view(token, _FIELDS) or {}

    def _lists(self, control):
        candidates = dict.fromkeys(
            token for kind in ("children", "owns", "linked") for token in _related(control, kind)
        )
        return [token for token in candidates if (node := self._node(token)).get("role") in CONTENTS and _visible(node)]

    def _adjacent_lists(self, field, clicked):
        opener = element_binding(clicked)
        if replace(self.target, node=opener.node) != opener:
            return []
        button = self._node(opener.node)
        if not _adjacent(field, button):
            return []
        self.pending = True
        if roots := self._lists(button):
            return roots
        # Some providers publish the disabled value, button and popup as unrelated siblings.
        roots = []
        for token in self.snapshot.source_tokens:
            node = self.snapshot.capture.node_view(token, ("role", "geometry", "states")) or {}
            if node.get("role") in CONTENTS and _visible(node) and _aligned(field, button, node):
                roots.append(token)
        return roots

    def _items(self, roots):
        pending, seen = list(roots), set()
        while pending:
            token = pending.pop()
            if token in seen:
                continue
            seen.add(token)
            node = self._node(token)
            if not _visible(node):
                continue
            role = node.get("role")
            if role in _ITEMS and (labels := _labels(node)):
                yield token, node, labels
            elif role in CONTENTS | {"group", "scroll_area", "row", "cell", "list_item", "menu_item"}:
                pending.extend(reversed(_related(node)))

    def resolve(self, scope, label):
        matches = [(token, node) for token, node, labels in self.items if label.strip() in labels]
        if not matches:
            options = ", ".join(repr(labels[0]) for _, _, labels in self.items[:16])
            detail = f"Visible options: {options}." if options else "No visible options yet."
            raise local_failure(f"No exact match for {label!r}. {detail}", "element_not_found")
        if len(matches) != 1:
            raise local_failure(f"Several options match {label!r}. Select one by ID.", "ambiguous_target")
        token, node = matches[0]
        if _state(node, "selected") is True:
            return None, token
        if _state(node, "enabled") is False:
            raise local_failure(f"Option {label!r} is disabled.", "input_unavailable")
        ref = self.snapshot.aliases.get(token)
        if ref is None:
            raise local_failure(f"Option {label!r} has no current control ID.", "observation_incomplete")
        option = scope.app.element(int(ref), window=scope.window)
        if not option.matches_binding(replace(self.target, node=token)):
            raise local_failure(f"Option {label!r} changed before selection.", "stale_target")
        return option, token

    def unchanged(self, observation, token):
        """Stop polling on a new value, selection or dismissal. None of these promotes the receipt."""
        current = target_snapshot(observation, self.target)
        if current is None or self._root not in current.aliases or token not in current.aliases:
            return False
        control = current.capture.node_view(self.target.node, _FIELDS) or {}
        root = current.capture.node_view(self._root, ("states",)) or {}
        option = current.capture.node_view(token, ("states",)) or {}
        return (
            _labels(control) == self._control_labels
            and _state(control, "expanded") != "collapsed"
            and _visible(root)
            and _visible(option)
            and _state(option, "selected") is not True
        )
