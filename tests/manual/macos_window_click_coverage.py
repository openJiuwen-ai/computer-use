# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Compare window-directed clicks in a covered native view or embedded WKWebView using real driver binaries."""

import argparse
import hashlib
import io
import json
import math
import os
import statistics
import subprocess
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from background_pointer_workflow import build_fixture, read_state
from computer_use import Computer, ComputerUseError
from computer_use.diagnostics import set_diagnostic_handler
from computer_use.paths import native_driver
from PIL import Image


def button_pixel(app, ref, size):
    image = app.read(view="image", window=ref, allow_foreground=False).screenshot
    width, height = size
    with Image.open(io.BytesIO(image)) as rendered:
        pixel = (round(rendered.width * 34 / width), round(rendered.height * (height - 44) / height))
        r, g, b = rendered.convert("RGB").getpixel(pixel)
        assert b > 150 and b > r + 80 and b > g + 30, (pixel, (r, g, b))
    return pixel


def stepper_clicks(directory, evidence):
    bundle = build_fixture(directory)
    title = uuid4().hex
    calls = evidence["calls"] = []
    packets = []
    submissions = []
    connections = []

    def diagnostic(event):
        if event.get("kind") == "connection":
            connections.append(str(Path(event["executable"]).resolve()))
        row = event.get("value")
        if (isinstance(row, dict) and row.get("kind") == "input_activity" and row.get("phase") == "willCall"
                and row.get("eventType") in (1, 2) and row.get("stage") in ("input", "cleanup")):
            packets.append({key: row[key] for key in ("stage", "eventType", "monotonicNs")})
        if (isinstance(row, dict) and row.get("phase") == "didReturn" and row.get("pointerEvent")
                and row.get("eventType") in (1, 2) and row.get("stage") in ("input", "cleanup")):
            submissions.append({key: row.get(key) for key in ("eventType", "nativeInvokedAtNs", "nativeReturnedAtNs")})

    set_diagnostic_handler(diagnostic)
    try:
        subprocess.run(["open", "-gn", bundle, "--args", directory, title, "--covered-window", "--stepper"], check=True)
        initial = read_state(directory, lambda s: s["order"]["samples"] > s["order"]["unknown"])
        stepper = initial["steppers"]["target"]
        assert stepper["value"] == 0 and stepper["autorepeat"]
        with Computer(allow_global_input=False) as client:
            (window,) = [w for w in client.list_windows(app_name=bundle.stem).windows if w.title == title + " target"]
            assert connections == [evidence["driver"]]
            app = client.app(window.app_id)
            ref = window.window_ref
            snapshot = app.read(view="image", window=ref, allow_foreground=False)
            x, y = stepper["point"]
            width, height = initial["size"]
            with Image.open(io.BytesIO(snapshot.screenshot)) as image:
                pixel = (round(x * image.width / width), round((height - y) * image.height / height))
            for count in range(1, 4):
                packets.clear()
                submissions.clear()
                receipt = app.click(at=app.point(pixel, window=ref), force_pointer=True)
                call = {"count": count, "status": receipt.status, "pixel": pixel, "packets": list(packets)}
                calls.append(call)
                def received(state, expected=count):
                    stepper = state["steppers"]["target"]
                    downs = [e for e in stepper["events"] if e["phase"] == "down"]
                    return (stepper["value"] >= expected and len(downs) >= expected
                            and any(e.get("type") == 2 and e["ns"] >= downs[-1]["ns"] for e in stepper["events"]))

                state = read_state(directory, received)
                target = state["steppers"]["target"]
                assert target["value"] == count and target["actions"] == list(range(1, count + 1)), target
                downs = [e for e in target["events"] if e["phase"] == "down"]
                assert len(downs) == count
                release = next(e for e in target["events"] if e.get("type") == 2 and e["ns"] >= downs[-1]["ns"])
                assert release["number"] == downs[-1]["number"] and target["delayedReads"] == 0
                if os.environ.get("COMPUTER_USE_DIAGNOSE_WINDOW_ORDER") == "1":
                    call["submissions"] = list(submissions)
                    assert [s["eventType"] for s in submissions] == [1, 2], submissions
                    for sent, received_event in zip(submissions, (downs[-1], release), strict=True):
                        assert 0 < sent["nativeInvokedAtNs"] <= sent["nativeReturnedAtNs"]
                        assert sent["nativeInvokedAtNs"] <= received_event["ns"]
                assert state["steppers"]["sibling"]["value"] == 0 and not state["steppers"]["sibling"]["events"]
                assert [p["eventType"] for p in packets] == [1, 2] and receipt.status in ("dispatched", "verified")
                assert all(not a.foreground_requested for a in receipt.impact.attempts)
                assert not state["order"]["raised"] and state["order"]["unknown"] == initial["order"]["unknown"]
                call["senderDownUpMs"] = (packets[1]["monotonicNs"] - packets[0]["monotonicNs"]) / 1e6
                call["receiverDownUpMs"] = (release["ns"] - downs[-1]["ns"]) / 1e6
                assert call["senderDownUpMs"] < 500 and call["receiverDownUpMs"] < 500
                call["receiver"] = target
    finally:
        state_path = directory / "state.json"
        if state_path.exists():
            evidence["lastState"] = json.loads(state_path.read_bytes())
        (directory / "stop").touch()
        set_diagnostic_handler(None)


