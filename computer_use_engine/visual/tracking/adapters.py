# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Convert one captured AX tree or one frame of OCR boxes into record-local candidates."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from math import ceil, floor, isfinite

from ...protocol.observation.model import NativeNode, NativeObservation
from ..model import VisualElement, VisualIndex
from .model import Box, Candidate


class AmbiguousRows(ValueError):
    """An observation cannot safely associate a fact with just one record."""


_LAYOUT_ROLES = ("group", "container")
_ACTION_ROLES = ("button", "link", "menu_item", "check_box", "radio_button", "switch")


def _get(item, name, default=None):
    return item.get(name, default) if isinstance(item, Mapping) else getattr(item, name, default)


def _check_capture(seen, **fields):
    for name, value in fields.items():
        if value is not None and value != "" and seen.setdefault(name, value) != value:
            raise ValueError(f"Mixed {name} in one observation")


def _box(rect):
    if rect is None or isinstance(rect, Box):
        return rect
    if _get(rect, "valid") is False:
        return None
    values = rect if isinstance(rect, (list, tuple)) else [_get(rect, k) for k in ("x", "y", "width", "height")]
    if any(type(v) not in (int, float) or not isfinite(v) for v in values):
        return None
    x, y, w, h = values
    if w <= 0 or h <= 0:
        return None
    return Box(floor(x), floor(y), ceil(x + w) - floor(x), ceil(y + h) - floor(y))


def _texts(*values):
    return tuple(dict.fromkeys(s.strip() for s in values if isinstance(s, str) and s.strip()))


def _flag(value):
    return value if isinstance(value, bool) else None


def _part(node, ref, capture, *, ocr=False):
    _check_capture(
        capture,
        frame_id=_get(node, "frame_id"),
        at_ms=_get(node, "at_ms"),
        mapping=_get(node, "mapping"),
        window=_get(node, "window"),
        generation=_get(node, "generation"),
    )
    role = _get(node, "role") or ("text" if ocr else "")
    text = _get(node, "text")
    extra = _get(node, "labels") or ()
    labels = _texts(
        _get(node, "name"),
        _get(node, "label"),
        text if isinstance(text, str) else _get(text, "content"),
        _get(_get(node, "control_value"), "value"),
        *((extra,) if isinstance(extra, str) else extra),
    )
    states = _get(node, "states") or node
    visible = _flag(_get(states, "visible"))
    if _get(states, "offscreen") is True or _get(states, "showing") is False:
        visible = False
    rect = _get(node, "box") or _get(node, "rect") or _get(node, "bounds")
    if rect is None:
        geometry = _get(node, "geometry") or {}
        rect = geometry.get("bounds") or geometry.get("frame")
    _check_capture(capture, space=_get(rect, "space"))
    return Candidate(
        key=_get(node, "key") or "",
        labels=labels,
        child=(role, labels[0]) if role and labels else None,
        box=_box(rect),
        status=_get(node, "status"),
        enabled=_flag(_get(states, "enabled")),
        visible=visible,
        ref=ref,
    )


def _alternative(candidate, requested):
    if not candidate or candidate[0] not in _ACTION_ROLES:
        return False
    return candidate[1] == requested[1] or candidate[0] == requested[0]


def _record(row, cells, child, statuses, pattern, *, ax=False):
    actions = [c for c in cells if child and c.child == child]
    if len(actions) > 1:
        raise AmbiguousRows("Multiple matching controls in one row")
    # An action label cannot establish the record's identity or status.
    facts = [
        c
        for c in cells
        if c.visible is not False and (not c.child or (c.child != child and c.child[0] not in _ACTION_ROLES))
    ]
    labels = _texts(*row.labels, *(s for c in facts for s in c.labels))
    keys = _texts(row.key, *(s for s in labels if pattern and pattern.fullmatch(s)))
    states = _texts(row.status, *(c.status for c in facts), *(s for s in labels if s in statuses))
    if len(keys) > 1 or len(states) > 1:
        raise AmbiguousRows("Conflicting record keys or statuses")
    control = actions[0] if actions else row
    if child and not actions:
        # Retain the record for identity checks but never substitute the row for a missing control.
        control = Candidate()
        if ax:
            conflicts = [c.child for c in cells if _alternative(c.child, child)]
            if len(conflicts) > 1:
                raise AmbiguousRows("Multiple alternative actions in one row")
            if conflicts:
                control = Candidate(child=conflicts[0])
    return Candidate(
        key=keys[0] if keys else "",
        labels=tuple(s for s in labels if s not in keys and s not in states),
        child=control.child if child else None,
        box=control.box,
        status=states[0] if states else None,
        enabled=False if row.enabled is False else control.enabled,
        visible=False if row.visible is False else control.visible,
        ref=control.ref,
    )


