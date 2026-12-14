# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Display-only behavior, with no connection to a live desktop."""

import importlib

import pytest
from held_drag_test_support import load_linux_source
from PIL import Image, ImageChops

load_linux_source()
pointer = importlib.import_module("computer_use_linux.system.agent_pointer")


def test_opt_out_never_starts_the_renderer(monkeypatch):
    monkeypatch.setenv("COMPUTER_USE_POINTER", "0")
    display = pointer.AgentPointer()
    display.show((50, 60), "click")
    with display.hidden(capture=True):
        assert display.latest is None and display.window_id is None
    display.close()


def test_held_progress_preserves_press_time_and_ends_once(monkeypatch):
    monkeypatch.delenv("COMPUTER_USE_POINTER", raising=False)
    display = pointer.AgentPointer()
    monkeypatch.setattr(display, "_run", lambda: None)
    state = {"state": "holding", "position": {"x": 50, "y": 60}}
    display.held(state)
    first = display.latest
    display.held(state)
    assert display.latest is first and first.kind == "press"
    display.held(dict(state, position={"x": 62, "y": 64}))
    assert display.latest.kind == "drag"
    display.held({"state": "expired"})
    last = display.latest
    assert last.point == (62, 64) and last.kind == "release"
    display.release()
    assert display.latest is last
    display.close()


def test_feedback_is_distinct_for_buttons_hold_and_release():
    pytest.importorskip("Xlib")
    paint = importlib.import_module("computer_use_linux.system.agent_pointer_x11")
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
