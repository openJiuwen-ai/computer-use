# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Windows real-input diagnostic, not natural-query agent acceptance.

Run in an unlocked Windows desktop after installing/building this SDK:
  uv run python tests/manual/windows_held_drag.py --output C:\\temp\\cua-held-probe

The owned WinForms fixture independently records delivered DOWN/MOVE/UP events.
Also run inside the existing child-session entry to validate that input domain.
"""

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4


def wait_until(predicate, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(0.04)
    raise AssertionError("The real fixture did not reach the expected state before the deadline")


def events(folder):
    path = folder / "events.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def run(folder):
    from computer_use import Computer
    from computer_use.errors import ComputerUseError

    folder = folder / ("run-" + uuid4().hex[:8])
    folder.mkdir()
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    fixture = Path(__file__).with_name("fixtures") / "HeldDragForms.cs"
    binary = folder / "HeldDragForms.exe"
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/target:winexe",
            "/r:System.Drawing.dll",
            "/r:System.Windows.Forms.dll",
            f"/out:{binary}",
            fixture,
        ],
        check=True,
    )
    tag = "Held drag probe " + uuid4().hex
    child = subprocess.Popen([binary, tag, str(folder)])
    computer = None
    previous = wt.POINT()
    owned_positions = ()
    try:
        ready = folder / "ready.json"
        wait_until(ready.exists)
        geometry = json.loads(ready.read_text())
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        user32.SetProcessDpiAwarenessContext(wt.HANDLE(-4))
        assert user32.GetCursorPos(ctypes.byref(previous))
        owned_positions = (geometry["start"], geometry["middle"], geometry["end"])
        assert user32.GetForegroundWindow() == geometry["hwnd"], "Activate the owned fixture before running this probe"
        computer = Computer()
        app = computer.app(window_title=tag)
        gesture = computer.begin_drag(tuple(geometry["start"]), timeout=10)
        feedback = gesture.move_and_observe(tuple(geometry["middle"]), app=app)
        assert feedback.gesture["state"] == "holding", feedback.gesture
        assert feedback.observation and feedback.observation.screenshot, "The real action-after image was not delivered"
        (folder / "while-held.png").write_bytes(feedback.observation.screenshot)
        assert not any(event["kind"] == "up" for event in events(folder)), "Observation prematurely released the mouse"
        gesture.move_to(tuple(geometry["end"]))
        gesture.release()
        released = gesture.status()
        assert released["state"] == "released", released
        wait_until(lambda: any(event["kind"] == "up" for event in events(folder)))
        first = events(folder)
        assert sum(event["kind"] == "down" for event in first) == 1
        assert sum(event["kind"] == "up" for event in first) == 1
        assert sum(event["kind"] == "move" for event in first) >= 2
        gesture.release()
        assert len(events(folder)) == len(first), "Duplicate release delivered another mouse event"

        expiring = computer.begin_drag(tuple(geometry["start"]), timeout=1)
        # No SDK call drives the native deadline during this wait.
        time.sleep(1.4)
        expired = expiring.status()
        assert expired["state"] == "expired", expired
        wait_until(lambda: sum(event["kind"] == "up" for event in events(folder)) == 2)
        final = events(folder)
        down = [event for event in final if event["kind"] == "down"]
        up = [event for event in final if event["kind"] == "up"]
        assert len(down) == len(up) == 2
        duration = up[1]["milliseconds"] - down[1]["milliseconds"]
        assert 800 <= duration <= 1800, f"Real window observed deadline release after {duration} ms"
        before = len(final)
        try:
            expiring.move_to(tuple(geometry["end"]))
        except ComputerUseError as error:
            expired_error = str(error)
        else:
            raise AssertionError("Expired movement unexpectedly succeeded")
        assert len(events(folder)) == before, "Expired movement delivered an extra event"
        assert user32.GetForegroundWindow() == geometry["hwnd"]
        scroll = computer.scroll("down", at=tuple(geometry["middle"]), pages=1)
        wait_until(lambda: any(e["kind"].startswith("wheel--") for e in events(folder)[before:]))
        wheel = events(folder)[before:]
        assert user32.GetForegroundWindow() == geometry["hwnd"]
        drag = computer.drag(tuple(geometry["start"]), tuple(geometry["end"]))
        wait_until(lambda: any(e["kind"] == "up" for e in events(folder)[before + len(wheel):]))
        once = events(folder)[before + len(wheel):]
        assert [e["kind"] for e in once if e["kind"] in ("down", "up")] == ["down", "up"]
        assert (once[-1]["x"], once[-1]["y"]) == (420, 100)
        for result in (scroll, drag):
            attempt, = result.impact["attempts"]
            assert attempt["route"] == "global_input"
            assert attempt["actual"]["desktop_changes"]["global_input"] == "yes"
        return {
            "status": "passed",
            "explicit_scroll": wheel,
            "explicit_drag": once,
            "fixture_directory": str(folder),
            "explicit_release": released,
            "expired": expired,
            "deadline_event_ms": duration,
            "expired_move_error": expired_error,
            "window_events": final,
        }
    finally:
        try:
            if computer is not None:
                computer.close()
        finally:
            # Only undo the fixture's own last move, after the held input is released.
            current = wt.POINT()
            if (owned_positions and user32.GetForegroundWindow() == geometry["hwnd"]
                    and user32.GetCursorPos(ctypes.byref(current))
                    and [current.x, current.y] in owned_positions and not (user32.GetAsyncKeyState(1) & 0x8000)):
                user32.SetCursorPos(previous.x, previous.y)
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    report = {"platform": platform.platform(), "scope": "real Win32 input and screenshot diagnostic"}
    try:
        if sys.platform != "win32":
            report.update(
                status="skipped", reason="Windows interactive desktop is required; no native input was attempted"
            )
        else:
            report.update(run(args.output))
    except Exception as error:
        report.update(status="failed", error=f"{type(error).__name__}: {error}")
        raise
    finally:
        (args.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        sys.stdout.write(json.dumps(report, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
