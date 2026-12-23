# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Place native OCR on the same pixels and window layers as the composite."""

from __future__ import annotations

import math

from computer_use.protocol.captures import MAX_VISUAL_LINES, MAX_VISUAL_UTF16


class CanvasText:
    def __init__(self):
        self.lines = []
        self.overflow = ()
        self.provider = None
        self.reason = None
        self.languages = set()
        self.partial = self.truncated = self.recognized = False

    def draw(self, piece, stamp, fitted):
        """Later layers cover earlier labels even when the new layer has no OCR."""
        left, top, width, height = piece.box
        visual = stamp.get("visualText")
        source_lines = visual["lines"] if visual and piece.scope_confirmed else ()
        if self.lines or source_lines:
            with fitted.getchannel("A") as alpha:
                self.lines = [line for line in self.lines if not _covered(line[2], left, top, alpha)]
                if source_lines:
                    for line in source_lines:
                        rect = line["rect"]
                        x, w, col = _project_axis(rect["x"], rect["width"], stamp["width"], width, left)
                        y, h, row = _project_axis(rect["y"], rect["height"], stamp["height"], height, top)
                        if alpha.getpixel((col, row)):
                            # Rasterize source edges independently. Summing projected
                            # floats can spuriously cross an adjacent pixel boundary.
                            bounds = (
                                left + math.floor(rect["x"] * width / stamp["width"]),
                                top + math.floor(rect["y"] * height / stamp["height"]),
                                left + math.ceil((rect["x"] + rect["width"]) * width / stamp["width"]),
                                top + math.ceil((rect["y"] + rect["height"]) * height / stamp["height"]),
                            )
                            self.lines.append((line, (x, y, w, h), bounds))
        if visual is None:
            self.partial = True
            return
        self.provider = visual["source"]  # All native pieces come from the same platform session.
        self.languages.add(visual["language"])
        self.reason = self.reason or visual.get("reason")
        self.partial |= visual["status"] != "complete" or not piece.scope_confirmed
        self.recognized |= visual["status"] != "unavailable" and piece.scope_confirmed
        self.truncated |= visual["truncated"]

    def metadata(self):
        self.overflow = ()
        if self.provider is None:
            return {}
        rows = []
        units = 0
        truncated = self.truncated
        for line, (x, y, width, height), _ in self.lines:
            units += len(line["text"].encode("utf-16-le")) // 2
            if len(rows) == MAX_VISUAL_LINES or units > MAX_VISUAL_UTF16:
                # The displayed AX tree becomes known after composition. Keep
                # just the still-visible tail in case a duplicate frees space.
                self.overflow = tuple(
                    (item["text"], box, item.get("confidence")) for item, box, _ in self.lines[len(rows):]
                )
                truncated = True
                break
            rows.append({**line, "rect": {"x": x, "y": y, "width": width, "height": height}})
        status = "partial" if self.partial or truncated else "complete"
        return {
            "visualText": {
                "source": self.provider, "status": status if self.recognized else "unavailable",
                "language": next(iter(self.languages)) if len(self.languages) == 1 else None,
                "truncated": truncated and self.recognized, "lines": rows,
                **({"reason": self.reason} if self.reason and not self.recognized else {}),
            }
        }


def _project_axis(origin, extent, source, size, offset):
    """Sample the projected source center and publish a box pointing at that same pixel."""
    center = (origin + extent / 2) * size / source
    pixel = min(size - 1, math.floor(center))
    scale = size / source
    start, length = offset + origin * scale, extent * scale or math.ulp(0.0)
    if math.floor(start + length / 2) != offset + pixel or start + length > offset + size:
        # Scaling the two terms separately or adding the offset can move a
        # recomputed center across an edge. Rebuild only those boxes, bounded
        # by this layer. Derive the span from the rounded start.
        center = min(offset + center, math.nextafter(offset + pixel + 1, -math.inf))
        start = center - min(length / 2, center - offset, offset + size - center)
        if start < center:
            length = (center - start) * 2
    return start, length, pixel


def _covered(bounds, left, top, alpha):
    x0, y0, x1, y1 = bounds
    area = (max(0, x0 - left), max(0, y0 - top), min(alpha.width, x1 - left), min(alpha.height, y1 - top))
    if area[0] >= area[2] or area[1] >= area[3]:
        return False
    with alpha.crop(area) as overlap:
        return overlap.getbbox() is not None
