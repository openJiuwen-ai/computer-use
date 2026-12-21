"""Windows directed HWND diagnostic; not a natural-query task or global poster test."""

import argparse
import ctypes
import ctypes.wintypes as wt
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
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
    points = [(x, y) for y in range(pixels.height) for x in range(pixels.width) if pixels.getpixel((x, y)) == color]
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

    def move_receiver(number):
        # Hold the command open through acknowledgement. The fixture must
        # observe the signal even if a timer tick overlaps publication.
        with (output / f"move-receiver-{number}").open("x"):
            wait_until((output / f"receiver-moved-{number}").exists)

    def origin(event):
        return event["screen"][0] - event["x"], event["screen"][1] - event["y"]

    binary = output / "AppHeldDragForms.exe"
    fixture = Path(__file__).with_name("fixtures") / "AppHeldDragForms.cs"
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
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
    title = "Directed drag " + uuid4().hex
    child = subprocess.Popen([binary, title, output])
    computer = gesture = None
    try:
        wait_until(lambda: (output / "ready").exists())
        baseline = desktop()
        assert baseline["foreground"] != int((output / "ready").read_text()), "Fixture must remain background"
        computer = Computer()
        app = computer.app(window_title=title)
        observation = app.read(view="image")
        (output / "initial.png").write_bytes(observation.screenshot)
        start = marker(observation.screenshot, (30, 144, 255))
        end = marker(observation.screenshot, (255, 69, 0))
        middle = tuple((a + b) // 2 for a, b in zip(start, end))
        gesture = app.begin_drag(start, timeout=10)
        feedback = gesture.move_and_observe(middle)
        assert feedback.gesture["state"] == "holding" and feedback.gesture["scope"] == "app", feedback.gesture
        assert feedback.observation.screenshot
        (output / "while-held.png").write_bytes(feedback.observation.screenshot)
        assert not any(e["kind"] == "up" for e in events())
        move_receiver(1)
        previous = events()[-1]["screen"]
        before_move = len(events())
        gesture.move_to(end)
        assert max(abs(a - b) for a, b in zip(previous, events()[before_move]["screen"])) <= 8, (
            "Child motion changed the virtual pointer"
        )
        move_receiver(2)
        gesture.release()
        released = gesture.status()
        assert released["state"] == "released" and released["releaseDispatch"] == "dispatched"
        first = events()
        assert sum(e["kind"] == "down" for e in first) == sum(e["kind"] == "up" for e in first) == 1
        assert all(e["buttons"] & 1 for e in first if e["kind"] in ("down", "move"))
        assert len({e["hwnd"] for e in first}) == 1
        x, y = origin(first[0])
        assert origin(first[before_move]) == (x + 12, y + 7) and origin(first[-1]) == (x + 24, y + 14)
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
        second = events()[len(first) :]
        assert second[0]["kind"] == "down" and second[-1]["kind"] == "up"
        assert 800 <= second[-1]["milliseconds"] - second[0]["milliseconds"] <= 1800

        app.read(view="image")
        app.begin_drag(start)
        before_close = events()
        computer.close()
        computer = None
        wait_until(lambda: len(events()) > len(before_close))
        assert events()[-1]["kind"] == "up", "Disconnect did not release the original receiver"

        computer = Computer()
        app = computer.app(window_title=title)
        app.read(view="image")
        disappearing = app.begin_drag(start)
        before_gone = events()
        (output / "close-receiver").touch(exist_ok=False)
        wait_until(lambda: (output / "receiver-replaced").exists())
        disappearing.release()
        gone = disappearing.status()
        assert gone["state"] == "released" and gone["releaseDispatch"] == "notDispatched"
        assert events() == before_gone, "Cleanup was sent to a replacement HWND"
        # Losing the pressed HWND must not leave the sender reserved against
        # a later, independently observed target from this same connection.
        fresh_image = app.read(view="image").screenshot
        app.click(at=marker(fresh_image, (30, 144, 255)), force_pointer=True)
        fresh = events()[len(before_gone) :]
        assert [event["kind"] for event in fresh] == ["down", "up"]
        assert {event["hwnd"] for event in fresh} == {int((output / "receiver-replaced").read_text())}
        assert desktop() == baseline
        return {
            "status": "passed",
            "baseline": baseline,
            "explicit": released,
            "expired": expired,
            "recipient_gone": gone,
            "events": events(),
            "scope": "Background directed-message technical probe",
        }
    except Exception as error:
        if gesture is not None and computer is not None:
            # A missing UP is not enough to tell an expired gesture from
            # handoff or worker retirement. Sample the original connection.
            try:
                current = desktop()
                pid = wt.DWORD()
                user32.GetWindowThreadProcessId(wt.HWND(current["foreground"]), ctypes.byref(pid))
                error.add_note(f"Initial gesture at failure: {gesture.status()}, desktop: {current}")
                error.add_note(f"Foreground belongs to fixture: {pid.value == child.pid}")
            except Exception as query_error:  # noqa: BLE001 - preserve the original diagnostic
                error.add_note(f"Gesture state unavailable: {type(query_error).__name__}")
        raise
    finally:
        try:
            if computer is not None:
                computer.close()
        finally:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=8)


