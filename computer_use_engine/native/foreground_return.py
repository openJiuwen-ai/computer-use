# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Retain an addressed write’s desktop evidence through its public read suffix."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from computer_use.native.contracts import Cleanup, NativeImpact
    from computer_use.native.port import NativePort


@dataclass(frozen=True)
class ForegroundReturnReceipt:
    impact: NativeImpact
    preparation: tuple[str, ...]
    cleanup: Cleanup


@dataclass
class ForegroundReturn:
    port: NativePort
    operation: str | None = None
    session: tuple[int, str] | None = None
    receipt: dict | None = None
    separate_cleanup: bool = False

    async def finish(self):
        port = self.port
        if port.calls.retired or self.session != port.connection.session_identity:
            raise RuntimeError("The foreground return belongs to an unavailable native session")
        # The enclosing public call's original limit also covers this phase.
        with port.connection.retain_session(self.session), port.calls.claim(30000) as remaining:
            return await port.finish_foreground_return(self.operation, remaining())


current_return = ContextVar("postwrite_foreground_return", default=None)


@contextmanager
def foreground_return_scope(port):
    owner = ForegroundReturn(port)
    token = current_return.set(owner)
    try:
        yield owner
    finally:
        current_return.reset(token)
