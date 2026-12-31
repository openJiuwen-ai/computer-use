# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Limit repeated browser observations delivered to a model on one browser session."""

import hashlib
import json
import re
from collections import Counter, deque
from typing import NamedTuple
from uuid import uuid4

_OBSERVATIONS = {"snapshot", "inspectImage", "locate", "tabs", "waitFor"}
_CANVAS_TOKEN = re.compile(r"\[within=canvas-[0-9a-f]{12}\]")
_MAX_TARGETS = 8
_MAX_PERIOD = 6
_REPEAT_LIMIT = 2  # One initial observation, one recheck, then stop on unchanged evidence.


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).digest()


def _fingerprints(action, receipt):
    # Snapshot and frame handles are one-use capabilities, not evidence of progress.
    target = {k: v for k, v in action.get("target", {}).items() if k not in {"snapshotId", "screenshotRef"}}
    # Successful pagination can expose two distinct groups with identical labels.
    cursor = action.get("cursor") if receipt["status"] == "ok" else None
    # Checking that the original tab AND document are still bound is a different
    # operation from asking what is on the current page. Count both independently.
    guarded_read = action["kind"] == "snapshot" and bool(action.get("targetId") and action.get("documentId"))
    catalogue = action.get("domWatch") == "records" and action.get("recordQuery") == {"limit": 0}
    key = _digest((action["kind"], action.get("mode", "dom"), target, cursor, guarded_read, catalogue))
    value = receipt.get("value")
    if isinstance(value, dict):
        value = {k: v for k, v in value.items() if k not in {"snapshotId", "nextCursor"}}
        if isinstance(value.get("text"), str):
            value["text"] = _CANVAS_TOKEN.sub("[within]", value["text"])
    # A photo can finish loading or change without any change to the accessibility tree.
    pixels = hashlib.sha256(receipt.get("imageBase64", "").encode()).hexdigest()
    evidence = _digest(
        (
            receipt.get("targetId"),
            receipt.get("documentId"),
            receipt["status"],
            receipt.get("reason"),
            value,
            receipt.get("coordinateSpace"),
            receipt.get("clipped"),
            receipt.get("imageSize"),
            pixels,
        )
    )
    return key, evidence, pixels


def _cause(receipt):
    if receipt["status"] == "ok":
        return "unchanged"
    reason = receipt.get("reason")
    if reason in {"image_obscured", "unsupported_image", "stale_ref", "stale_cursor", "no_dom"}:
        return reason
    return "observation_failed"


class _VisualClick(NamedTuple):
    page: tuple[str, str]
    point: tuple[int, int]
    pixels: str


def _matching_rounds(sequence, size, candidate):
    # The latest point must match the same screen in every previous round.
    if any(step.pixels != candidate.pixels for step in sequence[::size]):
        return False
    changed = 0
    for phase in range(size):
        steps = sequence[phase::size]
        if any(step.point != steps[0].point for step in steps):
            return False
        if any(step.pixels != steps[0].pixels for step in steps):
            changed += 1
    # Tolerate one changing frame (e.g. a transient loading indicator) in a longer sequence.
    return changed == 0 or (size >= 3 and changed == 1)


