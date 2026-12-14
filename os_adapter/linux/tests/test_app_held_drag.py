# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Real owner processes and deadlines; substituted directed X11 packet transport."""

import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from held_drag_test_support import load_linux_source

# Load this checkout before importing backend modules, including in subprocess fixtures.
load_linux_source()
from computer_use_linux.contracts.protocol import Failure, Request  # noqa: E402
from computer_use_linux.control.native_app_drag import NativeAppDrag  # noqa: E402
from computer_use_linux.control.native_drag_session import NativeHeldDrag  # noqa: E402
from computer_use_linux.system.app_drag_pointer import AppDragPointer, AppDragWitness  # noqa: E402
from computer_use_linux.system.held_input_worker import Frames, HeldInputWorker, send_frame  # noqa: E402

SCOPE = ("s", "instance", "window", "surface")
ROUTE = {"window": 20, "receiver": 21, "pid": 100, "start": "123", "chain": [20, 21], "point": [110, 120]}


def request():
    return Request(time.monotonic() + 5, threading.Event())


def intent(kind, identifier, timeout=5000, point=(110, 120)):
    parameters = {"gestureId": identifier}
    if kind != "drag_end":
        parameters.update(x=point[0], y=point[1])
    if kind == "drag_begin":
        parameters["timeoutMs"] = timeout
    return {"kind": kind, "parameters": parameters}


