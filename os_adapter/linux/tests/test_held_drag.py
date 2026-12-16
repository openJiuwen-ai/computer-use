# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Real processes, pipes, clocks and flock; substituted XTEST event port.

These regressions establish lifetime/coordination behavior, not real desktop
delivery. The separate Xvfb test exercises the production XTEST connection.
"""

import importlib
import io
import json
import os
import select
import signal
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from computer_use.protocol.drag import decode_drag_state
from held_drag_test_support import load_linux_source

SOURCE = Path(__file__).resolve().parents[1] / "src"
load_linux_source()
drag = importlib.import_module("computer_use_linux.control.native_drag_session")
protocol = importlib.import_module("computer_use_linux.contracts.protocol")


def request(seconds=5):
    return protocol.Request(time.monotonic() + seconds, threading.Event())


def intent(kind, identifier, x=10, y=20, timeout=1000):
    params = {"gestureId": identifier}
    if kind != "drag_end":
        params.update(x=x, y=y)
    if kind == "drag_begin":
        params["timeoutMs"] = timeout
    return drag.drag_intent({"kind": kind, "parameters": params})


@pytest.fixture(name="scene")
def held_drag_scene(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("DISPLAY", ":test-held-input")
    log = tmp_path / "events.jsonl"
    modes = {"owner": "normal", "recovery": "normal", "delay": 0}

    def launch(channel, fd, recovery):
        command = [
            sys.executable,
            str(Path(__file__).with_name("held_input_fixture.py")),
            str(channel.fileno()),
            str(log),
            modes["recovery"] if recovery else modes["owner"],
            "release" if recovery else "owner",
            str(modes["delay"]),
        ]
        return subprocess.Popen(
            command,
            pass_fds=(channel.fileno(), fd),
            close_fds=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    backend = SimpleNamespace(desktop=SimpleNamespace(session_type="x11", can_input=True), stopped=threading.Event())
    manager = drag.NativeHeldDrag(backend, launch=launch)

    def events():
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    yield SimpleNamespace(manager=manager, modes=modes, events=events, identifier=str(uuid.uuid4()))
    manager.close()
    if manager.current and manager.current.fd is not None:
        # Tests of failed cleanup deliberately retain the quarantined lease.
        os.close(manager.current.fd)
        manager.current.fd = None


def complete(scene, timeout=4):
    assert scene.manager.current.completed.wait(timeout)
    return decode_drag_state(scene.manager.state({"gestureId": scene.identifier}))


def test_segmented_motion_keeps_one_pair_and_original_deadline(scene):
    m, identifier = scene.manager, scene.identifier
    m.execute(intent("drag_begin", identifier, timeout=5000), request())
    first = decode_drag_state(m.state({"gestureId": identifier}))
    m.execute(intent("drag_move", identifier, 88, 20), request())
    after = decode_drag_state(m.state({"gestureId": identifier}))
    assert after["state"] == "holding" and after["remainingMs"] < first["remainingMs"]
    assert after["position"] == {"x": 88, "y": 20}
    m.execute(intent("drag_end", identifier), request())
    state = complete(scene)
    assert state["state"] == "released" and state["endReason"] == "explicit_release"
    assert [e[0] for e in scene.events()].count(4) == 1
    assert [e[0] for e in scene.events()].count(5) == 1
    before = len(scene.events())
    assert m.execute(intent("drag_end", identifier), request())["accepted"] == 0
    with pytest.raises(protocol.Failure, match="ended"):
        m.execute(intent("drag_move", identifier, 90, 20), request())
    assert len(scene.events()) == before


def test_held_owner_finishes_while_the_subscriber_is_stalled(scene, monkeypatch):
    from computer_use_linux.__main__ import start_display
    from computer_use_linux.agent_pointer.publisher import Notices

    manager, identifier = scene.manager, scene.identifier
    desktop = manager.backend.desktop
    seen, resume, timed_out = threading.Event(), threading.Event(), threading.Event()

    def stalled(_self, _event):
        seen.set()
        if not resume.wait(4):
            timed_out.set()
        raise OSError("display disconnected")

    monkeypatch.delenv("COMPUTER_USE_POINTER", raising=False)
    monkeypatch.setattr(Notices, "notice", stalled)
    start_display(desktop)
    try:
        manager.execute(intent("drag_begin", identifier, timeout=5000), request())
        assert seen.wait(1)
        manager.execute(intent("drag_move", identifier, 88, 20), request())
        manager.execute(intent("drag_end", identifier), request())
        assert complete(scene)["endReason"] == "explicit_release"
        assert [event[0] for event in scene.events() if event[0] in (4, 5)] == [4, 5]
        assert not timed_out.is_set()
    finally:
        resume.set()
        desktop.activity.post("close")


def test_expiry_runs_without_further_calls_or_observation_progress(scene):
    scene.manager.execute(intent("drag_begin", scene.identifier), request())
    state = complete(scene)
    assert state["state"] == "expired" and state["remainingMs"] == 0
    events = scene.events()
    down, up = next(e for e in events if e[0] == 4), next(e for e in events if e[0] == 5)
    assert 0.9 <= up[4] - down[4] < 1.6


def test_same_desktop_lock_is_retained_across_rpc_and_crash_cleanup(scene):
    scene.modes.update(owner="crash_press", delay=0.5)
    with pytest.raises(protocol.Failure):
        scene.manager.execute(intent("drag_begin", scene.identifier, timeout=5000), request())
    # Recovery may already have completed before execute returns. Inspect the
    # same lease while recovery is deliberately paused using a separate probe.
    assert complete(scene)["state"] == "released"
    assert [e[0] for e in scene.events()].count(5) == 1


def test_lock_blocks_other_session_until_confirmed_release(scene):
    m = scene.manager
    m.execute(intent("drag_begin", scene.identifier, timeout=5000), request())
    with pytest.raises(protocol.Failure) as error:
        protocol.acquire_desktop_lease(request(0.08), m.identity)
    assert error.value.code == "deadline_exceeded"
    m.execute(intent("drag_end", scene.identifier), request())
    complete(scene)
    fd = protocol.acquire_desktop_lease(request(0.2), m.identity)
    os.close(fd)


def test_recovery_keeps_lock_after_owner_has_died(scene):
    scene.modes.update(owner="crash_press", delay=0.8)
    errors = []

    def begin():
        try:
            scene.manager.execute(intent("drag_begin", scene.identifier, timeout=5000), request())
        except protocol.Failure as error:
            errors.append(error)

    thread = threading.Thread(target=begin)
    thread.start()
    deadline = time.monotonic() + 2
    while not any(e[0] == 4 for e in scene.events()) and time.monotonic() < deadline:
        time.sleep(0.01)
    assert any(e[0] == 4 for e in scene.events())
    time.sleep(0.1)
    assert scene.manager.current.process.poll() is not None
    with pytest.raises(protocol.Failure, match="deadline"):
        protocol.acquire_desktop_lease(request(0.1), scene.manager.identity)
    thread.join(3)
    assert errors and complete(scene)["state"] == "released"


def test_unconfirmed_release_quarantines_domain_and_reports_unknown(scene):
    scene.modes.update(owner="fail_release", recovery="fail_release")
    scene.manager.execute(intent("drag_begin", scene.identifier, timeout=5000), request())
    result = scene.manager.execute(intent("drag_end", scene.identifier), request())
    assert result["error"]["code"] == "execution_unknown"
    state = complete(scene)
    assert state["state"] == "unknown" and state["endReason"] is None
    assert "could not be confirmed" in scene.manager.cleanup_failure(scene.identifier)
    assert "Injected XTEST release failure." in scene.manager.cleanup_failure(scene.identifier)
    with pytest.raises(protocol.Failure, match="deadline"):
        protocol.acquire_desktop_lease(request(0.1), scene.manager.identity)
    with pytest.raises(protocol.Failure, match="owns"):
        scene.manager.admit({"kind": "click", "parameters": {}}, True)


@pytest.mark.parametrize(
    ("mode", "message"),
    [
        ("error", "Injected begin failure"),
        ("wrong_id", "Unexpected App begin reply"),
        ("silent", "Timed out waiting for App owner reply"),
        ("progress", "Timed out waiting for App owner reply"),
        ("eof", "App owner disconnected before reply"),
    ],
)
def test_parent_fixture_requires_a_confirmed_begin_within_its_setup_budget(tmp_path, mode, message):
    # Exercise the existing parent entry point with a real owner subprocess;
    # replace only its reply stream to test setup failure, not input behavior.
    script = """
