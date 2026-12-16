# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Production XTEST and capture integration. Run only on an isolated X server.

env -u WAYLAND_DISPLAY XDG_SESSION_TYPE=x11 CUA_X11_NATIVE_TEST=1 \
    xvfb-run -a python -m pytest os_adapter/linux/tests/test_held_drag_x11.py -q
Requires python-xlib and Pillow. The overlay test also needs the GdkPixbuf SVG loader.
"""

import os
import signal
import sys
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or os.environ.get("CUA_X11_NATIVE_TEST") != "1",
    reason="Requires explicitly selected isolated Linux X11/XTEST server; not a desktop acceptance substitute.",
)


@pytest.fixture(name="desktop")
def x11_desktop(monkeypatch):
    monkeypatch.delenv("COMPUTER_USE_POINTER", raising=False)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "src"))
    from computer_use_linux.__main__ import start_display
    from computer_use_linux.control.native_drag_session import NativeHeldDrag
    from computer_use_linux.system.x11 import X11
    from Xlib import X, display

    observer = display.Display()
    window = observer.screen().root.create_window(
        20,
        20,
        400,
        300,
        0,
        observer.screen().root_depth,
        X.InputOutput,
        X.CopyFromParent,
        background_pixel=observer.screen().white_pixel,
        event_mask=X.ButtonPressMask | X.ButtonReleaseMask | X.PointerMotionMask | X.KeyPressMask | X.KeyReleaseMask,
        override_redirect=True,
    )
    window.map()
    observer.sync()
    native = X11(lambda _xid: None, allow_global_input=True)
    assert native.activity is None
    start_display(native)
    manager = NativeHeldDrag(SimpleNamespace(desktop=native))
    yield SimpleNamespace(x=X, observer=observer, window=window, native=native, manager=manager)
    manager.close()
    native.close()
    window.destroy()
    observer.sync()
    observer.close()


def request():
    from computer_use_linux.contracts.protocol import Request

    return Request(time.monotonic() + 10, threading.Event())


def command(kind, identifier, x=50, y=60, timeout=5000):
    params = {"gestureId": identifier}
    if kind != "drag_end":
        params.update(x=x, y=y)
    if kind == "drag_begin":
        params["timeoutMs"] = timeout
    return {"kind": kind, "parameters": params}


def events(desktop):
    desktop.observer.sync()
    output = []
    while desktop.observer.pending_events():
        output.append(desktop.observer.next_event())
    return output


def test_unrelated_window_with_same_class_is_still_discoverable(desktop):
    desktop.window.set_wm_class("computer-use", "AgentPointer")
    desktop.observer.sync()
    assert desktop.window.id in {item.key for item in desktop.native.windows()}


def overlay(native, parent=None):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        for w in native.root.query_tree().children:
            if (
                w.get_wm_class() == (f"computer-use-{parent or os.getpid()}", "AgentPointer")
                and w.get_attributes().map_state == native.xlib.IsViewable
            ):
                return w
        time.sleep(0.005)
    raise AssertionError("The visual pointer was not mapped")


@pytest.fixture(name="recorded")
def recorded_frames(desktop, monkeypatch):
    from computer_use_linux.agent_pointer.publisher import Notices

    records = []
    notice = Notices.notice

    def record(self, event):
        frame = notice(self, event)
        if frame is not None:
            records.append(frame)
        return frame

    monkeypatch.setattr(Notices, "notice", record)

    def take(kind):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if records and records[-1]["kind"] == kind:
                return records.pop()
            time.sleep(0.005)
        raise AssertionError(f"Missing {kind} in {records}")

    return take


def test_agent_pointer_is_inert_and_withdraws_on_desktop_read(desktop, recorded):
    from xml.etree import ElementTree

    pytest.importorskip("gi")
    from computer_use_linux.agent_pointer.assets import MOTION, SVG
    from Xlib.ext import shape

    native, x = desktop.native, desktop.x
    before, _ = native.capture(None, "test", request())
    focus = native.d.get_input_focus().focus
    point = (160, 140)
    native.pointer_sequence("click", (point,), request(), button="right", count=2)
    feedback = recorded("click")
    assert (feedback["point"], feedback["count"], feedback["button"]) == (point, 2, "right")
    window = overlay(native)
    assert not window.shape_get_rectangles(shape.SK.Input).rectangles
    # The decoration's origin moves with its size. Its painted tip stays on the button event.
    geometry = window.get_geometry()
    design = float(ElementTree.fromstring(SVG).attrib["width"])
    side = round(design * MOTION["display"]["scale"])
    assert (geometry.width, geometry.height) == (side, side)
    tip_x, tip_y = MOTION["hotspot"]
    assert abs(geometry.x + tip_x * side / design - point[0]) <= 0.5
    assert abs(geometry.y + tip_y * side / design - point[1]) <= 0.5
    assert window.id not in {item.key for item in native.windows()}
    assert native.d.get_input_focus().focus == focus
    native.require_hit(SimpleNamespace(window=SimpleNamespace(key=desktop.window.id)), (165, 145))
    # The second gesture lands inside the decoration while it is still showing.
    native.pointer_sequence("click", ((165, 145),), request())
    received = [event.detail for event in events(desktop) if event.type == x.ButtonPress]
    assert received == [3, 3, 1]
    # Only the test observer can wait for the asynchronous decoration. The first
    # frame can still contain it. The production capture never waits or retries.
    native.activity.completed("begin", {"mode": "read", "target": {}}, {}, None)
    deadline = time.monotonic() + 1
    while True:
        after, _ = native.capture(None, "test", request())
        if after["png"] == before["png"] or time.monotonic() >= deadline:
            break
    assert before["png"] == after["png"]
    assert window.get_attributes().map_state != x.IsViewable
    native.pointer_sequence("scroll", (point,), request(), direction="down", pages=0.125)
    assert recorded("scroll")["direction"] == "down"


def test_missing_display_dependencies_do_not_change_click_delivery(desktop, monkeypatch):
    from computer_use_linux.agent_pointer import publisher

    failed = threading.Event()

    def unavailable():
        failed.set()
        raise FileNotFoundError("missing UI executable")

    monkeypatch.setattr(publisher, "launch", unavailable)
    native, x = desktop.native, desktop.x
    native.pointer_sequence("click", ((160, 140),), request())
    native.pointer_sequence("click", ((162, 140),), request(), button="middle")
    assert failed.wait(1)
    assert [event.detail for event in events(desktop) if event.type == x.ButtonPress] == [1, 2]


def test_throwing_ui_sink_cannot_abort_a_click_or_release(desktop, monkeypatch):
    from computer_use_linux.agent_pointer.publisher import Notices

    called = threading.Event()

    def offline(_self, _event):
        called.set()
        raise RuntimeError("display failed")

    native, x = desktop.native, desktop.x
    with monkeypatch.context() as patch:
        patch.setattr(Notices, "notice", offline)
        native.pointer_sequence("click", ((160, 140),), request(), count=2)
        assert called.wait(1)
        native.pointer_sequence("drag", ((165, 145), (200, 140)), request())
        identifier = str(uuid.uuid4())
        desktop.manager.execute(command("drag_begin", identifier), request())
        desktop.manager.execute(command("drag_end", identifier), request())
        assert desktop.manager.current.completed.wait(3)
    assert not native.root.query_pointer().mask & x.Button1Mask
    assert [e.type for e in events(desktop) if e.type in (x.ButtonPress, x.ButtonRelease)] == [
        x.ButtonPress,
        x.ButtonRelease,
    ] * 4


def test_stalled_renderer_and_full_queue_never_gate_input_or_capture(desktop, monkeypatch):
    from computer_use_linux.agent_pointer import publisher

    launched = []
    start = publisher.launch

    def track():
        launched.append(start())
        return launched[-1]

    monkeypatch.setattr(publisher, "launch", track)
    native, x = desktop.native, desktop.x
    before, _ = native.capture(None, "test", request(), max_dimension=256)
    native.pointer_sequence("click", ((160, 140),), request())
    overlay(native)
    process = launched[0]
    process.send_signal(signal.SIGSTOP)
    try:
        _, status = os.waitpid(process.pid, os.WUNTRACED)
        assert os.WIFSTOPPED(status)
        # Check capture before a full pipe can cause the subscriber to retire
        # the suspended process. X11 may still composite the previous image.
        native.activity.post("read", None)
        image, _ = native.capture(None, "test", request(), max_dimension=256)
        assert image["png"] and (image["width"], image["height"]) == (before["width"], before["height"])
        assert process.poll() is None
        for i in range(5000):
            native.activity.post("click", 100 + i % 25, 90, "left", 1, None)
        native.require_hit(SimpleNamespace(window=SimpleNamespace(key=desktop.window.id)), (165, 145))
        native.pointer_sequence("click", ((165, 145),), request())
        assert process.poll() is None
        native.pointer_sequence("drag", ((165, 145), (200, 140)), request())
        # Repeat under back pressure, then verify automatic button release.
        native.activity.post("read", None)
        image, _ = native.capture(None, "test", request(), max_dimension=256)
        assert image["png"]
        identifier = str(uuid.uuid4())
        desktop.manager.execute(command("drag_begin", identifier, timeout=1000), request())
        assert desktop.manager.current.completed.wait(3)
        assert not native.root.query_pointer().mask & x.Button1Mask
        trace = events(desktop)
        assert [e.type for e in trace if e.type == x.ButtonPress or e.type == x.ButtonRelease] == [
            x.ButtonPress,
            x.ButtonRelease,
        ] * 4
    finally:
        process.kill()
        process.wait(2)
    native.pointer_sequence("click", ((162, 140),), request(), button="middle")
    assert [e.detail for e in events(desktop) if e.type == x.ButtonPress] == [2]


def test_real_x11_hold_capture_move_release_and_one_shot_neighbor(desktop, recorded):
    m, native, x = desktop.manager, desktop.native, desktop.x
    identifier = str(uuid.uuid4())
    m.execute(command("drag_begin", identifier), request())
    recorded("press")
    assert native.root.query_pointer().mask & x.Button1Mask
    # Observe via the independent, production capture connection while DOWN.
    image, transform = native.capture(None, "test", request(), max_dimension=256)
    assert image["png"] and native.root.query_pointer().mask & x.Button1Mask
    binding = SimpleNamespace(image=image, transform=transform, instance=None)
    target = native.point(binding, 180 / transform[2], 90 / transform[3])
    m.execute(command("drag_move", identifier, *target), request())
    m.execute(command("drag_move", identifier, 165, 90), request())
    recorded("drag")
    assert native.root.query_pointer().mask & x.Button1Mask
    m.execute(command("drag_end", identifier), request())
    assert m.current.completed.wait(3)
    assert recorded("drop")["point"] == (165, 90)
    assert not native.root.query_pointer().mask & x.Button1Mask
    trace = events(desktop)
    assert len([e for e in trace if e.type == x.ButtonPress]) == 1
    assert len([e for e in trace if e.type == x.ButtonRelease]) == 1
    assert any(e.type == x.MotionNotify and e.state & x.Button1Mask for e in trace)
    release = next(e for e in trace if e.type == x.ButtonRelease)
    assert (release.root_x, release.root_y) == (165, 90)
    native.pointer_sequence("drag", ((50, 60), (90, 60)), request())
    recorded("drop")
    trace = events(desktop)
    assert len([e for e in trace if e.type == x.ButtonPress]) == 1
    assert len([e for e in trace if e.type == x.ButtonRelease]) == 1


def test_real_x11_deadline_and_owner_crash_release(desktop, recorded):
    for crash in (False, True):
        identifier = str(uuid.uuid4())
        desktop.manager.execute(command("drag_begin", identifier, timeout=1000), request())
        assert desktop.native.root.query_pointer().mask & desktop.x.Button1Mask
        if crash:
            desktop.manager.current.process.kill()
        assert desktop.manager.current.completed.wait(4)
        recorded("release")
        assert not desktop.native.root.query_pointer().mask & desktop.x.Button1Mask
        state = desktop.manager.state({"gestureId": identifier})
        assert state["state"] in ("released", "expired")
        trace = events(desktop)
        assert len([e for e in trace if e.type == desktop.x.ButtonPress]) == 1
        assert len([e for e in trace if e.type == desktop.x.ButtonRelease]) == 1


def test_long_hold_is_distinct_from_idle_and_lost_release_is_bounded(desktop):
    from computer_use_linux.agent_pointer.display import Sample
    from computer_use_linux.agent_pointer.x11 import Overlay

    with Overlay() as renderer:
        for kind in ("press", "drag"):
            sample = Sample((100, 100), kind, 0)
            assert renderer.draw(sample, 31) is not None and renderer.visible
            assert renderer.draw(sample, 59) is not None and renderer.visible
            assert renderer.draw(sample, 66) is None and not renderer.visible
        assert renderer.draw(Sample((100, 100), "release", 0), 31) is None and not renderer.visible


def test_real_xfixes_names_only_apply_at_the_agent_point(desktop):
    from computer_use_linux.agent_pointer.assets import RULES
    from computer_use_linux.agent_pointer.x11 import Overlay
    from Xlib.protocol import rq

    class NameCursor(rq.Request):
        _request = rq.Struct(
            rq.Card8("opcode"),
            rq.Opcode(23),
            rq.RequestLength(),
            rq.Cursor("cursor"),
            rq.LengthOf("name", 2),
            rq.Pad(2),
            rq.String8("name"),
        )

    client = desktop.observer
    assert client.xfixes_query_version().major_version >= 2
    font = client.open_font("cursor")
    desktop.native.pointer_sequence("click", ((155, 140),), request())
    with Overlay() as renderer:
        # Exercise the server's atom round trip for each configured theme spelling.
        names = RULES["cursors"]
        assert set(names.values()) == set(RULES["glyphs"]) - {"hover", "drop"}
        assert names["xterm"] == "text" and names["hand2"] == "link" and names["dnd-none"] == "no-drop"
        for name, role in [*names.items(), ("custom", None)]:
            cursor = font.create_glyph_cursor(font, 152, 153, (0, 0, 0), (65535, 65535, 65535))
            NameCursor(
                display=client.display, opcode=client.display.get_extension_major("XFIXES"), cursor=cursor, name=name
            )
            desktop.window.change_attributes(cursor=cursor)
            client.sync()
            assert renderer.system_role((155, 140)) == role
            assert renderer.system_role((156, 140)) is None
            cursor.free()
    font.close()


def test_protocol_input_and_first_desktop_frame(desktop):
    """Run under dbus-run-session on isolated Xvfb, with and without a compositor."""
    import json
    import select
    import subprocess

    import computer_use_linux
    from Xlib import XK

    gi = pytest.importorskip("gi")
    try:
        gi.require_version("Atspi", "2.0")
    except ValueError:
        pytest.skip("The complete Linux driver requires the Atspi typelib")
    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        pytest.skip("Use dbus-run-session for the protocol integration test")
    d, x = desktop.observer, desktop.x
    desktop.window.set_input_focus(x.RevertToParent, x.CurrentTime)
    d.sync()
    package = Path(computer_use_linux.__file__).resolve().parents[1]
    process = subprocess.Popen(
        [sys.executable, "-m", "computer_use_linux"],
        env={**os.environ, "PYTHONPATH": str(package)},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    sequence, session = -1, None

    def rpc(method, **params):
        nonlocal sequence, session
        sequence += 1
        request_data = {"version": 6, "id": sequence, "method": method, "params": params}
        if sequence:
            request_data.update(session=session, timeoutMs=4000)
        process.stdin.write(json.dumps(request_data).encode() + b"\n")
        process.stdin.flush()
        assert select.select([process.stdout], [], [], 5)[0], method
        reply = json.loads(process.stdout.readline())
        assert reply["id"] == sequence and "error" not in reply, reply.get("error")
        session = reply["session"]
        return reply["result"]

    def action(kind, **params):
        target = {"global": True, "session": session}
        intent = {"globalInput": True, "kind": kind, "parameters": params}
        operation = rpc("begin", mode="write", target=target, intent=intent)["operation"]
        command_data = {"kind": "global_input", "primitiveId": "global", "target": target, "foreground": False}
        receipt = rpc("execute", operation=operation, step=1, command=command_data)
        assert rpc("finish", operation=operation)["cleanup"] == "complete"
        assert receipt["dispatch"] == "dispatched"

    def capture():
        target = {
            "session": session,
            "instance": None,
            "rootWindow": None,
            "surface": None,
            "node": None,
            "capture": None,
        }
        operation = rpc("begin", mode="read", target=target, intent={"kind": "read", "parameters": {}})["operation"]
        result = rpc("capture", operation=operation, target=target, kind="desktop", maxDimension=1024)
        rpc("finish", operation=operation)
        assert all("AgentPointer" not in item["app"] for item in result["observation"]["windows"])
        return result["screenshot"]["png"]

    try:
        assert rpc("hello", globalInputAllowed=True)["platform"] == "linux"
        original = capture()
        point = (160, 140)
        action("click", x=point[0], y=point[1])
        window = overlay(desktop.native, process.pid)
        assert [e.detail for e in events(desktop) if e.type == x.ButtonPress] == [1]
        action("insert", text="sample")
        deadline = time.monotonic() + 1
        # The I-beam has a centered tip. Observe the actual overlay through a separate X connection.
        while time.monotonic() < deadline:
            frame = window.get_geometry()
            if abs(frame.x + frame.width / 2 - point[0]) <= 0.5 and abs(frame.y + frame.height / 2 - point[1]) <= 0.5:
                break
            time.sleep(0.005)
        else:
            pytest.fail("I-beam did not follow the global text intent")
        keys = [e for e in events(desktop) if e.type in (x.KeyPress, x.KeyRelease)]
        typed = "".join(XK.keysym_to_string(d.keycode_to_keysym(e.detail, 0)) for e in keys if e.type == x.KeyPress)
        assert typed == "sample" and len(keys) == 12
        assert d.get_input_focus().focus == desktop.window
        # An X server may return the preceding frame immediately after a hide.
        # Only the test waits for the compositor, never the production capture.
        assert capture()
        deadline = time.monotonic() + 2
        while window.get_attributes().map_state == x.IsViewable and time.monotonic() < deadline:
            time.sleep(0.005)
        assert window.get_attributes().map_state != x.IsViewable
        assert capture() == original
    finally:
        process.stdin.close()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
            raise
        process.stdout.close()
