# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Immutable inputs. Times are milliseconds on the producer's shared monotonic clock."""

from dataclasses import dataclass, field
from functools import cached_property
from time import monotonic_ns
from typing import ClassVar, Literal
from uuid import uuid4

from computer_use.frames.output import image_version
from computer_use.protocol.primitives import is_exact_type


def now_ms() -> int:
    return monotonic_ns() // 1_000_000


@dataclass(frozen=True)
class Scope:
    source: str
    window: str
    generation: int

    def __post_init__(self):
        if not self.source or not self.window or self.generation < 0:
            raise ValueError("Identify the source, window and nonnegative generation")


@dataclass(frozen=True)
class Config:
    history: int = 512
    frames: int = 48
    frame_bytes: int = 64 * 1024 * 1024
    pointers: int = 512
    pending: int = 32
    tolerance_ms: int = 150
    radius_px: int = 16
    max_text: int = 4096

    def __post_init__(self):
        if min(self.history, self.frames, self.frame_bytes, self.pointers, self.pending, self.max_text) < 1:
            raise ValueError("Capacities must be positive")
        if min(self.tolerance_ms, self.radius_px) < 0:
            raise ValueError("Tolerances must be nonnegative")


@dataclass(frozen=True)
class Budget:
    images: int = 2
    image_bytes: int = 8 * 1024 * 1024

    def __post_init__(self):
        if min(self.images, self.image_bytes) < 0:
            raise ValueError("Negative image budget")


@dataclass(frozen=True)
class Event:
    scope: Scope
    at_ms: int
    event_id: str = field(default_factory=lambda: uuid4().hex, kw_only=True)
    kind: ClassVar[str]

    def __post_init__(self):
        if not is_exact_type(self.at_ms, int) or self.at_ms < 0 or not self.event_id:
            raise ValueError("Expected a nonnegative timestamp and an event id")


@dataclass(frozen=True)
class Frame(Event):
    kind = "frame"
    frame_id: str
    data: bytes = field(repr=False)
    mime: str = "image/png"
    mapping: str = "source-pixels"

    def __post_init__(self):
        super().__post_init__()
        if self.mime not in ("image/png", "image/jpeg", "image/webp") or not self.frame_id:
            raise ValueError("Provide a frame id and an encoded PNG, JPEG or WebP")
        if not self.data or not isinstance(self.data, bytes):
            raise TypeError("Provide immutable image bytes")

    @classmethod
    def from_rendered(cls, scope, frame_id, image):
        """Carry the SDK version through a transient projection without rehashing the image."""
        frame = cls(scope, now_ms(), frame_id, image.jpeg, "image/jpeg")
        object.__setattr__(frame, "content_version", image.content_version)
        return frame

    @cached_property
    def content_version(self):
        return image_version(self.data)


@dataclass(frozen=True)
class Pointer(Event):
    kind = "pointer"
    x: int
    y: int
    actor: Literal["user", "agent", "unknown"]
    mapping: str = "source-pixels"


@dataclass(frozen=True)
class Speech(Event):
    segment: str
    revision: int
    text: str
    span: tuple[int, int]
    focus: tuple[int, int] | None = None
    final: bool = False
    aligned: bool = True

    @property
    def kind(self):
        return "speech.final" if self.final else "speech.partial"

    def __post_init__(self):
        super().__post_init__()
        if not self.segment or self.revision < 0 or not isinstance(self.span, tuple):
            raise ValueError("Invalid speech segment")
        start, end = self.span
        if self.focus is not None and not isinstance(self.focus, tuple):
            raise ValueError("Word interval must be immutable")
        left, right = self.focus or self.span
        if not 0 <= start <= left <= right <= end:
            raise ValueError("Word interval must lie in the utterance")


@dataclass(frozen=True)
class Text(Event):
    kind = "text"
    text: str


@dataclass(frozen=True)
class Goal(Event):
    """A committed change of intent. Increasing versions are assigned by the host."""

    kind = "goal"
    version: int
    text: str


@dataclass(frozen=True)
class Control(Event):
    kind = "control"
    action: Literal["pause", "resume", "stop"]

    def __post_init__(self):
        super().__post_init__()
        if self.action not in ("pause", "resume", "stop"):
            raise ValueError("Unknown control action")


@dataclass(frozen=True)
class Observation(Event):
    kind = "observation"
    text: str
    frame_id: str = ""
    call_id: str = ""


@dataclass(frozen=True)
class Receipt(Event):
    """Tool progress. A returned call can still have an unknown effect."""

    kind = "receipt"
    call_id: str
    stage: Literal["requested", "returned", "cancelled", "failed", "blocked"]
    effect: Literal["unknown", "possible", "none", "confirmed"]
    request_id: str = ""

    def __post_init__(self):
        super().__post_init__()
        if not self.call_id or self.stage not in ("requested", "returned", "cancelled", "failed", "blocked"):
            raise ValueError("Invalid call id or stage")
        if self.effect not in ("unknown", "possible", "none", "confirmed"):
            raise ValueError("Invalid effect")


@dataclass(frozen=True)
class Basis:
    session: str
    goal_version: int
    control_epoch: int
    paused: bool
    input_version: int


@dataclass(frozen=True)
class Published:
    accepted: bool
    seq: int
    reason: str = ""


@dataclass(frozen=True)
class Change:
    seq: int
    received_ms: int
    kind: str
    at_ms: int
    event_id: str
    frame_id: str = ""
    event: Event | None = None  # Only small non-frame events are retained in the journal.


@dataclass(frozen=True)
class Notice:
    upto: int
    kinds: frozenset[str]
    gap: bool
