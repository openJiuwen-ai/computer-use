# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Write boundary shared by structured and viewport backends."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from urllib.parse import urlsplit


class Rejected(ValueError):
    """The action was rejected before the requested write."""

    point: tuple[int, int] | None = None
    obstruction: dict | None = None


@dataclass
class Attempt:
    deadline: float
    dispatch: str = "notDispatched"
    checkpoint: Callable[[], None] | None = None
    cleanup: str | None = None

    def remaining(self) -> int:
        ms = int((self.deadline - monotonic()) * 1000)
        if ms <= 0:
            raise TimeoutError()
        return ms

    def begin_write(self) -> int:
        if self.checkpoint is not None:
            try:
                self.checkpoint()
            except asyncio.CancelledError as exc:
                raise Rejected("cancelled") from exc
            except TimeoutError as exc:
                raise Rejected("timeout") from exc
        remaining = self.remaining()
        # An exception after this point is never evidence of non-dispatch.
        self.dispatch = "partial" if self.dispatch in {"dispatched", "partial"} else "unknown"
        return remaining


def check_url(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None:
        raise Rejected("invalid_url")


def check_document(action: dict, current: str) -> None:
    if action.get("documentId") and action["documentId"] != current:
        raise Rejected("document_changed")
