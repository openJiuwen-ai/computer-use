# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Read-only record tracking and bounded feedback for an existing gesture."""

from .adapters import AmbiguousRows, ax_candidates, ocr_candidates
from .model import Box, Candidate, Target, TrackView, Transform, When
from .pixels import PixelMatch, PixelTracker
from .servo import DragSample, DragServo, ServoConfig, ServoDecision, ServoResult, run_servo
from .wait import wait_for
from .watch import Decision, Motion, Watch

__all__ = [
    "AmbiguousRows",
    "Box",
    "Candidate",
    "Decision",
    "DragSample",
    "DragServo",
    "Motion",
    "PixelMatch",
    "PixelTracker",
    "ServoConfig",
    "ServoDecision",
    "ServoResult",
    "Target",
    "TrackView",
    "Transform",
    "Watch",
    "When",
    "ax_candidates",
    "ocr_candidates",
    "run_servo",
    "wait_for",
]
