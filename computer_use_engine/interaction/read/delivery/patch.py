# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Deliver only the element lines that changed since the last delivered tree.

A window that barely changed still arrives, today, as a complete element list: the
application header repeats, every untouched control repeats, and the model pays for all of
it. Element references are session identities, not per-read numbers -- an unchanged control
keeps the same reference across reads -- so the unchanged lines are pure repetition.

This module therefore re-renders nothing and re-collects nothing. It compares the rendered
text of a read with the rendered text of the last tree delivered for the same application
and view, and, when the difference is small, reports only that difference:

    App: 'Finder'. Window 'Downloads'.
    Tree: patch -- 47 unchanged, 0 added, 1 changed, 0 removed.
    Element references not shown are unchanged and still address the same elements.
    ~ 12 button "Kind"

It is deliberately conservative:
    * enabled unless ``COMPUTER_USE_DELIVERY_PATCH=0``;
    * the mode only ever takes the place of a *full* delivery -- a read the gate already
      collapsed to ``unchanged`` is never turned into a patch;
    * a patch is refused when either text carries a paging or truncation hint, because a
      partial list cannot be differenced against a complete one;
    * a patch is refused when the application header moved, when more than
      ``_MAX_CHANGES`` lines changed, or when the change touches more than
      ``_MAX_SHARE`` of the previous lines: a large difference is cheaper as a full tree;
    * a retained baseline expires in ``_TTL_S`` seconds.
"""

from __future__ import annotations

import os
import re
import time

# A rendered element line starts with its reference: optional indentation, the number,
# then at least one space before the role.
_REF_LINE = re.compile(r"^(\s*)(\d+)\s+")
# A paged or truncated rendering cannot be differenced against a complete one.
_PAGED = re.compile(r"read\(\)|showing \d+ of \d+|\(partial:")
_TTL_S = 60.0
_MAX_KEYS = 8
_MAX_CHANGES = 12
_MAX_SHARE = 0.4
_LAST: dict[tuple, tuple[float, str, list[str]]] = {}


def small_change(touched: int, previous_count: int) -> bool:
    """Accept bounded changes only after the producer has verified row identity."""
    return 0 < touched <= _MAX_CHANGES and touched <= _MAX_SHARE * previous_count


def enabled() -> bool:
    """Whether changed-lines-only delivery is switched on for this process.

    On by default: a small change must not be paid for as a complete tree. A patch that
    cannot be justified falls back to the full text, so the default costs nothing when it
    does not apply; ``COMPUTER_USE_DELIVERY_PATCH=0`` restores full-only delivery.
    """
    return os.environ.get("COMPUTER_USE_DELIVERY_PATCH", "1") != "0"


def stats() -> dict:
    """Retained baselines for diagnostics."""
    return {"retained": len(_LAST), "enabled": enabled()}


def header_of(text: str) -> str:
    """The identifying first line of a rendered observation."""
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return ""


def lines_of(text: str) -> list[str]:
    """Element lines of a rendered observation, in render order."""
    return [line for line in text.splitlines() if _REF_LINE.match(line)]


def acceptable(text: str) -> bool:
    """Whether a rendering may take part in a patch at all."""
    return bool(text.strip()) and not _PAGED.search(text)


def forget(key: tuple) -> None:
    """Drop the retained baseline of one application and view."""
    _LAST.pop(key, None)


def record(key: tuple, text: str, *, now: float | None = None) -> None:
    """Retain what this application and view last delivered, bounding age and key count."""
    if not acceptable(text):
        forget(key)
        return
    now = time.monotonic() if now is None else now
    for stale in [entry for entry, retained in _LAST.items() if retained[0] <= now]:
        _LAST.pop(stale, None)
    while len(_LAST) >= _MAX_KEYS and key not in _LAST:
        oldest = min(_LAST, key=lambda entry: _LAST[entry][0])
        _LAST.pop(oldest, None)
    _LAST[key] = (now + _TTL_S, header_of(text), lines_of(text))


def patch(key: tuple, text: str, *, now: float | None = None) -> str | None:
    """The patch that stands in for a full delivery of this text, or ``None`` to send it all."""
    now = time.monotonic() if now is None else now
    retained = _LAST.get(key)
    if retained is None or retained[0] <= now:
        return None
    return _render(retained[1], retained[2], text)


def within_lifetime(age: float) -> bool:
    return enabled() and 0 <= age < _TTL_S


def from_baseline(previous: str, text: str, *, age: float) -> str | None:
    """Compare against a consumer-owned baseline without updating the SDK cache."""
    if not within_lifetime(age) or not acceptable(previous):
        return None
    return _render(header_of(previous), lines_of(previous), text)


def _render(previous_header: str, baseline: list[str], text: str) -> str | None:
    if not acceptable(text):
        return None
    header = header_of(text)
    if not baseline or header != previous_header:
        # A different window is a different tree: nothing here can stand in for it.
        return None
    previous = _map(baseline)
    current = _map(lines_of(text))
    if not current:
        return None
    unchanged: list[str] = []
    changed: list[str] = []
    added: list[str] = []
    for ref, line in current.items():
        old = previous.get(ref)
        if old is None:
            added.append(line)
        elif old == line:
            unchanged.append(line)
        else:
            changed.append(line)
    removed = [ref for ref in previous if ref not in current]
    touched = len(changed) + len(added) + len(removed)
    if not touched:
        # Byte-identical element lines: nothing to patch, the caller may still fold it whole.
        return None
    if not small_change(touched, len(previous)):
        return None
    body = [f"~ {line.strip()}" for line in changed]
    body += [f"+ {line.strip()}" for line in added]
    if removed:
        body.append("removed: " + ", ".join(removed))
    return "\n".join(
        [
            header,
            (f"Tree: patch -- {len(unchanged)} unchanged, {len(added)} added, "
            f"{len(changed)} changed, {len(removed)} removed."),
            "Element references not shown are unchanged and still address the same elements.",
            *body,
        ]
    )


def _map(lines: list[str]) -> dict[str, str]:
    """Element lines keyed by their session reference, in render order."""
    result: dict[str, str] = {}
    for line in lines:
        match = _REF_LINE.match(line)
        if match is not None:
            result.setdefault(match.group(2), line)
    return result
