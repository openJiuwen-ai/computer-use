# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Keep a launched window read until its document text has left the startup shell."""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import replace
from typing import TYPE_CHECKING

from computer_use.interaction.read.model import AppObservation

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from computer_use.interaction.read.app_read.model import ReadRequest
    from computer_use.interaction.read.model import MenuAppObservation

_DOCUMENT_MARKER = "Document text: "
STARTUP_TREE_SETTLE_MS = 4000
_STARTUP_TREE_POLL_S = 0.3


def _document_bodies(text: str) -> list[str]:
    """Decode the JSON strings that follow each delivered Document text label."""
    bodies = []
    decoder = json.JSONDecoder()
    start = 0
    while True:
        index = text.find(_DOCUMENT_MARKER, start)
        if index < 0:
            return bodies
        cursor = index + len(_DOCUMENT_MARKER)
        if cursor < len(text) and text[cursor] == '"':
            try:
                value, end = decoder.raw_decode(text, cursor)
            except json.JSONDecodeError:
                start = cursor + 1
                continue
            if isinstance(value, str):
                bodies.append(value)
            start = end
            continue
        start = cursor


def startup_document_unready(text: str) -> bool:
    """True when every captured document text is still only placeholder characters."""
    if not isinstance(text, str) or _DOCUMENT_MARKER not in text:
        return False
    bodies = _document_bodies(text)
    if not bodies:
        return False
    return not any(any(char.isalnum() for char in body) for body in bodies)


def launched_tree_needs_settle(request: ReadRequest, observation: object) -> bool:
    """Settle only the window read that this call launched."""
    return (
        isinstance(observation, AppObservation)
        and observation.launch is not None
        and request.menu_path is None
        and request.view != "image"
        and startup_document_unready(observation.text)
    )


def launched_view_needs_settle(launch: object, view: str, menu_path: object, text: str) -> bool:
    """Settle the public window view when this read launched the application."""
    return launch is not None and menu_path is None and view != "image" and startup_document_unready(text)


async def settle_launched_tree(
    request: ReadRequest,
    observation: AppObservation | MenuAppObservation,
    read_again: Callable[[ReadRequest], Awaitable[AppObservation | MenuAppObservation]],
    *,
    settle_ms: int = STARTUP_TREE_SETTLE_MS,
) -> AppObservation | MenuAppObservation:
    """Re-read a launched window while its document text is still a startup placeholder."""
    if not launched_tree_needs_settle(request, observation):
        return observation
    launch = observation.launch
    deadline = time.monotonic() + settle_ms / 1000
    current = observation
    while startup_document_unready(current.text) and time.monotonic() < deadline:
        await asyncio.sleep(_STARTUP_TREE_POLL_S)
        remaining_ms = max(1, int((deadline - time.monotonic()) * 1000))
        try:
            current = await read_again(replace(request, allow_launch=False, timeout_ms=remaining_ms))
        except Exception:  # noqa: BLE001 - the launched observation remains usable if the later read fails
            return observation
        if not isinstance(current, AppObservation):
            return observation
    if isinstance(current, AppObservation) and current.launch is None and launch is not None:
        current = replace(current, launch=launch)
    return current