@contextmanager
def probe_directory():
    root = Path(tempfile.mkdtemp(prefix="cu-hold-"))
    try:
        yield root
    finally:
        # A capture helper can still have its image mapped as the driver exits.
        # Retry removal only for this copy's binaries. Never suppress a leak.
        deadline = time.monotonic() + 3
        while True:
            try:
                shutil.rmtree(root)
                break
            except PermissionError as error:
                binary = Path(error.filename or "")
                if (
                    binary.parent != root / "os_adapter/windows/.build"
                    or binary.suffix.lower() not in {".exe", ".dll"}
                    or time.monotonic() >= deadline
                ):
                    raise
                time.sleep(0.04)


@contextmanager
def probe_driver(source_path, edit):
    """Build and use a modified SDK copy without editing the checkout or the target."""
    from computer_use.paths import native_driver
    from computer_use_native_tools.native import build_windows

    checkout = Path(__file__).resolve().parents[2]
    with probe_directory() as root:
        for part in ("windows/Sources", "windows/Build", "windows/Workers", "assets/agent-pointer"):
            shutil.copytree(checkout / "os_adapter" / part, root / "os_adapter" / part)
        (root / "os_adapter/macos/Sources/Preview").mkdir(parents=True)
        source = root / "os_adapter/windows/Sources" / source_path
        source.write_text(edit(source.read_text(encoding="utf-8")), encoding="utf-8")
        driver = build_windows(root)
        with patch("computer_use.native.connection.native_driver", return_value=native_driver(root=root)):
            yield driver


def run_with_recycle(output):
    """Force a private read-recycle receipt on a test build only."""

    def recycle(code):
        before_recycle = '                if (response.ContainsKey("recycleReadWorker")'
        assert code.count(before_recycle) == 1
        probe = """
                if (pairs.HasHeldPair && (method == "capture" || method == "begin"))
                {
                    var file = System.IO.Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "workers.log");
                    System.IO.File.AppendAllText(file, method + " " + ((NativeChildProcess)child).ProcessId +
                                                 Environment.NewLine);
                    if (method == "capture" && !writeRequest) response["recycleReadWorker"] = true;
                }
"""
        return code.replace(before_recycle, probe + before_recycle)

    with probe_driver("Runtime/NativeIsolatedRuntime.cs", recycle) as driver:
        report = run(output)
        log = (driver.parent / "workers.log").read_text(encoding="utf-8").splitlines()
        capture = next(i for i, line in enumerate(log) if line.startswith("capture "))
        before = int(log[capture].split()[1])
        after = int(next(line.split()[1] for line in log[capture + 1 :] if line.startswith("begin ")))
        assert before != after, "The regression did not replace the UIA worker during the hold"
        report["readRecycle"] = {
            "before": before,
            "after": after,
            "driver": hashlib.sha256(driver.read_bytes()).hexdigest(),
        }
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--recycle-read-worker", action="store_true", help="Build an isolated read recycling test copy")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    report = {"status": "failed", "scope": "Windows HWND directed technical probe"}
    try:
        report = run_with_recycle(args.output) if args.recycle_read_worker else run(args.output)
    except Exception as error:
        report["error"] = f"{type(error).__name__}: {error}"
        report["notes"] = getattr(error, "__notes__", [])
        raise
    finally:
        (args.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
