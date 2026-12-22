# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Convert one captured AX tree or one frame of OCR boxes into record-local candidates."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import replace
from math import ceil, floor, isfinite

from ...protocol.observation.model import NativeNode, NativeObservation
from ..model import VisualElement, VisualIndex
from .model import Box, Candidate


class AmbiguousRows(ValueError):
    """An observation cannot safely associate a fact with just one record."""


_ACTION_ROLES = ("button", "link", "menu_item", "check_box", "radio_button", "switch")


def _get(item, name, default=None):
    return item.get(name, default) if isinstance(item, Mapping) else getattr(item, name, default)


def _check_capture(seen, **fields):
    for field, value in fields.items():
        if value is not None and value != "" and seen.setdefault(field, value) != value:
            raise ValueError(f"Mixed {field} in one observation")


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
            conflicts = [
                c.child
                for c in cells
                if c.child and (c.child[1] == child[1] or c.child[0] == child[0] and child[0] in _ACTION_ROLES)
            ]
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
    for name in ("children", "rows", "cells"):
        relation = relations.get(name)
        if relation is None:
            continue
        children = _get(relation, "targets", ())
        if (
            _get(relation, "unavailable_positions")
            or _get(relation, "offset")
            or _get(relation, "total") not in (None, len(children))
            or (children and _get(relation, "evidence") == "candidate")
        ):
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
    return tuple(_record(row, cells, child, statuses, pattern, ax=True) for _, (row, *cells) in rows)


def _ax_rows(nodes, roots, capture, roles, pattern, *, for_click=False):
    rows, seen = [], {}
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
        if role in roles:
            identifier = _get(node, "identifier")
            if pattern and identifier and pattern.fullmatch(identifier):
                part = replace(part, labels=(*part.labels, identifier))
            owner = len(rows)
            rows.append((role, [part]))
        elif owner is not None:
            rows[owner][1].append(part)
        if for_click and role in _ACTION_ROLES:
            # Text drawn inside any action is not an independent record field.
            continue
        stack.extend(
            (entry, owner, part.visible is False, part.enabled is False) for entry in reversed(tuple(_children(node)))
        )
    return rows


def click_candidates(nodes, roots, target, row_roles):
    """Require stronger row evidence for input than for observational tracking."""
    result = []
    labels = set(target.labels)
    for role, (row, *cells) in _ax_rows(nodes, roots, {}, row_roles, None, for_click=True):
        record = _record(row, cells, target.child, (), None, ax=True)
        selected = labels.issubset(record.labels) and record.child == target.child
        if role in ("group", "container") and selected and record.enabled is True:
            _verify_alignment(cells, labels, record.box)
        result.append(record)
    return tuple(result)


def _verify_alignment(cells, labels, button):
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
    if found != labels or not all(boxes):
        raise AmbiguousRows("Cannot confirm the button and fields in a single row")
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
