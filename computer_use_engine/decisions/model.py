# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class DecisionQuestion:
    """A choice among explicit IDs, using JSON context and an optional PNG."""

    node: str
    question: str
    context: Mapping[str, object]
    choices: Mapping[str, str]
    screenshot: bytes | None = field(default=None, repr=False)


class DecisionRefusal(Exception):
    """The provider explicitly declined the required question."""


class InvalidChoice(ValueError):
    """The provider did not return a complete answer using the offered IDs."""


class DecisionBackend(Protocol):
    """Synchronous choice interface for configured and caller-owned backends."""

    def choose(self, request: DecisionQuestion) -> str:
        """Return one offered ID."""
        ...

    def choose_step(self, operation: DecisionQuestion, target: DecisionQuestion) -> tuple[str, str | None]:
        """Ask two questions about the same context in a single request."""
        ...
