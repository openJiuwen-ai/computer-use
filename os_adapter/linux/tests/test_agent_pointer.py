# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Display-only behavior, with no connection to a live desktop."""

import importlib
import os
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from held_drag_test_support import load_linux_source
from PIL import Image, ImageChops

load_linux_source()
pointer = importlib.import_module("computer_use_linux.agent_pointer.display")
publisher = importlib.import_module("computer_use_linux.agent_pointer.publisher")


def test_opt_out_never_starts_the_renderer(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_POINTER", "0")
    assert importlib.import_module("computer_use_linux.agent_pointer").connect() is None


def test_held_progress_preserves_press_time_and_ends_once():
    data = publisher.Notices()
    state = ("held", "holding", {"x": 50, "y": 60})
    assert data.notice(state)["kind"] == "press"
    assert data.notice(state) is None
    assert data.notice(("held", "holding", {"x": 62, "y": 64}))["kind"] == "drag"
    last = data.notice(("held", "released", None))
    assert last["point"] == (62, 64) and last["kind"] == "drop"
    assert data.notice(("release",)) is None
    assert data.notice(state)["kind"] == "press"
    assert data.notice(("held", "expired", None))["kind"] == "release"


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
    published = importlib.import_module("computer_use_linux.agent_pointer").published
    queue = []
    published(queue, "inspect", {}, graph)
    assert events.notice(queue.pop()) is None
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
        published(queue, "begin", params, {})
        assert "secret" not in repr(queue)
        notice = events.notice(queue.pop())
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
    events.notice(("observation", [{"id": "n", "properties": [extent]}]))
    events.notice(("begin", "click", "n", "", "left", 1, False))
    events.notice(("show", (50, 40), "press"))
    context = ("context", "n", "link")
    assert events.notice(context) is None
    assert events.notice(("dispatch",)) is None
    assert events.notice(("release",))["kind"] == "release"
    assert events.notice(context) == {"kind": "begin", "point": (50, 40), "role": "link"}
    assert events.notice(("dispatch",))["kind"] == "click"
    assert events.notice(context) is None
    assert events.notice(("dispatch",)) is None


def test_text_uses_the_observed_receiver_when_the_request_targets_a_window():
    from computer_use_linux.agent_pointer import published
    from computer_use_linux.contracts.native_observation import value

    events = publisher.Notices()
    queue = []
    bounds = {"x": 70, "y": 200, "width": 50, "height": 40}
    properties = [
        {"key": ["linux.atspi", "role"], "value": value("document text")},
        {"key": ["linux.atspi", "editable"], "value": value(True)},
        {"key": ["linux.atspi", "Component.extents"], "value": value(bounds)},
    ]
    graph = {"kind": "observation", "nodes": [{"id": "n", "properties": properties}]}
    published(queue, "inspect", {}, graph)
    events.notice(queue.pop())
    assert events.notice(("begin", "click", "n", "", "left", 1, False))["role"] == "text"
    events.notice(("begin", "insert", None, "", "left", 1, False))
    context = {"kind": "inputContext", "binding": {"node": None}, "input": {"editor": "n"}}
    published(queue, "inspect", {}, context)
    assert events.notice(queue.pop()) == {"kind": "begin", "role": "text", "point": (95, 220)}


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
        events.notice(("observation", [{"id": "b", "properties": [*fields, extra]}]))
        assert events.notice(("begin", "click", "b", "", "left", 1, False))["role"] == expected


def test_full_mailbox_keeps_the_latest_32_events_without_a_consumer():
    mailbox = importlib.import_module("computer_use_linux.agent_pointer").Mailbox()
    for i in range(5000):
        mailbox.append(("show", (i, 8), "click"))
    assert mailbox.take() == ("show", (4968, 8), "click")


def test_failed_mailbox_wakeup_cannot_abort_publication(monkeypatch):
    module = importlib.import_module("computer_use_linux.agent_pointer")
    wake = Mock()
    wake.empty.side_effect = RuntimeError("display offline")
    monkeypatch.setattr(module, "SimpleQueue", lambda: wake)
    mailbox = module.Mailbox()
    mailbox.append(("show", (4, 8), "press"))
    mailbox.append(("release",))
    mailbox.append(None)
    assert wake.empty.call_count == 3
    assert mailbox.take() == ("show", (4, 8), "press")
    assert mailbox.take() == ("release",)
    assert mailbox.take() is None


@pytest.mark.parametrize("fail", [True, False])
def test_drag_feedback_follows_the_actual_release(fail):
    from computer_use_linux.contracts.protocol import Failure
    from computer_use_linux.system.x11 import X11

    native = X11.__new__(X11)
    native.can_input = native.allow_global_input = True
    native.require_idle_input = Mock()
    native.xlib = SimpleNamespace(MotionNotify=6, ButtonPress=4, ButtonRelease=5, KeyRelease=3)
    native.root = SimpleNamespace(get_geometry=lambda: SimpleNamespace(width=400, height=300))
    native.keys, native.buttons, native.agent_pointer = set(), set(), []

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
    for event in native.agent_pointer:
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
    driver = """
import os, signal, subprocess, sys, threading
from computer_use_linux.agent_pointer import connect, publisher

launched = threading.Event()

def launch():
    child = subprocess.Popen([sys.executable, "-c", "import signal; signal.pause()"],
                             stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, start_new_session=True)
    os.kill(child.pid, signal.SIGSTOP)
    os.waitpid(child.pid, os.WUNTRACED)
    print(child.pid, flush=True)
    launched.set()
    return child

publisher.launch = launch
mailbox = connect()
mailbox.append(("show", (30, 40), "press"))
assert launched.wait(3)
mailbox.append(None)
"""
    env = dict(os.environ, COMPUTER_USE_POINTER="1", PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"))
    parent = subprocess.run([sys.executable, "-c", driver], env=env, stdout=subprocess.PIPE, timeout=6, check=True)
    pid = int(parent.stdout)
    try:
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    finally:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
