# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Limit repeated browser observations delivered to a model on one browser session."""

import hashlib
import json
import re
from collections import Counter

_OBSERVATIONS = {"snapshot", "inspectImage", "locate", "tabs", "waitFor"}
_CANVAS_TOKEN = re.compile(r"\[within=canvas-[0-9a-f]{12}\]")
_MAX_TARGETS = 8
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
    return key, evidence


def _cause(receipt):
    if receipt["status"] == "ok":
        return "unchanged"
    reason = receipt.get("reason")
    if reason in {"image_obscured", "unsupported_image", "stale_ref", "stale_cursor", "no_dom"}:
        return reason
    return "observation_failed"


class ObservationProgress:
    """Detect repeated reads, including alternating snapshot/photo loops. Never gate a write."""

    def __init__(self):
        self._latest = {}
        self._repeats = Counter()

    def record(self, action, receipt):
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

        key, evidence = _fingerprints(action, receipt)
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
