# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Presentation options scoped to one public observation call."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from weakref import ReferenceType, ref


@dataclass(slots=True)
class _VisualRequest:
    # None defers the decision to collection of each window's pixels.
    enabled: bool | None
    prepare: Callable | None
    overflow: tuple[ReferenceType, tuple] | None = None


_request: ContextVar[_VisualRequest | None] = ContextVar("computer_use_visual_request", default=None)


@contextmanager
def visual_text_scope(enabled: bool | None, *, prepare: Callable | None = None) -> Iterator[None]:
    """Finish an observation before its identity is recorded by the SDK and host."""
    request = None if enabled is False and prepare is None else _VisualRequest(enabled, prepare)
    token = _request.set(request)
    try:
        yield
    finally:
        # Long-lived native connection readers inherit the startup context.
        # Resetting only the caller's token would leave the first App, its
        # presentation and the OCR request live in those tasks.
        if request is not None:
            request.enabled = False
            request.prepare = None
            request.overflow = None
        _request.reset(token)


def remember_visual_overflow(png, rows):
    """Only the already composited, visible tail is eligible to fill slots freed by AX coverage."""
    request = _request.get()
    if request is not None and request.prepare is not None:
        request.overflow = ref(png), rows


def visual_overflow(png):
    """Bind candidate rows to one exact image in this observation, never an equal byte copy."""
    request = _request.get()
    if request is not None and request.overflow is not None and request.overflow[0]() is png:
        return request.overflow[1]
    return ()


def prepare_visual_observation(state):
    request = _request.get()
    return request.prepare(state) if request is not None and request.prepare is not None else state


@contextmanager
def window_visual_text(tree):
    """Resolve automatic OCR against this member only, including a missing tree."""
    request = _request.get()
    if request is None or request.enabled is not None:
        yield
        return
    with visual_text_scope(tree is None or tree.capture.visual_text_needed(), prepare=request.prepare):
        yield


def visual_text_requested() -> bool:
    """Whether the current window capture asked for OCR evidence."""
    request = _request.get()
    return request is not None and request.enabled is True