def _repeated_cycle(history, candidate):
    """Two full cycles in a document. Require more evidence for a site that repeatedly reloads."""
    for size in range(1, min(_MAX_PERIOD, len(history) // 2) + 1):
        if history[-size].point != candidate.point:
            continue
        sequence = history[-2 * size:]
        if any(step.page != candidate.page for step in sequence):
            # A one-point sequence across documents is often just the Next button.
            if len(history) < 3 * size or len({step.point for step in sequence}) < 2:
                continue
            sequence = history[-3 * size:]
        if _matching_rounds(sequence, size, candidate):
            return size, len(sequence)
    return None


class _VisualCycles:
    """Follow consecutive native clicks bound to exact window captures. Never retain raw images."""

    def __init__(self):
        self._frame = None
        self._history = deque(maxlen=3 * _MAX_PERIOD)
        self._cycle = None

    def observe(self, receipt, pixels):
        page = receipt.get("targetId"), receipt.get("documentId")
        if not all(page) or not receipt.get("screenshotRef") or not receipt.get("imageBase64"):
            self._history.clear()
            return
        if self._history and self._history[-1].page[0] != page[0]:
            self._history.clear()
        self._frame = receipt["screenshotRef"], page, pixels

    def _candidate(self, action):
        target = action.get("target", {})
        if not self._frame or action.get("kind") != "click" or target.get("by") != "vision":
            return None
        token, page, pixels = self._frame
        if token != target.get("screenshotRef") or "x" not in target or "y" not in target:
            return None
        if (action.get("targetId", page[0]), action.get("documentId", page[1])) != page:
            return None
        return _VisualClick(page, (target["x"], target["y"]), pixels)

    def before(self, action):
        click = self._candidate(action)
        if not self._cycle and click:
            self._cycle = _repeated_cycle(list(self._history), click)
        if not self._cycle:
            return None
        return {
            "actionId": action.get("actionId") or uuid4().hex,
            "status": "blocked", "reason": "no_progress", "terminal": True, "writesBlocked": True,
            "attempts": [],
            "blockers": [{
                "trigger": "no_progress", "kind": "click", "cause": "visual_cycle",
                "period": self._cycle[0], "count": self._cycle[1],
            }],
            "guidance": (
                "Earlier clicks were dispatched and the same screen and click pattern returned. "
                "This request was not dispatched. Stop all actions. Report what remains unverified to the user."
            ),
        }

    def record(self, action, receipt):
        click = self._candidate(action)
        self._frame = None
        if receipt.get("status") == "ok":
            if action["kind"] == "snapshot" and receipt.get("coordinateSpace") == "window_image":
                return  # observe() will bind the digest computed for the ordinary read guard.
            page = receipt.get("targetId"), receipt.get("documentId")
            if click and click.page == page and any(
                a.get("route") == "native" and a.get("dispatch") == "dispatched"
                for a in receipt.get("attempts", ())
            ):
                self._history.append(click)
                return
        self._history.clear()


class ObservationProgress:
    """Detect repeated reads and stop corroborated visual click cycles before the next dispatch."""

    def __init__(self):
        self._latest = {}
        self._repeats = Counter()
        self._visual = _VisualCycles()

    def before(self, action) -> dict | None:
        """Called on the serialized worker before starting any browser operation."""
        return self._visual.before(action)

    def record(self, action, receipt):
        self._visual.record(action, receipt)
        kind = action["kind"]
        attempts = receipt.get("attempts", [])
        guarded = receipt.get("writesBlocked") is True
        if guarded and receipt["status"] == "blocked" and not attempts:
            # A rejected replay produced no change. Preserve prior observation evidence.
            return receipt
        if (
            kind not in _OBSERVATIONS
            or receipt["status"] not in {"ok", "error"}
            or any(step.get("dispatch") != "notDispatched" for step in attempts)
        ):
            # Input, grounding, tab changes, cancellation and user takeover start a new observation run.
            self._latest.clear()
            self._repeats.clear()
            return receipt

        key, evidence, pixels = _fingerprints(action, receipt)
        if kind == "snapshot" and receipt.get("coordinateSpace") == "window_image" and receipt["status"] == "ok":
            self._visual.observe(receipt, pixels)
        previous = self._latest.pop(key, None)
        self._latest[key] = (evidence, kind, _cause(receipt))
        if len(self._latest) > _MAX_TARGETS:
            self._latest.pop(next(iter(self._latest)))
        if previous != self._latest[key]:
            # A new field, changed value or changed pixels also break a snapshot loop.
            self._repeats.clear()
            return receipt

        self._repeats[key] += 1
        if self._repeats[key] < _REPEAT_LIMIT:
            if (receipt["status"] == "ok" and action.get("domWatch") == "records"
                    and action.get("recordQuery") == {"limit": 0}):
                return {**receipt, "catalogueUnchanged": True}
            return receipt

        # Only project bounded, known labels. Do not echo page text, queries, error details or frames.
        blockers = []
        for observed in reversed(self._latest):
            if self._repeats[observed]:
                _, name, cause = self._latest[observed]
                blockers.append(
                    {
                        "trigger": "no_progress",
                        "kind": name,
                        "count": self._repeats[observed] + 1,
                        "cause": cause,
                    }
                )
        return {
            "status": "blocked",
            "reason": "no_progress",
            "actionId": receipt.get("actionId"),
            **({"writesBlocked": True, "uncertainActionId": receipt["uncertainActionId"]} if guarded else {}),
            "attempts": [
                {"route": step["route"], "dispatch": "notDispatched"}
                for step in attempts
                if step.get("route") in {"web", "dom", "native"}
            ],
            "blockers": blockers,
            "guidance": (
                "Stop this observation loop. Do not request another snapshot or image. "
                "Return verified results, what is unresolved and what the user needs to do."
            ),
        }