def withdrawn_windows(directory, evidence):
    """Compare a stale point before the press with the same window withdrawing during a live press."""
    bundle = build_fixture(directory)
    for case in ("ordered-out", "minimized", "hidden"):
        _withdrawn_window(directory / case, bundle, case, evidence)


def _withdrawn_window(path, bundle, case, evidence):
    path.mkdir()
    title = uuid4().hex
    calls = []
    record = evidence[case] = {"calls": calls}
    connections, packets = [], []

    def diagnostic(event):
        if event.get("kind") == "connection":
            connections.append(str(Path(event["executable"]).resolve()))
        row = event.get("value")
        if isinstance(row, dict) and row.get("kind") == "input_activity" and row.get("phase") == "willCall":
            packets.append({key: row[key] for key in ("stage", "eventType", "monotonicNs")})

    def click(app, point):
        packets.clear()
        try:
            result = app.click(at=point, force_pointer=True)
            call = {"status": result.status}
            assert all(not a.foreground_requested for a in result.impact.attempts)
        except ComputerUseError as error:
            call = {"error": error.code, "effect": error.effect, "detail": error.detail}
        call["packets"] = list(packets)
        calls.append(call)
        return call

    flags = ["--covered-window", "--withdraw-window", "--web-buttons", "--title-controls", "--side-by-side"]
    set_diagnostic_handler(diagnostic)
    process = subprocess.Popen(["open", "-gnW", bundle, "--args", path, title, *flags])
    try:
        initial = read_state(path, lambda s: s["webReady"] and all(s["onScreen"].values()))
        with Computer(allow_global_input=False) as client:
            (w,) = [w for w in client.list_windows(app_name=bundle.stem).windows if w.title == title + " target"]
            assert connections == [evidence["driver"]]
            app = client.app(w.app_id)
            ref = w.window_ref
            xy = button_pixel(app, ref, initial["size"])
            point = app.point(xy, window=ref)
            assert click(app, point)["status"] in ("dispatched", "verified")
            warm = read_state(path, lambda s: s["edits"]["target"] == 1 and s["keyWindows"]["target"])
            record["warm"] = warm
            flag = {"ordered-out": "withdraw-before", "minimized": "minimize-target", "hidden": "hide-app"}[case]
            (path / flag).touch()
            before = read_state(path, lambda s: not s["onScreen"]["target"] and
                                (s["hidden"] if case == "hidden" else s["keyWindows"]["sibling"]))
            if case == "minimized":
                assert before["minimized"]["target"]
            record["before"] = before
            (path / "measure-input").touch()
            read_state(path, lambda s: s["inputOrder"]["samples"] >= 2)
            call = click(app, point)
            # A route that can really deliver to a withdrawn view may succeed.
            # An unlocated window-only attempt must not report an ineffective click.
            if "error" in call:
                assert call["effect"] == "none" and not call["packets"], call
                expected = 1
            else:
                assert call["status"] in ("dispatched", "verified"), call
                expected = 2
            state = read_state(path, lambda s: s["edits"]["target"] == expected)
            assert state["webEvents"]["target"] == ["mousedown", "mouseup", "click"] * expected
            if case == "ordered-out":
                assert before["withdrawals"][0]["targetWasKey"]
                # The fixture now performs a separate user restoration. Measure
                # each SDK call after WindowServer has published that state.
                (path / "measure-input").unlink()
                (path / "restore-target").touch()
                read_state(path, lambda s: s["onScreen"]["target"] and s["keyWindows"]["target"])
                xy = button_pixel(app, ref, initial["size"])
                samples = state["inputOrder"]["samples"]
                (path / "measure-input").touch()
                read_state(path, lambda s: s["inputOrder"]["samples"] >= samples + 2)
                (path / "withdraw-on-down").touch()
                call = click(app, app.point(xy, window=ref))
                assert call["status"] in ("dispatched", "verified")
                packets = [(p["stage"], p["eventType"]) for p in call["packets"]]
                pair = [("input", 1), ("cleanup", 2)]
                assert packets in (pair, [("preparation", 5), *pair]), call
                expected += 1
                state = read_state(path, lambda s: s["edits"]["target"] == expected and len(s["withdrawals"]) == 2)
                transition = state["withdrawals"][-1]
                down, up = state["windowEvents"]["target"][-2:]
                assert transition["siblingBecameKey"] and transition["targetWasKey"]
                assert down["type"] == "down" and down["key"] and up["type"] == "up" and not up["visible"]
                assert down["active"] and up["active"], (down, up)
                assert down["ns"] <= transition["ns"] <= up["ns"] and not up["key"]
        closed_at = read_state(path, lambda _: True)["inputOrder"]["samples"]
        after = read_state(path, lambda s: s["inputOrder"]["samples"] > closed_at)
        assert after["edits"] == {"target": expected, "sibling": 0}
        assert after["webEvents"]["target"] == ["mousedown", "mouseup", "click"] * expected
        assert not after["webEvents"]["sibling"] and not after["windowEvents"]["sibling"]
        assert not after["onScreen"]["target"] and not after["reappeared"]
        assert not after["inputOrder"]["raised"] and not after["inputOrder"]["unknown"]
        record["afterClose"] = after
        if case == "minimized":
            with Computer(allow_global_input=False) as peer:
                (sibling,) = [w for w in peer.list_windows(app_name=bundle.stem).windows if w.title == title + " sibling"]
                peer_app = peer.app(sibling.app_id)
                pixel = button_pixel(peer_app, sibling.window_ref, initial["size"])
                sibling_click = click(peer_app, peer_app.point(pixel, window=sibling.window_ref))
                assert sibling_click["status"] in ("dispatched", "verified")
                read_state(path, lambda s: s["edits"]["sibling"] == 1)
            closed_at = read_state(path, lambda _: True)["inputOrder"]["samples"]
            control = read_state(path, lambda s: s["inputOrder"]["samples"] > closed_at)
            assert control["edits"] == {"target": expected, "sibling": 1} and control["minimized"]["target"]
            assert control["webEvents"]["sibling"] == ["mousedown", "mouseup", "click"]
            assert not control["reappeared"] and not control["inputOrder"]["raised"] and not control["inputOrder"]["unknown"]
            record["siblingControl"] = control
    finally:
        state_file = path / "state.json"
        if state_file.exists():
            record["lastState"] = json.loads(state_file.read_bytes())
        set_diagnostic_handler(None)
        (path / "stop").touch()
        process.wait(timeout=8)