import importlib.util, json, sys, time
from pathlib import Path
path, log, mode = sys.argv[1:]
support_spec = importlib.util.spec_from_file_location(
    "held_drag_test_support", Path(path).with_name("held_drag_test_support.py")
)
support = importlib.util.module_from_spec(support_spec)
sys.modules["held_drag_test_support"] = support
support_spec.loader.exec_module(support)
spec = importlib.util.spec_from_file_location("app_fixture", path)
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
original = fixture.Frames
class SetupFrames:
    def __init__(self, channel):
        self.frames, self.ready = original(channel), False
    def read(self, timeout):
        if not self.ready:
            self.ready = True
            return self.frames.read(timeout)
        time.sleep(min(timeout, 0.01))
        if mode == "error":
            return {"event": "reply", "id": 1, "error": "Injected begin failure"}
        if mode == "wrong_id":
            return {"event": "reply", "id": 2, "state": {"state": "holding"}}
        if mode == "eof":
            raise EOFError("Injected owner EOF")
        return {"event": "progress"} if mode == "progress" else None
fixture.Frames = SetupFrames
sys.argv = [path, "0", log, "normal", "parent", json.dumps({"point": [110, 120]})]
fixture.main()
"""
    log = tmp_path / "setup-events.jsonl"
    process = subprocess.Popen(
        [sys.executable, "-c", script, str(Path(__file__).with_name("app_held_input_fixture.py")), str(log), mode],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        _stdout, stderr = process.communicate(b"x", timeout=5)
        assert process.returncode != 0
        assert not log.with_suffix(".ready.json").exists()
        assert message in stderr.decode()
    finally:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        process.communicate(timeout=2)


def test_read_and_status_are_allowed_but_other_writes_and_ids_are_not(scene):
    m = scene.manager
    m.execute(intent("drag_begin", scene.identifier), request())
    m.admit({"kind": "read", "parameters": {}}, False)
    assert m.state({"gestureId": str(uuid.uuid4())})["state"] == "unknown"
    with pytest.raises(protocol.Failure, match="owns"):
        m.admit({"kind": "click", "parameters": {}}, True)
    with pytest.raises(protocol.Failure, match="owns"):
        m.execute(intent("drag_end", str(uuid.uuid4())), request())
    assert m.state({"gestureId": scene.identifier})["state"] == "holding"


def test_reader_eof_releases_while_main_execution_is_idle_or_blocked(scene):
    from computer_use_linux.runtime.server import Server

    scene.manager.execute(intent("drag_begin", scene.identifier, timeout=5000), request())
    server = Server(None, source=io.BytesIO(b""), output=io.StringIO())
    server.native = SimpleNamespace(drags=scene.manager)
    # No call to Server.run or NativeExecution.close: only the reader advances.
    server._reader()  # pylint: disable=protected-access
    state = complete(scene)
    assert state["state"] == "released" and state["endReason"] == "connection_closed"


def test_reader_cancel_notifies_owner_without_execution_loop(scene):
    from computer_use_linux.runtime.server import Server

    begin_request = request()
    scene.manager.execute(intent("drag_begin", scene.identifier, timeout=5000), begin_request)

    class WaitingSource:
        sent = False

        def readline(self, _limit):
            if not self.sent:
                self.sent = True
                return b'{"version":6,"session":"test","cancel":1}\n'
            assert scene.manager.current.completed.wait(2)
            return b""

    server = Server(None, source=WaitingSource(), output=io.StringIO())
    server.native = SimpleNamespace(drags=scene.manager)
    server.version, server.session = 6, "test"
    server.pending[1] = [begin_request]
    # Read cancellation directly; Server.run would also advance the execution loop.
    server._reader()  # pylint: disable=protected-access
    assert complete(scene)["endReason"] == "cancelled"
    assert sum(event[0] == 5 for event in scene.events()) == 1


@contextmanager
def cancellation_stream(manager, context, *, queued=False):
    from computer_use_linux.runtime.server import Server

    processed, eof = threading.Event(), threading.Event()
    frames = []
    if queued:
        frames.append({"version": 6, "session": "test", "id": 2, "method": "read", "params": {}, "timeoutMs": 5000})
    frames.append({"version": 6, "session": "test", "cancel": 2})
    lines = iter((json.dumps(frame) + "\n").encode() for frame in frames)

    class OpenSource:
        @staticmethod
        def readline(_limit):
            line = next(lines, None)
            if line is not None:
                return line
            processed.set()
            assert eof.wait(5), "Test did not finish before its open-stream bound"
            return b""

    server = Server(None, source=OpenSource(), output=io.StringIO())
    server.native = SimpleNamespace(drags=manager)
    server.version, server.session = 6, "test"
    if not queued:
        server.pending[2] = [context]
    # Keep only the reader active to isolate cancellation from the execution loop.
    reader = threading.Thread(target=server._reader)  # pylint: disable=protected-access
    reader.start()
    try:
        yield server, processed
    finally:
        eof.set()
        reader.join(3)
        assert not reader.is_alive() and server.fatal is None


@pytest.mark.parametrize("cancelled_request", ["read", "queued", "previous_gesture"])
def test_reader_cancel_does_not_release_an_unrelated_gesture(scene, cancelled_request):
    cancelled = request()
    if cancelled_request == "previous_gesture":
        scene.manager.execute(intent("drag_begin", scene.identifier, timeout=5000), cancelled)
        scene.manager.execute(intent("drag_end", scene.identifier), request())
        complete(scene)
        scene.identifier = str(uuid.uuid4())
    scene.manager.execute(intent("drag_begin", scene.identifier, timeout=5000), request())
    releases_before = sum(event[0] == 5 for event in scene.events())
    with cancellation_stream(scene.manager, cancelled, queued=cancelled_request == "queued") as (server, processed):
        assert processed.wait(2)
        assert server.pending[2][0].cancelled.is_set()
        assert not scene.manager.current.completed.wait(0.4)
        assert scene.manager.state({"gestureId": scene.identifier})["state"] == "holding"
        assert sum(event[0] == 5 for event in scene.events()) == releases_before
    # EOF remains session-wide and still pairs the untouched current gesture.
    assert complete(scene)["endReason"] == "connection_closed"
    assert sum(event[0] == 5 for event in scene.events()) == releases_before + 1


def test_cancel_before_owner_binding_is_completed_by_the_admitted_call(scene, monkeypatch):
    creating, continue_launch = threading.Event(), threading.Event()
    original_launch, context, errors = scene.manager.launch, request(), []

    def launch(*args):
        creating.set()
        assert continue_launch.wait(3)
        return original_launch(*args)

    monkeypatch.setattr(scene.manager, "launch", launch)

    def begin():
        try:
            scene.manager.execute(intent("drag_begin", scene.identifier, timeout=5000), context)
        except protocol.Failure as error:
            errors.append(error)

    execution = threading.Thread(target=begin)
    execution.start()
    try:
        assert creating.wait(2)
        with cancellation_stream(scene.manager, context) as (_server, processed):
            try:
                assert processed.wait(1), "Cancel of an unbound request blocked behind owner creation"
                assert context.cancelled.is_set()
            finally:
                continue_launch.set()
            execution.join(3)
            assert not execution.is_alive()
            assert errors and errors[0].code == "cancelled"
            assert scene.manager.current.completed.wait(2)
            assert not any(event[0] in (4, 5) for event in scene.events())
    finally:
        continue_launch.set()
        execution.join(3)


def test_stop_signal_is_observed_by_supervisor_without_main_execution(scene):
    scene.manager.execute(intent("drag_begin", scene.identifier, timeout=5000), request())
    scene.manager.backend.stopped.set()
    assert complete(scene)["endReason"] == "connection_closed"


def test_parent_death_closes_control_pipe_and_child_releases_before_lease(scene, tmp_path):
    log = tmp_path / "orphan-events.jsonl"
    process = subprocess.Popen(
        [sys.executable, str(Path(__file__).with_name("held_input_fixture.py")), "parent", str(log)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        assert select.select([process.stdout], [], [], 5)[0]
        assert "owner" in json.loads(process.stdout.readline())
        process.kill()
        process.wait(timeout=2)
        # The owner inherited the *same* lease, so parent death cannot unlock
        # before the child's EOF path has paired its physical release.
        fd = protocol.acquire_desktop_lease(request(3), scene.manager.identity)
        os.close(fd)
        trace = [json.loads(line) for line in log.read_text().splitlines()]
        assert [e[0] for e in trace].count(4) == 1
        assert [e[0] for e in trace].count(5) == 1
        assert next(e for e in trace if e[0] == 5)[4] - next(e for e in trace if e[0] == 4)[4] < 2
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=2)


def test_blocked_input_owner_has_independent_watchdog_and_recovery(scene):
    scene.modes["owner"] = "block_motion"
    with pytest.raises(protocol.Failure):
        scene.manager.execute(intent("drag_begin", scene.identifier), request())
    assert complete(scene)["state"] == "expired"
    assert [e[0] for e in scene.events()].count(5) == 1


def test_wayland_and_missing_xtest_do_not_advertise_held_route():
    for desktop in (
        SimpleNamespace(session_type="wayland", can_input=False),
        SimpleNamespace(session_type="x11", can_input=False),
    ):
        manager = drag.NativeHeldDrag(SimpleNamespace(desktop=desktop))
        assert not manager.supported
        with pytest.raises(protocol.Failure) as error:
            manager.admit(intent("drag_begin", str(uuid.uuid4())), True, global_input=True)
        assert error.value.code == "unsupported_operation"


def global_receipt(scene, *, x=10, seconds=5, authorized=True):
    from computer_use_linux.control.native_global_input import NativeGlobalInput
    from computer_use_linux.runtime.native_operation import NativeOperation

    desktop = scene.manager.backend.desktop
    desktop.keys, desktop.buttons, desktop.allow_global_input = set(), set(), authorized
    backend = SimpleNamespace(desktop=desktop, ensure_unlocked=lambda: None)
    unit = NativeGlobalInput(backend)
    unit.drags = scene.manager
    operation = NativeOperation(
        {"session": "test", "global": True},
        time.monotonic() + seconds,
        intent("drag_begin", scene.identifier, x=x),
        writable=True,
    )
    result = unit.execute(
        operation,
        {"kind": "global_input", "primitiveId": "global", "target": operation.target, "foreground": False},
        request(seconds),
    )
    return result, operation


@pytest.mark.parametrize("mode,x", [("normal", 1200), ("busy", 10)])
def test_known_prepress_failure_is_not_dispatched_and_needs_no_cleanup(scene, mode, x):
    scene.modes["owner"] = mode
    receipt, operation = global_receipt(scene, x=x)
    assert receipt["dispatch"] == "notDispatched" and not operation.dispatched
    assert receipt["cleanup"] == "complete" and receipt["errorCode"] is not None
    assert scene.events() == []
    assert complete(scene)["state"] == "unknown"


def test_lease_acquisition_failure_does_not_claim_possible_input(scene):
    fd = protocol.acquire_desktop_lease(request(), scene.manager.identity)
    try:
        receipt, operation = global_receipt(scene, seconds=0.08)
        assert receipt["dispatch"] == "notDispatched" and not operation.dispatched
        assert receipt["errorCode"] == "deadline_exceeded" and receipt["cleanup"] == "complete"
        assert scene.manager.current is None and scene.events() == []
    finally:
        os.close(fd)


def test_missing_global_authorization_does_not_start_held_owner(scene):
    receipt, operation = global_receipt(scene, authorized=False)
    assert receipt["dispatch"] == "notDispatched" and not operation.dispatched
    assert receipt["errorCode"] == "permission_required" and receipt["cleanup"] == "complete"
    assert scene.manager.current is None and scene.events() == []


def test_press_failure_pairs_release_without_claiming_dispatch_success(scene):
    scene.modes["owner"] = "fail_press"
    receipt, operation = global_receipt(scene)
    assert operation.dispatched and receipt["dispatch"] == "partial"
    assert receipt["errorCode"] == "execution_unknown"
    assert complete(scene)["state"] == "released"
    assert [e[0] for e in scene.events()].count(4) == 1
    assert [e[0] for e in scene.events()].count(5) == 1


@pytest.mark.parametrize(
    "field,value",
    [("timeoutMs", 0), ("timeoutMs", 60001), ("timeoutMs", True), ("x", float("nan")), ("gestureId", "not-a-uuid")],
)
def test_bad_intent_rejected_before_dispatch(field, value):
    value_intent = intent("drag_begin", str(uuid.uuid4()))
    value_intent["parameters"][field] = value
    with pytest.raises(protocol.Failure):
        drag.drag_intent(value_intent)


@pytest.mark.parametrize("fail", [False, True])
def test_held_drag_feedback_requires_confirmed_release(scene, fail):
    from computer_use_linux.agent_pointer.publisher import Notices
    from computer_use_linux.contracts.activity import Activity

    notices, frames = Notices(), []
    manager, identifier = scene.manager, scene.identifier
    stream = manager.backend.desktop.activity = Activity()
    if fail:
        scene.modes.update(owner="fail_release", recovery="fail_release")
    manager.execute(intent("drag_begin", identifier, timeout=5000), request())
    manager.execute(intent("drag_move", identifier, 88, 20), request())
    result = manager.execute(intent("drag_end", identifier), request())
    state = complete(scene)
    assert state["state"] == ("unknown" if fail else "released")
    if fail:
        assert result["error"]["code"] == "execution_unknown"
    # Drain only after the gesture, including its release, has finished.
    stream.post("close")
    for event in iter(stream.take, ("close",)):
        frame = notices.notice(event)
        if frame:
            frames.append(frame["kind"])
    assert frames[0] == "press" and "drag" in frames
    assert frames[-1] == ("cancel" if fail else "drop")
    assert frames.count("drop") == int(not fail)
    assert not notices.held
