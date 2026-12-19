# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Display-only behavior, with no connection to a live desktop."""

import importlib
import io
import json
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from held_drag_test_support import load_linux_source
from PIL import Image, ImageChops

load_linux_source()
pointer = importlib.import_module("computer_use_linux.agent_pointer.display")
publisher = importlib.import_module("computer_use_linux.agent_pointer.publisher")
activity = importlib.import_module("computer_use_linux.contracts.activity")
driver = importlib.import_module("computer_use_linux.__main__")


def observation(nodes):
    return json.dumps({"result": {"kind": "observation", "nodes": nodes}})


def test_display_fault_cannot_change_a_completed_reply_or_its_replay(monkeypatch):
    from computer_use_linux.contracts.protocol import Request
    from computer_use_linux.runtime.server import Server

    seen, release = threading.Event(), threading.Event()
    received = []

    def broken(_self, event):
        received.append(event)
        seen.set()
        release.wait(3)
        raise ValueError("display projection failed")

    monkeypatch.delenv("COMPUTER_USE_POINTER", raising=False)
    monkeypatch.setattr(publisher.Notices, "notice", broken)
    output = io.StringIO()
    server = Server(None, source=io.BytesIO(), output=output)
    server.version = 6
    server.backend = SimpleNamespace(pump=lambda: None, desktop=SimpleNamespace(session_type="x11"))
    driver.start_display(server.backend.desktop)
    server.native = SimpleNamespace(perform=Mock(return_value={"dispatch": "dispatched"}))
    raw = {"id": 1, "session": server.session, "version": 6, "method": "execute", "timeoutMs": 200, "params": {}}
    try:
        server.execute(raw, Request(time.monotonic() + 0.2, threading.Event()))
        assert seen.wait(1)
        server.execute(raw, Request(time.monotonic() + 0.2, threading.Event()))
        assert received == [("dispatch", "dispatched")]
        assert server.native.perform.call_count == 1
    finally:
        release.set()
        server.backend.desktop.activity.post("close")
    assert [json.loads(line)["result"]["dispatch"] for line in output.getvalue().splitlines()] == ["dispatched"] * 2


