# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Callbacks that guard one XTEST pointer sequence and report its progress."""

from collections.abc import Callable
from dataclasses import dataclass

from computer_use_linux.contracts.protocol import Failure


class PointerPlacementChanged(Failure):
    """The addressed point moved or became covered while its click was being prepared."""

    def __init__(self, detail):
        super().__init__(detail, "stale_target")


def _noop() -> None:
    """Leave an optional pointer sequence hook inactive."""


@dataclass(frozen=True)
class PointerCallbacks:
    validate: Callable[[], None] = _noop
    before_dispatch: Callable[[], None] = _noop
    validate_drag: Callable[[], None] | None = None
    scroll_step_complete: Callable[[], None] = _noop
    event_progress: Callable[..., None] | None = None
    freeze_points: Callable[[], tuple[tuple[float, float], ...]] | None = None
