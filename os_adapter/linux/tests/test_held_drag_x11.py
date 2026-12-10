# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Production XTEST and capture integration. Run only on an isolated X server.

env -u WAYLAND_DISPLAY XDG_SESSION_TYPE=x11 CUA_X11_NATIVE_TEST=1 \
    xvfb-run -a python -m pytest os_adapter/linux/tests/test_held_drag_x11.py -q
Requires python-xlib and Pillow, as in the Linux driver requirements.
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


def test_real_x11_hold_capture_move_release_and_one_shot_neighbor(desktop):
    m, native, x = desktop.manager, desktop.native, desktop.x
    identifier = str(uuid.uuid4())
    m.execute(command("drag_begin", identifier), request())
    assert native.root.query_pointer().mask & x.Button1Mask
    # Observe via the independent, production capture connection while DOWN.
    image, transform = native.capture(None, "test", request(), max_dimension=256)
    assert image["png"] and native.root.query_pointer().mask & x.Button1Mask
    binding = SimpleNamespace(image=image, transform=transform, instance=None)
    target = native.point(binding, 180 / transform[2], 90 / transform[3])
    m.execute(command("drag_move", identifier, *target), request())
    m.execute(command("drag_move", identifier, 165, 90), request())
    assert native.root.query_pointer().mask & x.Button1Mask
    m.execute(command("drag_end", identifier), request())
    assert m.current.completed.wait(3)
    assert not native.root.query_pointer().mask & x.Button1Mask
    trace = events(desktop)
    assert len([e for e in trace if e.type == x.ButtonPress]) == 1
    assert len([e for e in trace if e.type == x.ButtonRelease]) == 1
    assert any(e.type == x.MotionNotify and e.state & x.Button1Mask for e in trace)
    release = next(e for e in trace if e.type == x.ButtonRelease)
    assert (release.root_x, release.root_y) == (165, 90)
    native.pointer_sequence("drag", ((50, 60), (90, 60)), request())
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
        assert not desktop.native.root.query_pointer().mask & desktop.x.Button1Mask
        state = desktop.manager.state({"gestureId": identifier})
        assert state["state"] in ("released", "expired")
        trace = events(desktop)
        assert len([e for e in trace if e.type == desktop.x.ButtonPress]) == 1
        assert len([e for e in trace if e.type == desktop.x.ButtonRelease]) == 1
