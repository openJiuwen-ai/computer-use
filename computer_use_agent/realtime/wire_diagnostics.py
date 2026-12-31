# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Per-connection event correlation. Retain no payloads or server-provided identifiers."""

from collections import Counter, deque
from time import monotonic

_SENT = {
    "session.update",
    "conversation.item.create",
    "input_audio_buffer.append",
    "input_audio_buffer.commit",
    "input_audio_buffer.clear",
    "input_image_buffer.append",
    "response.create",
    "response.cancel",
}
_RECEIVED = {
    "session.updated",
    "input_audio_buffer.committed",
    "input_audio_buffer.cleared",
    "conversation.item.created",
    "conversation.item.done",
    "response.created",
    "response.done",
    "response.failed",
    "error",
}


def _item_type(item):
    if item.get("type") == "function_call_output":
        return "function_call_output"
    content = item.get("content")
    if isinstance(content, list) and content and isinstance(content[0], dict):
        kind = content[0].get("type")
        if kind in ("input_text", "input_image"):
            return kind
    return "other"


class WireDiagnostics:
    """The reader can receive a rejection before the corresponding send returns."""

    def __init__(self):
        self._started = monotonic()
        self._sequence = 0
        self._history = deque(maxlen=128)
        self._sent = Counter()
        self._received = Counter()

    def sending(self, event, chars):
        kind = event["type"]
        self._sequence += 1
        entry = {
            "seq": self._sequence,
            "type": kind if kind in _SENT else "other",
            "ms": round((monotonic() - self._started) * 1000),
            "chars": chars,
            "sent": False,
        }
        if kind == "conversation.item.create":
            entry["item_type"] = _item_type(event["item"])
        self._history.append((event["event_id"], entry))
        return entry

    def sent(self, entry):
        entry["sent"] = True
        self._sent[entry["type"]] += 1

    def received(self, kind):
        if isinstance(kind, str) and kind in _RECEIVED:
            self._received[kind] += 1

    def snapshot(self, reference):
        # Only error.event_id can point at a client request. The envelope ID belongs to the server.
        result = {
            "sent": dict(self._sent),
            "received": dict(self._received),
            "recent": [entry.copy() for _, entry in list(self._history)[-24:]],
            "reference": "absent",
        }
        if isinstance(reference, str) and reference:
            result["reference"] = "unmatched"
            for key, entry in reversed(self._history):
                if key == reference:
                    result.update(reference="matched", related=entry.copy())
                    break
        return result