def _children(node):
    if _get(node, "children") is not None:
        return _get(node, "children")
    relations = _get(node, "relations") or {}
    # A table can expose the same cells through a column projection and
    # the row tree. Use an explicitly enumerated row collection if available.
    rows = relations.get("rows")
    ordered = _get(rows, "enumeration") == "enumerated" and _get(rows, "evidence") in ("reported", "verified")
    by_row = _get(node, "role") in ("table", "grid", "tree_grid") and ordered and _get(rows, "targets")
    for name in (("rows",) if by_row else ("children", "rows", "cells")):
        relation = relations.get(name)
        if relation is None:
            continue
        children = _get(relation, "targets", ())
        partial = _get(relation, "unavailable_positions") or _get(relation, "offset")
        provisional = children and _get(relation, "evidence") == "candidate"
        if partial or provisional or _get(relation, "total") not in (None, len(children)):
            raise ValueError("Incomplete AX membership; request a fresh tree")
        if children:
            return children
    return ()


def ax_candidates(
    tree: NativeObservation | NativeNode | Mapping | Iterable[NativeNode | Mapping],
    *,
    child: tuple[str, str] | None = None,
    statuses: Iterable[str] = (),
    key_pattern: str | None = None,
    row_roles: Iterable[str] = ("row", "list_item", "tree_item"),
    frame_id: str | None = None,
) -> tuple[Candidate, ...]:
    """Read a NativeObservation or nested host nodes (role, name, children, ref, box, states).

    A host can supply explicit key/labels/status on a row. For native trees use a
    full-match key_pattern such as r"D[0-9]+" on record text or row identifier.
    Pass the entire observation for nodes with child references. Node refs are
    local to this observation. All geometry stays in its source units.
    """
    capture = {}
    _check_capture(capture, frame_id=frame_id)
    if isinstance(tree, NativeObservation):
        _check_capture(capture, frame_id=tree.id)
        if any(
            issue.path == ("nodes",) and issue.state in ("partial", "stale", "timeout", "error")
            for issue in tree.issues
        ):
            raise ValueError("Incomplete AX node collection")
    nodes = _get(tree, "nodes", {})
    roots = _get(tree, "roots")
    if roots is None:
        roots = (tree,) if isinstance(tree, (Mapping, NativeNode)) else tree
    else:
        _check_capture(
            capture,
            frame_id=_get(tree, "frame_id"),
            at_ms=_get(tree, "at_ms"),
            mapping=_get(tree, "mapping"),
            window=_get(tree, "window"),
            generation=_get(tree, "generation"),
        )
    pattern = re.compile(key_pattern) if key_pattern else None
    statuses = set(statuses)
    rows = _ax_rows(nodes, roots, capture, set(row_roles), pattern)
    return tuple(_record(entry.row, entry.cells, child, statuses, pattern, ax=True) for entry in rows)


@dataclass
class _AxRow:
    role: str
    row: Candidate
    cells: list[Candidate] = field(default_factory=list)
    wrapped: bool = False


def _ax_rows(nodes, roots, capture, roles, pattern, *, for_click=False):
    rows, seen, wrappers = [], {}, []
    stack = [(item, None, False, False) for item in reversed(tuple(roots))]
    while stack:
        item, owner, hidden, disabled = stack.pop()
        link = isinstance(item, (str, int))
        node = nodes.get(item) if link else item
        if node is None:
            raise ValueError("AX child missing from this capture")
        identity = ("ref", item) if link else ("object", id(node))
        if identity in seen:
            if seen[identity] != owner:
                raise AmbiguousRows("AX node shared by multiple rows")
            continue
        seen[identity] = owner
        part = _part(node, item if link else _get(node, "ref"), capture)
        if hidden or disabled:
            part = replace(part, visible=False if hidden else part.visible, enabled=False if disabled else part.enabled)
        role = _get(node, "role")
        # A layout wrapper inside an explicit row belongs to that row.
        # A nested semantic row or a distinct host record remains independent.
        identifier = _get(node, "identifier")
        identified = pattern and identifier and pattern.fullmatch(identifier)
        layout = role in _LAYOUT_ROLES and not any((part.key, part.labels, identifier))
        inside_row = owner is not None and rows[owner].role in ("row", "tree_item", "list_item")
        if role in roles and not (layout and inside_row):
            if identified:
                part = replace(part, labels=(*part.labels, identifier))
            if layout and owner is not None:
                wrappers.append((owner, len(rows)))
            owner = len(rows)
            rows.append(_AxRow(role, part))
        elif owner is not None:
            if layout:
                rows[owner].wrapped = True
            rows[owner].cells.append(part)
        if for_click and role in _ACTION_ROLES:
            # Text drawn inside any action is not an independent record field.
            continue
        stack.extend(
            (entry, owner, part.visible is False, part.enabled is False) for entry in reversed(tuple(_children(node)))
        )
    # Some rows consist of a title and a separate, unnamed control bar.
    # Only take controls directly inside that bar. Never collect text or
    # buttons across independent rows or recursively flatten the whole list.
    for parent, index in wrappers:
        content = rows[index].cells
        if all(not c.labels or (c.child and c.child[0] == "button") for c in content):
            rows[parent].cells.extend(c for c in content if c.child)
    return rows


