# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Session-owned held X11 input, with supervision independent of observation."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
import uuid
from collections import OrderedDict
from copy import deepcopy
from pathlib import Path

from computer_use_linux.contracts.protocol import (
    Failure,
    acquire_desktop_lease,
    fields,
    finite,
    integer,
    require,
    string,
)
from computer_use_linux.system.held_input_worker import Frames, send_frame
from computer_use_linux.windowing.desktop import coordination_identity

DRAG_INTENTS = ("drag_begin", "drag_move", "drag_end")


def gesture_id(value):
    string(value)
    try:
        uuid.UUID(value)
    except ValueError as error:
        raise Failure("gestureId must be a UUID.", "invalid_request") from error
    return value


def drag_intent(value, *, element=False):
    fields(value, ("kind", "parameters"))
    kind = value["kind"]
    require(kind in DRAG_INTENTS, "Invalid held drag intent.")
    keys = ("gestureId",) if kind == "drag_end" or element else ("gestureId", "x", "y")
    params = fields(value["parameters"], (*keys, "timeoutMs") if kind == "drag_begin" else keys)
    gesture_id(params["gestureId"])
    if kind != "drag_end" and not element:
        finite(params["x"])
        finite(params["y"])
    if kind == "drag_begin":
        integer(params["timeoutMs"], 1000, 60000)
    return deepcopy(value)


def unknown_state(identifier):
    return {
        "gestureId": identifier,
        "state": "unknown",
        "remainingMs": None,
        "timeoutMs": None,
        "endReason": None,
        "position": None,
        "sampledAtUptimeMs": time.monotonic() * 1000,
    }


