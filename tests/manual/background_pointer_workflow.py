# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Run public SDK coordinate input on overlapping windows of a separate disposable AppKit receiver."""

import argparse
import io
import json
import math
import os
import plistlib
import runpy
import subprocess
import time
import uuid
from pathlib import Path

from computer_use import Computer, ComputerUseError
from PIL import Image


def build_fixture(output):
    bundle = output / "BackgroundPointerProbe.app"
    binary = bundle / "Contents/MacOS/BackgroundPointerProbe"
    binary.parent.mkdir(parents=True)
    source = Path(__file__).with_name("fixtures") / "BackgroundPointerProbe.swift"
    subprocess.run(["swiftc", str(source), "-o", str(binary)], check=True)
    (bundle / "Contents/Info.plist").write_bytes(
        plistlib.dumps(
            {
                "CFBundleIdentifier": "local.computer-use.background-pointer-probe",
                "CFBundleName": binary.name,
                "CFBundleExecutable": binary.name,
                "CFBundlePackageType": "APPL",
                "CFBundleVersion": "1",
                "LSUIElement": True,
            }
        )
    )
    subprocess.run(["codesign", "--force", "--sign", "-", str(bundle)], check=True)
    return bundle


def read_state(output, predicate):
    path = output / "state.json"
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        if path.exists():
            state = json.loads(path.read_text())
            if state["frontChanged"] or state["inFront"]:
                raise AssertionError("system foreground changed during the background fixture")
            if predicate(state):
                return state
        time.sleep(0.05)
    raise AssertionError(f"receiver did not reach the expected state: {path.read_text() if path.exists() else 'absent'}")


def run_element_drag(output, bundle, title, endpoints):
    from computer_use_native_tools.evaluation.provenance import source_parent_runtime_snapshot

    assert os.environ.get("COMPUTER_USE_MACOS_DRIVER") == "parent"
    expected_driver = source_parent_runtime_snapshot(Path(__file__).resolve().parents[2])
    support = runpy.run_path(str(Path(__file__).with_name("maps_obsidian_background_workflow.py")))
    monitor = support["DesktopMonitor"](output, target_bundles=("local.computer-use.background-pointer-probe",))
    result = {"endpoints": endpoints}
    windows = ()
    try:
        monitor.observer_executable()
        subprocess.run(["open", "-gn", str(bundle), "--args", str(output), title, "--element-drags"], check=True)
        before = read_state(output, lambda _: True)
        windows = tuple(before["windows"].values())
        # Coverage is measured over the SDK call; the receiver separately
        # checks that showing its test windows never activated the fixture.
        monitor.start()
        window_samples = support["events"](output / "windows.jsonl")
        result["window_setup"] = {
            "placement_guard": before["placementGuardWID"],
            "observed_guard": window_samples[0]["window"],
        }
        initial = next(row["state"] for row in window_samples if row["event"] == "state")
        assert set(windows).issubset(initial["overlappingTargetWindowIDs"]), (
            "The independent observer did not find both probes behind the original foreground window"
        )
        with Computer(allow_global_input=False) as computer:
            scope, = [
                item for item in computer.list_windows(app_name=bundle.stem).windows
                if item.title == f"{title} target" and item.app_is_foreground is False
            ]
            result["driver"] = support["verified_driver"](computer, expected_driver["driver"], None)
            result["source"] = expected_driver["source"]["source_sha256"]
            app = computer.app(scope.app_id)
            ref = scope.window_ref
            view = "tree" if endpoints == "elements" else "both"
            observation = app.read(view=view, full=True, window=ref)
            result["observed_tree"] = observation.text

            def pixel(x, y):
                screenshot = observation.screenshot
                assert screenshot
                binding = support["observed_binding"](computer, scope)
                metadata = support["capture_metadata"](screenshot) or support["image_metadata"](screenshot) or {}
                assert metadata.get("kind") == "window"
                with Image.open(io.BytesIO(screenshot)) as image:
                    assert image.size == (metadata.get("width"), metadata.get("height"))
                    piece = (0, 0, image.width, image.height)
                root = None
                if str(metadata.get("id", "")).startswith("canvas:"):
                    root = support["composed_window_root"](observation, metadata, binding)
                    assert root is not None, "The observed canvas did not identify the exact probe window piece"
                    piece = root["root_piece"]
                else:
                    assert metadata.get("scope") == binding["surface"]
                left, top, pixel_width, pixel_height = piece
                width, height = before["size"]
                point = left + pixel_width * x / width, top + pixel_height * (height - y) / height
                support["require_original_window_point"](point, root)
                result["image_endpoint"] = {"capture": metadata["id"], "window_piece": piece, "point": point}
                return app.point(point, window=ref)

            if endpoints == "elements":
                assert observation.screenshot is None
            start = (
                pixel(121, 38) if endpoints == "element-end"
                else app.element("Probe drag source", window=ref).target
            )
            end = (
                pixel(154, 61) if endpoints == "element-start"
                else app.element("Probe drag destination", window=ref).target
            )
            monitor.require_no_interference()
            try:
                receipt = app.drag(start, end, window=ref)
            except ComputerUseError as error:
                result["error"] = {"code": error.code, "effect": error.effect, "detail": error.detail}
                raise
            result["receipt"] = {"status": receipt.status, "detail": receipt.detail}
            assert receipt.status in ("dispatched", "verified")
            assert receipt.impact and receipt.impact.attempts
            for attempt in receipt.impact.attempts:
                assert not attempt.foreground_requested
                assert attempt.actual and attempt.actual.foreground_changed == "no"
            state = result["receiver"] = read_state(output, lambda row: row["models"]["target"]["commits"] == 1)
            actual = state["models"]["target"]
            assert actual["events"][0] == "down" and actual["events"][-1] == "up"
            assert set(actual["events"][1:-1]) == {"dragged"}
            for name, expected in (("down", (121, 38)), ("up", (154, 61))):
                assert all(math.isclose(a, b, abs_tol=1) for a, b in zip(
                    actual["pointerPoints"][name], expected, strict=True
                )), actual
            assert all(math.isclose(a, b, abs_tol=1) for a, b in zip(
                actual["rectangle"], (133, 45, 42, 32), strict=True
            )), actual
            assert state["models"]["sibling"] == before["models"]["sibling"]
    finally:
        try:
            state_file = output / "state.json"
            if "receiver" not in result and state_file.exists():
                result["receiver"] = json.loads(state_file.read_text())
            result["desktop"] = monitor.finish(windows)
            (output / "result.json").write_text(json.dumps(result, indent=2))
        finally:
            (output / "stop").touch()
    assert result["desktop"]["status"] == "pass"