def _button_fields(cells, target):
    # A file name may itself be a link. Its caption can identify a different
    # button, but that link can never substitute for the requested action.
    for cell in cells:
        # Waiting by name does not bind any of the other buttons already
        # present before the requested one appears.
        if cell.child and cell.child[0] == "button" and cell.child != target.child:
            continue
        if cell.child and cell.child[0] == "link" and cell.child[1] != target.child[1]:
            yield replace(cell, child=None, ref=None)
        else:
            yield cell


def button_candidates(nodes, roots, target, row_roles, *, for_click):
    """Only evaluate control ambiguity on records containing the requested fields."""
    result = []
    labels = set(target.labels)
    for entry in _ax_rows(nodes, roots, {}, row_roles, None, for_click=True):
        row = entry.row
        fields = list(_button_fields(entry.cells, target))
        identity = _record(row, fields, None, (), None)
        if not labels.issubset(identity.labels):
            result.append(identity)
            continue
        record = _record(row, fields, target.child, (), None, ax=True)
        layout = entry.role in _LAYOUT_ROLES
        if for_click and record.enabled is True and any((layout, entry.wrapped)):
            _verify_alignment(fields, labels, record.box, required=layout)
        result.append(record)
    return tuple(result)


def _verify_alignment(cells, labels, button, *, required):
    # A flat AX group may describe an entire list with only one enabled button.
    # The group name alone cannot identify a record. Every requested field must
    # come from a visible cell sharing a horizontal band with the actual button.
    boxes = [button]
    found = set()
    for cell in cells:
        if cell.visible is False or (cell.child and cell.child[0] in _ACTION_ROLES):
            continue
        matched = labels.intersection(cell.labels)
        if matched:
            boxes.append(cell.box)
            found.update(matched)
    if required and (found != labels or not all(boxes)):
        raise AmbiguousRows("Cannot confirm the button and fields in a single row")
    # Explicit rows supply membership even without geometry. Reject conflicting
    # geometry when a nested layout puts a button in a different band.
    if not button:
        return
    boxes = [box for box in boxes if box]
    top = max(box.y for box in boxes)
    bottom = min(box.y + box.height for box in boxes)
    if (bottom - top) * 2 < min(box.height for box in boxes):
        raise AmbiguousRows("Button and fields do not share a row")


def _overlap(a, b):
    overlap = min(a.y + a.height, b.y + b.height) - max(a.y, b.y)
    return overlap * 2 >= min(a.height, b.height)


def _group_words(words):
    # Sweep all words, including rows whose key was not recognized. A tall word
    # touching both rows must not transfer an action onto the sole readable key.
    rows, active = [], []
    for word in sorted(words, key=lambda item: (item.box.y, item.box.x)):
        active = [r for r in active if any(c.box.y + c.box.height > word.box.y for c in r)]
        matches = [r for r in active if any(_overlap(c.box, word.box) for c in r)]
        if not matches:
            row = [word]
            rows.append(row)
            active.append(row)
        elif len(matches) > 1 or any(not _overlap(c.box, word.box) for c in matches[0]):
            raise AmbiguousRows("OCR word overlaps multiple rows")
        else:
            matches[0].append(word)
    return rows


def ocr_candidates(
    lines: VisualIndex | Iterable[VisualElement | Mapping],
    *,
    child: tuple[str, str] | None = None,
    statuses: Iterable[str] = (),
    key_pattern: str | None = None,
    anchors: Iterable[str] = (),
    frame_id: str | None = None,
) -> tuple[Candidate, ...]:
    """Group OCR words by vertical overlap with one key or explicit anchor per record.

    In a row, every pair of words must overlap by half the shorter height.
    Use child=("text", "Download") for ordinary OCR. Text alone never supplies
    a button role or an enabled flag. Host dictionaries use text and rect (xywh).
    Untagged boxes must all come from the same capture, as guaranteed by the caller.
    """
    capture = {}
    _check_capture(capture, frame_id=frame_id)
    if isinstance(lines, VisualIndex):
        if lines.truncated:
            raise ValueError("Truncated OCR cannot establish unique rows")
        _check_capture(capture, frame_id=lines.frame_id, source=lines.source)
        lines = lines.elements
    pattern = re.compile(key_pattern) if key_pattern else None
    anchors, statuses = set(anchors), set(statuses)
    words = []
    for line in lines:
        _check_capture(capture, source=_get(line, "source"))
        part = _part(line, _get(line, "ref"), capture, ocr=True)
        if not part.labels:
            continue
        if not part.box:
            raise ValueError("OCR words require a finite, positive rectangle")
        words.append(part)
    records = []
    for group in _group_words(words):
        markers = [w for w in group if w.labels[0] in anchors or (pattern and pattern.fullmatch(w.labels[0]))]
        if len(markers) > 1:
            raise AmbiguousRows("Multiple OCR anchors in one row")
        if (anchors or pattern) and not markers:
            continue
        row = replace(markers[0], labels=()) if markers else Candidate()
        records.append(_record(row, sorted(group, key=lambda c: c.box.x), child, statuses, pattern))
    return tuple(records)