class _Owner:
    """One process generation. Its lease outlives its process until confirmed UP."""

    def __init__(
        self, identifier, fd, launch, recover, stopped=None, scope=None, route=None, dispose=lambda: None, feedback=None
    ):
        self.identifier, self.fd, self.scope, self.route = identifier, fd, scope, route
        self.recover = recover
        self.feedback = feedback
        self.dispose = dispose
        self.stopped = stopped
        self.state = unknown_state(identifier)
        self.deadline = None
        self.armed = False
        self.release_entered = False
        self.confirmed = False
        self.completed = threading.Event()
        self.condition = threading.Condition()
        self.send_lock = threading.Lock()
        self.replies = {}
        self.sequence = 0
        self.failure = None
        self.stop_at = None
        self.terminal_at = None
        self.ready = False
        self.channel, child = socket.socketpair()
        try:
            self.process = launch(child, fd, False)
        except BaseException:
            self.dispose()
            self.channel.close()
            os.close(fd)
            self.fd = None
            raise
        finally:
            child.close()
        threading.Thread(target=self._supervise, name="x11-drag-supervisor", daemon=True).start()

    def send(self, value):
        with self.send_lock:
            send_frame(self.channel, value)

    def stop(self, reason):
        with self.condition:
            if self.confirmed or self.completed.is_set():
                return
            if self.stop_at is None:
                self.stop_at = time.monotonic()
        try:
            self.send({"action": "stop", "reason": reason})
        except OSError:
            # The supervisor handles EOF/process loss with its original lease.
            pass

    def call(self, action, params, ctx, on_dispatch):
        with self.condition:
            self.sequence += 1
            identifier = self.sequence
        try:
            with self.condition:
                while not self.ready:
                    ctx.check()
                    if self.completed.is_set():
                        raise Failure(self.failure or "Held input owner could not start.", "input_unavailable")
                    self.condition.wait(0.025)
            ctx.check()
            self.send({"id": identifier, "action": action, "parameters": params})
            # Until the owner replies, native transport entry is unknown. A
            # concrete reply replaces this provisional IPC-loss uncertainty.
            on_dispatch()
            with self.condition:
                while identifier not in self.replies:
                    ctx.check()
                    if self.completed.is_set():
                        raise Failure(self.failure or "Held input owner ended.", "execution_unknown", effect="possible")
                    self.condition.wait(0.025)
                return self.replies.pop(identifier)
        except BaseException:
            self.stop("cancelled" if ctx.cancelled.is_set() or ctx.stopped.is_set() else "operation_failed")
            raise

    def snapshot(self):
        with self.condition:
            result = deepcopy(self.state)
            now = time.monotonic()
            result["sampledAtUptimeMs"] = now * 1000
            if result["state"] == "holding" and self.deadline is not None:
                result["remainingMs"] = max(0, int((self.deadline - now) * 1000))
            if self.scope is not None:
                result["scope"] = "app"
            return result

    def _accept(self, frame):
        with self.condition:
            if frame["event"] == "ready":
                self.ready = True
            if "state" in frame:
                self.state = frame["state"]
                self.state["gestureId"] = self.identifier
                if self.route is not None and self.state.get("position") is not None:
                    self.route["point"] = [self.state["position"]["x"], self.state["position"]["y"]]
            if frame["event"] == "armed":
                self.armed = True
                self.deadline = (self.state["sampledAtUptimeMs"] + self.state["remainingMs"]) / 1000
            if frame["event"] == "releasing":
                self.release_entered = True
            if frame["event"] == "terminal":
                self.confirmed = self.state["state"] in ("released", "expired")
                self.terminal_at = time.monotonic()
            if frame["event"] == "reply":
                self.replies[frame["id"]] = frame
            self.condition.notify_all()
        if frame["event"] == "releasing":
            self.send({"action": "release_ack"})
        elif self.feedback is not None and frame["event"] in ("progress", "terminal"):
            self._notify_held()

    def _notify_held(self):
        state = self.state
        if state.get("releaseDispatch") == "notDispatched":
            self.feedback(("cancel",))
        else:
            self.feedback(("held", state.get("state"), state.get("position")))

    def _supervise(self):
        frames = Frames(self.channel)
        try:
            while True:
                frame = frames.read(0.025)
                if frame is not None:
                    self._accept(frame)
                now = time.monotonic()
                if self.stopped is not None and self.stopped.is_set():
                    self.stop("connection_closed")
                if self.terminal_at is not None and now - self.terminal_at >= 0.25:
                    break
                # Independent watchdog also bounds a blocked X sync in the
                # input owner; ordinary expiry is handled inside the owner.
                limit = self.stop_at + 1 if self.stop_at is not None else None
                if self.deadline is not None:
                    limit = min(limit, self.deadline + 1) if limit else self.deadline + 1
                if limit is not None and now >= limit and not self.confirmed:
                    self.failure = "Held input owner did not complete bounded cleanup."
                    break
        except (EOFError, OSError, ValueError) as error:
            self.failure = self.failure or str(error) or "Held input owner disconnected."
        finally:
            # Fence the old generation before opening any recovery connection.
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait()
            if self.armed and not self.confirmed:
                try:
                    if self.scope is not None and self.release_entered:
                        raise Failure("Application mouse-up may already be dispatched; recovery cannot replay it.",
                                      "execution_unknown", effect="possible")
                    recovered = self.recover(self.fd)
                    position = recovered
                    with self.condition:
                        if isinstance(recovered, dict) and "releaseDispatch" in recovered:
                            position = recovered.get("position")
                            self.state["releaseDispatch"] = recovered["releaseDispatch"]
                        reason = (
                            "expired" if self.deadline and time.monotonic() >= self.deadline else "operation_failed"
                        )
                        self.state.update(
                            state="expired" if reason == "expired" else "released", remainingMs=0, endReason=reason
                        )
                        if position is not None:
                            self.state["position"] = position
                        self.confirmed = True
                except Exception as error:  # noqa: BLE001 - retain lease on any provider cleanup failure
                    self.failure = f"Held-input recovery could not be confirmed: {error}"
                    with self.condition:
                        release = getattr(error, "release_dispatch", self.state.get("releaseDispatch"))
                        self.state = unknown_state(self.identifier)
                        if self.scope is not None:
                            self.state.update(scope="app", releaseDispatch=release)
            if self.confirmed or not self.armed:
                os.close(self.fd)
                self.fd = None
            self.channel.close()
            self.dispose()
            with self.condition:
                self.completed.set()
                self.condition.notify_all()
            if self.feedback is not None and self.terminal_at is None:
                self._notify_held()


