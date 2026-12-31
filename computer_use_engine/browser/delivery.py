# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One caller-owned baseline. Web reference numbers are valid only with the new snapshot ID."""

import re
from time import monotonic

from computer_use.interaction.read.delivery import patch, repeat

_PATCHABLE = re.compile(r"^(\s*(?:\[e\d+\] \S+|StaticText) )")


def _select(old, new, age):
    if old == new:
        return ("unchanged", "Tree: unchanged") if repeat.can_fold(age) else None
    if not patch.within_lifetime(age):
        return None
    before, after = old.split("\n"), new.split("\n")
    if len(before) != len(after):
        return None
    changes = []
    for number, (left, right) in enumerate(zip(before, after), 1):
        if left == right:
            continue
        match = _PATCHABLE.match(left)
        if not match or not right.startswith(match[0]):
            return None
        changes.append(f"{number}: {right}")
    if not patch.small_change(len(changes), len(before)):
        return None
    return "patch", "\n".join(["Tree: patch (replace 1-based lines)", *changes])


class SnapshotDelivery:
    def __init__(self):
        self._last = None

    def present(self, action, value):
        last, self._last = self._last, None
        if not isinstance(value, dict):
            return value
        current = dict(value)
        verified = current.pop("_verifiedBase", None)
        if "focusRefs" in action or "cursor" in action or current.get("truncated", True):
            return current
        identity = (current.get("targetId"), current.get("documentId"))
        text = current.get("text")
        if not all(identity) or not current.get("snapshotId"):
            return current
        if not isinstance(text, str) or not text:
            return current
        now = monotonic()
        self._last = (identity, current["snapshotId"], text, now)
        if not last or identity != last[0] or not (last[1] == verified == action.get("afterSnapshotId")):
            return current
        selection = _select(last[2], text, now - last[3])
        if selection:
            mode, body = selection
            if len(body) + len(verified) + 48 < len(text):
                return {**current, "delivery": mode, "baseSnapshotId": verified, "text": body}
        return current
