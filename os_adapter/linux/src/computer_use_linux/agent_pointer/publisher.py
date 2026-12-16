# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Reduce already published facts to small, anonymous, one-way display messages."""

import atexit
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from .assets import RULES


def _published_rows(line):
    # The v6 writer puts only session metadata and root IDs before the node
    # array. Decode one record at a time. A single loads() of a large tree
    # would hold the driver's interpreter lock even on this background thread.
    header = re.search(r'"nodes"\s*:\s*\[\s*', line)
    if not header:
        return
    decode = json.JSONDecoder().raw_decode
    offset = header.end()
    for index in range(4096):
        if line[offset] == "]":
            break
        row, offset = decode(line, offset)
        yield row
        while line[offset] in " ,\t\r\n":
            offset += 1
        if (index + 1) % 128 == 0:
            time.sleep(0.0001)  # Yield between batches, only on the subscriber.


class Notices:
    def __init__(self):
        self.nodes = {}
        self.node = self.kind = self.role = self.point = None
        self.held = self.moved = self.pulsed = False
        self.count, self.button = 1, "left"

    def _index(self, rows):
        # Read only published role, visibility and geometry from the frozen graph.
        facts = {"role", "Component.extents", "editable", "showing", "visible", "enabled", "sensitive"}
        for node in rows:
            props = node.get("properties")
            if not props:
                continue
            fields = {p["key"][1]: p["value"]["data"] for p in props if p.get("value") and p["key"][1] in facts}
            if fields.get("showing") is False or fields.get("visible") is False:
                self.nodes.pop(node["id"], None)
                continue
            bounds = fields.get("Component.extents")
            if not isinstance(bounds, dict):
                continue
            rect = {k: v["data"] for k, v in bounds["fields"]}
            if rect["width"] <= 0 or rect["height"] <= 0:
                self.nodes.pop(node["id"], None)
                continue
            center = (rect["x"] + rect["width"] // 2, rect["y"] + rect["height"] // 2)
            role = "text" if fields.get("editable") is True else RULES["elements"].get(str(fields.get("role")).lower())
            if fields.get("enabled") is False or fields.get("sensitive") is False:
                role = "not-allowed"
            if len(self.nodes) >= 8192:
                self.nodes.clear()
            self.nodes[node["id"]] = center, role, time.monotonic()

    def _aim(self):
        entry = self.nodes.get(self.node)
        if entry and time.monotonic() - entry[2] <= 30:
            return entry[:2]
        return None, None

    def _gesture(self, point, kind, button="left", count=1, direction=None):
        if kind == "press":
            self.held, self.moved = True, False
        elif kind == "drag":
            self.moved |= self.point != point
            self.held = True
        elif kind == "release":
            if not self.held:
                return None
            self.held = False
            if self.moved:
                kind = "drop"
        if kind in ("click", "scroll"):
            self.pulsed = True
        self.point = point
        return {
            "kind": kind,
            "point": point,
            "count": count,
            "button": button,
            "direction": direction,
            "physical": True,
            "role": self.role,
        }

    def notice(self, event):
        name, *args = event
        if name == "observation":
            self._index(_published_rows(args[0]))
            return None
        if name in ("press", "drag", "click", "scroll"):
            x, y, *options = args
            return self._gesture((x, y), name, *options)
        # Late target or dispatch notices must not interrupt a hold or repeat a pulse.
        if name in ("context", "dispatch") and (self.held or self.pulsed):
            return None
        if name == "held":
            state, x, y, release = args
            if state == "holding" and x is not None and y is not None:
                point = (x, y)
                if not self.held or self.point != point:
                    return self._gesture(point, "drag" if self.held else "press")
                return None
            name = "release" if state in ("released", "expired") and release != "notDispatched" else "cancel"
        elif name == "release" and not args[0]:
            name = "cancel"
        if name == "cancel":
            self.held = self.moved = False
            self.point = None
            return {"kind": "cancel"}
        if name == "release":
            return self._gesture(self.point, "release")
        elif name == "read" and not args[0]:
            return {"kind": "hide"}
        elif name == "begin":
            self.kind, self.node, key, self.button, self.count, globally = args
            self.pulsed = False
            point, element = self._aim()
            self.role = RULES["intents"].get(self.kind) or RULES["keys"].get(key.lower()) or element
            if self.kind.startswith("drag_"):
                return None
            self.held = self.moved = False
            if self.role or point or globally:
                return {"kind": "begin", "point": point, "role": self.role, "globalInput": globally}
        elif name == "context":
            node, editor, focused, native_role = args
            node = node or editor or focused
            if self.kind and node and self.node in (None, node):
                self.node = node
                point, element = self._aim()
                self.role = self.role or RULES["elements"].get(str(native_role).lower()) or element
                if point and self.role:
                    return {"kind": "begin", "point": point, "role": self.role}
        elif name == "dispatch" and args[0] == "dispatched" and self.kind == "click":
            point, _ = self._aim()
            if point:
                self.pulsed = True
                return {"kind": "click", "point": point, "count": self.count, "button": self.button, "role": self.role}
        elif name == "finish":
            self.role = self.kind = self.node = None
            return {"kind": "finish"}
        return None


def launch():
    # Reuse exactly the installed payload even under the bundled driver's python -I.
    bootstrap = (
        "import sys; sys.path.insert(0,sys.argv.pop(1)); "
        "from computer_use_linux.agent_pointer.display import bind_parent; "
        "bind_parent(int(sys.argv.pop(1))); "
        "from computer_use_linux.agent_pointer.display import main; main()"
    )
    process = subprocess.Popen(
        [sys.executable, "-I", "-c", bootstrap, str(Path(__file__).resolve().parents[2]), str(os.getpid())],
        close_fds=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        bufsize=0,
    )
    os.set_blocking(process.stdin.fileno(), False)
    return process


def _retire(process):
    # Only this daemon owns child I/O and reaping. The driver never joins it.
    try:
        process.stdin.close()
        process.kill()
        process.wait()
    finally:
        atexit.unregister(process.kill)


def _hide_still_pending(process, written):
    # Only the subscriber queries its own pipe, after the read has finished.
    # The hide is the last frame. An empty pipe means it was consumed. If
    # everything is pending, the renderer hasn't drawn its first frame yet.
    try:
        import fcntl
        import termios

        count = fcntl.ioctl(process.stdin.fileno(), termios.FIONREAD, bytes(4))
        return 0 < int.from_bytes(count, sys.byteorder) < written
    except (ImportError, OSError):
        return False


def forward(take):
    notices = Notices()
    process = None
    written, last = 0, None
    try:
        while True:
            event = take()
            if event == ("close",):
                return
            try:
                notice = notices.notice(event)
                if not notice:
                    continue
                if process is None:
                    if notice["kind"] in ("hide", "finish"):
                        continue
                    process = launch()
                    written, last = 0, None
                    # Even if the helper is suspended before its kernel death signal is armed,
                    # shutdown just signals it. Only the background worker ever waits for it.
                    atexit.register(process.kill)
                if last == "hide" and notice["kind"] == "finish" and _hide_still_pending(process, written):
                    stale, process = process, None
                    _retire(stale)
                    continue
                frame = json.dumps(notice, allow_nan=False).encode("ascii") + b"\n"
                if len(frame) <= 512:
                    # <= PIPE_BUF. No partial frames, even under back pressure.
                    try:
                        written += os.write(process.stdin.fileno(), frame)
                        last = notice["kind"]
                    except BlockingIOError:
                        # Drop intermediate motion. A lost hide or terminal frame
                        # could leave a stopped window on the screen indefinitely.
                        if notice["kind"] in ("hide", "release", "drop", "cancel"):
                            stale, process = process, None
                            _retire(stale)
            except (OSError, subprocess.SubprocessError):
                return
            except (KeyError, TypeError, ValueError, IndexError, AttributeError):
                continue
    finally:
        if process is not None:
            _retire(process)
