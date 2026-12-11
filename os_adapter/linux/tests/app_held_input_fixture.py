# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Subprocess-only App transport fixture; no display or global input APIs."""

import json
import socket
import subprocess
import sys
import time

# Documented low-level process exit deliberately bypasses fixture cleanup.
from os import _exit as exit_process
from pathlib import Path
from types import SimpleNamespace

from held_drag_test_support import load_linux_source

# Load this checkout before importing backend modules, including in subprocess fixtures.
load_linux_source()
from computer_use_linux.contracts.protocol import Failure  # noqa: E402
from computer_use_linux.system.held_input_worker import Frames, HeldInputWorker, send_frame  # noqa: E402


class Port:
    directed = True
    xlib = SimpleNamespace(MotionNotify=6, ButtonPress=4, ButtonRelease=5, EnterNotify=7, LeaveNotify=8)

    def __init__(self, path, mode, route):
        self.path, self.mode, self.route, self.pressed = path, mode, route, False
        self.preflights = 0
        self.packet_counts = {}
        self.release_dispatch = None

    def pointer_preflight(self, _kind, _points):
        self.preflights += 1
        if self.mode == "fail_preflight" and self.preflights > 1:
            raise Failure("Directed move failed before transport entry.", "input_unavailable")

    def require_idle_input(self):
        pass

    def _packet(self, kind, detail, x, y):
        before_send = getattr(self, "before_send", None)
        if before_send is not None:
            before_send(kind)
        with open(self.path, "a", encoding="utf-8") as log:
            log.write(
                json.dumps(
                    {
                        "kind": kind,
                        "point": [x, y],
                        "route": self.route,
                        "time": time.monotonic(),
                        "transport": "process",
                        "mechanism": "XSendEvent",
                        "detail": detail,
                    }
                )
                + "\n"
            )
        if kind == 4:
            self.pressed = True
            if self.mode == "crash_press":
                exit_process(29)
        if kind == 6 and self.pressed and self.mode == "fail_move":
            raise Failure("Directed move failed after press.", "execution_unknown", effect="possible")
        if kind == 5 and self.mode == "fail_release":
            raise Failure("Directed release not confirmed.", "execution_unknown", effect="possible")
        if kind == 5 and self.mode == "crash_release":
            exit_process(29)
        if kind == 8 and self.mode == "fail_leave":
            raise Failure("Directed Leave not confirmed after successful UP.", "execution_unknown", effect="possible")
        if kind == 8 and self.mode == "crash_leave":
            exit_process(29)
        self.packet_counts[kind] = self.packet_counts.get(kind, 0) + 1
        return True

    def _event(self, kind, detail=0, x=0, y=0):
        if kind == 5 and self.mode == "gone":
            self.release_dispatch = "notDispatched"
            return False
        if kind == 5 and self.mode == "release_preflight":
            raise Failure("Directed release failed before transport entry.", "input_unavailable")
        if kind == 4:
            self._packet(7, 0, x, y)
        self._packet(kind, detail, x, y)
        if kind == 5:
            self.release_dispatch = "dispatched"
            self._packet(8, 0, x, y)
        return True

    def release(self):
        return self._event(5, 1, *self.route["point"])


def wait_for_event(frames, event):
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        try:
            frame = frames.read(max(0, deadline - time.monotonic()))
        except EOFError as error:
            raise RuntimeError(f"App owner disconnected before {event}.") from error
        if frame is not None and frame.get("event") == event:
            return frame
    raise RuntimeError(f"Timed out waiting for App owner {event}.")


def main():
    if sys.argv[4] == "parent":
        time.sleep(float(sys.argv[6]) if len(sys.argv) > 6 else 0)
        parent, child = socket.socketpair()
        owner = subprocess.Popen(
            [sys.executable, __file__, str(child.fileno()), sys.argv[2], "normal", "owner", sys.argv[5]],
            pass_fds=(child.fileno(),),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        )
        child.close()
        try:
            frames = Frames(parent)
            wait_for_event(frames, "ready")
            send_frame(
                parent,
                {
                    "id": 1,
                    "action": "begin",
                    "parameters": {
                        "gestureId": "01234567-89ab-cdef-0123-456789abcdef",
                        "x": 110,
                        "y": 120,
                        "timeoutMs": 5000,
                    },
                },
            )
            reply = wait_for_event(frames, "reply")
            if reply.get("id") != 1:
                raise RuntimeError(f"Unexpected App begin reply: {reply!r}")
            if reply.get("error"):
                raise RuntimeError(f"App begin failed: {reply['error']}")
            if reply.get("state", {}).get("state") != "holding":
                raise RuntimeError(f"App begin did not establish a held press: {reply!r}")
            Path(sys.argv[2]).with_suffix(".ready.json").write_text(json.dumps({"ownerPid": owner.pid}))
            if sys.stdin.buffer.read(1) != b"x":
                raise RuntimeError("Expected the parent-exit command after confirmed holding.")
            # Deliberately bypass cleanup only after confirmed holding: the
            # test verifies the surviving owner's real parent-death cleanup.
            exit_process(0)
        finally:
            parent.close()
            try:
                owner.wait(timeout=2)
            except subprocess.TimeoutExpired:
                owner.kill()
                owner.wait()
    channel = socket.socket(fileno=int(sys.argv[1]))
    port = Port(sys.argv[2], sys.argv[3], json.loads(sys.argv[5]))
    if sys.argv[4] == "release":
        try:
            sent = port.release()
            result = {"releaseDispatch": "dispatched" if sent else "notDispatched"}
        except Failure as error:
            result = {"releaseDispatch": port.release_dispatch, "error": str(error)}
        send_frame(channel, {"event": "recovered", **result})
    else:
        send_frame(channel, {"event": "ready"})
        HeldInputWorker(channel, port).run()
    channel.close()


if __name__ == "__main__":
    main()
