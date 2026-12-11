# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Subprocess event port for lifecycle tests; deliberately not an X11 server."""

import json
import socket
import subprocess
import sys
import threading
import time
import uuid

# Documented low-level process exit deliberately bypasses fixture cleanup.
from os import _exit as exit_process
from types import SimpleNamespace

from held_drag_test_support import load_linux_source

# Load this checkout before importing backend modules, including in subprocess fixtures.
load_linux_source()
from computer_use_linux.contracts.protocol import Failure  # noqa: E402
from computer_use_linux.system.held_input_worker import HeldInputWorker, send_frame  # noqa: E402


class EventPort:
    xlib = SimpleNamespace(MotionNotify=6, ButtonPress=4, ButtonRelease=5)

    def __init__(self, path, mode):
        self.path, self.mode, self.pressed = path, mode, False

    def _event(self, kind, detail=0, x=0, y=0):
        with open(self.path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps([kind, detail, x, y, time.monotonic()]) + "\n")
        if kind == 4:
            self.pressed = True
            if self.mode == "crash_press":
                exit_process(29)
            if self.mode == "fail_press":
                raise Failure("Injected XTEST press failure.", "execution_unknown", effect="possible")
        if kind == 6 and self.pressed:
            if self.mode == "block_motion":
                time.sleep(20)
            if self.mode == "fail_move":
                raise Failure("Injected XTEST motion failure.", "execution_unknown", effect="possible")
        if kind == 5 and self.mode == "fail_release":
            raise Failure("Injected XTEST release failure.", "execution_unknown", effect="possible")

    def release(self):
        self._event(5, 1)

    @staticmethod
    def pointer_preflight(_kind, points):
        if any(not (0 <= coordinate < 1000) for point in points for coordinate in point):
            raise Failure("Outside desktop.", "invalid_request")

    def require_idle_input(self):
        if self.mode == "busy":
            raise Failure("Desktop already has physical input held.", "input_unavailable")


def main():
    channel = socket.socket(fileno=int(sys.argv[1]))
    desktop = EventPort(sys.argv[2], sys.argv[3])
    if sys.argv[4] == "release":
        time.sleep(float(sys.argv[5]))
        try:
            desktop.release()
            result = {}
        except Failure as error:
            result = {"error": str(error)}
        send_frame(channel, {"event": "recovered", **result})
    else:
        send_frame(channel, {"event": "ready"})
        HeldInputWorker(channel, desktop).run()
    channel.close()


def parent_fixture():
    from computer_use_linux.contracts.protocol import Request
    from computer_use_linux.control.native_drag_session import NativeHeldDrag

    def launch(channel, fd, recovery):
        return subprocess.Popen(
            [
                sys.executable,
                __file__,
                str(channel.fileno()),
                sys.argv[2],
                "normal",
                "release" if recovery else "owner",
                "0",
            ],
            pass_fds=(channel.fileno(), fd),
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    manager = NativeHeldDrag(
        SimpleNamespace(desktop=SimpleNamespace(session_type="x11", can_input=True)), launch=launch
    )
    identifier = str(uuid.uuid4())
    manager.execute(
        {"kind": "drag_begin", "parameters": {"gestureId": identifier, "x": 10, "y": 20, "timeoutMs": 5000}},
        Request(time.monotonic() + 5, threading.Event()),
    )
    # The parent reads one UTF-8 JSON frame from this pipe, not a diagnostic log.
    ready = (json.dumps({"owner": manager.current.process.pid}) + "\n").encode("utf-8")
    sys.stdout.buffer.write(ready)
    sys.stdout.buffer.flush()
    while True:
        time.sleep(10)


if __name__ == "__main__":
    parent_fixture() if sys.argv[1] == "parent" else main()