class NativeHeldDrag:
    def __init__(self, backend, *, launch=None, recover=None):
        self.backend = backend
        self.identity = (
            coordination_identity(backend.desktop) if hasattr(backend.desktop, "session_type") else "accessibility"
        )
        self.display = os.environ.get("DISPLAY", "")
        self.environment = os.environ.copy()
        self.launch = launch or self._launch
        self.recover = recover or self._recover
        self.lock = threading.RLock()
        self.current = None
        self.finished = OrderedDict()
        self.finished_scopes = {}
        self.closed = False

    @property
    def supported(self):
        return getattr(self.backend.desktop, "session_type", None) == "x11" and getattr(
            self.backend.desktop, "can_input", False
        )

    @property
    def app_supported(self):
        return (getattr(self.backend.desktop, "session_type", None) == "x11"
                and getattr(self.backend.desktop, "can_app_drag", False))

    def _launch(self, channel, lease_fd, recovery, *, app_route=None):
        environment = self.environment.copy()
        environment["DISPLAY"] = self.display
        # Bundled drivers run as `python -I <runtime-directory>`; their package
        # and vendored dependencies are not necessarily installed in Python's
        # site-packages. Reuse exactly that trusted payload, including under -I.
        bootstrap = (
            "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); "
            "runpy.run_module('computer_use_linux.system.held_input_worker',run_name='__main__')"
        )
        command = [
            sys.executable,
            "-I",
            "-c",
            bootstrap,
            str(Path(__file__).resolve().parents[2]),
            str(channel.fileno()),
        ]
        if recovery:
            command.append("release")
        if app_route is not None:
            command.extend(("--app", json.dumps(app_route)))
        return subprocess.Popen(
            command,
            pass_fds=(channel.fileno(), lease_fd),
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=environment,
        )

    def _recover(self, fd, *, launch=None):
        parent, child = socket.socketpair()
        process = None
        try:
            process = (launch or self.launch)(child, fd, True)
            child.close()
            frames, deadline = Frames(parent), time.monotonic() + 2
            while time.monotonic() < deadline:
                frame = frames.read(min(0.05, deadline - time.monotonic()))
                if frame and frame.get("event") == "recovered":
                    if frame.get("error"):
                        error = Failure(frame["error"], "execution_unknown", effect="possible")
                        error.release_dispatch = frame.get("releaseDispatch")
                        raise error
                    return frame if "releaseDispatch" in frame else frame.get("position")
            raise Failure("X11 release recovery timed out.", "execution_unknown", effect="possible")
        finally:
            child.close()
            parent.close()
            if process is not None:
                if process.poll() is None:
                    process.kill()
                process.wait()

    @staticmethod
    def _app_witness(route):
        from computer_use_linux.system.app_drag_pointer import AppDragWitness

        return AppDragWitness(route)

    def _retire(self):
        if self.current is not None and self.current.completed.is_set() and self.current.fd is None:
            self.finished[self.current.identifier] = self.current.snapshot()
            self.finished_scopes[self.current.identifier] = self.current.scope
            self.current = None
            while len(self.finished) > 32:
                old, _ = self.finished.popitem(last=False)
                self.finished_scopes.pop(old, None)

    def admit(self, intent, writable, *, global_input=False, scope=None):
        if not writable:
            return
        kind = intent["kind"]
        staged = kind in DRAG_INTENTS
        if staged:
            require(global_input or scope is not None, "Held drag requires explicit global or original App scope.")
            require(self.supported if global_input else self.app_supported,
                    "This desktop has no requested held input route.", "unsupported_operation")
        with self.lock:
            if self.current is not None and self.current.confirmed:
                self.current.completed.wait(0.3)
            self._retire()
            identifier = intent["parameters"].get("gestureId") if staged else None
            if self.current is not None:
                require(
                    not self.current.confirmed or kind == "drag_end",
                    "Drag gesture has ended; no input sent.",
                    "stale_target",
                )
                require(
                    staged
                    and identifier == self.current.identifier
                    and scope == self.current.scope
                    and kind in ("drag_move", "drag_end")
                    and not self.current.completed.is_set(),
                    "A held drag owns this desktop; release it before another write.",
                    "invalid_request",
                )
                return
            if kind == "drag_end" and identifier in self.finished:
                require(scope == self.finished_scopes[identifier], "Drag scope changed.", "stale_target")
                return
            require(
                kind not in ("drag_move", "drag_end") and not (staged and identifier in self.finished),
                "Drag gesture has ended or is unknown; no input sent.",
                "stale_target",
            )

    def execute(self, intent, ctx, *, on_dispatch=lambda: None, scope=None, app_route=None):
        self.admit(intent, True, global_input=scope is None, scope=scope)
        kind, params = intent["kind"], intent["parameters"]
        if kind == "drag_begin" and scope is not None:
            require(app_route is not None, "App drag requires its original native receiver.")
        if kind == "drag_begin":
            fd = acquire_desktop_lease(ctx, self.identity)
            with self.lock:
                if self.closed or ctx.stopped.is_set() or ctx.cancelled.is_set():
                    os.close(fd)
                    raise Failure("Input connection closed before press.", "cancelled")
                launch, recover = self.launch, self.recover

                def dispose():
                    pass

                if scope is not None:
                    witness = None

                    def launch(channel, lease, recovery):
                        nonlocal witness
                        if not recovery:
                            witness = self._app_witness(app_route)
                        return self._launch(channel, lease, recovery, app_route=app_route)

                    def recover(lease):
                        if not witness.check():
                            return {"releaseDispatch": "notDispatched"}
                        return self._recover(lease, launch=launch)

                    def dispose():
                        if witness is not None:
                            witness.close()

                self.current = _Owner(
                    params["gestureId"], fd, launch, recover, getattr(self.backend, "stopped", None),
                    scope, app_route, dispose, feedback=getattr(self.backend.desktop, "notify_pointer", None)
                )
                owner = self.current
        else:
            with self.lock:
                owner = self.current
            if owner is None:
                return {"accepted": 0, "entered": False}
        ctx.held_gesture = owner.identifier
        return owner.call(
            {"drag_begin": "begin", "drag_move": "move", "drag_end": "end"}[kind], params, ctx, on_dispatch
        )

    def state(self, params):
        fields(params, ("gestureId",))
        identifier = gesture_id(params["gestureId"])
        with self.lock:
            self._retire()
            if self.current is not None and self.current.identifier == identifier:
                return self.current.snapshot()
            result = deepcopy(self.finished.get(identifier, unknown_state(identifier)))
            result["sampledAtUptimeMs"] = time.monotonic() * 1000
            return result

    def cleanup_failure(self, identifier):
        with self.lock:
            owner = self.current
            if owner is None or owner.identifier != identifier:
                return None
            if owner.completed.is_set() and owner.fd is not None:
                return owner.failure
        return None

    def cleanup_complete(self, identifier):
        with self.lock:
            if identifier in self.finished:
                return True
            owner = self.current
            return (
                owner is not None
                and owner.identifier == identifier
                and (owner.confirmed or owner.completed.is_set() and owner.fd is None)
            )

    def interrupt(self, reason, *, close=False, identifier=None):
        """Reader-safe; never waits for the AX/capture execution thread."""
        with self.lock:
            if close:
                self.closed = True
            owner = self.current
        if owner is not None and (identifier is None or owner.identifier == identifier):
            owner.stop(reason)

    def close(self):
        self.interrupt("connection_closed", close=True)
        with self.lock:
            owner = self.current
        if owner is not None:
            owner.completed.wait(3.5)
