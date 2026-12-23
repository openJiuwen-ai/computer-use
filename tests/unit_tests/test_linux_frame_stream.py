# coding: utf-8
# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Linux live frames keep capture, pointer and stream lifetimes separate."""

import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

LINUX_SRC = Path(__file__).resolve().parents[2] / "os_adapter" / "linux" / "src"
if str(LINUX_SRC) not in sys.path:
    sys.path.insert(0, str(LINUX_SRC))

frame_stream = pytest.importorskip("computer_use_linux.capture.frame_stream")
native = pytest.importorskip("computer_use_linux.runtime.native")


class _Image:
    def __init__(self, width=2, height=2, value=7):
        self.width = width
        self.height = height
        self.size = (width, height)
        self._value = value

    def convert(self, _mode):
        return self

    def tobytes(self, _kind, _order):
        return bytes([self._value, 0, 0, 255]) * (self.width * self.height)

    def crop(self, box):
        return _Image(box[2] - box[0], box[3] - box[1], self._value)


class _Desktop:
    def __init__(self):
        self.d = SimpleNamespace(close=lambda: None)
        self.closed = False

        def close():
            self.closed = True

        self.d.close = close


def _stub_execution(monkeypatch, *, can_input):
    class Dummy:
        def __init__(self, *args, **kwargs):
            self.supported = False
            self.app_supported = False
            self.drags = self
            self.inspect = None
            self.native_key = None
            self.focus_lost = None
            self.current_view = None
            self.finished = None
            self.release_native_resources = None
            self.expire = None
            self.text_page = None

    for name in (
        "NativeStore",
        "NativeDirectory",
        "NativeFacts",
        "NativeText",
        "NativeAction",
        "NativeCapture",
        "NativeKeyboardRecipients",
        "NativeElementPointer",
        "NativeKeyboard",
        "NativeTypedText",
        "NativeDesktopInput",
        "NativePaste",
        "NativePointer",
        "NativeLaunch",
        "NativeGlobalInput",
        "NativeAppDrag",
        "NativeResourceScope",
        "ContextUnits",
        "NativeInputContextPipeline",
        "NativeQueryPipeline",
        "NativeCapturePipeline",
        "NativeInputPipeline",
        "NativeClickPipeline",
        "NativeCurrentReceiver",
        "InputUnits",
    ):
        if hasattr(native, name):
            monkeypatch.setattr(native, name, Dummy)
    backend = SimpleNamespace(
        ax=SimpleNamespace(native_key=None, focus_lost=None),
        desktop=SimpleNamespace(can_capture=True, can_input=can_input, session_type="x11", can_app_drag=False),
        coordinate=None,
    )
    return native.NativeExecution(backend, "session")


def test_linux_pointer_capabilities_still_require_native_input(monkeypatch):
    without_input = _stub_execution(monkeypatch, can_input=False)
    assert "nativeFrameStreamV1" in without_input.capabilities
    assert "nativePointer" not in without_input.capabilities
    assert "nativeDesktopInput" not in without_input.capabilities
    with_input = _stub_execution(monkeypatch, can_input=True)
    assert "nativePointer" in with_input.capabilities
    assert "nativeDesktopInput" in with_input.capabilities


def test_linux_frame_stream_ends_when_the_window_moves(monkeypatch):
    host = frame_stream.FrameStreamHost(SimpleNamespace(desktop=SimpleNamespace(can_capture=True)))
    desktop = _Desktop()
    grabs = [
        (_Image(), (10, 20), 11, 22),
        (_Image(), (10, 20), 11, 22),
        (_Image(), (40, 20), 11, 22),
    ]

    monkeypatch.setattr(frame_stream, "X11", lambda _retire: desktop)
    monkeypatch.setattr(host, "_grab", lambda *_args, **_kwargs: grabs.pop(0) if grabs else (_Image(), (40, 20), 11, 22))

    started = host.run({"action": "start", "kind": "window", "name": "cua-linux-move", "fps": 60, "selector": "calc"})
    try:
        deadline = time.time() + 1
        ended = False
        while time.time() < deadline:
            header = host.ring.header()
            if header["flags"] & 1:
                ended = True
                break
            time.sleep(0.02)
        assert started["width"] == 2
        assert ended
    finally:
        host.close()


def test_linux_frame_stream_picks_the_largest_matching_window():
    host = frame_stream.FrameStreamHost(SimpleNamespace(desktop=SimpleNamespace(can_capture=True)))
    windows = [
        SimpleNamespace(
            title="Calculator",
            app="calc",
            wm_class=("calc",),
            mapped=True,
            rect=(0, 0, 10, 10),
            key=1,
            pid=11,
        ),
        SimpleNamespace(
            title="Calculator Pro",
            app="calc",
            wm_class=("calc",),
            mapped=True,
            rect=(4, 8, 40, 30),
            key=2,
            pid=22,
        ),
        SimpleNamespace(
            title="Notes",
            app="notes",
            wm_class=("notes",),
            mapped=True,
            rect=(0, 0, 80, 80),
            key=3,
            pid=33,
        ),
    ]
    desktop = SimpleNamespace(windows=lambda: windows, native=lambda key: f"drawable:{key}")
    chosen = host._window(desktop, "calc", "calc")
    assert chosen["id"] == 2
    assert chosen["width"] == 40
    assert chosen["height"] == 30
    assert chosen["drawable"] == "drawable:2"


def test_linux_frame_stream_restart_uses_a_fresh_stop_event(monkeypatch):
    host = frame_stream.FrameStreamHost(SimpleNamespace(desktop=SimpleNamespace(can_capture=True)))
    desktops = []

    def make_desktop(_retire):
        desktop = _Desktop()
        desktops.append(desktop)
        return desktop

    monkeypatch.setattr(frame_stream, "X11", make_desktop)
    monkeypatch.setattr(host, "_grab", lambda *_args, **_kwargs: (_Image(), (0, 0), 0, 0))

    host.run({"action": "start", "kind": "desktop", "name": "cua-linux-restart-1", "fps": 30})
    first_stop = host.stop
    first_thread = host.thread
    host.run({"action": "start", "kind": "desktop", "name": "cua-linux-restart-2", "fps": 30})
    try:
        assert first_stop.is_set()
        assert not first_thread.is_alive()
        assert host.stop is not first_stop
        assert host.thread is not first_thread
        assert host.thread.is_alive()
        assert desktops[0].closed
        time.sleep(0.05)
        assert host.ring.header()["latest"] >= 1
    finally:
        host.close()
