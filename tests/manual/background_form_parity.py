# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Run one identical, local Chrome task on the two source-checkout drivers.

On Windows use windows_background_matrix.py OUTPUT chrome --quiet --repeat 20.
On macOS run this file with OUTPUT --repeat 20. No user document or profile is used.
"""

import argparse
import hashlib
import io
import json
import platform
import subprocess
import time
import traceback
from pathlib import Path
from uuid import uuid4

from computer_use import Computer
from computer_use.paths import native_driver
from PIL import Image

FORM = Path(__file__).with_name("fixtures") / "windows_background_form.html"


def wait_for(predicate, timeout=6):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if value := predicate():
            return value
        time.sleep(0.025)
    raise AssertionError("Expected effect missing from the isolated form")


def marker(png, color):
    image = Image.open(io.BytesIO(png)).convert("RGB")
    # The same CSS colors arrive in sRGB or the display profile. Find the
    # dominant filled region of the requested hue, ignoring small icons.
    from collections import Counter

    palette = Counter(image.get_flattened_data() if hasattr(image, "get_flattened_data") else image.getdata())
    red = color[0] > color[2]
    fill = next(
        (
            rgb
            for rgb, count in palette.most_common(64)
            if count > 1000 and (rgb[0] - rgb[2] if red else rgb[2] - rgb[0]) > 145
        ),
        None,
    )
    assert fill, f"Fixture marker {color} absent from the actual window capture"
    from PIL import ImageChops

    binary = [channel.point(lambda x, v=v: 255 if x == v else 0) for channel, v in zip(image.split(), fill)]
    left, top, right, bottom = ImageChops.darker(ImageChops.darker(binary[0], binary[1]), binary[2]).getbbox()
    return (left + right) // 2, (top + bottom) // 2


def form_state(title, token):
    data = title.split(token + "|", 1)[1].split("|")[0]
    if data == "ready":
        return {
            "inner": 0,
            "outer": 0,
            "selected": "other",
            "submitted": 0,
            "text": "",
            "neighbor": "neighbor",
            "changes": 0,
        }
    submitted, changes, value, neighbor, active, inner, outer, last = json.loads(data)
    codes = ("", "test搜索", "test42", "<unexpected>")
    return {
        "inner": inner,
        "outer": outer,
        "selected": {0: "other", 1: "search"}.get(active),
        "submitted": submitted,
        "changes": changes,
        "text": codes[value],
        "lastText": codes[last],
        "neighbor": "neighbor" if neighbor else "<changed>",
    }


def exercise(app, call, state, report, repeat, *, window=None):
    image = call("read", lambda: app.read(view="image", window=window), read=True).screenshot
    field, viewport = marker(image, (30, 144, 255)), marker(image, (255, 69, 0))
    payload = report["payload"]
    report["chains"] = []
    for index in range(repeat):
        if index:
            wait_for(lambda: state()["selected"] == "other" and state()["inner"] == 0)
            image = call("read", lambda: app.read(view="image", window=window), read=True).screenshot
        point, inner = app.point(field, window=window), app.point(viewport, window=window)
        before = state()
        assert before["neighbor"] == "neighbor" and before["submitted"] == index and before["text"] == "", before
        start = time.perf_counter()
        call(
            "scroll",
            lambda inner=inner: app.scroll("down", at=inner, pages=0.5, window=window),
            lambda: wait_for(lambda: state()["inner"] > 0 and state()["outer"] == 0),
        )
        offset = state()["inner"]
        call(
            "edit",
            lambda point=point: app.click(at=point, window=window),
            lambda: wait_for(lambda: state()["selected"] == "search"),
        )
        call(
            "text", lambda: app.type_text(payload, window=window), lambda: wait_for(lambda: state()["text"] == payload)
        )
        call(
            "submit",
            lambda: app.press_key("Return", window=window),
            lambda index=index: wait_for(lambda: state()["submitted"] == index + 1),
        )
        elapsed = round(1000 * (time.perf_counter() - start), 1)
        final = state()
        assert final["neighbor"] == "neighbor" and final["lastText"] == payload, final
        assert final["submitted"] == index + 1 and final["outer"] == 0, final
        report["chains"].append(
            {
                "elapsedMs": elapsed,
                "offset": offset,
                "submitted": final["submitted"],
                "changes": final["changes"] - before["changes"],
            }
        )
    time.sleep(0.2)
    report["state"] = state()
    assert report["state"]["submitted"] == repeat, report["state"]


def exercise_search(app, call, state, report, repeat, *, window=None):
    """Exercise the same two-field form on WinForms and AppKit."""
    report["chains"] = []
    for index in range(repeat):
        image = call("read", lambda: app.read(view="image", window=window), read=True).screenshot
        field = app.point(marker(image, (30, 144, 255)), window=window)
        before = state()
        assert before["text"] == "" and before["neighbor"] == "neighbor" and before["submitted"] == index
        start = time.perf_counter()
        call(
            "edit",
            lambda field=field: app.click(at=field, window=window),
            lambda: wait_for(lambda: state()["selected"] == "search"),
        )
        call(
            "text",
            lambda: app.type_text(report["payload"], window=window),
            lambda: wait_for(lambda: state()["text"] == report["payload"]),
        )
        call(
            "submit",
            lambda: app.press_key("Return", window=window),
            lambda index=index: wait_for(lambda: state()["submitted"] == index + 1),
        )
        elapsed = round(1000 * (time.perf_counter() - start), 1)
        final = report["state"] = state()
        assert final["lastText"] == report["payload"] and final["neighbor"] == "neighbor" and not final["text"], final
        assert final["submitted"] == index + 1 and final["changes"] > before["changes"], final
        report["chains"].append(
            {"elapsedMs": elapsed, "submitted": final["submitted"], "changes": final["changes"] - before["changes"]}
        )


def macos(output, repeat, ascii_only=False, native=False, floating=False):
    output.mkdir(parents=True)
    binary = output / "BackgroundFormCover"
    subprocess.run(["swiftc", FORM.with_name("BackgroundFormCover.swift"), "-o", binary], check=True)
    token = "CUA" + uuid4().hex[:8]
    report = {
        "macOS": platform.mac_ver()[0],
        "scenario": "search" if native else "chrome",
        "cases": [],
        "repeat": repeat,
        "driverSHA256": hashlib.sha256(Path(native_driver()["command"]).read_bytes()).hexdigest(),
    }
    report["payload"] = "test42" if ascii_only else "test搜索"
    page = FORM.resolve().as_uri() + ("?repeat" if repeat > 1 else "")
    if native:
        from background_keyboard_workflow import build_fixture

        page = build_fixture(output, "BackgroundSearchForm", "local.computer-use.background-search-form")
    report["floating"] = floating
    cover = subprocess.Popen([binary, output, page, token] + (["--floating"] if floating else []))

    def snapshot():
        path = output / "state"
        latest = json.loads(path.read_bytes()) if path.is_file() else {}
        if latest.get("error"):
            raise RuntimeError(latest["error"])
        return latest

    def state():
        if native:
            return json.loads((output / "search.json").read_bytes())
        return form_state(snapshot()["title"], token)

    def call(name, operation, verify=None, *, read=False):
        entry = {"name": name}
        start_counts = snapshot()
        report["cases"].append(entry)
        start = time.perf_counter()
        try:
            result = operation()
        finally:
            entry["elapsedMs"] = round(1000 * (time.perf_counter() - start), 1)
            end_counts = snapshot()
            entry["observed"] = {
                key: end_counts[key] - start_counts[key]
                for key in (
                    "hidEvents",
                    "samples",
                    "foregroundChanges",
                    "focusChanges",
                    "cursorChanges",
                    "uncovered",
                )
            }
        if not read:
            entry.update(
                status=result.status,
                observation=result.observation_status,
                attempts=json.loads(json.dumps(result.impact["attempts"], default=dict)),
            )
            assert result.status in ("dispatched", "verified") and entry["attempts"], entry
            assert result.impact["global_input_allowed"], entry
            assert all(a["declared_global_input"] != "yes" and not a["foreground_requested"] for a in entry["attempts"])
        if verify:
            entry["effectVerified"] = False
            verify()
            entry["effectVerified"] = True
        return result

    try:
        wait_for(lambda: snapshot().get("ready"), 18)
        (output / "measure").touch()
        wait_for(lambda: snapshot().get("samples", 0) > 2)
        with Computer() as computer:
            windows = computer.list_windows(app_name="BackgroundSearchForm" if native else "Google Chrome").windows
            (owned,) = [w for w in windows if token + "|" in (w.title or "") and not w.app_is_foreground]
            app = computer.app(owned.app_id)
            window = owned.window_ref
            app.read(view="image", window=window)
            (exercise_search if native else exercise)(app, call, state, report, repeat, window=window)
        final = snapshot()
        assert final["ready"] and final["samples"] and final["focusObserved"], final
        assert all(final[key] == 0 for key in ("foregroundChanges", "focusChanges", "cursorChanges", "uncovered")), (
            final
        )
        report["passed"] = True
    except Exception:
        report.update(passed=False, failure=traceback.format_exc(limit=5))
        raise
    finally:
        report["desktop"] = snapshot()
        (output / "stop").touch()
        cover.wait(timeout=8)
        (output / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--ascii", action="store_true")
    parser.add_argument("--native", action="store_true")
    parser.add_argument("--floating", action="store_true")
    args = parser.parse_args()
    macos(args.output.resolve(), args.repeat, args.ascii, args.native, args.floating)
