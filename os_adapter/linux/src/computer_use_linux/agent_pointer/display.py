# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Private X11 UI process. stdin is a read-only pipe, never the driver protocol."""

import json
import os
import select
import sys
import time
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Sample:
    point: tuple
    kind: str
    at: float
    count: int = 1
    button: str = "left"
    direction: str | None = None
    role: str | None = None
    physical: bool = False
    active: bool = False


class Display:
    def __init__(self):
        self.latest = None
        self.hidden = False

    def accept(self, message, now, current_point):
        kind = message["kind"]
        if kind == "cancel":
            self.hidden, self.latest = True, None
        elif kind == "hide":
            self.hidden = True
            # A late finish after a desktop read must not replay an old pulse.
            if self.latest and self.latest.kind not in ("press", "drag"):
                self.latest = None
        elif kind == "finish":
            self.hidden = self.latest is None
            if self.latest and self.latest.active:
                self.latest = replace(self.latest, active=False, at=now)
        else:
            point = message.get("point")
            physical = message.get("physical", False)
            if not point and message.get("globalInput") and message.get("role"):
                point = current_point()
                physical = True
            if not point:
                return
            self.hidden = False
            self.latest = Sample(
                tuple(point),
                kind,
                now,
                message.get("count", 1),
                message.get("button", "left"),
                message.get("direction"),
                message.get("role"),
                physical,
                kind == "begin",
            )


def bind_parent(parent):
    # Linux PR_SET_PDEATHSIG also covers a stopped renderer and a killed driver.
    # Check the parent again to cover its death between spawn and prctl.
    import ctypes
    import signal

    return ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) == 0 and os.getppid() == parent


def main(parent=None):
    if parent is not None and not bind_parent(parent):
        return

    from .x11 import Overlay

    state = Display()
    stream = sys.stdin.fileno()
    pending = b""
    delay = None
    with Overlay() as overlay:
        while True:
            if select.select([stream], [], [], delay)[0]:
                chunk = os.read(stream, 65536)
                if not chunk:
                    return
                *lines, pending = (pending + chunk).split(b"\n")
                for line in lines:
                    state.accept(json.loads(line), time.monotonic(), overlay.current_point)
            delay = None
            if state.hidden:
                overlay.hide()
            elif state.latest:
                delay = overlay.draw(state.latest, time.monotonic())


if __name__ == "__main__":
    main()