@pytest.fixture
def scene(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("DISPLAY", ":test-app-held")
    modes = {"owner": "normal", "recovery": "normal", "witness": True}
    log = tmp_path / "packets.jsonl"
    manager = NativeHeldDrag(
        SimpleNamespace(
            desktop=SimpleNamespace(session_type="x11", can_input=False, can_app_drag=True), stopped=threading.Event()
        )
    )

    def launch(channel, fd, recovery, *, app_route=None):
        assert app_route is not None, "App lifecycle attempted to enter the global input owner"
        return subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).with_name("app_held_input_fixture.py")),
                str(channel.fileno()),
                str(log),
                modes["recovery"] if recovery else modes["owner"],
                "release" if recovery else "owner",
                json.dumps(app_route),
            ],
            pass_fds=(channel.fileno(), fd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    monkeypatch.setattr(manager, "_launch", launch)
    monkeypatch.setattr(
        manager, "_app_witness", lambda _route: SimpleNamespace(check=lambda: modes["witness"], close=lambda: None)
    )
    yield SimpleNamespace(
        manager=manager,
        modes=modes,
        identifier=str(uuid.uuid4()),
        events=lambda: [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else [],
    )
    manager.close()
    if manager.current and manager.current.fd is not None:
        os.close(manager.current.fd)
        manager.current.fd = None


def execute(scene, kind, **kwargs):
    return scene.manager.execute(
        intent(kind, scene.identifier, **kwargs),
        request(),
        scope=SCOPE,
        app_route=dict(ROUTE) if kind == "drag_begin" else None,
    )


def completed(scene):
    assert scene.manager.current.completed.wait(4)
    return scene.manager.state({"gestureId": scene.identifier})


def test_directed_continuation_keeps_scope_pair_and_original_deadline(scene):
    execute(scene, "drag_begin")
    first = scene.manager.state({"gestureId": scene.identifier})
    execute(scene, "drag_move", point=(150, 140))
    second = scene.manager.state({"gestureId": scene.identifier})
    assert first["scope"] == second["scope"] == "app"
    assert second["position"] == {"x": 150, "y": 140} and second["remainingMs"] < first["remainingMs"]
    with pytest.raises(Failure):
        scene.manager.execute(
            intent("drag_move", scene.identifier), request(), scope=("s", "other", "window", "surface")
        )
    with pytest.raises(Failure):
        scene.manager.execute(intent("drag_move", scene.identifier), request())
    execute(scene, "drag_end")
    state = completed(scene)
    assert state["state"] == "released" and state["releaseDispatch"] == "dispatched"
    count = len(scene.events())
    assert execute(scene, "drag_end")["accepted"] == 0
    assert len(scene.events()) == count
    assert [e["kind"] for e in scene.events()].count(4) == 1
    assert [e["kind"] for e in scene.events()].count(5) == 1
    assert [e["kind"] for e in scene.events()].count(7) == 1
    assert [e["kind"] for e in scene.events()].count(8) == 1
    assert all(e["mechanism"] == "XSendEvent" and e["route"]["receiver"] == 21 for e in scene.events())


@pytest.mark.parametrize("reason", ["expired", "cancelled", "connection_closed"])
def test_directed_deadline_and_interrupt_cleanup_never_enter_global_owner(scene, reason):
    execute(scene, "drag_begin", timeout=1000 if reason == "expired" else 5000)
    if reason != "expired":
        scene.manager.interrupt(reason)
    state = completed(scene)
    assert state["endReason"] == reason and state["remainingMs"] == 0
    assert state["releaseDispatch"] == "dispatched"
    assert [e["kind"] for e in scene.events()].count(5) == 1
    assert [e["kind"] for e in scene.events()].count(8) == 1


def test_crashed_directed_owner_recovers_only_original_receiver(scene):
    scene.modes["owner"] = "crash_press"
    with pytest.raises(Failure):
        execute(scene, "drag_begin")
    state = completed(scene)
    assert state["state"] == "released" and state["releaseDispatch"] == "dispatched"
    releases = [e for e in scene.events() if e["kind"] == 5]
    assert len(releases) == 1 and releases[0]["route"]["receiver"] == 21


def test_crashed_directed_owner_releases_latest_virtual_position(scene):
    execute(scene, "drag_begin")
    execute(scene, "drag_move", point=(160, 170))
    scene.manager.current.process.kill()
    assert completed(scene)["releaseDispatch"] == "dispatched"
    releases = [event for event in scene.events() if event["kind"] == 5]
    assert len(releases) == 1 and releases[0]["point"] == [160, 170]


def test_crashed_owner_cannot_recover_to_a_receiver_retired_by_surviving_witness(scene):
    execute(scene, "drag_begin")
    scene.modes["witness"] = False
    scene.manager.current.process.kill()
    assert completed(scene)["releaseDispatch"] == "notDispatched"
    assert not any(event["kind"] == 5 for event in scene.events())


def test_lost_surviving_witness_quarantines_without_addressing_a_fresh_connection(scene, monkeypatch):
    def lost():
        raise Failure("Witness connection lost", "execution_unknown")

    monkeypatch.setattr(scene.manager, "_app_witness", lambda _route: SimpleNamespace(check=lost, close=lambda: None))
    execute(scene, "drag_begin")
    scene.manager.current.process.kill()
    assert completed(scene)["state"] == "unknown"
    assert scene.manager.cleanup_failure(scene.identifier)
    assert not any(event["kind"] == 5 for event in scene.events())


def test_disappeared_receiver_ends_without_release_to_replacement(scene):
    scene.modes["owner"] = "gone"
    execute(scene, "drag_begin")
    assert execute(scene, "drag_end")["accepted"] == 0
    state = completed(scene)
    assert state["state"] == "released" and state["releaseDispatch"] == "notDispatched"
    assert not any(e["kind"] == 5 for e in scene.events())


def test_partial_directed_failure_preserves_prefix_and_cleans_original_pair(scene):
    scene.modes["owner"] = "fail_move"
    result = execute(scene, "drag_begin")
    assert result["entered"] and result["accepted"] >= 2 and result["error"]["code"] == "execution_unknown"
    assert result["cleanup"] == "complete"
    assert completed(scene)["state"] == "released"
    assert [e["kind"] for e in scene.events()].count(4) == 1
    assert [e["kind"] for e in scene.events()].count(5) == 1


def test_unconfirmed_directed_cleanup_quarantines_domain(scene):
    scene.modes.update(owner="fail_release", recovery="fail_release")
    execute(scene, "drag_begin")
    result = execute(scene, "drag_end")
    assert result["cleanup"] == "failed"
    assert completed(scene)["state"] == "unknown"
    assert scene.manager.cleanup_failure(scene.identifier)


@pytest.mark.parametrize(
    "mode, ending", [("fail_release", "explicit"), ("crash_release", "explicit"), ("fail_release", "expired")]
)
def test_uncertain_directed_up_is_never_replayed_by_worker_or_recovery(scene, mode, ending):
    scene.modes["owner"] = mode
    execute(scene, "drag_begin", timeout=1000 if ending == "expired" else 5000)
    if ending == "explicit":
        try:
            execute(scene, "drag_end")
        except Failure:
            assert mode == "crash_release"
    assert completed(scene)["state"] == "unknown"
    assert scene.manager.cleanup_failure(scene.identifier)
    scene.manager.close()
    assert sum(event["kind"] == 5 for event in scene.events()) == 1


def test_release_failure_before_transport_entry_can_recover_once(scene):
    scene.modes["owner"] = "release_preflight"
    execute(scene, "drag_begin")
    execute(scene, "drag_end")
    assert completed(scene)["releaseDispatch"] == "dispatched"
    assert sum(event["kind"] == 5 for event in scene.events()) == 1


@pytest.mark.parametrize("ending", ["explicit", "expired", "crash_leave"])
def test_leave_failure_never_replays_confirmed_up_and_retains_dispatch_fact(scene, ending):
    scene.modes["owner"] = "crash_leave" if ending == "crash_leave" else "fail_leave"
    execute(scene, "drag_begin", timeout=1000 if ending == "expired" else 5000)
    if ending != "expired":
        try:
            result = execute(scene, "drag_end")
            assert result["cleanup"] == "failed"
            assert result["inputAccepted"] == 1 and result["cleanupAccepted"] == 0
            assert result["cleanupEntered"]
        except Failure:
            assert ending == "crash_leave"
    state = completed(scene)
    assert state["state"] == "unknown"
    assert state["releaseDispatch"] == (None if ending == "crash_leave" else "dispatched")
    assert scene.manager.cleanup_failure(scene.identifier)
    scene.manager.close()
    assert sum(event["kind"] == 5 for event in scene.events()) == 1
    assert sum(event["kind"] == 8 for event in scene.events()) == 1


def test_recovery_preserves_up_confirmation_when_leave_cleanup_fails(scene):
    scene.modes.update(owner="crash_press", recovery="fail_leave")
    with pytest.raises(Failure):
        execute(scene, "drag_begin")
    state = completed(scene)
    assert state["state"] == "unknown" and state["releaseDispatch"] == "dispatched"
    assert scene.manager.cleanup_failure(scene.identifier)
    assert sum(event["kind"] == 5 for event in scene.events()) == 1
    assert sum(event["kind"] == 8 for event in scene.events()) == 1


def test_directed_up_waits_for_parent_journal_ack_before_transport_entry(tmp_path):
    parent, child = socket.socketpair()
    log = tmp_path / "events.jsonl"
    process = subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__).with_name("app_held_input_fixture.py")),
            str(child.fileno()),
            str(log),
            "normal",
            "owner",
            json.dumps(ROUTE),
        ],
        pass_fds=(child.fileno(),),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    child.close()
    frames = Frames(parent)
    try:
        assert frames.read(2)["event"] == "ready"
        send_frame(
            parent, {"id": 1, "action": "begin", "parameters": intent("drag_begin", str(uuid.uuid4()))["parameters"]}
        )
        while frames.read(2)["event"] != "reply":
            pass
        send_frame(parent, {"id": 2, "action": "stop", "reason": "cancelled"})
        assert frames.read(2)["event"] == "releasing"
        # Deliberately leave the parent alive without acknowledging its journal.
        reply = frames.read(2)
        assert reply["cleanup"] == "failed" and reply["state"]["state"] == "unknown"
        process.wait(2)
        assert not any(json.loads(line)["kind"] == 5 for line in log.read_text().splitlines())
    finally:
        parent.close()
        if process.poll() is None:
            process.kill()
        process.wait()


