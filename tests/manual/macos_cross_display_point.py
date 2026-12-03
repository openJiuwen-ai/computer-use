# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Retain a published window pixel while its owned AppKit window moves to another physical display."""

import argparse
import hashlib
import io
import json
import os
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from background_pointer_workflow import build_fixture, read_state
from computer_use import Computer
from computer_use.diagnostics import set_diagnostic_handler
from PIL import Image


def capture(app, ref, frame, path):
    png = app.read(view="image", window=ref, allow_foreground=False).screenshot
    path.write_bytes(png)
    width, height = frame[2:]
    with Image.open(io.BytesIO(png)) as image:
        x = round(image.width * 34 / width)
        y = round(image.height * (height - 44) / height)
        rgb = image.convert("RGB").getpixel((x, y))
        if not (rgb[2] > 150 and rgb[2] > rgb[0] + 80 and rgb[2] > rgb[1] + 30):
            raise AssertionError("The published image does not show the blue control at the expected point")
        geometry = {
            "image": path.name,
            "imageSha256": hashlib.sha256(png).hexdigest(),
            "pixels": list(image.size),
            "selectedPixel": [x, y],
            "rgb": rgb,
            "windowLocalTopLeft": [x * width / image.width, y * height / image.height],
        }
    return app.point((x, y), window=ref), geometry


