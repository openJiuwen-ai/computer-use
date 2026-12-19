# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Retain an addressed write’s desktop evidence through its public read suffix."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from time import monotonic
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from computer_use.native.contracts import Cleanup, NativeImpact
    from computer_use.native.port import NativePort


@dataclass(frozen=True)
class ForegroundReturnReceipt:
    impact: NativeImpact
    preparation: tuple[str, ...]
    cleanup: Cleanup

    @property
    def unchanged(self) -> bool:
        """Only an uneventful release can leave a receiver sample usable."""
        impact = self.impact
        return (
            impact is not None and self.cleanup == "complete" and not self.preparation
            and impact.coverage == "complete" and not impact.effects and not impact.omitted_effects
            and impact.foreground_changed == "no" and impact.foreground_restoration in ("notNeeded", "notUsed")
        )


@dataclass
class ForegroundReturn:
    port: NativePort
    operation: str | None = None
    session: tuple[int, str] | None = None
    receipt: dict | None = None
    deadline: float | None = None
    separate_cleanup: bool = False

    async def finish(self):
        port = self.port
        if port.calls.retired or self.session != port.connection.session_identity:
            raise RuntimeError("The foreground return belongs to an unavailable native session")
        # A transferred click outlives the initiating claim, never its deadline.
        timeout = 30000 if self.deadline is None else int((self.deadline - monotonic()) * 1000)
        if timeout < 1:
            raise TimeoutError("The original foreground return budget expired")
        with port.connection.retain_session(self.session), port.calls.claim(timeout) as remaining:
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