@pytest.mark.parametrize("startup_delay", [0, 3.2])
def test_confirmed_parent_death_allows_surviving_owner_one_directed_up(tmp_path, startup_delay):
    log = tmp_path / "events.jsonl"
    stderr = (tmp_path / "fixture.log").open("wb")
    parent = subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__).with_name("app_held_input_fixture.py")),
            "0",
            str(log),
            "normal",
            "parent",
            json.dumps(ROUTE),
            str(startup_delay),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=stderr,
        start_new_session=True,
    )
    try:
        # Interpreter startup is setup, not the parent-death cleanup budget.
        # Wait until the real owner has confirmed the held press, then cause
        # actual parent exit; the UP/Leave still have the original 3s bound.
        ready, setup_until = log.with_suffix(".ready.json"), time.monotonic() + 10
        while not ready.exists() and time.monotonic() < setup_until:
            assert parent.poll() is None, (tmp_path / "fixture.log").read_text()
            time.sleep(0.01)
        assert ready.exists(), "Parent fixture never established the held press; see fixture.log"
        assert sum(json.loads(line)["kind"] == 4 for line in log.read_text().splitlines()) == 1
        died_at = time.monotonic()
        parent.stdin.write(b"x")
        parent.stdin.flush()
        assert parent.wait(3) == 0
        events = [json.loads(line) for line in log.read_text().splitlines()]
        while time.monotonic() < died_at + 3:
            events = [json.loads(line) for line in log.read_text().splitlines()]
            if any(event["kind"] == 8 for event in events):
                break
            time.sleep(0.01)
        assert sum(event["kind"] == 5 for event in events) == 1
        assert sum(event["kind"] == 8 for event in events) == 1
        assert all(died_at <= event["time"] <= died_at + 3 for event in events if event["kind"] in (5, 8))
    finally:
        try:
            os.killpg(parent.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        parent.wait(3)
        parent.stdin.close()
        stderr.close()


def test_cleanup_only_dispatch_does_not_claim_a_new_input_packet(scene, monkeypatch):
    scene.modes["owner"] = "fail_preflight"
    execute(scene, "drag_begin")
    unit = NativeAppDrag(SimpleNamespace(ax=None), None, None, None, scene.manager)
    monkeypatch.setattr(unit, "endpoint", lambda *_args: ((150, 140), None))
    target = dict(zip(("session", "instance", "rootWindow", "surface"), SCOPE), node=None, capture="image")
    operation = SimpleNamespace(
        target=target, intent=intent("drag_move", scene.identifier), dispatched=False, cleanup="complete"
    )
    result = unit.execute(
        operation, {"kind": "app_drag", "primitiveId": "app_drag", "target": target, "foreground": False}, request()
    )
    assert result["dispatch"] == "partial" and result["cleanup"] == "complete"
    effects = {effect["stage"]: effect["state"] for effect in result["impact"]["effects"]}
    assert effects == {"input": "notInvoked", "cleanup": "invoked"}
    assert completed(scene)["state"] == "released"


class BadWindow(Exception):
    pass


@pytest.fixture
def packet_port():
    packets, destroyed = [], set()
    windows = {}
    xlib = SimpleNamespace(
        MotionNotify=6,
        ButtonPress=4,
        ButtonRelease=5,
        EnterNotify=7,
        LeaveNotify=8,
        NotifyAncestor=0,
        NotifyNormal=0,
        CurrentTime=0,
        NONE=0,
        Button1Mask=256,
        StructureNotifyMask=1 << 17,
    )

    class Window:
        def __init__(self, xid, parent):
            self.id, self.parent = xid, parent
            windows[xid] = self

        def get_attributes(self):
            if self.id in destroyed:
                raise BadWindow()
            return SimpleNamespace(your_event_mask=0)

        def change_attributes(self, **_kwargs):
            pass

        def query_tree(self):
            return SimpleNamespace(parent=windows[self.parent])

        @staticmethod
        def translate_coords(_root, x, y):
            return SimpleNamespace(x=x - 100, y=y - 100)

        def send_event(self, packet, **options):
            packets.append((self.id, packet, options))

    root = Window(1, 1)
    Window(20, 1)
    Window(21, 20)
    process = SimpleNamespace(pid=100, process_start="123")
    desktop = SimpleNamespace(
        xlib=xlib,
        native=windows.__getitem__,
        info=lambda _id: process,
        pump=lambda: None,
        root=root,
        bad_window_error=BadWindow,
        d=SimpleNamespace(sync=lambda: None, pending_events=lambda: 0),
        close=lambda: None,
        events=SimpleNamespace(
            MotionNotify=lambda **kw: dict(kw, packet_kind=6),
            ButtonPress=lambda **kw: dict(kw, packet_kind=4),
            ButtonRelease=lambda **kw: dict(kw, packet_kind=5),
            EnterNotify=lambda **kw: dict(kw, packet_kind=7),
            LeaveNotify=lambda **kw: dict(kw, packet_kind=8),
        ),
    )
    port = AppDragPointer(desktop, dict(ROUTE))
    return port, packets, destroyed, process


def test_surviving_witness_remembers_destroy_even_when_xid_and_process_are_reused(packet_port):
    port, _, _, process = packet_port
    witness = AppDragWitness(dict(ROUTE), connect=lambda: port.desktop)
    try:
        assert witness.check()
        port.desktop.retire(21)
        # The provider reports the same PID/start and all XIDs are now live,
        # but the surviving connection has seen destruction of the original.
        assert process.process_start == ROUTE["start"]
        assert witness.check() is False
    finally:
        witness.close()


def test_actual_packet_builder_uses_original_client_coordinates_and_virtual_buttons(packet_port):
    port, packets, _, _ = packet_port
    # Exercise the packet builder directly: button masks and client coordinates are the test boundary.
    assert port._event(4, 1, 110, 120)  # pylint: disable=protected-access
    assert port._event(6, 0, 130, 145)  # pylint: disable=protected-access
    assert port.release((130, 145)) == "dispatched"
    assert [p[1]["packet_kind"] for p in packets] == [7, 4, 6, 5, 8]
    assert [p[1]["state"] for p in packets] == [0, 0, 256, 256, 0]
    assert [(p[1]["event_x"], p[1]["event_y"]) for p in packets] == [
        (10, 20), (10, 20), (30, 45), (30, 45), (30, 45)
    ]
    assert packets[0][1]["flags"] == packets[-1][1]["flags"] == 2  # same screen; no focus claim
    assert all(p[0] == 21 and p[2]["event_mask"] == 0 and p[2]["propagate"] is False for p in packets)


@pytest.mark.parametrize("parent_exits", [False, True])
def test_release_waits_for_reparent_after_socket_eof_within_original_ack_budget(packet_port, monkeypatch, parent_exits):
    port, packets, _, _ = packet_port
    clock = [0.0]
    monkeypatch.setattr(os, "getppid", lambda: 200 if parent_exits and clock[0] >= 0.015 else 100)
    monkeypatch.setattr(time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))

    def closed(_data):
        raise BrokenPipeError("Parent's file table closed before reparenting")

    worker = HeldInputWorker(SimpleNamespace(sendall=closed), port, clock=lambda: clock[0])
    if parent_exits:
        worker.event(5, 1, (110, 120))
        assert [packet[1]["packet_kind"] for packet in packets] == [5, 8]
        assert worker.release_dispatch == "dispatched"
        assert 0.015 <= clock[0] <= 0.5
    else:
        with pytest.raises(Failure, match="acknowledgement disconnected"):
            worker.event(5, 1, (110, 120))
        assert not packets and worker.release_dispatch is None
        assert clock[0] <= 0.5
    assert worker.release_entered


