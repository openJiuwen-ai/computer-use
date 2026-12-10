# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Private X11 input owner. No AX/capture work or host-model loop runs here.

The inherited lease descriptor is deliberately kept open until process exit.
The supervisor holds another reference to the same open file description.
"""

from __future__ import annotations

import json
import math
import os
import select
import socket
import sys
import time

from computer_use_linux.contracts.protocol import Failure


def send_frame(channel, value):
    channel.sendall(json.dumps(value, allow_nan=False, separators=(",", ":")).encode() + b"\n")


class Frames:
    def __init__(self, channel):
        self.channel, self.buffer = channel, b""

    def read(self, timeout):
        if b"\n" not in self.buffer:
            if not select.select([self.channel], [], [], max(0, timeout))[0]:
                return None
            data = self.channel.recv(16384)
            if not data:
                raise EOFError
            self.buffer += data
            if len(self.buffer) > 65536:
                raise ValueError("Oversized private input command.")
            if b"\n" not in self.buffer:
                return None
        line, self.buffer = self.buffer.split(b"\n", 1)
        return json.loads(line)


class HeldInputWorker:
    """One gesture generation and one X connection, including its deadline."""

    def __init__(self, channel, desktop, *, clock=time.monotonic):
        self.channel, self.desktop, self.clock = channel, desktop, clock
        self.frames = Frames(channel)
        self.gesture = None
        self.deadline = None
        self.timeout_ms = None
        self.position = None
        self.owned = False
        self.ended = False
        self.reason = None
        self.accepted = 0
        self.entered = False
        self.cleanup_attempted = False
        self.cleanup_error = None
        self.release_dispatch = None
        self.release_entered = False
        self.parent_pid = os.getppid()
        self.input_accepted = self.cleanup_accepted = 0
        self.input_entered = self.cleanup_entered = False

    def snapshot(self):
        state = "holding" if self.owned else "expired" if self.reason == "expired" else "released"
        if self.timeout_ms is None or self.release_entered and self.owned:
            result = {
                "gestureId": self.gesture,
                "state": "unknown",
                "remainingMs": None,
                "timeoutMs": None,
                "endReason": None,
                "position": None,
                "sampledAtUptimeMs": self.clock() * 1000,
            }
            if getattr(self.desktop, "directed", False):
                result.update(scope="app", releaseDispatch=self.release_dispatch)
            return result
        result = {
            "gestureId": self.gesture,
            "state": state,
            "remainingMs": max(0, int((self.deadline - self.clock()) * 1000)) if self.owned else 0,
            "timeoutMs": self.timeout_ms,
            "endReason": self.reason,
            "position": {"x": self.position[0], "y": self.position[1]} if self.position else None,
            "sampledAtUptimeMs": self.clock() * 1000,
        }

        if getattr(self.desktop, "directed", False):
            result.update(scope="app", releaseDispatch=self.release_dispatch)
        return result

    def publish(self, event, **values):
        if event == "reply" and getattr(self.desktop, "directed", False):
            values.update(inputAccepted=self.input_accepted, cleanupAccepted=self.cleanup_accepted,
                          inputEntered=self.input_entered, cleanupEntered=self.cleanup_entered)
        send_frame(self.channel, dict(event=event, state=self.snapshot(), **values))

    def before_send(self, kind, cleanup):
        if kind == self.desktop.xlib.ButtonRelease:
            self.release_entered = True
            # The parent must record the attempt before the native API can
            # run, even when its watchdog kills an owner with unread frames.
            until = self.clock() + 0.5
            try:
                self.publish("releasing")
                while self.clock() < until:
                    frame = self.frames.read(min(0.025, until - self.clock()))
                    if frame is not None and frame["action"] == "release_ack":
                        break
                    if frame is not None and frame["action"] != "stop":
                        raise Failure("Unexpected App release acknowledgement.", "execution_unknown")
                else:
                    raise Failure("App release acknowledgement timed out; no mouse-up was replayed.",
                                  "execution_unknown")
            except (EOFError, OSError) as error:
                # This is an OS parent identity check, not a guess from EOF.
                # After reparenting the old supervisor cannot recover input;
                # the surviving owner may therefore finish this UP once.
                # Linux closes descriptors before reparenting children. EOF
                # can therefore precede the changed PPID; use only the
                # remaining acknowledgement budget to confirm parent death.
                while os.getppid() == self.parent_pid and self.clock() < until:
                    time.sleep(min(0.005, max(0, until - self.clock())))
                if os.getppid() == self.parent_pid:
                    raise Failure("App release acknowledgement disconnected.", "execution_unknown") from error
        self.entered = True
        if cleanup:
            self.cleanup_entered = True
        else:
            self.input_entered = True

    def event(self, kind, detail=0, point=None, *, cleanup=False):
        prior = self.entered, self.input_entered, self.cleanup_entered
        if getattr(self.desktop, "directed", False):
            def before_send(actual=kind):
                return self.before_send(
                    actual, cleanup or actual == getattr(self.desktop.xlib, "LeaveNotify", None)
                )

            self.desktop.before_send = before_send
        else:
            self.entered = True
        x, y = point or self.position or (0, 0)
        counts = getattr(self.desktop, "packet_counts", None)
        before = dict(counts) if counts is not None else {}
        try:
            sent = self.desktop._event(kind, detail, x, y)  # pylint: disable=protected-access
        finally:
            if counts is not None:
                for packet, count in counts.items():
                    delta = count - before.get(packet, 0)
                    self.accepted += delta
                    if cleanup or packet == self.desktop.xlib.LeaveNotify:
                        self.cleanup_accepted += delta
                    else:
                        self.input_accepted += delta
                if kind == self.desktop.xlib.ButtonRelease:
                    self.release_dispatch = self.desktop.release_dispatch
        if sent is not False and counts is None:
            self.accepted += 1
            if cleanup:
                self.cleanup_accepted += 1
            else:
                self.input_accepted += 1
        elif sent is False:
            # An absent original App recipient is a known non-dispatch, not
            # uncertain transport entry. Keep any earlier packet evidence.
            self.entered, self.input_entered, self.cleanup_entered = prior
        if kind == self.desktop.xlib.ButtonRelease:
            self.release_dispatch = "notDispatched" if sent is False else "dispatched"
        if point is not None:
            self.position = point
        if self.owned and kind != self.desktop.xlib.ButtonRelease:
            self.publish("progress")

    def stop(self, reason, *, cleanup=True):
        if self.ended:
            return
        if self.owned:
            if self.release_entered:
                raise Failure("Application mouse-up was entered; failed termination cannot replay it.",
                              "execution_unknown", effect="possible")
            self.cleanup_attempted = True
            self.event(self.desktop.xlib.ButtonRelease, 1, cleanup=cleanup)
            self.owned = False
        self.reason, self.ended = reason, True
        self.publish("terminal")

    def check_live(self, wait=0):
        if self.deadline is not None and self.clock() >= self.deadline:
            self.stop("expired")
            raise Failure("Drag gesture expired; no further motion was sent.", "stale_target")
        try:
            command = self.frames.read(min(wait, max(0, self.deadline - self.clock())))
        except EOFError:
            self.stop("connection_closed")
            raise
        if command is not None:
            if command["action"] != "stop":
                raise Failure("Overlapping private drag commands.", "request_conflict")
            self.stop(command["reason"])
            raise Failure("Drag gesture cancelled.", "cancelled")
        if self.clock() >= self.deadline:
            self.stop("expired")
            raise Failure("Drag gesture expired; no further motion was sent.", "stale_target")

    def begin(self, params):
        self.gesture = params["gestureId"]
        plan = self.desktop.pointer_preflight("click", ((params["x"], params["y"]),))
        # Use preflight for range validation without depending on its plan shape.
        del plan
        point = (round(params["x"]), round(params["y"]))
        self.desktop.require_idle_input()
        self.event(self.desktop.xlib.MotionNotify, point=point)
        self.timeout_ms = params["timeoutMs"]
        self.deadline = self.clock() + self.timeout_ms / 1000
        # Journal ownership BEFORE transport entry, including a lost press reply.
        self.owned = True
        self.publish("armed")
        self.event(self.desktop.xlib.ButtonPress, 1)
        self.check_live(0.012)
        self.event(self.desktop.xlib.MotionNotify, point=point)

    def move(self, params):
        self.desktop.pointer_preflight("click", ((params["x"], params["y"]),))
        start, end = self.position, (round(params["x"]), round(params["y"]))
        steps = max(1, min(60, math.ceil(math.dist(start, end) / 8)))
        for step in range(1, steps + 1):
            self.check_live(0.012)
            point = tuple(round(a + (b - a) * step / steps) for a, b in zip(start, end))
            self.event(self.desktop.xlib.MotionNotify, point=point)

    def run(self):
        try:
            while not self.ended:
                wait = 0.05 if self.deadline is None else min(0.05, max(0, self.deadline - self.clock()))
                command = self.frames.read(wait)
                if self.deadline is not None and self.clock() >= self.deadline:
                    self.stop("expired")
                    break
                if command is None:
                    continue
                self.accepted, self.entered = 0, False
                self.input_accepted = self.cleanup_accepted = 0
                self.input_entered = self.cleanup_entered = False
                try:
                    action, params = command["action"], command.get("parameters", {})
                    if action == "begin" and self.gesture is None:
                        self.begin(params)
                    elif action == "move" and self.owned and params["gestureId"] == self.gesture:
                        self.move(params)
                    elif action == "end" and params["gestureId"] == self.gesture:
                        self.stop("explicit_release", cleanup=False)
                    elif action == "stop":
                        self.stop(command["reason"])
                    else:
                        raise Failure("The original held gesture is unavailable.", "stale_target")
                    self.publish("reply", id=command.get("id"), accepted=self.accepted, entered=self.entered)
                except Exception as error:  # noqa: BLE001 - provider exceptions must preserve the input prefix
                    try:
                        self.stop("operation_failed")
                    except Exception as cleanup_error:  # noqa: BLE001 - cleanup must not replace the original error
                        # Original dispatch failure is returned below; the
                        # supervisor separately reports failed paired cleanup.
                        self.cleanup_error = str(cleanup_error)
                    self.publish(
                        "reply",
                        id=command.get("id"),
                        accepted=self.accepted,
                        entered=self.entered,
                        cleanup="failed" if self.owned else "complete",
                        cleanupError=self.cleanup_error,
                        error={"code": getattr(error, "code", "execution_unknown"), "detail": str(error)},
                    )
                    break
        except EOFError:
            self.stop("connection_closed")
        finally:
            # A failed release stays owned: the supervisor retains the lease
            # and performs bounded recovery after this owner has exited.
            if not self.ended and not self.cleanup_attempted:
                self.stop("operation_failed")
            if getattr(self.desktop, "directed", False) and self.release_entered and not self.ended:
                try:
                    # Deadline/disconnect failures need the same known-UP
                    # fact as command replies when only Leave failed.
                    self.publish("termination_failed")
                except OSError:
                    pass  # A dead parent cannot receive further evidence.


def main():
    from computer_use_linux.system.x11 import X11

    channel = socket.socket(fileno=int(sys.argv[1]))
    desktop = None
    try:
        directed = "--app" in sys.argv
        desktop = X11(lambda _xid: None, allow_global_input=not directed)
        port = desktop
        if directed:
            from computer_use_linux.system.app_drag_pointer import AppDragPointer
            route = json.loads(sys.argv[sys.argv.index("--app") + 1])
            app_port = AppDragPointer(desktop, route)
            port = app_port
        if len(sys.argv) > 2 and sys.argv[2] == "release":
            if directed:
                try:
                    result = {"releaseDispatch": app_port.release(route["point"])}
                except Exception as error:  # noqa: BLE001 - retain an UP confirmed before failed Leave cleanup
                    result = {"releaseDispatch": app_port.release_dispatch, "error": str(error)}
                send_frame(channel, {"event": "recovered", **result})
            else:
                pointer = desktop.root.query_pointer()
                desktop._event(desktop.xlib.ButtonRelease, 1)  # pylint: disable=protected-access
                send_frame(channel, {"event": "recovered", "position": {"x": pointer.root_x, "y": pointer.root_y}})
        else:
            send_frame(channel, {"event": "ready"})
            HeldInputWorker(channel, port).run()
    finally:
        if desktop is not None:
            # Do not let X11.close replay a failed held release: ownership lives
            # in HeldInputWorker/the supervisor, not desktop.buttons.
            desktop.close()
        channel.close()


if __name__ == "__main__":
    main()
