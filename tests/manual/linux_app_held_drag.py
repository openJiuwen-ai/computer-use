# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Public SDK App held drag diagnostic, not natural-query acceptance.

Run on an isolated X11 desktop with the installed candidate SDK and GTK3:
  CUA_PUBLIC_DRAG_ISOLATED=1 python tests/manual/linux_app_held_drag.py --output OUTPUT
The system /usr/bin/python3 must provide GTK3 and python-xlib. No global input
is allowed. The existing global strict-button probes remain separate.
"""

import argparse
import hashlib
import io
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path
from uuid import uuid4


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def wait(predicate, timeout=12):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = predicate()
        if result:
            return result
        time.sleep(0.05)
    raise AssertionError("Owned GTK fixture did not reach the expected state")


def pixels(image, color):
    rgb = image.convert("RGB")
    selected = []
    for y in range(rgb.height):
        for x in range(rgb.width):
            r, g, b = rgb.getpixel((x, y))
            matches = (
                (r < 70 and 110 < g < 180 and b > 220) if color == "blue" else (r > 210 and 80 < g < 170 and b < 80)
            )
            if matches:
                selected.append((x, y))
    assert len(selected) >= 100, f"No unambiguous {color} fixture region in delivered image"
    xs, ys = zip(*selected)
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)


def events(folder):
    path = folder / "events.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def near(actual, expected, tolerance=4):
    assert all(abs(a - b) <= tolerance for a, b in zip(actual, expected)), (actual, expected)


def system_input():
    code = (
        "import contextlib,json,sys; from Xlib import display\n"
        "with contextlib.redirect_stdout(sys.stderr):\n"
        "    d=display.Display()\n"
        "p=d.screen().root.query_pointer(); f=d.get_input_focus().focus; "
        "print(json.dumps(dict(x=p.root_x,y=p.root_y,mask=p.mask,focus=getattr(f,'id',f)))); d.close()"
    )
    return json.loads(subprocess.check_output(["/usr/bin/python3", "-c", code], text=True))


def run(folder):
    assert sys.platform == "linux" and os.environ.get("XDG_SESSION_TYPE") == "x11"
    assert os.environ.get("CUA_PUBLIC_DRAG_ISOLATED") == "1", "Explicit isolated-display opt-in required"
    import computer_use
    from computer_use import Computer
    from PIL import Image

    sdk_path = Path(computer_use.__file__).resolve()
    assert "site-packages" in sdk_path.parts, f"Expected installed SDK, got {sdk_path}"
    title = "Public SDK held drag " + uuid4().hex[:12]
    fixture_log = (folder / "fixture.log").open("w")
    child = subprocess.Popen(
        ["/usr/bin/python3", str(Path(__file__).with_name("fixtures") / "LinuxAppDrag.py"), str(folder), title],
        stdout=fixture_log,
        stderr=subprocess.STDOUT,
    )
    computer = gesture = None
    try:
        wait(lambda: (folder / "ready.json").exists())
        ready = json.loads((folder / "ready.json").read_text())
        computer = Computer(allow_global_input=False)
        applications = computer.list_apps()
        save(
            folder / "applications.json",
            [
                {name: getattr(item, name) for name in ("id", "display_name", "is_running", "identifier", "aliases")}
                for item in applications
            ],
        )
        matches = [
            item
            for item in applications
            if item.is_running and title in (item.display_name, item.identifier, *item.aliases)
        ]
        assert len(matches) == 1, f"Expected one owned application named {title}; see applications.json"
        app = computer.app(matches[0].id)
        before = app.read(view="image")
        assert before.screenshot, "No initial real application image"
        first = bytes(before.screenshot)
        (folder / "before.png").write_bytes(first)
        (folder / "before.txt").write_text(before.text)
        with Image.open(io.BytesIO(first)) as image:
            start, target = pixels(image, "blue"), pixels(image, "orange")
            size = image.size
        middle = ((start[0] + target[0]) / 2, (start[1] + target[1]) / 2)
        source = {
            "api": "App.point",
            "space": "delivered application image pixels",
            "frame_sha256": hashlib.sha256(first).hexdigest(),
            "image_size": size,
            "start": start,
            "first_destination": middle,
            "final_destination": target,
        }
        system_before = system_input()
        gesture = app.begin_drag(start, timeout=30)
        initial_state = gesture.status()
        feedback = gesture.move_and_observe(middle)
        assert feedback.observation_error is None and feedback.gesture_error is None
        assert feedback.gesture and feedback.gesture["state"] == "holding", feedback.gesture
        assert 0 < feedback.gesture["remainingMs"] < initial_state["remainingMs"] <= 30000
        assert feedback.observation and feedback.observation.screenshot, "No action-after image"
        held_png = bytes(feedback.observation.screenshot)
        (folder / "held.png").write_bytes(held_png)
        with Image.open(io.BytesIO(held_png)) as image:
            actual_middle, fresh_target = pixels(image, "blue"), pixels(image, "orange")
        near(actual_middle, middle)
        assert actual_middle != start, "Image did not reflect real movement"
        assert not any(e["kind"] == "up" for e in events(folder)), "Read/feedback prematurely released input"
        origin = ready["origin"]
        native_middle = (origin[0] + middle[0], origin[1] + middle[1])
        position = feedback.gesture["position"]
        near((position["x"], position["y"]), native_middle)
        moves = [e for e in events(folder) if e["kind"] == "move"]
        assert moves, "Owned GTK window received no held motion"
        near(moves[-1]["root"], native_middle)
        second = gesture.move_and_observe(fresh_target)
        assert second.gesture["state"] == "holding" and second.observation.screenshot
        (folder / "aligned-held.png").write_bytes(second.observation.screenshot)
        with Image.open(io.BytesIO(second.observation.screenshot)) as image:
            near(pixels(image, "blue"), fresh_target)
        gesture.release()
        ended = gesture.status()
        assert ended["state"] == "released", ended
        wait(lambda: any(e["kind"] == "up" for e in events(folder)))
        trace = events(folder)
        system_after = system_input()
        assert system_before == system_after, (system_before, system_after)
        assert all(event["synthetic"] for event in trace)
        assert all(event["buttons"] & 256 for event in trace if event["kind"] == "move")
        assert sum(e["kind"] == "down" for e in trace) == 1
        assert sum(e["kind"] == "up" for e in trace) == 1
        near(trace[-1]["root"], (origin[0] + fresh_target[0], origin[1] + fresh_target[1]))
        gesture.release()
        assert events(folder) == trace, "Repeated release delivered another event"
        return {
            "status": "passed",
            "installed_sdk": str(sdk_path),
            "display": os.environ.get("DISPLAY"),
            "coordinate_source": source,
            "observed_middle": actual_middle,
            "initial_state": initial_state,
            "feedback_state": feedback.gesture,
            "final_feedback_state": second.gesture,
            "released_state": ended,
            "system_input_before": system_before,
            "system_input_after": system_after,
            "window_events": trace,
            "first_image_sha256": source["frame_sha256"],
            "held_image_sha256": hashlib.sha256(held_png).hexdigest(),
            "scope": (
                "Directed public SDK -> installed production driver; GTK independently observes real events. "
                "Not natural-agent acceptance or MCP presentation verification."
            ),
        }
    finally:
        try:
            if gesture is not None:
                gesture.release()
            if computer is not None:
                computer.close()
        finally:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=5)
            fixture_log.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    assert not (args.output / "ready.json").exists(), "Use a fresh output directory for every run"
    report = {"status": "failed", "scope": "directed public SDK technical probe"}
    try:
        report = run(args.output)
    except Exception as error:
        report.update(error=f"{type(error).__name__}: {error}", traceback=traceback.format_exc())
        raise
    finally:
        save(args.output / "report.json", report)
        sys.stdout.write(json.dumps(report, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
