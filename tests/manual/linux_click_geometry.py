# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run from the checkout with /usr/bin/python3 tests/manual/linux_click_geometry.py.

Starts its own Xvfb and D-Bus session. Install Debian packages python3-gi,
gir1.2-gtk-3.0, gir1.2-atspi-2.0, at-spi2-core, python3-xlib, python3-pil,
dbus-daemon, xvfb, openbox, xauth and libxkbcommon-x11-0. Set --output to
a new directory to retain per-action receipts and independently logged GTK events.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Event

WINDOW = "SDK Linux click recipient"
NAMES = (
    "Hover A", "Partly obscured C", "Under sibling D", "Scroll target", "Revealable row",
    "Selected page content", "Hidden page content", "Removed page content",
)


@contextmanager
def child(*args):
    proc = subprocess.Popen(args)
    try:
        yield proc
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def acquire_elements(native, ctx):
    ax = native.b.ax
    for _ in range(36):
        ax.begin(ctx)
        _, members, _, _ = native.directory.discover(ctx, include_installations=False)
        for app, windows in members.items():
            if any(w.window.title == WINDOW for w in windows):
                rows = native.directory.read(app, ctx)["surfaces"]
                surface = next((r for r in rows if r["title"] == WINDOW and r["node"]), None)
                if surface:
                    root = native.store.get(surface["node"], surface["surface"]).obj
                    by_name, stack = {}, [root]
                    while stack:
                        obj = stack.pop()
                        name = ax.call(ax.atspi.Accessible.get_name, obj)
                        if name in NAMES:
                            assert name not in by_name
                            by_name[name] = obj
                        stack.extend(ax.children(obj, 60, []))
                    if set(by_name) == set(NAMES):
                        return surface, by_name
        ctx.pause(0.08)
    raise AssertionError("Owned GTK elements did not appear")


def element_click(native, ctx, target):
    opened = native.perform(
        "begin",
        {
            "mode": "write",
            "target": target,
            "intent": {"kind": "click", "parameters": {}},
            "clickContract": "v3",
            "actionIntentOffers": "v1",
        },
        ctx,
    )
    op = opened["operation"]
    try:
        facts = native.perform(
            "inspect",
            {
                "operation": op,
                "target": target,
                "query": {
                    "kind": "inputContext",
                    "within": [],
                },
            },
            ctx,
        )
        # These DrawingAreas expose no semantic click. Each can only receive this one physical route.
        (pointer,) = facts["primitives"]
        assert pointer["unit"] == "pointer_sequence"
        offer = pointer["click"]
        assert offer["admission"] == "ready" or "background" in offer["preparationOptions"], offer
        command = {"kind": "pointer_sequence", "primitiveId": pointer["id"], "target": target, "foreground": False}
        return offer, native.perform("execute", {"operation": op, "step": 1, "command": command}, ctx)
    finally:
        native.perform("finish", {"operation": op}, ctx)