def document_commands(directory, evidence):
    bundle = build_fixture(directory)
    title = uuid4().hex
    args = [directory, title, "--covered-window", "--side-by-side", "--web-buttons",
            "--title-controls", "--document-commands"]
    calls = evidence["calls"] = []
    connected = []

    def diagnostic(event):
        if event.get("kind") == "connection":
            connected.append(str(Path(event["executable"]).resolve()))

    def require_background(state):
        assert not state["frontChanged"] and not state["inFront"], state["documentContext"]
        assert not state["order"]["raised"] and state["order"]["unknown"] == 0, state["order"]

    set_diagnostic_handler(diagnostic)
    try:
        subprocess.run(["open", "-gn", bundle, "--args", *args], check=True)
        initial = read_state(directory, lambda s: s["webReady"] and s["order"]["samples"])
        require_background(initial)
        width, height = initial["size"]
        with Computer(allow_global_input=False) as client:
            windows = {w.title.split()[-1]: w for w in client.list_windows(app_name=bundle.stem).windows
                       if w.title.startswith(title)}
            assert set(windows) == {"target", "sibling"} and connected == [evidence["driver"]]
            app = client.app(windows["target"].app_id)
            sibling, target = (windows[name].window_ref for name in ("sibling", "target"))
            for index, (button, physical) in enumerate((("explicit", True), ("responder", True), ("responder", False)), 1):
                pixel = button_pixel(app, sibling, initial["size"])
                prime = app.click(at=app.point(pixel, window=sibling), force_pointer=True)
                before = read_state(directory, lambda s, n=index: s["webEvents"]["sibling"].count("click") == n)
                require_background(before)
                assert before["documentContext"] == {"key": "sibling", "main": "sibling"}, before["documentContext"]
                target_before = before["documentCommands"]["target"]
                sibling_before = before["documentCommands"]["sibling"]
                assert prime.status in ("dispatched", "verified")
                call = {"button": button, "physical": physical, "before": before["documentContext"]}
                calls.append(call)
                if physical:
                    shot = app.read(view="image", window=target, allow_foreground=False)
                    x, y = target_before["points"][button]
                    with Image.open(io.BytesIO(shot.screenshot)) as image:
                        pixel = (round(x * image.width / width), round((height - y) * image.height / height))
                    call["pixel"] = pixel
                    receipt = app.click(at=app.point(pixel, window=target), force_pointer=True)
                else:
                    receipt = app.element(button, window=target).click()
                call["status"] = receipt.status
                call["preparations"] = [p for a in receipt.impact.attempts for p in a.preparation]
                try:
                    after = read_state(directory, lambda s, n=index: sum(
                        len(doc["commands"]) for doc in s["documentCommands"].values()) >= n)
                finally:
                    latest = json.loads((directory / "state.json").read_bytes())
                    call["receiver"] = latest["documentCommands"]
                    call["order"] = latest["order"]
                    call["frontChanged"] = latest["frontChanged"]
                require_background(after)
                result = after["documentCommands"]["target"]
                assert after["documentCommands"]["sibling"] == sibling_before
                assert len(result["commands"]) == len(target_before["commands"]) + 1
                assert (result["commands"][-1]["source"], result["commands"][-1]["button"]) == ("target", button)
                if physical:
                    assert len(result["downs"][button]) == len(target_before["downs"][button]) + 1
                assert receipt.status in ("dispatched", "verified")
        require_background(read_state(directory, lambda _: True))
    finally:
        (directory / "stop").touch()
        set_diagnostic_handler(None)


