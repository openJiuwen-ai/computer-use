# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Immutable request shapes for the native observation adapter."""

from __future__ import annotations

import math
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING

from computer_use.protocol.primitives import is_exact_type

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from computer_use.protocol.records import RelationPage


reading_write_result = ContextVar("reading_write_result", default=False)
reading_foreground_tree = ContextVar("reading_foreground_tree", default=False)


@contextmanager
def foreground_tree() -> Iterator[None]:
    """Limit the visible profile to this operation, including nested window collection."""
    token = reading_foreground_tree.set(True)
    try:
        yield
    finally:
        reading_foreground_tree.reset(token)


_observation_deadline = ContextVar("optional_observation_deadline", default=None)


class OptionalObservationBudgetExceeded(TimeoutError):
    """Only optional collection time expired; the native session was not cancelled."""


@contextmanager
def optional_observation_budget(timeout_ms: int) -> Iterator[None]:
    """Share a soft collection allowance without shortening input/resource lifetimes."""
    if not is_exact_type(timeout_ms, int) or not 1 <= timeout_ms <= 120000:
        raise ValueError("Invalid optional observation budget")
    deadline = time.monotonic() + timeout_ms / 1000
    previous = _observation_deadline.get()
    token = _observation_deadline.set(min(previous, deadline) if previous is not None else deadline)
    try:
        yield
    finally:
        _observation_deadline.reset(token)


def remaining_observation_budget_ms() -> int | None:
    """Inspect messages carry the remaining soft budget; no RPC timer is cancelled."""
    deadline = _observation_deadline.get()
    if deadline is None:
        return None
    remaining = math.ceil((deadline - time.monotonic()) * 1000)
    if remaining < 1:
        raise OptionalObservationBudgetExceeded("Optional observation collection budget exhausted")
    return remaining


@contextmanager
def write_result_observation() -> Iterator[None]:
    """Identify the automatic observation of a completed or uncertain input."""
    token = reading_write_result.set(True)
    try:
        yield
    finally:
        reading_write_result.reset(token)


@dataclass(frozen=True)
class NativeNodeQuery:
    """One collection profile, separate from its operation, target and deadline.

    Values retain their original identity until the adapter builds the wire
    request. Construction neither consumes iterables nor performs validation.

    Attributes:
        fields: Native fields requested for each collected object.
        max_nodes: Existing object-count budget for this collection.
        max_depth: Existing relation-depth budget for this collection.
        children_page: Optional continuation of the native children relationship.
        relation_page: Optional continuation of another native relationship.
        advertised_fields: Optional fields to query only when advertised.
        follow_relations: Optional native relationships to collect alongside children.
        focused_fields: Optional fields restricted to focused native objects.
        primary_fields: Optional fields restricted to primary text objects.
        text_content: Optional negotiated, read-only capture of independent native text.
        action_detail: Negotiated action evidence demand for internal matching; None retains full observation.
        focused_element: Optional same-scope focus sample supplementing the ordinary native children.
        strict_window: Windows-only collection restricted to the bound native window.
        settle_result_rows_ms: Optional macOS settling deadline measured from native collection start.
    """

    fields: Iterable[str]
    max_nodes: int
    max_depth: int
    children_page: RelationPage | None = None
    relation_page: RelationPage | None = None
    advertised_fields: Iterable[str] | None = None
    follow_relations: Iterable[str] | None = None
    focused_fields: Iterable[str] | None = None
    primary_fields: Iterable[str] | None = None
    text_content: bool | None = None
    action_detail: str | None = None
    focused_element: bool | None = None
    visible_only: bool = False
    viewport_lookup: bool = False
    strict_window: bool = False
    settle_result_rows_ms: int | None = None
