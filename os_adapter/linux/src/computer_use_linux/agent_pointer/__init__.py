# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Write-only, lossy UI event sink. No rendering, provider calls or IPC on the sender."""

import atexit
import os
import threading
from collections import deque
from queue import SimpleQueue


class Mailbox:
    """A bounded deque with a coalesced wake-up. Producers never wait on the consumer."""

    def __init__(self):
        self._events = deque(maxlen=32)
        self._wake = SimpleQueue()

    def append(self, event):
        try:
            self._events.append(event)
            if self._wake.empty():
                self._wake.put(None)
        except Exception:  # noqa: BLE001 - a broken wake-up cannot become an input error
            return

    def retire(self):
        self._events = deque(maxlen=0)

    def take(self):
        while not self._events:
            self._wake.get()
        return self._events.popleft()


def connect():
    if os.environ.get("COMPUTER_USE_POINTER") == "0":
        return None
    events = Mailbox()

    def shutdown():
        # Only interpreter exit drains the worker. Input, release and desktop
        # retirement never join it, even if the renderer has been suspended.
        events.append(None)
        worker.join(timeout=0.6)

    def consume():
        try:
            from .publisher import forward

            forward(events)
        except Exception:  # noqa: BLE001 - a missing asset, library or process is local to presentation
            return
        finally:
            events.retire()
            atexit.unregister(shutdown)

    worker = threading.Thread(target=consume, daemon=True, name="Pointer notices")
    atexit.register(shutdown)
    try:
        worker.start()
    except RuntimeError:
        atexit.unregister(shutdown)
        return None
    return events


def published(events, method, params, result):
    """Only forward completed operations. Never retain typed text, key streams or image payloads."""
    if method == "begin":
        target = params["target"]
        if params["mode"] == "read":
            if not target.get("surface"):
                events.append(("hide",))
            return
        intent = params["intent"]
        p = intent["parameters"]
        key = p.get("key", "")
        events.append(
            (
                "begin",
                intent["kind"],
                target.get("node"),
                key if len(key) > 1 else "",
                p.get("button", "left"),
                p.get("count", 1),
                target.get("global", False),
            )
        )
    elif method == "finish":
        events.append(("finish",))
    elif method == "inspect" and result.get("kind") == "observation":
        events.append(("observation", result["nodes"]))
    elif method == "inspect" and result.get("kind") == "inputContext":
        receiver = result.get("input") or {}
        node = result["binding"].get("node") or receiver.get("editor") or receiver.get("focusedNode")
        events.append(("context", node, result.get("nativeRole")))
    elif method == "execute" and result.get("dispatch") == "dispatched":
        events.append(("dispatch",))
