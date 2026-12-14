# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Separate GTK process writing widget receipts independently of the driver."""

import json
from pathlib import Path

import gi

# Select GI versions before importing their namespaces.
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Atk, Gdk, GLib, Gtk  # noqa: E402

events = Path("events.jsonl")
window = Gtk.Window(title="SDK Linux click recipient")
window.set_default_size(560, 420)
window.move(30, 30)
window.connect("destroy", Gtk.main_quit)
vertical = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
window.add(vertical)
top = Gtk.Fixed()
top.set_size_request(-1, 88)
vertical.pack_start(top, False, True, 0)


class ViewportAccessible(Gtk.ScrolledWindowAccessible, Atk.Component):
    __gtype_name__ = "CuaClickViewportAccessible"

    def do_ref_accessible_at_point(self, x, y, coordinate_type):
        # Report the visible widget at this screen coordinate; the same method handles every row.
        # GTK3's stock scrolled window on this image reports only its own accessible.
        x0, y0 = window.get_window().get_origin()[-2:]
        vx, vy = self.get_widget().translate_coordinates(window, 0, 0)
        if (
            coordinate_type == Atk.CoordType.SCREEN
            and vx <= x - x0 < vx + view.get_allocated_width()
            and vy <= y - y0 < vy + view.get_allocated_height()
        ):
            for widget in content.get_children():
                wx, wy = widget.translate_coordinates(window, 0, 0)
                if (
                    wx <= x - x0 < wx + widget.get_allocated_width()
                    and wy <= y - y0 < wy + widget.get_allocated_height()
                ):
                    return widget.get_accessible()
        return None


class ReportingViewport(Gtk.ScrolledWindow):
    __gtype_name__ = "CuaClickReportingViewport"


view = ReportingViewport()
view.set_accessible_type(ViewportAccessible.__gtype__)
view.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.ALWAYS)
vertical.pack_start(view, True, True, 0)
content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
view.add(content)
business = {}


def log(name, event, widget, **extra):
    with events.open("a") as stream:
        print(
            json.dumps(dict(receiver=name, event=event, widgetWidth=widget.get_allocated_width(), **extra)), file=stream
        )


class RevealableAccessible(Gtk.WidgetAccessible, Atk.Component):
    __gtype_name__ = "CuaClickRevealableAccessible"

    def do_scroll_to(self, position):
        widget = self.get_widget()
        viewport = widget.get_ancestor(Gtk.ScrolledWindow)
        adjustment = viewport.get_vadjustment()
        _, y = widget.translate_coordinates(content, 0, 0)
        adjustment.clamp_page(y, y + widget.get_allocated_height())
        log("Revealable row", "scroll_to", widget, position=int(position), adjustment=adjustment.get_value())
        return True


class RevealableTile(Gtk.DrawingArea):
    __gtype_name__ = "CuaClickRevealableTile"


def tile(name, width=110, height=44):
    if name == "Revealable row":
        widget = RevealableTile()
        widget.set_accessible_type(RevealableAccessible.__gtype__)
    else:
        widget = Gtk.DrawingArea()
    widget.get_accessible().set_name(name)
    widget.set_size_request(width, height)
    widget.add_events(
        Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK
    )
    pressed = False
    business[name] = 0

    def on_enter(widget, event):
        if name == "Hover A":
            widget.set_size_request(190, height)
            window.check_resize()
            log(name, "hover", widget)
        return False

    def on_down(widget, event):
        nonlocal pressed
        pressed = True
        log(name, "down", widget, rootPoint=[event.x_root, event.y_root])
        return True

    def on_up(widget, event):
        nonlocal pressed
        log(name, "up", widget, rootPoint=[event.x_root, event.y_root])
        if pressed:
            business[name] += 1
            pressed = False
            log(name, "activated", widget, count=business[name])
        return True

    widget.connect("enter-notify-event", on_enter)
    widget.connect("button-press-event", on_down)
    widget.connect("button-release-event", on_up)
    return widget


top.put(tile("Hover A"), 20, 14)
top.put(tile("Under sibling D"), 250, 14)
top.put(tile("Neighbour B"), 285, 14)
top.put(tile("Partly obscured C"), 425, 14)
for i in range(14):
    content.pack_start(tile("Scroll target" if i == 13 else f"Row {i}"), False, True, 0)
content.pack_start(tile("Revealable row"), False, True, 0)

# Stock GtkNotebook/ATK Selection: no custom page-selection implementation.
# The separately logged GTK callback proves selection is followed by real
# pointer delivery; selecting a page is not itself a click on its content.
notebook = Gtk.Notebook()
notebook.set_size_request(-1, 140)
vertical.pack_start(notebook, False, True, 0)
page_targets = []
for label, name in (
    ("Current", "Selected page content"),
    ("Hidden", "Hidden page content"),
    ("Withdraw", "Removed page content"),
):
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    target = tile(name)
    body.pack_start(target, True, True, 0)
    page_targets.append(target)
    notebook.append_page(body, Gtk.Label(label=label))


def page_changed(widget, page, index):
    log("Notebook", "page-selected", widget, page=index)
    if index == 2:
        page_targets[index].destroy()
        log("Removed page content", "destroyed", widget, page=index)


notebook.connect("switch-page", page_changed)
window.show_all()
cover = Gtk.Window(type=Gtk.WindowType.POPUP)
cover.set_accept_focus(False)
cover.set_type_hint(Gdk.WindowTypeHint.TOOLTIP)
cover.add(tile("Occluding window", 30, 44))


def show_cover():
    x, y = window.get_window().get_origin()[-2:]
    cover.move(x + 425 + 40, y + 14)
    cover.show_all()
    return False


GLib.timeout_add(70, show_cover)
GLib.timeout_add(100, lambda: (Path("receiver.ready").touch(), False)[1])
Gtk.main()
