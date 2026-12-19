# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""One-way native activity. Only the driver owns the bounded producer endpoint."""

from collections import deque
from queue import SimpleQueue


class Activity:
    """Retain immutable facts, never callbacks, request objects or mutable replies."""

    __slots__ = ("_events", "_wake")

    def __init__(self):
        self._events = deque(maxlen=32)
        self._wake = SimpleQueue()

    def post(self, *facts):
        # Both operations are nonblocking builtins. No consumer code runs on this thread.
        try:
            if any(value is not None and type(value) not in (str, int, float, bool) for value in facts):
                return
            self._events.append(facts)
            if self._wake.empty():
                self._wake.put(None)
        except Exception:  # noqa: BLE001 - loss of a notification cannot affect input
            return

    def take(self):
        while not self._events:
            self._wake.get()
        return self._events.popleft()

    def held(self, state):
        point = state.get("position")
        if not isinstance(point, dict):
            point = {}
        self.post("held", state.get("state"), point.get("x"), point.get("y"), state.get("releaseDispatch"))

    def completed(self, method, params, result, encoded):
        # The server has already written and cached the reply. Reuse the immutable
        # observation line without traversing a tree here or retaining a screenshot.
        if method == "begin":
            target = params["target"]
            if params["mode"] == "read":
                self.post("read", target.get("surface"))
                return
            intent = params["intent"]
            options = intent["parameters"]
            key = options.get("key", "") if intent["kind"] == "key" else ""
            self.post(
                "begin",
                intent["kind"],
                target.get("node"),
                key if len(key) > 1 else "",
                options.get("button", "left"),
                options.get("count", 1),
                target.get("global", False),
            )
        elif method == "finish":
            self.post("finish")
        elif method == "inspect" and result.get("kind") == "observation":
            self.post("observation", encoded)
        elif method == "inspect" and result.get("kind") == "inputContext":
            receiver = result.get("input") or {}
            self.post(
                "context",
                result["binding"].get("node"),
                receiver.get("editor"),
                receiver.get("focusedNode"),
                result.get("nativeRole"),
            )
        elif method == "execute":
            self.post("dispatch", result.get("dispatch"))
