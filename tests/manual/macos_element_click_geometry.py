# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Check native receiver counters when an element's background AX hit is coarse or partially covered."""

import argparse
import hashlib
import io
import json
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer, ComputerUseError
from intent_execution_workflow import read_state
from PIL import Image


def hit_evidence(bundle, state):
    probe = bundle / "Contents/MacOS/ElementClickGeometryProbe"
    return json.loads(subprocess.check_output([probe, "--inspect", str(state["pid"])]))


def receiver_evidence(bundle, state, app, window):
    ax = hit_evidence(bundle, state)
    view = app.read(view="image", window=window)
    x, y, width, height = state["targetRect"]
    with Image.open(io.BytesIO(view.screenshot)) as image:
        area = (round(x * image.width), round(y * image.height),
                round((x + width) * image.width), round((y + height) * image.height))
        pixels = image.convert("RGB").crop(area).tobytes()
    return {"ax": ax, "pixelsSha256": hashlib.sha256(pixels).hexdigest()}


def run(folder):
    folder.mkdir(parents=True, exist_ok=True)
    token = uuid4().hex
    bundle = build_fixture(folder, "ElementClickGeometryProbe", "local.computer-use.geometry-" + token)
    process = subprocess.Popen(["open", "-gnW", bundle, "--args", folder, token, "--transparent"])
    try:
        first = read_state(folder, lambda s: s["mode"] == "exact")
        assert first["front"] != first["pid"]
        with Computer(allow_global_input=False) as client:
            (window,) = [w for w in client.list_windows(app_name=bundle.stem).windows if w.title == token]
            app = client.app(window.app_id)
            assert "Original surface" in app.read(view="tree", window=window.window_ref, full=True).text
            original = app.element("Original surface", window=window.window_ref)
            mismatches, records, observations = [], [], {}
            for mode, error in [("exact", None), ("partial", None), ("coarse-island", None),
                                ("transparent-pass", "input_unavailable"), ("transparent-intercept", "input_unavailable"),
                                ("coarse-cover", "input_unavailable"), ("cover", "input_unavailable"),
                                ("window-covered", None), ("window-covered-conflict", "input_unavailable"),
                                ("window-covered-transparent", "input_unavailable"),
                                ("window-covered-replaced", "stale_target"),
                                ("removed", "stale_target")]:
                (folder / "mode").write_text(mode)
                before = read_state(folder, lambda s, mode=mode: s["mode"] == mode)
                covered = mode.startswith("window-covered")
                if covered:
                    until = time.monotonic() + 2
                    while hit_evidence(bundle, before)["application"]["relation"] != "siblingWindow":
                        assert time.monotonic() < until, (mode, "covering window did not receive the native hit")
                        time.sleep(0.03)
                if mode.startswith("transparent"):
                    observations[mode] = receiver_evidence(bundle, before, app, window.window_ref)
                try:
                    receipt = original.click()
                except ComputerUseError as failure:
                    outcome = (failure.code, failure.effect)
                else:
                    outcome = None if receipt.status in ("dispatched", "verified") else receipt.status
                # Let the fixture publish independent receiver counters, including an
                # unexpected down when the SDK claims it refused before dispatch.
                time.sleep(0.15)
                after = read_state(folder, lambda s, mode=mode: s["mode"] == mode)
                events = tuple(after[key] - before[key] for key in ("downs", "ups", "wrong"))
                expected = ((error, "possible" if covered else "none"), (0, 0, 0)) if error else (None, (1, 1, 0))
                selections = after["selections"] - before["selections"]
                records.append({"mode": mode, "outcome": outcome, "actualEvents": events, "expect": expected,
                                "windowSelections": selections})
                if covered:
                    assert selections == 1, records[-1]
                if mode == "window-covered-replaced":
                    assert before["originalPresent"] and not after["originalPresent"]
                assert after["front"] == first["front"]
                if (outcome, events) != expected:
                    mismatches.append((mode, outcome, events, expected))
            (folder / "results.json").write_text(json.dumps({"cases": records, "transparent": observations}, indent=2))
            assert observations["transparent-pass"] == observations["transparent-intercept"], observations
            assert not mismatches, mismatches
    finally:
        (folder / "mode").write_text("stop")
        process.wait(timeout=5)


def mixed_grid(folder, provider):
    folder.mkdir(parents=True, exist_ok=True)
    token = uuid4().hex
    bundle = build_fixture(folder, "MixedGridClickProbe", "local.computer-use.grid-" + token)
    process = subprocess.Popen(["open", "-gnW", bundle, "--args", folder, token, provider])
    try:
        first = read_state(folder, lambda s: s["mode"] == "published")
        assert first["front"] != first["pid"] and first["cursorOutside"]
        with Computer(allow_global_input=False) as client:
            (window,) = [w for w in client.list_windows(app_name=bundle.stem).windows if w.title == token]
            app = client.app(window.app_id)
            snapshot = app.read(view="image", window=window.window_ref)
            with Image.open(io.BytesIO(snapshot.screenshot)) as image:
                target = app.point((first["x"] * image.width, first["y"] * image.height), window=window.window_ref)
            for count, mode in enumerate(["published", "empty", "published", "covered"], 1):
                (folder / "mode").write_text(mode)
                before = read_state(folder, lambda s, mode=mode: s["mode"] == mode)
                receipt = app.click(at=target, force_pointer=True)
                assert receipt.status in ("dispatched", "verified")
                after = read_state(folder, lambda s, count=count: len(s["events"]) >= 2 * count)
                assert after["events"] == ["down", "up"] * count and after["cursorOutside"]
                assert after["front"] == first["front"] and after["coverEvents"] == []
                if mode == "covered":
                    assert after["editorSelections"] == before["editorSelections"] + 1
            grid = next(w for w in client.list_windows(app_name=bundle.stem).windows if w.title == token + " grid")
            grid_image = app.read(view="image", window=grid.window_ref)
            with Image.open(io.BytesIO(grid_image.screenshot)) as image:
                grid_point = app.point((first["x"] * image.width, first["y"] * image.height), window=grid.window_ref)
            (folder / "mode").write_text("editor-over-grid")
            before = read_state(folder, lambda s: s["mode"] == "editor-over-grid")
            try:
                app.click(at=grid_point, force_pointer=True)
            except ComputerUseError as error:
                assert error.code == "input_unavailable" and "cursor" in str(error).lower(), error
            else:
                raise AssertionError("The covered spreadsheet accepted a raw click away from the physical cursor.")
            time.sleep(0.15)
            after = read_state(folder, lambda s: s["mode"] == "editor-over-grid")
            assert after["events"] == before["events"] and after["coverEvents"] == []
            assert after["gridSelections"] == before["gridSelections"] + 1
            assert after["front"] == first["front"] and after["cursorOutside"]
            (folder / "results.json").write_text(json.dumps(after, indent=2))
    finally:
        (folder / "mode").write_text("stop")
        process.wait(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--vcl-library", type=Path, help="Also exercise the mixed AppKit/Aqua VCL receiver")
    args = parser.parse_args()
    run(args.output.resolve())
    if args.vcl_library:
        mixed_grid(args.output.resolve() / "mixed", args.vcl_library.resolve(strict=True))