def test_destroyed_or_reused_process_cannot_receive_motion_or_cleanup(packet_port):
    port, packets, destroyed, process = packet_port
    # Start at the packet boundary to test identity validation before motion and cleanup.
    port._event(4, 1, 110, 120)  # pylint: disable=protected-access
    process.process_start = "replacement"
    with pytest.raises(Failure, match="process"):
        port._event(6, 0, 130, 145)  # pylint: disable=protected-access
    assert port.release((130, 145)) == "notDispatched"
    assert len(packets) == 2
    process.process_start = "123"
    destroyed.add(21)
    assert port.release((130, 145)) == "notDispatched"
    assert len(packets) == 2


def test_enter_dispatch_is_retained_if_original_receiver_disappears_before_press(packet_port, monkeypatch):
    port, packets, destroyed, _ = packet_port
    receiver = port.desktop.native(21)
    original = receiver.send_event

    def destroy_after_enter(packet, **options):
        original(packet, **options)
        if packet["packet_kind"] == 7:
            destroyed.add(21)

    monkeypatch.setattr(receiver, "send_event", destroy_after_enter)
    worker = HeldInputWorker(None, port)
    with pytest.raises(Failure, match="exists"):
        worker.event(4, 1, (110, 120))
    assert worker.accepted == worker.input_accepted == 1
    assert worker.input_entered and not worker.cleanup_entered
    assert port.release((110, 120)) == "notDispatched"
    assert [packet[1]["packet_kind"] for packet in packets] == [7]