def exercise():
    from computer_use_linux.contracts.protocol import Request
    from computer_use_linux.runtime.native import NativeExecution
    from computer_use_linux.runtime.native_backend import NativeBackend

    stop = Event()
    backend = NativeBackend(True, stop)
    native = NativeExecution(backend, "fixture")
    try:
        assert backend.desktop.session_type == "x11" and backend.desktop.can_input
        ctx = Request(time.monotonic() + 45, stop, pump=backend.pump)
        surface, nodes = acquire_elements(native, ctx)
        for name in NAMES:
            obj = nodes[name]
            before = native.b.ax.rect(obj)
            path = Path("events.jsonl")
            event_offset = path.stat().st_size
            target = {
                "session": "fixture",
                "instance": surface["instance"],
                "rootWindow": surface["window"],
                "surface": surface["surface"],
                "node": native.store.keep(surface["surface"], obj),
                "capture": None,
            }
            offer, receipt = element_click(native, ctx, target)
            until = time.monotonic() + 0.65
            while True:
                with path.open("rb") as stream:
                    stream.seek(event_offset)
                    events = [json.loads(line) for line in stream if line.endswith(b"\n")]
                if any(e["event"] == "activated" for e in events) or time.monotonic() >= until:
                    break
                ctx.pause(0.015)
            with Path("results.jsonl").open("a") as stream:
                print(
                    json.dumps(
                        {
                            "target": name, "binding": target, "before": before, "offer": offer,
                            "receipt": receipt, "receiver": events,
                        }
                    ),
                    file=stream,
                )
            requested = [(e["receiver"], e["event"]) for e in events if e["event"] in ("down", "up", "activated")]
            if name == "Removed page content":
                assert receipt["dispatch"] == "notDispatched" and requested == [], (receipt, events)
                assert any(e["event"] == "destroyed" for e in events), events
                assert any(
                    "Selection.select_child" in step["observations"][0] and step["dispatch"] == "dispatched"
                    for step in receipt["click"]["preparationEvidence"]
                ), receipt
                assert receipt["click"]["continuation"]["kind"] == "observe", receipt
                continue
            if name == "Scroll target" and receipt["dispatch"] == "notDispatched":
                # GTK versions without the Component.scroll_to implementation may decline this stock DrawingArea.
                assert "background" in offer["preparationOptions"] and requested == [], (offer, events)
                continue
            assert receipt["errorCode"] is None and receipt["dispatch"] == "dispatched", receipt
            assert requested == [(name, kind) for kind in ("down", "up", "activated")], events
            down = next(e for e in events if e["event"] == "down")
            center = (before[0] + before[2] // 2, before[1] + before[3] // 2)
            if name == "Hover A":
                assert down["widgetWidth"] > before[2] and tuple(down["rootPoint"]) == center
            if name in ("Under sibling D", "Partly obscured C"):
                assert tuple(down["rootPoint"]) != center
            if name == "Revealable row":
                assert [e["event"] for e in events].count("scroll_to") == 1 and before[0] < 0
                assert any(
                    "originalTargetViewportProgress=confirmed" in step["observations"]
                    for step in receipt["click"]["preparationEvidence"]
                )
            if name == "Selected page content":
                assert not any(e["event"] == "page-selected" for e in events), events
            if name == "Hidden page content":
                assert [e["page"] for e in events if e["event"] == "page-selected"] == [1], events
                assert any(
                    "originalTargetPageProgress=confirmed" in step["observations"]
                    for step in receipt["click"]["preparationEvidence"]
                ), receipt
    finally:
        native.close()
        backend.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--in-test-session", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    here = Path(__file__).resolve()
    if args.in_test_session:
        with child("openbox"), child(sys.executable, here.parent / "fixtures" / "linux_geometry_gtk.py") as receiver:
            for _ in range(50):
                if Path("receiver.ready").exists():
                    break
                assert receiver.poll() is None, "The owned GTK process stopped"
                time.sleep(0.04)
            Path("events.jsonl").touch()
            exercise()
        return
    with tempfile.TemporaryDirectory(prefix="sdk-linux-geometry-") as temporary:
        folder = Path(temporary) if args.output is None else args.output.resolve()
        if args.output is not None:
            folder.mkdir(parents=True, exist_ok=False)
        runtime = Path(temporary) / "runtime"
        runtime.mkdir(mode=0o700)
        env = dict(
            os.environ,
            XDG_RUNTIME_DIR=str(runtime),
            XDG_SESSION_TYPE="x11",
            GDK_BACKEND="x11",
            NO_AT_BRIDGE="0",
            GTK_MODULES="gail:atk-bridge",
            PYTHONPATH=os.pathsep.join(filter(None, (
                str(here.parents[2] / "os_adapter/linux/src"), os.environ.get("PYTHONPATH"),
            ))),
        )
        for key in ("WAYLAND_DISPLAY", "AT_SPI_BUS_ADDRESS", "DBUS_SESSION_BUS_ADDRESS"):
            env.pop(key, None)
        subprocess.run(
            [
                "dbus-run-session",
                "--",
                "xvfb-run",
                "-a",
                "-s",
                "-screen 0 1024x768x24 -nolisten tcp",
                sys.executable,
                here,
                "--in-test-session",
            ],
            check=True,
            cwd=folder,
            env=env,
        )
        sys.stdout.write(f"{len(NAMES)} GTK click cases passed" + (f" in {folder}" if args.output else "") + "\n")


if __name__ == "__main__":
    main()
