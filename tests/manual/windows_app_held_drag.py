"""Windows directed HWND diagnostic; not a natural-query task or global poster test."""

import argparse
import ctypes
import ctypes.wintypes as wt
import io
import json
import os
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from PIL import Image


def wait_until(predicate):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.04)
    raise AssertionError("Owned fixture did not reach the required state")


def marker(image, color):
    pixels = Image.open(io.BytesIO(image)).convert("RGB")
    points = [(x, y) for y in range(pixels.height) for x in range(pixels.width)
              if pixels.getpixel((x, y)) == color]
    assert points, f"Fixture marker {color} missing from real delivered image"
    return tuple((min(p[i] for p in points) + max(p[i] for p in points)) // 2 for i in (0, 1))


def run(output):
    from computer_use import Computer

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wt.HWND
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
    user32.SetProcessDpiAwarenessContext.argtypes = [wt.HANDLE]
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

    def desktop():
        point = wt.POINT()
        assert user32.GetCursorPos(ctypes.byref(point))
        return {"foreground": user32.GetForegroundWindow(), "cursor": [point.x, point.y]}

    def events():
        path = output / "events.jsonl"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    binary = output / "AppHeldDragForms.exe"
    fixture = Path(__file__).with_name("fixtures") / "AppHeldDragForms.cs"
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    subprocess.run([compiler, "/nologo", "/target:winexe", "/r:System.Drawing.dll",
                    "/r:System.Windows.Forms.dll", f"/out:{binary}", fixture], check=True)
    title = "Directed drag " + uuid4().hex
    child = subprocess.Popen([binary, title, output])
    computer = None
    try:
        wait_until(lambda: (output / "ready").exists())
        baseline = desktop()
        assert baseline["foreground"] != int((output / "ready").read_text()), "Fixture must remain background"
        computer = Computer(allow_global_input=False)
        app = computer.app(window_title=title)
        observation = app.read(view="image")
        (output / "initial.png").write_bytes(observation.screenshot)
        start = marker(observation.screenshot, (30, 144, 255))
        end = marker(observation.screenshot, (255, 69, 0))
        middle = tuple((a + b) // 2 for a, b in zip(start, end))
        gesture = app.begin_drag(start, timeout=10)
        feedback = gesture.move_and_observe(middle)
        assert feedback.gesture["state"] == "holding" and feedback.gesture["scope"] == "app"
        assert feedback.observation.screenshot
        (output / "while-held.png").write_bytes(feedback.observation.screenshot)
        assert not any(e["kind"] == "up" for e in events())
        (output / "move-receiver").write_text("1")
        wait_until(lambda: (output / "receiver-moved").exists() and (output / "receiver-moved").read_text() == "1")
        previous = events()[-1]["screen"]
        before_move = len(events())
        gesture.move_to(end)
        assert max(abs(a - b) for a, b in zip(previous, events()[before_move]["screen"])) <= 8, (
            "Child motion changed the virtual pointer"
        )
        (output / "move-receiver").write_text("2")
        wait_until(lambda: (output / "receiver-moved").read_text() == "2")
        gesture.release()
        released = gesture.status()
        assert released["state"] == "released" and released["releaseDispatch"] == "dispatched"
        first = events()
        assert sum(e["kind"] == "down" for e in first) == sum(e["kind"] == "up" for e in first) == 1
        assert all(e["buttons"] & 1 for e in first if e["kind"] in ("down", "move"))
        assert len({e["hwnd"] for e in first}) == 1
        assert first[-1]["screen"] == first[-2]["screen"], "UP moved with its child HWND instead of the virtual pointer"
        gesture.release()
        assert events() == first
        assert desktop() == baseline
        assert all(e["foreground"] == baseline["foreground"] and e["cursor"] == baseline["cursor"] for e in first)

        final_image = app.read(view="image").screenshot
        (output / "released.png").write_bytes(final_image)
        final_point = marker(final_image, (30, 144, 255))
        assert max(abs(a - b) for a, b in zip(final_point, end)) <= 2
        expiring = app.begin_drag(start, timeout=1)
        time.sleep(1.4)
        expired = expiring.status()
        assert expired["state"] == "expired" and expired["releaseDispatch"] == "dispatched"
        second = events()[len(first):]
        assert second[0]["kind"] == "down" and second[-1]["kind"] == "up"
        assert 800 <= second[-1]["milliseconds"] - second[0]["milliseconds"] <= 1800

        app.read(view="image")
        app.begin_drag(start)
        before_close = events()
        computer.close()
        computer = None
        wait_until(lambda: len(events()) > len(before_close))
        assert events()[-1]["kind"] == "up", "Disconnect did not release the original receiver"

        computer = Computer(allow_global_input=False)
        app = computer.app(window_title=title)
        app.read(view="image")
        disappearing = app.begin_drag(start)
        before_gone = events()
        (output / "close-receiver").write_text("close owned child")
        wait_until(lambda: (output / "receiver-replaced").exists())
        disappearing.release()
        gone = disappearing.status()
        assert gone["state"] == "released" and gone["releaseDispatch"] == "notDispatched"
        assert events() == before_gone, "Cleanup was sent to a replacement HWND"
        assert desktop() == baseline
        return {"status": "passed", "baseline": baseline, "explicit": released, "expired": expired,
                "recipient_gone": gone, "events": events(), "scope": "Background directed-message technical probe"}
    finally:
        if computer is not None:
            computer.close()
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    report = {"status": "failed", "scope": "Windows HWND directed technical probe"}
    try:
        report = run(args.output)
    except Exception as error:
        report["error"] = f"{type(error).__name__}: {error}"
        raise
    finally:
        (args.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