def run(directory, deployment, require_mixed_scale=False):
    directory.mkdir(parents=True)
    placement = directory / "placement"
    source = Path(__file__).with_name("fixtures") / "OwnedProbeWindowPlacement.swift"
    subprocess.run(["swiftc", source, "-o", placement], check=True)
    report = json.loads(subprocess.check_output([placement, "--displays"]))
    report.update(status="displaysRead", runs=[], mixedOneAndTwoTimesScaleTested=False)
    report["mixedBackingScales"] = len({display["backingScale"] for display in report["displays"]}) > 1
    output = directory / "evidence.json"
    directions = [("primary", "negative"), ("negative", "primary")]
    if require_mixed_scale:
        by_scale = {display["backingScale"]: str(display["id"]) for display in report["displays"]}
        if 1 not in by_scale or 2 not in by_scale:
            report["status"] = "mixedScaleUnavailable"
            output.write_text(json.dumps(report, indent=2) + "\n")
            raise ValueError("This verification requires two active displays with 1× and 2× backing scales")
        directions = [(by_scale[1], by_scale[2]), (by_scale[2], by_scale[1])]
    bundle = build_fixture(directory)
    report["status"] = "fixtureBuilt"
    if not deployment:
        output.write_text(json.dumps(report, indent=2) + "\n")
        return
    if os.environ.get("COMPUTER_USE_MACOS_DRIVER") != "parent":
        raise ValueError("Run with COMPUTER_USE_MACOS_DRIVER=parent to test the source-built development driver")

    title = uuid4().hex
    packets = []

    def diagnostic(event):
        if event.get("kind") == "connection":
            report["runtime"] = event["runtime"]
            report["globalInputAllowed"] = event["globalInputAllowed"]
        native = event.get("value")
        if (
            isinstance(native, dict)
            and native.get("kind") == "input_activity"
            and native.get("phase") == "willCall"
            and native.get("eventType") in (1, 2)
            and native.get("stage") in ("input", "cleanup")
        ):
            fields = ("eventType", "stage", "mechanism", "transport", "eventWindow", "recipientPID", "monotonicNs")
            packets.append({field: native.get(field) for field in fields})

    set_diagnostic_handler(diagnostic)
    process = subprocess.Popen(["open", "-gnW", bundle, "--args", directory, title, "--cross-display"])
    report["status"] = "incomplete"
    try:
        first = read_state(directory, lambda s: bool(s["windows"]))
        report["fixture"] = {"pid": first["pid"], "windows": first["windows"]}

        def position(name, display):
            values = [placement, bundle, str(first["pid"]), str(first["windows"][name]), title + " " + name, display]
            result = json.loads(subprocess.check_output(values, timeout=6))
            expected = {key: result["display"][key] for key in ("id", "backingScale")}
            state = read_state(directory, lambda sample: sample["windowDisplays"].get(name) == expected)
            result["appKitWindowDisplay"] = state["windowDisplays"][name]
            return result

        position("target", directions[0][0])
        with Computer(allow_global_input=False) as client:
            choices = client.list_windows(app_name=bundle.stem).windows
            (target,) = [window for window in choices if window.title == title + " target"]
            app = client.app(target.app_id)
            for index, (start, end) in enumerate(directions, 1):
                entry = {"from": start, "to": end}
                report["runs"].append(entry)
                old = entry["capturedWindow"] = position("target", "read")
                sibling = entry["siblingAtOldPosition"] = position("sibling", start)
                assert sibling["frame"] == old["frame"]
                point, snapshot = capture(app, target.window_ref, old["frame"], directory / f"{start}.png")
                entry["capture"] = snapshot
                moved = entry["movedWindow"] = position("target", end)
                assert old["wid"] == moved["wid"] and old["frame"][2:] == moved["frame"][2:]
                assert old["display"]["id"] != moved["display"]["id"]
                if require_mixed_scale:
                    assert (old["display"]["id"], moved["display"]["id"]) == (int(start), int(end))
                    assert (old["display"]["backingScale"], moved["display"]["backingScale"]) == (
                        (1, 2) if index == 1 else (2, 1)
                    )
                else:
                    assert (moved["frame"][0] < 0) == (end == "negative")
                assert position("sibling", "read")["frame"] == old["frame"]
                packets.clear()
                receipt = app.click(at=point, force_pointer=True)
                entry.update(receipt=json.loads(json.dumps(receipt, default=dict)), businessPackets=list(packets))
                state = read_state(directory, lambda s, n=index: s["models"]["target"]["clicks"] >= n)
                actual = state["models"]["target"]
                local_x, top_y = snapshot["windowLocalTopLeft"]
                frame_x, frame_y, _, height = moved["frame"]
                expected = [local_x, height - top_y]
                entry.update(
                    received=actual["pointerPoints"],
                    receiverDisplays=actual["pointerDisplays"],
                    expectedLocal=expected,
                    expectedQuartz=[frame_x + local_x, frame_y + top_y],
                )
                assert receipt.status in ("dispatched", "verified") and not any(
                    attempt.foreground_requested for attempt in receipt.impact.attempts
                )
                assert actual["clicks"] == index and actual["events"] == ["down", "up"] * index
                assert not state["models"]["sibling"]["events"]
                for phase in ("down", "up"):
                    assert all(abs(a - b) <= 1 for a, b in zip(actual["pointerPoints"][phase], expected, strict=True))
                    assert actual["pointerDisplays"][phase] == {
                        "id": moved["display"]["id"],
                        "backingScale": moved["display"]["backingScale"],
                    }
                assert [row["eventType"] for row in packets] == [1, 2]
        time.sleep(0.15)
        final = read_state(directory, lambda _: True)
        assert final["models"]["target"]["events"] == ["down", "up"] * 2 and not final["models"]["sibling"]["events"]
        transitions = {
            (entry["capturedWindow"]["display"]["backingScale"], entry["receiverDisplays"]["down"]["backingScale"])
            for entry in report["runs"]
        }
        report.update(status="verified", afterClose=final, mixedOneAndTwoTimesScaleTested=transitions == {(1, 2), (2, 1)})
    except Exception as error:
        report["failure"] = str(error)
        raise
    finally:
        if (directory / "state.json").exists():
            report["lastState"] = json.loads((directory / "state.json").read_bytes())
        (directory / "stop").touch()
        set_diagnostic_handler(None)
        output.write_text(json.dumps(report, indent=2) + "\n")
        process.wait(timeout=8)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new directory for both screenshots and the report")
    parser.add_argument("--run", action="store_true", help="show the two owned background windows and run both moves")
    parser.add_argument("--require-mixed-scale", action="store_true", help="verify both 1×→2× and 2×→1× on the live desktop")
    args = parser.parse_args()
    run(args.directory.resolve(), args.run, args.require_mixed_scale)