def test_native_end_needs_no_window_capture_or_accessibility_provider(scene):
    execute(scene, "drag_begin")
    unit = NativeAppDrag(SimpleNamespace(ax=None), None, None, None, scene.manager)
    target = dict(zip(("session", "instance", "rootWindow", "surface"), SCOPE), node=None, capture=None)
    operation = SimpleNamespace(
        target=target, intent=intent("drag_end", scene.identifier), dispatched=False, cleanup="complete"
    )
    result = unit.execute(
        operation, {"kind": "app_drag", "primitiveId": "app_drag", "target": target, "foreground": False}, request()
    )
    assert result["dispatch"] == "dispatched" and result["cleanup"] == "complete"
    assert result["impact"]["effects"][0]["transport"] == "process"
    completed(scene)


def test_native_unit_wrong_scope_cannot_interrupt_the_original_hold(scene):
    execute(scene, "drag_begin")
    unit = NativeAppDrag(SimpleNamespace(ax=None), None, None, None, scene.manager)
    target = dict(zip(("session", "instance", "rootWindow", "surface"), SCOPE), node=None, capture=None)
    target["surface"] = "another-window"
    operation = SimpleNamespace(target=target, intent=intent("drag_end", scene.identifier),
                                dispatched=False, cleanup="complete")
    with pytest.raises(Failure):
        unit.execute(operation, {"kind": "app_drag", "primitiveId": "app_drag", "target": target,
                                 "foreground": False}, request())
    assert scene.manager.state({"gestureId": scene.identifier})["state"] == "holding"
    assert not any(event["kind"] == 5 for event in scene.events())
    execute(scene, "drag_end")
    completed(scene)