def run(output, endpoints="pixels"):
    output.mkdir(parents=True)
    bundle = build_fixture(output)
    title = f"Pointer Probe {uuid.uuid4().hex}"
    if endpoints != "pixels":
        return run_element_drag(output, bundle, title, endpoints)
    subprocess.run(["open", "-gn", str(bundle), "--args", str(output), title], check=True)
    try:
        before = read_state(output, lambda _: True)
        width, height = before["size"]
        sentinel = before["models"]["sibling"]
        with Computer(allow_global_input=False) as computer:
            matches = [
                row
                for row in computer.list_windows(app_name=bundle.stem).windows
                if row.title == f"{title} target" and row.app_is_foreground is False
            ]
            assert len(matches) == 1, "The native catalogue did not identify the background probe window"
            scope = matches[0]
            app = computer.app(scope.app_id)

            def observe():
                image = app.read(view="image", window=scope.window_ref).screenshot
                assert image, "SDK returned no window image"
                return Image.open(io.BytesIO(image)).size

            def point(size, x, y):
                return app.point(
                    (round(size[0] * x / width), round(size[1] * (height - y) / height)),
                    window=scope.window_ref,
                )

            size = observe()
            click = app.click(at=point(size, 34, 44), force_pointer=True)
            state = read_state(output, lambda s: s["models"]["target"]["clicks"] == 1)
            assert state["models"]["target"]["events"] == ["down", "up"]
            assert state["models"]["sibling"] == sentinel

            size = observe()
            drag = app.drag(point(size, 120, 38), point(size, 154, 61))
            state = read_state(output, lambda s: s["models"]["target"]["commits"] == 1)
            actual = state["models"]["target"]
            assert actual["events"].count("down") == 2 and actual["events"].count("up") == 2
            assert "dragged" in actual["events"]
            for measured, expected in zip(actual["rectangle"], (134, 45, 42, 32), strict=True):
                assert math.isclose(measured, expected, abs_tol=1), actual
            assert state["models"]["sibling"] == sentinel

            size = observe()
            scroll = app.scroll("down", at=point(size, 215, 49), pages=0.25)
            final = read_state(output, lambda s: s["models"]["target"]["wheels"] == 1)
            assert final["models"]["target"]["offset"] < 0 and final["models"]["sibling"] == sentinel
            for receipt in (click, drag, scroll):
                assert receipt.status in ("dispatched", "verified")
                assert receipt.impact and receipt.impact.attempts
                for attempt in receipt.impact.attempts:
                    assert not attempt.foreground_requested
                    assert attempt.actual and attempt.actual.foreground_changed == "no"
        (output / "verified.json").write_text(json.dumps(final, indent=2))
    finally:
        (output / "stop").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the fixture and evidence")
    parser.add_argument("--drag-endpoints", choices=("pixels", "element-start", "element-end", "elements"),
                        default="pixels", help="use the given endpoints in one gesture on the isolated AppKit probe")
    args = parser.parse_args()
    run(args.output.resolve(), args.drag_endpoints)
