# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Two live GTK tables with independent input logs. Commands only rename or close the original window."""

import json
from pathlib import Path

import gi

# Select GI versions before importing their namespaces.
gi.require_version("Gtk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, GLib, Gtk  # noqa: E402

TITLE = "Retained workbook"
windows = {}
entries = {}
events = {"original": [], "sibling": []}
flags = {"sameTitles": False, "originalClosed": False}


def publish():
    snapshot = {
        **flags,
        "values": {name: {cell: entry.get_text() for cell, entry in cells.items()} for name, cells in entries.items()},
        "events": events,
    }
    tmp = Path("state.pending")
    tmp.write_text(json.dumps(snapshot))
    tmp.replace("state.json")


def record(owner, cell, event, **payload):
    events[owner].append({"cell": cell, "event": event, **payload})
    publish()


def create(owner, x):
    win = Gtk.Window(title=f"{TITLE} {owner}")
    windows[owner] = win
    win.move(x, 50)
    grid = Gtk.Grid()
    grid.set_row_spacing(4)
    grid.set_column_spacing(4)
    grid.get_accessible().set_role(Atk.Role.TABLE)
    grid.get_accessible().set_name("Workbook")
    entries[owner] = {}
    win.add(grid)
    for row, col, address in ((0, 0, "A1"), (0, 1, "B1"), (1, 0, "A2"), (1, 1, "B2")):
        field = Gtk.Entry()
        field.set_width_chars(7)
        field.get_accessible().set_name(address)
        entries[owner][address] = field
        field.connect("button-press-event", lambda _field, _event, cell=address: record(owner, cell, "down") or False)
        field.connect("button-release-event", lambda _field, _event, cell=address: record(owner, cell, "up") or False)
        field.connect("changed", lambda widget, cell=address: record(owner, cell, "changed", value=widget.get_text()))
        field.connect("activate", lambda widget, cell=address: record(owner, cell, "commit", value=widget.get_text()))
        grid.attach(field, col, row, 1, 1)
    win.show_all()


def control():
    if not flags["sameTitles"] and Path("same-titles").exists():
        for win in windows.values():
            win.set_title(TITLE)
        flags["sameTitles"] = True
        publish()
    if not flags["originalClosed"] and Path("remove-original").exists():
        windows["original"].destroy()
        flags["originalClosed"] = True
        publish()
    return True


create("original", 40)
create("sibling", 450)
publish()
GLib.timeout_add(15, control)
Gtk.main()
