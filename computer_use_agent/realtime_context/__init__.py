# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Opt-in, window-scoped multimodal context. Does not import the agent runtime."""

from computer_use.frames.marker import ReferenceMarker

from .selection import Image, Snapshot
from .session import Session, open_session
from .types import (
    Basis,
    Budget,
    Change,
    Config,
    Control,
    Event,
    Frame,
    Goal,
    Notice,
    Observation,
    Pointer,
    Published,
    Receipt,
    Scope,
    Speech,
    Text,
    now_ms,
)

__all__ = [
    "Basis",
    "Budget",
    "Change",
    "Config",
    "Control",
    "Event",
    "Frame",
    "Goal",
    "Image",
    "Notice",
    "Observation",
    "Pointer",
    "Published",
    "Receipt",
    "ReferenceMarker",
    "Scope",
    "Session",
    "Snapshot",
    "Speech",
    "Text",
    "now_ms",
    "open_session",
]
