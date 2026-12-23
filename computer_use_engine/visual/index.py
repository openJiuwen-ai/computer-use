# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Build frame-scoped visual references from captured OCR evidence."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from itertools import chain
from typing import Any

from computer_use.protocol.captures import MAX_VISUAL_LINES, MAX_VISUAL_UTF16, capture_metadata
from computer_use.protocol.png import png_size

from .model import VisualElement, VisualIndex

DEFAULT_MAX_LINES = MAX_VISUAL_LINES


def visual_frame_id(png) -> str:
    """Return the capture identity that owns this exact image, or an empty string."""
    metadata = capture_metadata(png)
    return str(metadata["id"]) if metadata is not None else ""


def build_visual_index(
    png,
    *,
    frame_id: str | None = None,
    tree_text: str = "",
    document=None,
    metadata: Mapping[str, Any] | None = None,
    max_lines: int = DEFAULT_MAX_LINES,
    overflow: tuple = (),
) -> VisualIndex | None:
    """Turn captured OCR lines into visual-only references.

    Args:
        png: Delivered PNG whose ``visualText`` metadata supplies the regions.
        frame_id: Capture identity; derived from registered metadata when omitted.
        tree_text: Plain AX declarations when no structured document is available.
        document: Optional captured presentation. Compare exposed names without formatting full trees.
        metadata: Optional capture metadata for tests or callers that already hold it.
        max_lines: Maximum OCR lines considered for this index.
        overflow: Still-visible tail of an oversized composite, held until its AX coverage is known.

    Returns:
        A visual index, or None when the image has no usable OCR evidence.
    """
    if max_lines < 1:
        raise ValueError("max_lines must be positive")
    evidence = capture_metadata(png) if metadata is None else metadata
    if evidence is None:
        return None
    visual = evidence.get("visualText")
    if not isinstance(visual, Mapping) or visual.get("status") == "unavailable":
        return None

    size = png_size(png)
    width, height = float(size["width"]), float(size["height"])
    identity = frame_id if frame_id is not None else str(evidence.get("id") or "")
    lines = visual.get("lines") or ()
    regions = []
    seen: set[tuple[str, float, float]] = set()
    candidates = lines[:max_lines]
    if overflow:
        candidates = chain(candidates, (
            {"text": text, "rect": {"x": x, "y": y, "width": w, "height": h}, "confidence": confidence}
            for text, (x, y, w, h), confidence in overflow
        ))
    for line in candidates:
        if not isinstance(line, Mapping):
            continue
        label = _normalize_label(str(line.get("text") or ""))
        if not label:
            continue
        rect = line.get("rect") or {}
        try:
            x = float(rect["x"])
            y = float(rect["y"])
            item_width = float(rect["width"])
            item_height = float(rect["height"])
        except (KeyError, TypeError, ValueError):
            continue
        if item_width <= 0 or item_height <= 0:
            continue
        if x < 0 or y < 0:
            continue
        if x + item_width > width + 1e-6:
            continue
        if y + item_height > height + 1e-6:
            continue
        key = (label, round(x, 3), round(y, 3))
        if key in seen:
            continue
        seen.add(key)
        regions.append((label, (x, y, item_width, item_height), line.get("confidence")))
    covered = _covered_labels(regions, document, tree_text, evidence)
    elements = []
    remaining = MAX_VISUAL_UTF16
    for label, rect, confidence in regions:
        if label in covered:
            continue
        if overflow:
            remaining -= len(label.encode("utf-16-le")) // 2
            if len(elements) == max_lines or remaining < 0:
                break
        elements.append(
            VisualElement(
                ref=len(elements) + 1,
                label=label,
                rect=rect,
                source=visual.get("source", "windowsOCR"),
                confidence=confidence,
                frame_id=identity,
            )
        )

    if not elements:
        return None
    return VisualIndex(
        frame_id=identity,
        elements=tuple(elements),
        truncated=visual.get("status") == "partial" or bool(visual.get("truncated")) or len(lines) > max_lines,
        source=visual.get("source", "windowsOCR"),
    )


_CJK_GAP = re.compile(r"(?<=[㐀-䶿一-鿿豈-﫿])\s+(?=[㐀-䶿一-鿿豈-﫿])")


def _normalize_label(text: str) -> str:
    """Collapse OCR whitespace and the CJK gaps providers often insert."""
    return _CJK_GAP.sub("", " ".join(text.split()))