def test_native_missing_recipient_release_reports_no_transport_effect(scene):
    scene.modes["owner"] = "gone"
    execute(scene, "drag_begin")
    unit = NativeAppDrag(SimpleNamespace(ax=None), None, None, None, scene.manager)
    target = dict(zip(("session", "instance", "rootWindow", "surface"), SCOPE), node=None, capture=None)
    operation = SimpleNamespace(
        target=target, intent=intent("drag_end", scene.identifier), dispatched=False, cleanup="complete"
    )
    command = {"kind": "app_drag", "primitiveId": "app_drag", "target": target, "foreground": False}
    result = unit.execute(operation, command, request())
    assert result["dispatch"] == "notDispatched" and result["confirmation"] == "confirmed"
    assert result["impact"]["effects"][0]["state"] == "notInvoked"
    assert completed(scene)["releaseDispatch"] == "notDispatched"


def test_native_partial_failure_retains_directed_prefix_and_cleanup(scene, monkeypatch):
    scene.modes["owner"] = "fail_move"
    unit = NativeAppDrag(SimpleNamespace(ax=None, desktop=None), None, None, None, scene.manager)
    monkeypatch.setattr(unit, "endpoint", lambda *_args: ((110, 120), None))
    monkeypatch.setattr("computer_use_linux.control.native_app_drag.receiver_route", lambda *_args: dict(ROUTE))
    target = dict(zip(("session", "instance", "rootWindow", "surface"), SCOPE), node=None, capture="image")
    operation = SimpleNamespace(
        target=target, intent=intent("drag_begin", scene.identifier), dispatched=False, cleanup="complete"
    )
    command = {"kind": "app_drag", "primitiveId": "app_drag", "target": target, "foreground": False}
    result = unit.execute(operation, command, request())
    assert result["dispatch"] == "partial" and result["errorCode"] == "execution_unknown"
    assert result["cleanup"] == "complete"
    assert result["impact"]["effects"][0] == {
        "stage": "input",
        "device": "mouse",
        "transport": "process",
        "mechanism": "XSendEvent",
        "state": "invoked",
    }
    assert completed(scene)["state"] == "released"