def switch_windows(directory, evidence):
    """Verify cold A, first B, return to A and warm A under the same foreground window."""
    bundle = build_fixture(directory)
    title = uuid4().hex
    args = [directory, title, "--covered-window", "--side-by-side", "--web-buttons", "--title-controls"]
    calls = evidence["calls"] = []
    connected = []

    def diagnostic(event):
        if event.get("kind") == "connection":
            connected.append(str(Path(event["executable"]).resolve()))

    set_diagnostic_handler(diagnostic)
    try:
        subprocess.run(["open", "-gn", bundle, "--args", *args], check=True)
        initial = read_state(directory, lambda s: s["webReady"] and s["order"]["samples"] > s["order"]["unknown"])
        assert not initial["applicationActive"] and not any(initial["keyWindows"].values())
        counts = {"target": 0, "sibling": 0}
        with Computer(allow_global_input=False) as client:
            windows = {w.title.split()[-1]: w for w in client.list_windows(app_name=bundle.stem).windows
                       if w.title.startswith(title)}
            assert set(windows) == set(counts) and connected == [evidence["driver"]]
            app = client.app(windows["target"].app_id)
            for name in ("target", "sibling", "target", "target"):
                ref = windows[name].window_ref
                pixel = button_pixel(app, ref, initial["size"])
                before = read_state(directory, lambda _: True)
                receipt = app.click(at=app.point(pixel, window=ref), force_pointer=True)
                counts[name] += 1
                attempts = receipt.impact.attempts
                record = {"window": name, "keyBefore": before["keyWindows"], "activeBefore": before["applicationActive"],
                          "status": receipt.status, "preparations": [p for a in attempts for p in a.preparation]}
                calls.append(record)
                try:
                    after = read_state(directory, lambda s, owner=name, n=counts[name]: s["webEvents"][owner].count("click") >= n)
                finally:
                    record["receiver"] = json.loads((directory / "state.json").read_bytes())
                for owner, expected in counts.items():
                    assert after["webEvents"][owner] == ["mousedown", "mouseup", "click"] * expected
                    assert all(e["onButton"] and e["trusted"] for e in after["documentEvents"][owner])
                assert receipt.status in ("dispatched", "verified") and attempts
                assert all(not a.foreground_requested and a.actual.foreground_changed == "no" for a in attempts)
                pair = after["windowEvents"][name][-2:]
                assert [e["type"] for e in pair] == ["down", "up"] and all(e["active"] for e in pair), pair
                assert not (after["frontChanged"] or after["order"]["raised"])
                assert after["order"]["unknown"] == initial["order"]["unknown"]
        preparations = [call["preparations"] for call in calls]
        assert preparations[0].count("process-local application activation notification") == 1
        # Hover is a pointer preparation. Only window changes need a title
        # press, and none of these warm calls should activate the app again.
        for actual, switched in zip(preparations[1:], (True, True, False), strict=True):
            required = ["window-directed passive title press"] if switched else []
            assert actual in (required, [*required, "window-directed hover"]), actual
    finally:
        (directory / "stop").touch()
        set_diagnostic_handler(None)


