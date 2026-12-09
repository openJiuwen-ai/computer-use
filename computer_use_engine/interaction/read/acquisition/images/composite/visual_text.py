# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Place native OCR on the same pixels and window layers as the composite."""

from __future__ import annotations

import math

from computer_use.protocol.captures import MAX_VISUAL_LINES, MAX_VISUAL_UTF16


class CanvasText:
    def __init__(self):
        self.lines = []
        self.provider = None
        self.languages = set()
        self.partial = self.truncated = self.recognized = False

    def draw(self, piece, stamp, fitted):
        """Later layers cover earlier labels even when the new layer has no OCR."""
        left, top, width, height = piece.box
        visual = stamp.get("visualText")
        source_lines = visual["lines"] if visual and piece.scope_confirmed else ()
        if self.lines or source_lines:
            with fitted.getchannel("A") as alpha:
                self.lines = [line for line in self.lines if not _covered(line[1], left, top, alpha)]
                if source_lines:
                    sx, sy = width / stamp["width"], height / stamp["height"]
                    for line in source_lines:
                        rect = line["rect"]
                        x, y = rect["x"] * sx, rect["y"] * sy
                        w, h = rect["width"] * sx, rect["height"] * sy
                        center = min(width - 1, math.floor(x + w / 2)), min(height - 1, math.floor(y + h / 2))
                        if alpha.getpixel(center):
                            self.lines.append((line["text"], (left + x, top + y, w, h)))
        if visual is None:
            self.partial = True
            return
        self.provider = visual["source"]  # All native pieces come from the same platform session.
        self.languages.add(visual["language"])
        self.partial |= visual["status"] != "complete" or not piece.scope_confirmed
        self.recognized |= visual["status"] != "unavailable" and piece.scope_confirmed
        self.truncated |= visual["truncated"]

    def metadata(self):
        if self.provider is None:
            return {}
        rows = []
        units = 0
        truncated = self.truncated
        for label, (x, y, width, height) in self.lines:
            units += len(label.encode("utf-16-le")) // 2
            if len(rows) == MAX_VISUAL_LINES or units > MAX_VISUAL_UTF16:
                truncated = True
                break
            rows.append({"text": label, "rect": {"x": x, "y": y, "width": width, "height": height}})
        status = "partial" if self.partial or truncated else "complete"
        return {
            "visualText": {
                "source": self.provider, "status": status if self.recognized else "unavailable",
                "language": next(iter(self.languages)) if len(self.languages) == 1 else None,
                "truncated": truncated and self.recognized, "lines": rows,
            }
        }


def _covered(rect, left, top, alpha):
    x, y, w, h = rect
    area = (
        max(0, math.floor(x - left)), max(0, math.floor(y - top)),
        min(alpha.width, math.ceil(x + w - left)), min(alpha.height, math.ceil(y + h - top)),
    )
    if area[0] >= area[2] or area[1] >= area[3]:
        return False
    with alpha.crop(area) as overlap:
        return overlap.getbbox() is not None