def test_new_app_image_updates_geometry_without_rebinding_original_window():
    from computer_use_linux.system.x11 import X11

    original = SimpleNamespace(key=20, pid=100, process_start="123", rect=(100, 200, 600, 400))
    current = SimpleNamespace(key=20, pid=100, process_start="123", rect=(300, 400, 600, 400), mapped=True)
    selected = SimpleNamespace(alive=True)
    capture = SimpleNamespace(
        image={"width": 300, "height": 200}, transform=(100, 200, 2, 2), instance=selected, window=original
    )
    desktop = SimpleNamespace()

    def points(*args, **kwargs):
        return X11.points(desktop, *args, **kwargs)

    desktop.points = points
    captures = SimpleNamespace(input=lambda _target: SimpleNamespace(capture=capture))
    unit = NativeAppDrag(SimpleNamespace(ax=None, desktop=desktop), None, None, captures, None)
    unit.target = SimpleNamespace(window=lambda *_args: (selected, current))
    target = {"capture": "image"}
    assert unit.endpoint(target, {"x": 10, "y": 20}, request())[0] == (320, 440)
    capture.image = {"width": 600, "height": 400}
    capture.transform = (300, 400, 1, 1)
    assert unit.endpoint(target, {"x": 20, "y": 40}, request())[0] == (320, 440)
    current.key = 99
    with pytest.raises(Failure, match="identity"):
        unit.endpoint(target, {"x": 20, "y": 40}, request())