def run(directory, web, samples, baseline=None, title_controls=False, candidate=None):
    directory.mkdir(parents=True)
    bundle = build_fixture(directory)
    title = f"Window click {uuid4().hex}"
    binaries = {"candidate": (candidate or Path(native_driver()["command"])).resolve()}
    if baseline:
        binaries = {"baseline": baseline.resolve(), **binaries}
    connections = []
    traces = []
    counters = {}

    def diagnostic(event):
        if event.get("kind") == "connection":
            connections.append(Path(event["executable"]).resolve())
        value = event.get("value")
        if isinstance(value, dict) and value.get("kind") == "pointer_recipient_resolution":
            traces.append(value["resolution"])
        if isinstance(value, dict) and value.get("kind") == "native_metrics":
            counters["nativeMetricPackets"] = counters.get("nativeMetricPackets", 0) + 1
            for name in ("hostedPointerSearch", "hostedPointerRead"):
                counters[name] = counters.get(name, 0) + value["counters"].get(name, 0)

    report = {"status": "incomplete", "content": "WKWebView" if web else "NSView", "runs": {}, "warmups": []}
    set_diagnostic_handler(diagnostic)
    args = [str(directory), title, "--covered-window"]
    if web:
        args.append("--web-buttons")
    if title_controls:
        args.append("--title-controls")
    try:
        subprocess.run(["open", "-gn", str(bundle), "--args", *args], check=True)
        initial = read_state(directory, lambda s: s["order"]["samples"] > s["order"]["unknown"]
                             and (not web or s["webReady"]))
        assert not initial["order"]["raised"], initial["order"]
        report["initialKeyWindows"] = initial.get("keyWindows")
        report["initialApplicationActive"] = initial.get("applicationActive")
        unknown = initial["order"]["unknown"]
        with ExitStack() as stack:
            bound = {}
            for label, binary in binaries.items():
                # The only substitution points the SDK at a real built executable.
                with patch("computer_use.native.connection.native_driver", return_value={"command": str(binary), "args": []}):
                    client = stack.enter_context(Computer(allow_global_input=False))
                    windows = client.list_windows(app_name=bundle.stem).windows
                    (window,) = [item for item in windows if item.title == title + " target"]
                    assert connections == [binary], connections
                    connections.clear()
                    app = client.app(window.app_id)
                    pixel = button_pixel(app, window.window_ref, initial["size"])
                    bound[label] = (app, window.window_ref, pixel)
                    report["runs"][label] = {"sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                                             "pixel": pixel, "ms": [], "resolutions": {}, "preparationAttempts": 0,
                                             "nativeCounters": {}}

            count = 0

            def click(label, measured):
                nonlocal count
                app, ref, pixel = bound[label]
                target = app.point(pixel, window=ref)
                traces.clear()
                counters.clear()
                start = time.perf_counter_ns()
                receipt = app.click(at=target, force_pointer=True)
                elapsed = (time.perf_counter_ns() - start) / 1e6
                count += 1
                report["lastCall"] = {"build": label, "measured": measured, "status": receipt.status,
                                      "elapsedMs": elapsed, "resolutions": list(traces),
                                      "attempts": json.loads(json.dumps(receipt.impact.attempts, default=dict))}
                expected = (["mousedown", "mouseup", "click"] if web else ["down", "up"]) * count

                def received(s):
                    assert not s["order"]["raised"] and s["order"]["unknown"] == unknown, s["order"]
                    target = s["webEvents"]["target"] if web else s["models"]["target"]["events"]
                    sibling = s["webEvents"]["sibling"] if web else s["models"]["sibling"]["events"]
                    assert not sibling and expected[:len(target)] == target, (target, sibling)
                    return target == expected and (web or s["models"]["target"]["clicks"] == count)

                state = read_state(directory, received)
                report["lastReceiver"] = {"businessClicks": count, "order": state["order"],
                                          "foregroundChanged": state["frontChanged"], "siblingEvents": 0}
                attempts = receipt.impact.attempts
                assert receipt.status in ("verified", "dispatched") and attempts, receipt
                assert all(not a.foreground_requested and a.actual and a.actual.foreground_changed == "no"
                           for a in attempts), attempts
                if measured:
                    series = report["runs"][label]
                    series["ms"].append(elapsed)
                    for resolution in traces:
                        series["resolutions"][resolution] = series["resolutions"].get(resolution, 0) + 1
                    for name, value in counters.items():
                        series["nativeCounters"][name] = series["nativeCounters"].get(name, 0) + value
                    series["preparationAttempts"] += sum(
                        bool(a.preparation_only or any(effect.stage == "preparation" for effect in a.actual.effects))
                        for a in attempts
                    )
                else:
                    report["warmups"].append(dict(report["lastCall"]))

            for label in sorted(bound, key=lambda name: name != "candidate"):
                click(label, measured=False)
            for pair in range(samples):
                for label in (tuple(bound) if pair % 2 == 0 else reversed(bound)):
                    click(label, measured=True)
            for series in report["runs"].values():
                series["p50"] = statistics.median(series["ms"])
                series["p95"] = sorted(series["ms"])[math.ceil(0.95 * samples) - 1]
        final = read_state(directory, lambda s: s["order"]["samples"] > report["lastReceiver"]["order"]["samples"])
        assert not final["order"]["raised"] and final["order"]["unknown"] == unknown, final["order"]
        report["status"] = "passed"
    finally:
        set_diagnostic_handler(None)
        state_file = directory / "state.json"
        if state_file.is_file():
            state = json.loads(state_file.read_text())
            fields = ("models", "webEvents", "documentEvents", "windowEvents", "keyWindows", "applicationActive",
                      "order", "frontChanged", "inFront")
            report["finalWindowState"] = {k: state[k] for k in fields if k in state}
        (directory / "stop").touch()
        (directory / "evidence.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--web", action="store_true")
    parser.add_argument("--title-controls", action="store_true", help="Include a standard close button in the title bar.")
    parser.add_argument("--baseline", type=Path, help="Also run this driver, alternating the order by pair.")
    parser.add_argument("--candidate", type=Path, help="Use this real driver instead of the configured development build.")
    parser.add_argument("--samples", type=int, default=50)
    options = parser.parse_args()
    if options.samples <= 0:
        parser.error("--samples must be positive")
    run(options.directory.resolve(), options.web, options.samples, options.baseline, options.title_controls,
        options.candidate)