def _line_layout(member, regions, occurrences):
    """Compare a member's visible OCR to AX in its own native screen space."""
    coordinates = member["coordinates"]
    sx, b, c, sy, x0, y0 = coordinates["toNative"]
    if b or c:
        return None
    if sx <= 0 or sy <= 0:
        return None
    return coordinates["nativeSpace"], [
        (
            label if occurrences[label] == 1 else "",
            x0 + (x + w / 2) * sx, y0 + (y + h / 2) * sy, w * sx, h * sy,
        )
        for label, (x, y, w, h), _ in regions
    ]


def _structured_coverage(regions, document, evidence, occurrences):
    from computer_use.interaction.read.presentation.document import DisplayTree

    scope = evidence.get("scope")
    remaining = occurrences.copy()
    first = min(regions, key=lambda region: region[1][1])
    # A title can be the only OCR line. A body action can also share the
    # window name, so only match a first row near the top in its own text scale.
    top_row = first[1][1] <= 2 * first[1][3]
    origins = {}
    layouts = {}
    for part in document.parts:
        if isinstance(part, DisplayTree):
            continue
        if part.kind == "interface_header" and scope and top_row:
            # An image-only read still has a verified window heading. Never
            # match an arbitrary app name or a same-named region in the body.
            for member in part.values[0].scoped:
                if not member.expanded or member.scope_confirmed is False or not member.target:
                    continue
                if member.target.get("surface") == scope and member.title:
                    title = _normalize_label(member.title)
                    if first[0] == title and occurrences[title] == 1:
                        remaining.pop(title, None)
        if part.kind == "image_header":
            summary = part.values[0]
            if not summary.mapping_available or (summary.canvas or {}).get("id") != evidence.get("id"):
                continue
            pieces = Counter(window for window, _ in summary.pieces)
            for member in summary.captures:
                if not member["displayed"] or not member["scopeConfirmed"]:
                    continue
                surface = member["target"]["surface"]
                source = member["capture"]
                if surface == scope and source["id"] == evidence.get("id"):
                    layouts[surface] = (member, regions)
                elif summary.kind != "single":
                    # Use the original rectangles. Inverting rounded canvas pixels
                    # can turn a touching edge into a false intersection.
                    local = []
                    for line in source.get("visualText", {}).get("lines", ()):
                        label = _normalize_label(line["text"])
                        if label in occurrences:
                            origins.setdefault(label, []).append(surface)
                            rect = line["rect"]
                            box = (rect["x"], rect["y"], rect["width"], rect["height"])
                            local.append((label, box, line.get("confidence")))
                    if pieces[member["window"]] == 1:
                        layouts[surface] = (member, local)

    # Group a composite once. Repeating the same test for every occurrence
    # on every window is costly on grids of identical controls.
    local_names = {}
    if origins:
        for label, count in occurrences.items():
            sources = origins.get(label)
            # An occluded duplicate or a label in a different window leaves
            # the visible origin ambiguous. Keep these references.
            if sources and sources[0] in layouts and sources == [sources[0]] * count:
                local_names.setdefault(sources[0], []).append(label)

    for part in document.parts:
        if not isinstance(part, DisplayTree):
            continue
        surface = part.prepared.snapshot.surface
        if not scope or surface == scope:
            labels = list(remaining.elements())
        else:
            labels = [name for name in local_names.get(surface, ()) for _ in range(remaining[name])]
        if labels:
            layout = None
            if surface in layouts:
                member, local = layouts[surface]
                layout = _line_layout(member, local, occurrences)
            remaining -= Counter(part.prepared.handle.visual_names(labels, layout))
    return occurrences.keys() - remaining.keys()


def _covered_labels(regions, document, tree_text, evidence):
    # A single name does not identify which of two separate "Save" controls
    # appears in the tree. Keep both regions available for disambiguation.
    occurrences = Counter(label for label, _, _ in regions)
    if not occurrences:
        return set()
    if document is not None:
        from computer_use.interaction.read.presentation.document import DisplayDocument

        if isinstance(document, DisplayDocument):
            return _structured_coverage(regions, document, evidence, occurrences)
        tree_text = document.text
    candidates = {label for label, count in occurrences.items() if count == 1}
    # Text-only callers can provide a simple row declaration. Production
    # snapshots above never depend on role translations or header formatting.
    matches = set()
    for row in tree_text.splitlines():
        declaration = _ROW.fullmatch(row.partition("Document text:")[0].strip())
        if not declaration:
            continue
        number, role, name = declaration.groups()
        if role.casefold() in {"app", "application", "window", "sheet", "axwindow", "axapplication"}:
            continue
        if not number and not (name.startswith('"') and name.endswith('"')):
            continue
        label = _normalize_label(name.strip('"'))
        if label in candidates:
            matches.add(label)
    return matches


_ROW = re.compile(r"(?:(\d+)\s+)?([^\s:]+)(?:\s+\([^)]*\))?\s+(.+)")
