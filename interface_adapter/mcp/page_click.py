# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Private, per-execution evidence for a single posted browser-window click."""

import ctypes
import math
import os
import sys
from datetime import datetime


def _browser(pid):
    # Match the native process, not a model-supplied app name or window title.
    path = ctypes.create_string_buffer(4096)
    try:
        size = ctypes.CDLL("/usr/lib/libproc.dylib").proc_pidpath(pid, path, len(path))
    except (AttributeError, OSError):
        return None
    if size > 0:
        for name, channel in ((b"Google Chrome", "chrome"), (b"Microsoft Edge", "msedge")):
            if path.value.endswith(b"/" + name + b".app/Contents/MacOS/" + name):
                return channel
    return None


def _point(value):
    x, y = value["x"], value["y"]
    if any(type(v) not in (float, int) or not math.isfinite(v) for v in (x, y)):
        raise ValueError("Unknown screen location")
    return x, y


class PageClick:
    """Accept one matching down/up pair from the current native execution only."""

    @classmethod
    def optional(cls):
        if sys.platform == "darwin" and os.environ.get("COMPUTER_USE_PAGE_INPUT_RECEIPTS") == "1":
            return cls()
        return None

    def __init__(self):
        self._packets = []
        self._invalid = False

    def record(self, trace, value):
        if self._invalid or not isinstance(value, dict) or value.get("kind") != "input_activity":
            return
        if value.get("phase") != "didReturn" or value.get("eventType") not in (1, 2):
            return
        try:
            self._capture(trace, value)
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            self._invalid = True

    def _capture(self, trace, data):
        count = len(self._packets)
        if count >= 2 or data["version"] != 1 or data["intent"] != "click":
            self._invalid = True
            return
        if data["device"] != "mouse" or data["transport"] != "process" or data["mechanism"] != "CGEvent.postToPid":
            self._invalid = True
            return
        if data["nativeInvoked"] is not True or data.get("nativeAccepted") is False:
            self._invalid = True
            return
        if data["stage"] != ("input", "cleanup")[count] or data["eventType"] != count + 1 or not data["activityId"]:
            self._invalid = True
            return
        pid, window = data["recipientPID"], data["window"]
        if any(type(n) is not int or not 0 < n <= 0x7FFFFFFF for n in (pid, window)) or data["targetPID"] != pid:
            self._invalid = True
            return
        timestamp = datetime.fromisoformat(data["nativeTimestamp"])
        point, cursor = _point(data["point"]), _point(data["after"]["cursor"])
        # A physical click under the user's actual pointer is ambiguous.
        if timestamp.tzinfo is None or math.dist(point, cursor) < 4 or not 0 <= data["durationMs"] <= 12:
            self._invalid = True
            return
        stamp = round(timestamp.timestamp() * 1000 - data["durationMs"])
        self._packets.append(((trace, data["activityId"], pid, window, point, cursor), stamp))

    def evidence(self):
        if self._invalid or len(self._packets) != 2:
            return None
        (identity, down), (end, up) = self._packets
        if identity != end or not 0 <= up - down <= 1000:
            return None
        browser = _browser(identity[2])
        if not browser:
            return None
        return {"browser": browser, "down": down, "up": up, "x": identity[4][0], "y": identity[4][1]}
