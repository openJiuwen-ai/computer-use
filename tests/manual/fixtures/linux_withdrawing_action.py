# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""An ATK list row with an independent child, a deferred form and separate receivers."""

import json
import sys
import time
from pathlib import Path

import gi

# Select GI versions before importing their namespaces.
gi.require_version("Gtk", "3.0")
gi.require_version("Atk", "1.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Atk, Gdk, GLib, Gtk  # noqa: E402

case = sys.argv[1]
forms = []
events = Path("events.jsonl")
events.touch()


def log(event, receiver, **values):
    with events.open("a") as stream:
        print(json.dumps({"event": event, "receiver": receiver, "timeNs": time.monotonic_ns(), **values}), file=stream)


def open_form(source):
    form = Gtk.Window(title="Scheduled form for Original target")
    form.set_transient_for(win)
    form.set_default_size(330, 100)
    button = Gtk.Button(label="Mark reviewed")
    button.connect("clicked", lambda *_: log("form_action", "Mark reviewed", formIndex=forms.index(form)))
    form.add(button)
    forms.append(form)
    form.show_all()
    log("form_opened", "Original target", source=source, visibleForms=[f.get_title() for f in forms if f.get_visible()])
    return False


def select_row(source):
    log("row_selected", "Original target", source=source)
    # A delayed result must not prompt either a second selection or a second form.
    GLib.timeout_add(180 if case == "delayed" else 1, open_form, source)


class RowAccessible(Gtk.ContainerAccessible, Atk.Action, Atk.Component):
    __gtype_name__ = "CuaClickRecoveryRowAccessible"

    def do_get_n_actions(self):
        return 0 if Path("withdrawn").exists() else 1

    def do_atk_action_get_name(self, index):
        return "click" if index == 0 and self.do_get_n_actions() else None

    def do_do_action(self, index):
        log("action_entered", "Original target", index=index)
        if index != 0 or not self.do_get_n_actions():
            return False
        select_row("semantic")
        if case == "delayed":
            time.sleep(0.70)  # Longer than the Linux driver's AT-SPI call timeout.
        log("action_returned", "Original target")
        return True

    def do_ref_accessible_at_point(self, x, y, coordinate_type):
        obj = inner.get_accessible()
        if obj.contains(x, y, coordinate_type):
            return obj
        return self


class ProjectRow(Gtk.EventBox):
    __gtype_name__ = "CuaClickRecoveryProjectRow"


def track_pointer(widget, name, on_click):
    # An EventBox explicitly owns its background. An independently addressed
    # child consumes its own press/release before GTK can bubble them to the row.
    widget.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK)

    def down(_widget, event):
        log("down", name, x=event.x_root, y=event.y_root)
        return True

    def up(_widget, event):
        log("up", name, x=event.x_root, y=event.y_root)
        on_click()
        return True

    widget.connect("button-press-event", down)
    widget.connect("button-release-event", up)


win = Gtk.Window(title="Original click command")
win.set_default_size(440, 174)
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
win.add(box)
row = ProjectRow()
row.set_accessible_type(RowAccessible.__gtype__)
row.set_above_child(False)
row.set_visible_window(True)
row.get_accessible().set_role(Atk.Role.LIST_ITEM)
row.get_accessible().set_name("Original target")
row.set_size_request(440, 80)
layout = Gtk.Fixed()
row.add(layout)
inner = Gtk.EventBox()
inner.set_size_request(86, 44)
inner.set_visible_window(True)
inner.get_accessible().set_name("Independent item")
inner.add(Gtk.Label(label="Item"))
layout.put(inner, 328, 16)
track_pointer(inner, "Independent item", lambda: log("child_action", "Independent item"))
track_pointer(row, "Original target", lambda: select_row("pointer"))
box.pack_start(row, False, False, 0)
neighbour = Gtk.Button(label="Neighbour")
neighbour.connect("clicked", lambda *_: log("neighbour_action", "Neighbour"))
box.pack_start(neighbour, False, False, 0)
win.show_all()


def ready():
    x, y = inner.translate_coordinates(win, 0, 0)
    Path("ready").write_text(
        json.dumps(
            {
                "childPoint": [x + inner.get_allocated_width() / 2, y + inner.get_allocated_height() / 2],
                "clientSize": [win.get_allocated_width(), win.get_allocated_height()],
            }
        )
    )
    return False


GLib.timeout_add(80, ready)
Gtk.main()
