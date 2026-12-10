# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Owned GTK event consumer. Accepts normal addressed pointer packets, without reading system button state."""

import json
import os
import sys
import time
from pathlib import Path


def save(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def fixture(folder, title):
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    GLib.set_prgname(title)
    GLib.set_application_name(title)
    window = Gtk.Window(title=title)
    window.set_default_size(600, 260)
    window.set_decorated(False)
    window.move(80, 60)
    canvas = Gtk.Fixed()
    window.add(canvas)

    def tile(color, size):
        box = Gtk.EventBox()
        box.set_size_request(*size)
        rgba = Gdk.RGBA()
        rgba.parse(color)
        box.override_background_color(Gtk.StateFlags.NORMAL, rgba)
        return box

    target = tile("#ef7d21", (50, 50))
    block = tile("#1e90ff", (32, 32))
    canvas.put(target, 415, 95)
    canvas.put(block, 54, 104)
    label = Gtk.Label(label="Owned public SDK drag probe: blue block to orange target")
    canvas.put(label, 16, 18)
    block.add_events(
        Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK
    )
    held = False

    def origin():
        return tuple(window.get_window().get_origin())[-2:]

    def event(kind, value):
        record = {
            "kind": kind,
            "root": [value.x_root, value.y_root],
            "at": time.monotonic(),
            "synthetic": bool(value.send_event),
            "buttons": int(value.state),
        }
        with (folder / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record) + "\n")

    def down(_widget, value):
        nonlocal held
        if value.button == 1:
            held = True
            event("down", value)
        return True

    def move(_widget, value):
        if held and value.state & Gdk.ModifierType.BUTTON1_MASK:
            x, y = origin()
            canvas.move(block, round(value.x_root - x - 16), round(value.y_root - y - 16))
            event("move", value)
        return True

    def up(_widget, value):
        nonlocal held
        if value.button == 1 and held:
            event("up", value)
            held = False
        return True

    block.connect("button-press-event", down)
    block.connect("motion-notify-event", move)
    block.connect("button-release-event", up)
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    window.present()

    def ready():
        save(folder / "ready.json", {"title": title, "pid": os.getpid(), "origin": origin()})
        return False

    GLib.timeout_add(400, ready)
    Gtk.main()


if __name__ == "__main__":
    fixture(Path(sys.argv[1]), sys.argv[2])
