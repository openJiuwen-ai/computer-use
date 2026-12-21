# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""GTK-owned input effects, independent of SDK and MCP acknowledgements."""

import json
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

GLib.set_prgname("batch-parcels")
GLib.set_application_name("Batch parcels")
window = Gtk.Window(title="Parcel dispatch")
window.connect("destroy", Gtk.main_quit)
layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
window.add(layout)
field = Gtk.Entry(text="Draft")
field.get_accessible().set_name("Parcel code")
choices = Gtk.ListBox()
bays = []
for index, name in enumerate(("Bay Alder", "Bay Birch", "Bay Cedar")):
    bay = Gtk.RadioButton.new_with_label_from_widget(bays[0] if bays else None, name)
    choices.add(bay)
    bay.connect("toggled", lambda b, i=index: b.get_active() and choices.select_row(choices.get_row_at_index(i)))
    bays.append(bay)
choices.select_row(choices.get_row_at_index(0))
ready = Gtk.CheckButton(label="Mark ready")
save = Gtk.Button(label="Commit package")
clear = Gtk.Button(label="Clear dispatch")
draft = Gtk.Button(label="Commit draft", sensitive=False)
status = Gtk.Label(label="Awaiting dispatch")


def record(event):
    with Path("effects.jsonl").open("a", encoding="utf-8") as log:
        values = [event, field.get_text(), choices.get_selected_row().get_index(), ready.get_active()]
        log.write(json.dumps(values) + "\n")


def commit(_):
    status.set_text("Committed " + field.get_text())
    record("commit")


def reset(_):
    field.set_text("Draft")
    bays[0].set_active(True)
    ready.set_active(False)
    status.set_text("Dispatch cleared")
    record("clear")


save.connect("clicked", commit)
clear.connect("clicked", reset)
draft.connect("clicked", lambda _: record("wrong target"))
for control in (field, choices, ready, save, clear, draft, status):
    layout.add(control)
window.show_all()
GLib.timeout_add(300, lambda: Path("ready").touch())
Gtk.main()