def test_opt_out_never_starts_the_renderer(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_POINTER", "0")
    desktop = SimpleNamespace(session_type="x11", activity=None)
    driver.start_display(desktop)
    assert desktop.activity is None


@pytest.mark.parametrize(("registration", "parent"), [(-1, 41), (0, 42)])
def test_renderer_returns_without_opening_x11_when_parent_cannot_be_bound(monkeypatch, registration, parent):
    import ctypes

    kernel = SimpleNamespace(prctl=Mock(return_value=registration))
    monkeypatch.setattr(ctypes, "CDLL", lambda _: kernel)
    monkeypatch.setattr(pointer, "os", SimpleNamespace(getppid=lambda: parent))
    monkeypatch.setitem(sys.modules, "computer_use_linux.agent_pointer.x11", None)
    assert not pointer.bind_parent(41)
    assert pointer.main(parent=41) is None


def test_held_progress_preserves_press_time_and_ends_once():
    data = publisher.Notices()
    state = ("held", "holding", 50, 60, None)
    assert data.notice(state)["kind"] == "press"
    assert data.notice(state) is None
    assert data.notice(("held", "holding", 62, 64, None))["kind"] == "drag"
    last = data.notice(("held", "released", None, None, "dispatched"))
    assert last["point"] == (62, 64) and last["kind"] == "drop"
    assert data.notice(("release", True)) is None
    assert data.notice(state)["kind"] == "press"
    assert data.notice(("held", "expired", None, None, None))["kind"] == "release"


def test_observed_role_and_position_and_shortcut_are_display_only():
    from computer_use_linux.contracts.native_observation import value

    events = publisher.Notices()
    graph = {
        "kind": "observation",
        "nodes": [
            {
                "id": "n",
                "properties": [
                    {"key": ["linux.atspi", "role"], "value": value("entry")},
                    {
                        "key": ["linux.atspi", "Component.extents"],
                        "value": value({"x": 50, "y": 20, "width": 80, "height": 20}),
                    },
                    {"key": ["linux.atspi", "name"], "value": value("secret")},
                ],
            }
        ],
    }
    queue = activity.Activity()
    queue.completed("inspect", {}, graph, observation(graph["nodes"]))
    assert events.notice(queue.take()) is None
    for kind, key, role in (
        ("insert", "", "text"),
        ("replace", "", "text"),
        ("paste", "", "text"),
        ("key", "ctrl+c", "copy"),
        ("key", "ctrl+=", "zoom-in"),
        ("key", "F1", "help"),
        ("openMenu", "", "context-menu"),
    ):
        params = {
            "mode": "write",
            "target": {"node": "n"},
            "intent": {"kind": kind, "parameters": {"text": "secret", "key": key}},
        }
        queue.completed("begin", params, {}, None)
        event = queue.take()
        assert "secret" not in repr(event)
        notice = events.notice(event)
        assert notice == {"kind": "begin", "point": (90, 30), "role": role, "globalInput": False}
    state = pointer.Display()
    state.accept(notice, 0.0, lambda: pytest.fail("must not use the physical mouse for a directed target"))
    assert state.latest.active and state.latest.point == (90, 30)
    state.accept({"kind": "finish"}, 0.6, None)
    assert not state.latest.active
    state.accept({"kind": "begin", "globalInput": True, "role": "text"}, 1, lambda: (10, 20))
    assert state.latest.point == (10, 20) and state.latest.role == "text"
    assert state.latest.physical  # Only here may a vertical I-beam at the same point override text.


def test_glyph_coverage_and_transitions():
    pytest.importorskip("Xlib")
    paint = importlib.import_module("computer_use_linux.agent_pointer.x11")
    images = {paint.role_image(name).tobytes() for name in paint.RULES["glyphs"]}
    assert len(images) == 30
    state = pointer.Sample((1, 2), "begin", 0, role="text", active=True)
    assert [paint.role_for(state, t) for t in (0, 649, 650, 1800)] == ["text", "text", "progress", "wait"]
    assert paint.role_for(state, 1, "vertical-text") == "vertical-text"
    click = pointer.Sample((1, 2), "click", 0, role="link")
    assert paint.role_for(click, 150) is None and paint.role_for(click, 350) == "link"
    assert paint.role_for(pointer.Sample((1, 2), "drag", 0), 75, "no-drop") == "no-drop"
    assert paint.role_for(pointer.Sample((1, 2), "drag", 0), 75, "not-allowed") == "no-drop"


def test_display_scale_keeps_the_plane_and_text_on_the_same_target():
    pytest.importorskip("Xlib")
    paint = importlib.import_module("computer_use_linux.agent_pointer.x11")
    overlay = paint.Overlay.__new__(paint.Overlay)
    overlay.window = overlay.connection = Mock()
    overlay.gc, overlay.art = Mock(), Image.new("RGBA", (202, 202))
    overlay.alpha = overlay.little = True
    overlay.depth, overlay.visible, overlay.sample = 32, False, None
    side = round(50.4 * paint.MOTION["display"]["scale"])
    nose = tuple(v * side / 50.4 for v in paint.MOTION["hotspot"])
    for role, offset in ((None, nose), ("text", (side / 2, side / 2))):
        overlay.draw(pointer.Sample((125, 90), "begin", 0, role=role), 0)
        assert overlay.window.put_image.call_args.args[3:5] == (side, side)
        origin = overlay.window.configure.call_args.kwargs
        assert abs(origin["x"] + offset[0] - 125) <= 0.5
        assert abs(origin["y"] + offset[1] - 90) <= 0.5


def test_feedback_is_distinct_for_buttons_hold_and_release():
    pytest.importorskip("Xlib")
    paint = importlib.import_module("computer_use_linux.agent_pointer.x11")
    art = Image.new("RGBA", (202, 202))

    def draw(kind="click", ms=70, **kwargs):
        return paint.frame(art, pointer.Sample((15, 25), kind, 0, **kwargs), ms)

    left = draw()
    assert ImageChops.difference(left, draw(button="middle")).getbbox()
    assert left.tobytes() != draw(button="right").tobytes()
    assert draw(ms=340).getbbox() is None
    assert draw(ms=340, count=2).getbbox()
    assert ImageChops.difference(draw("press"), draw("press", ms=500)).getbbox()
    assert draw("drag").tobytes() != draw("press").tobytes()
    assert draw("release", ms=340).getbbox() is None
    assert len({draw("scroll", direction=d).tobytes() for d in ("up", "down", "left", "right")}) == 4


def test_uncomposited_silhouette_keeps_the_pixel_threshold_and_row_boundaries():
    pytest.importorskip("Xlib")
    paint = importlib.import_module("computer_use_linux.agent_pointer.x11")
    alpha = Image.frombytes("L", (4, 3), bytes([111, 112, 254, 255, 112, 0, 0, 255, 0, 0, 0, 0]))
    assert list(paint.bounding_runs(alpha)) == [(1, 0, 3, 1), (0, 1, 1, 1), (3, 1, 1, 1)]


def test_overlay_selects_the_first_compatible_32_bit_visual_or_falls_back():
    pytest.importorskip("Xlib")
    paint = importlib.import_module("computer_use_linux.agent_pointer.x11")
    rgb = SimpleNamespace(visual_class=paint.X.TrueColor, red_mask=0xFF0000)
    bgr = SimpleNamespace(visual_class=paint.X.TrueColor, red_mask=0xFF)
    indexed = SimpleNamespace(visual_class=paint.X.PseudoColor, red_mask=0xFF0000)
    depths = [SimpleNamespace(depth=24, visuals=[rgb]), SimpleNamespace(depth=32, visuals=[bgr, indexed])]
    assert paint.alpha_visual(depths) is None
    depths.append(SimpleNamespace(depth=32, visuals=[rgb, SimpleNamespace(**vars(rgb))]))
    assert paint.alpha_visual(depths) is rgb


def test_late_context_and_dispatch_neither_interrupt_a_hold_nor_repeat_a_click():
    from computer_use_linux.contracts.native_observation import value

    events = publisher.Notices()
    bounds = {"x": 10, "y": 20, "width": 80, "height": 40}
    extent = {"key": ["linux.atspi", "Component.extents"], "value": value(bounds)}
    events.notice(("observation", observation([{"id": "n", "properties": [extent]}])))
    events.notice(("begin", "click", "n", "", "left", 1, False))
    events.notice(("press", 50, 40))
    context = ("context", "n", None, None, "link")
    assert events.notice(context) is None
    assert events.notice(("dispatch", "dispatched")) is None
    assert events.notice(("release", True))["kind"] == "release"
    assert events.notice(context) == {"kind": "begin", "point": (50, 40), "role": "link"}
    assert events.notice(("dispatch", "dispatched"))["kind"] == "click"
    assert events.notice(context) is None
    assert events.notice(("dispatch", "dispatched")) is None


def test_text_uses_the_observed_receiver_when_the_request_targets_a_window():
    from computer_use_linux.contracts.native_observation import value

    events = publisher.Notices()
    queue = activity.Activity()
    bounds = {"x": 70, "y": 200, "width": 50, "height": 40}
    properties = [
        {"key": ["linux.atspi", "role"], "value": value("document text")},
        {"key": ["linux.atspi", "editable"], "value": value(True)},
        {"key": ["linux.atspi", "Component.extents"], "value": value(bounds)},
    ]
    graph = {"kind": "observation", "nodes": [{"id": "n", "properties": properties}]}
    queue.completed("inspect", {}, graph, observation(graph["nodes"]))
    events.notice(queue.take())
    assert events.notice(("begin", "click", "n", "", "left", 1, False))["role"] == "text"
    events.notice(("begin", "insert", None, "", "left", 1, False))
    context = {"kind": "inputContext", "binding": {"node": None}, "input": {"editor": "n"}}
    queue.completed("inspect", {}, context, None)
    assert events.notice(queue.take()) == {"kind": "begin", "role": "text", "point": (95, 220)}


def test_capture_restores_a_hold_without_replaying_the_press():
    state = pointer.Display()
    state.accept({"kind": "press", "point": [50, 80]}, 0, None)
    state.accept({"kind": "hide"}, 0.3, None)
    assert state.hidden
    state.accept({"kind": "finish"}, 0.5, None)
    assert not state.hidden and state.latest.kind == "press" and state.latest.at == 0


def test_observed_disabled_and_unavailable_controls_are_distinct():
    from computer_use_linux.contracts.native_observation import value

    events = publisher.Notices()
    fields = [
        {"key": ["linux.atspi", "Component.extents"], "value": value({"x": 1, "y": 2, "width": 50, "height": 40})},
        {"key": ["linux.atspi", "role"], "value": value("push button")},
    ]
    for flag, expected in ((None, "hover"), (False, "not-allowed"), (True, "hover")):
        extra = {"key": ["linux.atspi", "sensitive"], "value": value(flag) if flag is not None else None}
        events.notice(("observation", observation([{"id": "b", "properties": [*fields, extra]}])))
        assert events.notice(("begin", "click", "b", "", "left", 1, False))["role"] == expected


def test_full_mailbox_keeps_the_latest_32_events_without_a_consumer():
    mailbox = activity.Activity()
    for i in range(5000):
        mailbox.post("click", i, 8)
    assert mailbox.take() == ("click", 4968, 8)


def test_large_observation_only_decodes_the_bounded_prefix(monkeypatch):
    # A whole-reply json.loads can monopolise the driver's GIL for an entire tree.
    line = observation([{"id": "n", "properties": []}] * 5000)
    decode = json.JSONDecoder.raw_decode
    sizes = []

    def measured(self, value, idx=0):
        node, end = decode(self, value, idx)
        sizes.append(end - idx)
        return node, end

    monkeypatch.setattr(json.JSONDecoder, "raw_decode", measured)
    assert publisher.Notices().notice(("observation", line)) is None
    assert len(sizes) == 4096 and max(sizes) < 50


def test_unwritable_hide_retires_the_stale_renderer_and_allows_a_fresh_gesture(monkeypatch):
    # Only the background subscriber ever owns a process or writes a pipe.
    first, second = Mock(), Mock()
    launch = Mock(side_effect=[first, second])
    write = Mock(side_effect=[20, BlockingIOError(), 20])
    monkeypatch.setattr(publisher, "launch", launch)
    monkeypatch.setattr(publisher, "os", SimpleNamespace(write=write))
    events = iter([("press", 5, 7), ("read", None), ("click", 11, 13), ("close",)])
    publisher.forward(lambda: next(events))
    assert launch.call_count == 2
    first.kill.assert_called_once()
    assert write.call_args.args[0] == second.stdin.fileno()


@pytest.mark.skipif(sys.platform != "linux", reason="Linux pipe byte count on the writing end")
@pytest.mark.parametrize("status", ["starting", "stalled", "responsive"])
def test_unread_hide_only_retires_a_previously_active_renderer(monkeypatch, status):
    reader, writer = os.pipe()
    child = Mock(stdin=os.fdopen(writer, "wb", buffering=0))
    restarted = Mock()
    launch = Mock(side_effect=[child, restarted])
    monkeypatch.setattr(publisher, "launch", launch)

    def events():
        yield "click", 5, 7, "left", 1, None
        if status != "starting":
            assert json.loads(os.read(reader, 512))["kind"] == "click"
        yield "read", None
        if status == "responsive":
            assert json.loads(os.read(reader, 512))["kind"] == "hide"
        yield ("finish",)
        assert child.kill.called == (status == "stalled")
        yield "click", 11, 13, "left", 1, None
        yield ("close",)

    try:
        with os.fdopen(reader, "rb", buffering=0), open(os.devnull, "wb") as sink:
            restarted.stdin = sink
            publisher.forward(events().__next__)
    finally:
        child.stdin.close()
    assert launch.call_count == (2 if status == "stalled" else 1)


def test_mutable_extensions_to_a_receipt_never_cross_the_mailbox():
    mailbox = activity.Activity()
    receipt = {"dispatch": {"status": "dispatched"}}
    mailbox.completed("execute", {}, receipt, None)
    mailbox.post("close")
    assert mailbox.take() == ("close",)


def test_finishing_a_read_never_replays_a_stale_click_after_a_delayed_hide():
    state = pointer.Display()
    state.accept({"kind": "click", "point": [50, 80]}, 0, None)
    state.accept({"kind": "hide"}, 1, None)
    state.accept({"kind": "finish"}, 1, None)
    assert state.hidden
    state.accept({"kind": "click", "point": [55, 90]}, 2, None)
    assert not state.hidden and state.latest.point == (55, 90)


def test_failed_mailbox_wakeup_cannot_abort_publication(monkeypatch):
    wake = Mock()
    wake.empty.side_effect = RuntimeError("display offline")
    monkeypatch.setattr(activity, "SimpleQueue", lambda: wake)
    mailbox = activity.Activity()
    mailbox.post("press", 4, 8)
    mailbox.post("release", True)
    mailbox.post("close")
    assert wake.empty.call_count == 3
    assert mailbox.take() == ("press", 4, 8)
    assert mailbox.take() == ("release", True)
    assert mailbox.take() == ("close",)


@pytest.mark.parametrize("fail", [True, False])
def test_drag_feedback_follows_the_actual_release(fail):
    from computer_use_linux.contracts.protocol import Failure
    from computer_use_linux.system.x11 import X11

    native = X11.__new__(X11)
    native.can_input = native.allow_global_input = True
    native.require_idle_input = Mock()
    native.xlib = SimpleNamespace(MotionNotify=6, ButtonPress=4, ButtonRelease=5, KeyRelease=3)
    native.root = SimpleNamespace(get_geometry=lambda: SimpleNamespace(width=400, height=300))
    native.keys, native.buttons, native.activity = set(), set(), activity.Activity()

    def inject(kind, *_args):
        if fail and kind == native.xlib.ButtonRelease:
            raise OSError("release failed")

    native._event = inject  # pylint: disable=protected-access
    points = ((50, 70), (130, 80))
    if fail:
        with pytest.raises(Failure) as error:
            native.pointer_sequence("drag", points, Mock())
        assert error.value.code == "execution_unknown" and native.buttons == {1}
    else:
        native.pointer_sequence("drag", points, Mock())
        assert not native.buttons
    stream, display = publisher.Notices(), pointer.Display()
    native.activity.post("close")
    for event in iter(native.activity.take, ("close",)):
        display.accept(stream.notice(event), 0, None)
    display.accept({"kind": "finish"}, 1, None)
    assert not stream.held
    if fail:
        assert display.hidden and display.latest is None
    else:
        assert display.latest.kind == "drop" and display.latest.point == points[-1]


@pytest.mark.skipif(not hasattr(signal, "SIGSTOP"), reason="Requires POSIX process control")
def test_shutting_down_reaps_stopped_renderer():
    # A real interpreter shutdown can terminate daemon threads between EOF and kill.
    probe = """
import os, signal, subprocess, sys, threading
from computer_use_linux.agent_pointer import publisher
from computer_use_linux.__main__ import start_display
from types import SimpleNamespace

launched = threading.Event()

def launch():
    child = subprocess.Popen([sys.executable, "-c", "import signal; signal.pause()"],
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, start_new_session=True)
    os.kill(child.pid, signal.SIGSTOP)
    os.waitpid(child.pid, os.WUNTRACED)
    print(child.pid, flush=True)
    return child

publisher.launch = launch
desktop = SimpleNamespace(session_type="x11")
start_display(desktop)
notice = publisher.Notices.notice
def consume(self, event):
    if event[0] == "finish":
        launched.set()
    return notice(self, event)
publisher.Notices.notice = consume
desktop.activity.post("press", 30, 40)
desktop.activity.post("finish")
assert launched.wait(3)
desktop.activity.post("close")
"""
    env = dict(os.environ, COMPUTER_USE_POINTER="1", PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
    parent = subprocess.run([sys.executable, "-c", probe], env=env, stdout=subprocess.PIPE, timeout=6, check=True)
    pid = int(parent.stdout)
    try:
        # The driver no longer waits on renderer cleanup. Check externally.
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.01)
        pytest.fail("stopped renderer survived parent exit")
    finally:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
