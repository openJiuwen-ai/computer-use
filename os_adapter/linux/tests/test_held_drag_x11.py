# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Production XTEST and capture integration. Run only on an isolated X server.

env -u WAYLAND_DISPLAY XDG_SESSION_TYPE=x11 CUA_X11_NATIVE_TEST=1 \
    xvfb-run -a python -m pytest os_adapter/linux/tests/test_held_drag_x11.py -q
Requires python-xlib and Pillow. The overlay test also needs the GdkPixbuf SVG loader.
"""

import os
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


@pytest.fixture
def desktop(monkeypatch):
    monkeypatch.delenv("COMPUTER_USE_POINTER", raising=False)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "src"))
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
        event_mask=X.ButtonPressMask | X.ButtonReleaseMask | X.PointerMotionMask,
        override_redirect=True,
    )
    window.map()
    observer.sync()
    native = X11(lambda _xid: None, allow_global_input=True)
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


def test_agent_pointer_is_visible_but_inert_and_excluded_from_root_capture(desktop):
    pytest.importorskip("gi")
    from Xlib.ext import shape

    native, x = desktop.native, desktop.x
    before, _ = native.capture(None, "test", request())
    focus = native.d.get_input_focus().focus
    point = (160, 140)
    native.pointer_sequence("click", (point,), request(), button="right", count=2)
    pointer = native.agent_pointer
    assert (pointer.latest.point, pointer.latest.count, pointer.latest.button) == (point, 2, "right")
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if pointer.window_id and native.native(pointer.window_id).get_attributes().map_state == x.IsViewable:
            break
        time.sleep(0.01)
    else:
        pytest.fail("The visual pointer was not mapped")
    window = native.native(pointer.window_id)
    assert not window.shape_get_rectangles(shape.SK.Input).rectangles
    assert (window.get_geometry().x, window.get_geometry().y) == (141, 122)
    assert window.id not in {item.key for item in native.windows()}
    assert native.d.get_input_focus().focus == focus
    native.require_hit(SimpleNamespace(window=SimpleNamespace(key=desktop.window.id)), (165, 145))
    # The second gesture lands inside the decoration while it is still showing.
    native.pointer_sequence("click", ((165, 145),), request())
    received = [event.detail for event in events(desktop) if event.type == x.ButtonPress]
    assert received == [3, 3, 1]
    after, _ = native.capture(None, "test", request())
    assert before["png"] == after["png"]
    native.pointer_sequence("scroll", (point,), request(), direction="down", pages=0.125)
    assert pointer.latest.direction == "down"


def test_missing_display_dependencies_do_not_change_click_delivery(desktop, monkeypatch):
    monkeypatch.setitem(sys.modules, "computer_use_linux.system.agent_pointer_x11", None)
    native, x = desktop.native, desktop.x
    native.pointer_sequence("click", ((160, 140),), request())
    native.pointer_sequence("click", ((162, 140),), request(), button="middle")
    native.agent_pointer.close()
    assert native.agent_pointer.window_id is None
    assert native.agent_pointer.latest.button == "middle"
    assert [event.detail for event in events(desktop) if event.type == x.ButtonPress] == [1, 2]


def test_real_x11_hold_capture_move_release_and_one_shot_neighbor(desktop):
    m, native, x = desktop.manager, desktop.native, desktop.x
    identifier = str(uuid.uuid4())
    m.execute(command("drag_begin", identifier), request())
    assert native.agent_pointer.latest.kind == "press"
    assert native.root.query_pointer().mask & x.Button1Mask
    # Observe via the independent, production capture connection while DOWN.
    image, transform = native.capture(None, "test", request(), max_dimension=256)
    assert image["png"] and native.root.query_pointer().mask & x.Button1Mask
    binding = SimpleNamespace(image=image, transform=transform, instance=None)
    target = native.point(binding, 180 / transform[2], 90 / transform[3])
    m.execute(command("drag_move", identifier, *target), request())
    m.execute(command("drag_move", identifier, 165, 90), request())
    assert native.agent_pointer.latest.kind == "drag"
    assert native.root.query_pointer().mask & x.Button1Mask
    m.execute(command("drag_end", identifier), request())
    assert m.current.completed.wait(3)
    assert native.agent_pointer.latest.kind == "release"
    assert native.agent_pointer.latest.point == (165, 90)
    assert not native.root.query_pointer().mask & x.Button1Mask
    trace = events(desktop)
    assert len([e for e in trace if e.type == x.ButtonPress]) == 1
    assert len([e for e in trace if e.type == x.ButtonRelease]) == 1
    assert any(e.type == x.MotionNotify and e.state & x.Button1Mask for e in trace)
    release = next(e for e in trace if e.type == x.ButtonRelease)
    assert (release.root_x, release.root_y) == (165, 90)
    native.pointer_sequence("drag", ((50, 60), (90, 60)), request())
    assert native.agent_pointer.latest.kind == "release"
    trace = events(desktop)
    assert len([e for e in trace if e.type == x.ButtonPress]) == 1
    assert len([e for e in trace if e.type == x.ButtonRelease]) == 1


def test_real_x11_deadline_and_owner_crash_release(desktop):
    for crash in (False, True):
        identifier = str(uuid.uuid4())
        desktop.manager.execute(command("drag_begin", identifier, timeout=1000), request())
        assert desktop.native.root.query_pointer().mask & desktop.x.Button1Mask
        if crash:
            desktop.manager.current.process.kill()
        assert desktop.manager.current.completed.wait(4)
        assert desktop.native.agent_pointer.latest.kind == "release"
        assert not desktop.native.root.query_pointer().mask & desktop.x.Button1Mask
        state = desktop.manager.state({"gestureId": identifier})
        assert state["state"] in ("released", "expired")
        trace = events(desktop)
        assert len([e for e in trace if e.type == desktop.x.ButtonPress]) == 1
        assert len([e for e in trace if e.type == desktop.x.ButtonRelease]) == 1
