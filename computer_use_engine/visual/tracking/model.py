# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Window-local evidence. Region coordinates are half-open and never confer input authority."""

from dataclasses import dataclass, field
from math import ceil, floor, isfinite


@dataclass(frozen=True)
class Box:
    x: int
    y: int
    width: int
    height: int

    def __post_init__(self):
        if self.width <= 0 or self.height <= 0:
            raise ValueError("Expected positive region dimensions")

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.width // 2, self.y + self.height // 2


@dataclass(frozen=True)
class Candidate:
    """One action within one record. An observation-local ref expires with that view."""

    key: str = ""
    labels: tuple[str, ...] = ()
    child: tuple[str, str] | None = None
    box: Box | None = None
    status: str | None = None
    enabled: bool | None = None
    visible: bool | None = None
    ref: str | int | None = None


@dataclass(frozen=True)
class Transform:
    """Source units per pixel of an observation, with an optional crop origin."""

    scale_x: float = 1
    scale_y: float = 1
    left: int = 0
    top: int = 0

    def __post_init__(self):
        if not all(isfinite(v) and v > 0 for v in (self.scale_x, self.scale_y)):
            raise ValueError("Expected positive finite scales")

    def project(self, box: Box) -> Box:
        x = floor(box.x * self.scale_x)
        y = floor(box.y * self.scale_y)
        right = ceil((box.x + box.width) * self.scale_x)
        bottom = ceil((box.y + box.height) * self.scale_y)
        return Box(self.left + x, self.top + y, right - x, bottom - y)


@dataclass(frozen=True)
class TrackView:
    """Evidence from one authorized receiver on one monotonic timeline."""

    window: str
    generation: int
    frame_id: str
    at_ms: int
    candidates: tuple[Candidate, ...] = ()
    png: bytes | None = field(default=None, repr=False)
    mapping: str = "source-pixels"
    transform: Transform = Transform()
    discontinuity: bool = False

    def __post_init__(self):
        if not self.window or not self.frame_id or self.at_ms < 0 or self.generation < 0 or not self.mapping:
            raise ValueError("Missing window, mapping, frame identity or observation time")
        if not isinstance(self.candidates, tuple):
            raise TypeError("Provide an immutable tuple of candidates")
        if self.png is not None and not isinstance(self.png, bytes):
            raise TypeError("Expected immutable image bytes")


@dataclass(frozen=True)
class Target:
    key: str = ""
    labels: tuple[str, ...] = ()
    child: tuple[str, str] | None = None
    box: Box | None = None
    container: Box | None = None
    anchor: Box | None = None

    @classmethod
    def from_cells(cls, view: TrackView, cells: tuple[str, ...], *, child: tuple[str, str] | None = None):
        """Bind a unique table record from displayed values, with or without its business ID."""
        if not cells or any(not text for text in cells):
            raise ValueError("Provide identifying cell text")
        matches = [row for row in view.candidates if set(cells).issubset((row.key, *row.labels))]
        if len(matches) != 1:
            raise ValueError("Cell selection must identify exactly one record")
        key = matches[0].key
        return cls(key=key, labels=tuple(text for text in cells if text != key), child=child)

    def __post_init__(self):
        if not (self.key or self.labels or self.box):
            raise ValueError("A child alone does not identify a record")
        if self.box and (self.key or self.labels or self.child):
            raise ValueError("Use a separate pixel tracker for supplemental visual evidence")
        if (self.anchor or self.container) and not self.box:
            raise ValueError("Container and anchor require a visual target")
        if any(not value for value in self.labels):
            raise ValueError("Empty identity labels are not usable")


@dataclass(frozen=True)
class When:
    status: str | None = None
    enabled: bool | None = None
    stable_ms: int = 100
    max_gap_ms: int = 250

    def __post_init__(self):
        if self.stable_ms < 0 or self.max_gap_ms <= 0:
            raise ValueError("Invalid stability thresholds")