@pytest.mark.skipif(
    sys.platform != "linux" or os.environ.get("CUA_X11_NATIVE_TEST") != "1",
    reason="Requires explicitly selected isolated Linux X11 server.",
)
@pytest.mark.parametrize("ending", ["explicit", "expired", "crash", "destroyed", "reused"])
def test_real_directed_packets_do_not_change_system_pointer_buttons_or_focus(ending):
    from computer_use_linux.system.app_drag_pointer import receiver_route
    from computer_use_linux.system.x11 import X11
    from Xlib import X, Xatom, display
    from Xlib.protocol import request as xrequest

    observer = display.Display()
    root = observer.screen().root
    target = root.create_window(
        40,
        40,
        360,
        200,
        0,
        observer.screen().root_depth,
        X.InputOutput,
        X.CopyFromParent,
        override_redirect=True,
        event_mask=X.ButtonPressMask | X.ButtonReleaseMask | X.PointerMotionMask,
    )
    target.change_property(observer.intern_atom("_NET_WM_PID"), Xatom.CARDINAL, 32, [os.getpid()])
    target.map()
    other = root.create_window(
        440, 40, 200, 100, 0, observer.screen().root_depth, X.InputOutput, X.CopyFromParent, override_redirect=True
    )
    other.map()
    other.set_input_focus(X.RevertToParent, X.CurrentTime)
    observer.sync()
    native = X11(lambda _xid: None, allow_global_input=False)
    manager = NativeHeldDrag(SimpleNamespace(desktop=native, stopped=threading.Event()))
    identifier = str(uuid.uuid4())
    before = root.query_pointer()
    focus = observer.get_input_focus().focus.id
    try:
        window = native.info(target.id)
        route = receiver_route(native, window, (70, 80))
        manager.execute(
            intent("drag_begin", identifier, timeout=1000, point=(70, 80)), request(), scope=SCOPE, app_route=route
        )
        manager.execute(intent("drag_move", identifier, point=(180, 90)), request(), scope=SCOPE)
        if ending == "explicit":
            manager.execute(intent("drag_end", identifier), request(), scope=SCOPE)
        elif ending == "crash":
            manager.current.process.kill()
        elif ending == "destroyed":
            target.destroy()
            observer.sync()
            manager.execute(intent("drag_end", identifier), request(), scope=SCOPE)
        elif ending == "reused":
            target.destroy()
            observer.sync()
            # Recreate our own resource under the exact same XID/PID/start.
            # A fresh identity-only connection cannot distinguish this case.
            xrequest.CreateWindow(
                display=observer.display,
                depth=observer.screen().root_depth,
                wid=target.id,
                parent=root.id,
                x=40,
                y=40,
                width=360,
                height=200,
                border_width=0,
                window_class=X.InputOutput,
                visual=X.CopyFromParent,
                attrs={
                    "override_redirect": True,
                    "event_mask": X.ButtonPressMask | X.ButtonReleaseMask | X.PointerMotionMask,
                },
            )
            target.change_property(observer.intern_atom("_NET_WM_PID"), Xatom.CARDINAL, 32, [os.getpid()])
            target.map()
            observer.sync()
            manager.current.process.kill()
        assert manager.current.completed.wait(4)
        state = manager.state({"gestureId": identifier})
        assert state["scope"] == "app" and state["state"] in ("released", "expired")
        missing_original = ending in ("destroyed", "reused")
        assert state["releaseDispatch"] == ("notDispatched" if missing_original else "dispatched")
        after = root.query_pointer()
        assert (after.root_x, after.root_y, after.mask) == (before.root_x, before.root_y, before.mask)
        assert observer.get_input_focus().focus.id == focus
        observer.sync()
        events = []
        while observer.pending_events():
            event = observer.next_event()
            if event.type in (X.MotionNotify, X.ButtonPress, X.ButtonRelease, X.EnterNotify, X.LeaveNotify):
                events.append(event)
        assert sum(e.type == X.ButtonPress for e in events) == 1
        assert sum(e.type == X.ButtonRelease for e in events) == (0 if missing_original else 1)
        assert sum(e.type == X.EnterNotify for e in events) == 1
        assert sum(e.type == X.LeaveNotify for e in events) == (0 if missing_original else 1)
        assert all(e.send_event and e.window.id == target.id for e in events)
        assert any(e.type == X.MotionNotify and e.state & X.Button1Mask for e in events)
        if not missing_original:
            up = next(e for e in events if e.type == X.ButtonRelease)
            assert (up.root_x, up.root_y) == (180, 90)
    finally:
        manager.close()
        native.close()
        if ending != "destroyed":
            target.destroy()
        other.destroy()
        observer.sync()
        observer.close()
