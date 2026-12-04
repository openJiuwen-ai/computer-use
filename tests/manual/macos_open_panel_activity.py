# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Locate foreground changes while clicking the search field of an owned NSOpenPanel on a test desktop."""

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from subprocess import SubprocessError
from uuid import uuid4

from background_keyboard_workflow import build_fixture
from computer_use import Computer, ComputerUseError
from computer_use.diagnostics import set_diagnostic_handler
from computer_use.paths import native_driver
from intent_execution_workflow import read_state
from maps_obsidian_background_workflow import DesktopMonitor, events
from PIL import Image


def stamp():
    # Same clock as the native input and independent window observer.
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW)


def search_field(facts):
    (field,) = [row for row in facts if row["kind"] == "field"]
    return field


def capture_point(facts, width, height):
    (sheet,) = [row["rect"] for row in facts if row["kind"] == "sheet"]
    x, y, w, h = search_field(facts)["rect"]
    sx, sy, sw, sh = sheet
    assert min(w, h, sw, sh) > 0 and abs(width / height - sw / sh) < 0.015
    cx, cy = x + w / 2 - sx, y + h / 2 - sy
    assert 0 < cx < sw and 0 < cy < sh
    return cx * width / sw, cy * height / sh


def first_foreground_interval(pid, fixture, desktop, stages, native):
    # A workspace activation notification is a hint. Only actual frontmost samples
    # from the observer or fixture bound this interval. Ordering within it is unknown.
    samples = []
    current = None
    for row in desktop:
        if row["event"] == "start":
            current = row.get("pid")
        elif row["event"] == "state":
            current = row["state"].get("pid")
        elif row["event"] != "sample":
            continue
        if current and current > 0 and row.get("sampledAtNs"):
            samples.append((row["sampledAtNs"], current == pid))
    if fixture.get("firstForegroundNs"):
        samples.append((fixture["firstForegroundNs"], True))
    if fixture.get("lastElsewhereNs"):
        samples.append((fixture["lastElsewhereNs"], False))
    first = min((t for t, host in samples if host), default=None)
    if first is None:
        return None
    last = max((t for t, host in samples if not host and t < first), default=None)
    returns = {(r["activityId"], r["effectId"]): r for r in native if r.get("phase") == "didReturn"}
    effects = []
    for row in native:
        if row.get("phase") != "willCall" or row["monotonicNs"] > first:
            continue
        returned = returns.get((row["activityId"], row["effectId"]), {})
        if returned.get("nativeInvoked") is False:
            continue
        begin, end = row["monotonicNs"], returned.get("monotonicNs")
        entered, exited = returned.get("nativeInvokedAtNs"), returned.get("nativeReturnedAtNs")
        # The diagnostic envelope also contains window sampling and log emission.
        # Use it as a fallback for older records or an unfinished native call.
        measured = all(type(t) is int for t in (entered, exited, end)) and begin <= entered <= exited <= end
        start, stop = (entered, exited) if measured else (begin, end)
        if start > first or (last is not None and stop is not None and stop < last):
            continue
        effects.append({**row, "willCallNs": begin, "didReturnNs": end, "nativeInvokedAtNs": entered,
                        "nativeReturnedAtNs": exited, "intervalSource": "nativeCall" if measured else "diagnostics"})
    return {"lastObservedElsewhereNs": last, "firstObservedHostNs": first,
            "intersectingEffects": effects,
            "intersectingStages": [s["stage"] for s in stages if s["startNs"] <= first
                                   and (last is None or s.get("endNs", first) >= last)]}


def panel_verdict(report):
    desktop = report.get("desktop", {})
    if report.get("firstForegroundInterval") or any(
        r.get(k) == "yes" for r in report["native"]
        for k in ("targetWindowRaisedOverForeground", "processWindowRaisedOverForeground",
                  "foregroundChanged", "foregroundNetChanged")
    ):
        return "interference"
    if desktop.get("status") == "interference":
        return "inconclusive" if desktop.get("activationNoticeOnly") else "interference"
    if not report.get("inputVerified") or "failure" in report:
        return "incomplete"
    if desktop.get("status") == "pass":
        return "inputAndHostDesktopVerified"
    return "inconclusive"


def host_foreground_outcome(rows, host):
    if not rows or rows[0].get("event") != "start" or not host:
        return "unknown"
    original = rows[0]["pid"]
    observed = [r["state"]["pid"] for r in rows if r.get("event") == "state"]
    if not observed or any(pid not in (original, host) for pid in observed):
        return "unknown"
    if host not in observed:
        return "originalThroughout"
    return "returnedToOriginal" if observed[-1] == original else "hostAtLastSample"


@contextmanager
def watch_selection(binary, pid, expected, directory):
    path = directory / "command-selection.jsonl"
    stop = directory / "command-selection.stop"
    with path.open("w") as stream, subprocess.Popen(
        [binary, "--watch-selection", str(pid), expected, stop], stdout=stream
    ) as observer:
        try:
            deadline = time.monotonic() + 3
            while not events(path):
                if observer.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("Could not bind the original focused search field for selection sampling")
                time.sleep(0.01)
            yield
        finally:
            stop.touch()
            try:
                observer.wait(timeout=2)
            except subprocess.TimeoutExpired:
                observer.kill()
                observer.wait()


def run(directory, build_only, *, measure_host_foreground=False, replace_before_click=False, warm_click=False,
        select_all=None, cancel_label=None, choose_folder=False, choose_file=False, without_selection_delegate=False):
    directory.mkdir(parents=True, exist_ok=False)
    identifier = "local.computer-use.panel-activity-" + uuid4().hex
    bundle = build_fixture(directory, "OpenPanelActivityProbe", identifier)
    binary = bundle / "Contents/MacOS" / bundle.stem
    button_label = cancel_label
    if choose_file:
        button_label = "Use File"
    elif choose_folder:
        button_label = "Use Folder"
    if button_label:
        recognizer = directory / "IntentImagePoint"
        source = Path(__file__).with_name("fixtures") / "IntentImagePoint.swift"
        subprocess.run(["swiftc", source, "-o", recognizer], check=True)
    (directory / "empty").mkdir()
    if choose_file:
        for name in ("Amber", "Cobalt"):
            (directory / "empty" / name).write_text(name)
    monitor = DesktopMonitor(directory, target_bundles=(identifier,))
    monitor.observer_executable()
    if build_only:
        return

    marker = "cua-" + uuid4().hex
    report = {"status": "incomplete", "stages": [], "native": []}
    driver = Path(native_driver()["command"]).resolve()
    report["driverSha256"] = hashlib.sha256(driver.read_bytes()).hexdigest()
    report["driver"] = str(driver)
    connected = []

    def diagnostic(event):
        if event.get("kind") == "connection":
            connected.append(str(Path(event["executable"]).resolve()))
        value = event.get("value")
        if isinstance(value, dict) and value.get("kind") in ("input_activity", "pointer_recipient_resolution", "foreground_return"):
            keys = ("kind", "phase", "stage", "device", "eventType", "monotonicNs", "mechanism", "effectId",
                    "activityId", "resolution", "recipientPID", "presenterPID", "window", "eventWindow", "presenterWindow",
                    "sequence", "transport", "nativeInvoked", "nativeInvokedAtNs", "nativeReturnedAtNs",
                    "foregroundChanged", "foregroundNetChanged", "reason", "outcome", "originalPID", "targetPID",
                    "targetWindowRaisedOverForeground", "processWindowRaisedOverForeground",
                    "newlyOverlappingWindowIDs", "newlyOverlappingProcessWindowIDs")
            row = {k: value[k] for k in keys if k in value}
            for name in ("before", "after", "desktop"):
                if isinstance(value.get(name), dict):
                    row[name + "Foreground"] = value[name].get("foregroundPID")
            report["native"].append(row)

    def state():
        return json.loads((directory / "state.json").read_bytes())

    @contextmanager
    def timed(label):
        record = {"stage": label, "startNs": stamp()}
        report["stages"].append(record)
        try:
            yield record
        finally:
            record["endNs"] = stamp()

    measuring_click = False

    def check_desktop():
        if not measuring_click:
            monitor.require_no_interference()
            return
        rows = events(directory / "windows.jsonl")
        if host_foreground_outcome(rows, report["pid"]) == "unknown" or monitor.system_window_ids(rows):
            raise RuntimeError("Desktop ownership changed or could not be observed")
        if any(r["pid"] not in (rows[0]["pid"], report["pid"]) for r in rows if r["event"] == "activation"):
            raise RuntimeError("Another application took the foreground")
        if select_all and any(r.get("event") == "focus" and r.get("state") == "changed"
                              for r in events(directory / "focus.jsonl")):
            raise RuntimeError("The original user's focused window or control changed during the command test")

    @contextmanager
    def stage(label, *, field_after=None):
        nonlocal measuring_click
        if label == "window-directed click":
            measuring_click = measure_host_foreground
        check_desktop()
        before = state()
        assert measuring_click or before["firstForegroundNs"] is None, before
        try:
            with timed(label) as record:
                yield
            record["state"] = state()
            check_desktop()
            assert measuring_click or record["state"]["firstForegroundNs"] is None, f"host became frontmost by {label}"
        finally:
            if field_after is not None:
                observe_field(*field_after)

    @contextmanager
    def measured_client():
        with timed("client open"):
            client = Computer(allow_global_input=False)
        try:
            yield client
        finally:
            with timed("client close"):
                client.close()

    def facts(expected=marker):
        return json.loads(subprocess.check_output([binary, "--facts", str(report["pid"]), expected], timeout=10))

    def observe_field(label, key):
        with timed(label) as sample:
            try:
                report[key] = search_field(facts())
                if key == "afterWrite":
                    seen = state()
                    report["inputVerified"] = (
                        report[key]["hasTestText"] and seen["parentClicks"] == seen["siblingClicks"] == 0
                    )
            except (OSError, SubprocessError, ValueError, TypeError, KeyError) as error:
                # Keep the original write or interference failure if this read also fails.
                sample["failure"] = str(error)

    def save_receipt(receipt):
        return {"status": receipt.status, "detail": receipt.detail,
                "attempts": json.loads(json.dumps(receipt.impact.attempts, default=dict))}

    set_diagnostic_handler(diagnostic)
    variable = "COMPUTER_USE_DIAGNOSE_WINDOW_ORDER"
    old_value = os.environ.get(variable)
    os.environ[variable] = "1"
    try:
        options = ["--test-commands"] if select_all else []
        if choose_folder:
            options.append("--choose-folder")
        if choose_file:
            options.append("--choose-file")
            if without_selection_delegate:
                options.append("--without-selection-delegate")
        subprocess.run(["open", "-gn", bundle, "--args", directory, *options], check=True)
        initial = read_state(directory, lambda _: True)
        report["pid"] = initial["pid"]
        assert initial["firstForegroundNs"] is None, initial
        monitor.start()
        with stage("present sheet"):
            (directory / "present").touch()
            read_state(directory, lambda s: s["hasSheet"])
        with measured_client() as client:
            with stage("bind host"):
                app = client.app(identifier)
            with stage("read window list"):
                tree = app.read(view="tree", full=True, allow_foreground=False).text
                sheet_pattern = r"Window (\d+):[^\n]*modal[^\n]*parent="
                (ref,) = re.findall(sheet_pattern, tree)
                assert connected == [str(driver)], connected
            with stage("read original sheet"):
                if choose_file:
                    subprocess.run([binary, "--reveal-file-column", str(report["pid"])], check=True, timeout=5)
                snapshot = app.read(view="both", full=True, window=int(ref), allow_foreground=False)
                with Image.open(io.BytesIO(snapshot.screenshot)) as image:
                    dimensions = image.size
                report["captureSize"] = dimensions
            if button_label:
                if choose_file:
                    (directory / "file-picker.png").write_bytes(snapshot.screenshot)
                    xy = json.loads(subprocess.check_output([recognizer, "Cobalt", "--file-label"], input=snapshot.screenshot))
                    report["filePixel"] = xy
                    with stage("window-directed click"):
                        report["fileClick"] = save_receipt(app.click(at=app.point(tuple(xy), window=int(ref)), force_pointer=True))
                    snapshot = app.read(view="both", full=True, window=int(ref), allow_foreground=False)
                    (directory / "file-after-click.png").write_bytes(snapshot.screenshot)
                xy = json.loads(subprocess.check_output([recognizer, button_label], input=snapshot.screenshot))
                report["pixel"] = xy
                if choose_file:
                    (directory / "inspect-selection").touch()
                    selected = read_state(directory, lambda s: s.get("selectionBeforeConfirm") is not None)
                    report["selectionBeforeConfirm"] = selected["selectionBeforeConfirm"]
                    controls = facts(button_label)
                    (button,) = [r for r in controls if r["kind"] == "button"]
                    report["buttonBeforeConfirm"] = button
                    (sheet,) = [r["rect"] for r in controls if r["kind"] == "sheet"]
                    with Image.open(io.BytesIO(snapshot.screenshot)) as image:
                        x = sheet[0] + xy[0] * sheet[2] / image.width
                        y = sheet[1] + xy[1] * sheet[3] / image.height
                    bx, by, bw, bh = button["rect"]
                    assert bx <= x < bx + bw and by <= y < by + bh, (xy, sheet, button)
                    assert report["selectionBeforeConfirm"]["onlyCobalt"], report["selectionBeforeConfirm"]
                    assert button.get("enabled") is True, button
                point = app.point(tuple(xy), window=int(ref))
                seen = state()
                assert seen["generation"] == 1 and seen["hasSheet"] and not seen["dismissals"]
                with stage("window-directed click"):
                    receipt = app.click(at=point, force_pointer=True)
                    report["click"] = save_receipt(receipt)
                closed = read_state(directory, lambda s: not s["hasSheet"] and s["dismissals"])
                dismissal, = closed["dismissals"]
                assert dismissal["generation"] == seen["generation"]
                if choose_file:
                    assert dismissal["choseFixtureFile"], dismissal
                    assert report["selectionBeforeConfirm"]["generation"] == dismissal["generation"]
                    selections = [e for e in closed["fileSelections"] if e["files"]]
                    assert [e["files"] for e in selections] == ([] if without_selection_delegate else [["Cobalt"]]), closed
                    if selections:
                        report["selectedFile"] = selections[0]
                elif choose_folder:
                    assert dismissal["choseFixtureFolder"], dismissal
                else:
                    assert dismissal["cancelled"], dismissal
                assert closed["parentClicks"] == closed["siblingClicks"] == 0
                packets = [r["eventType"] for r in report["native"] if r.get("phase") == "didReturn"
                           and r.get("eventType") in (1, 2) and r.get("nativeInvoked") is not False]
                assert packets == [1, 2] * (2 if choose_file else 1), packets
                report.update(inputVerified=True, pixel=xy, dismissal=dismissal)
                return
            with stage("independent pre-click AX"):
                before = facts()
                report["before"] = before
                field = search_field(before)
                assert field.get("focused") is False and field.get("appFocusMatch") is not True, field
                assert field.get("hasTestText") is not True, "this run's marker was already present before input"
                point = capture_point(before, *dimensions)
                report["pixel"] = point
                requested = app.point(point, window=int(ref))
            if replace_before_click:
                old_point = requested

                def check_old_point(label):
                    start = len(report["native"])
                    record = {"stage": label, "startNs": stamp()}
                    report.setdefault("staleClicks", []).append(record)
                    try:
                        record["result"] = save_receipt(app.click(at=old_point, force_pointer=True))
                    except ComputerUseError as error:
                        record.update(error=error.code, effect=error.effect, detail=error.detail)
                    record["endNs"] = stamp()
                    record["mouseDownCalls"] = sum(r.get("phase") == "willCall" and r.get("eventType") == 1
                                                   for r in report["native"][start:])
                    assert record.get("effect") == "none" and record["mouseDownCalls"] == 0, record
                    assert record["error"] in ("stale_target", "blocked_by_modal", "observation_incomplete"), record

                with stage("replace original panel"):
                    (directory / "replace").touch()
                    deadline = time.monotonic() + 5
                    while not (directory / "closed.json").is_file():
                        assert time.monotonic() < deadline, "original open panel did not finish"
                        time.sleep(0.005)
                    check_old_point("after original completion")
                    read_state(directory, lambda s: s["generation"] == 2 and s["hasSheet"])
                    check_old_point("successor attached")
                with stage("bind replacement sheet"):
                    tree = app.read(view="tree", full=True, allow_foreground=False).text
                    (ref,) = re.findall(sheet_pattern, tree)
                    snapshot = app.read(view="both", full=True, window=int(ref), allow_foreground=False)
                    with Image.open(io.BytesIO(snapshot.screenshot)) as image:
                        fresh = facts()
                        point = capture_point(fresh, *image.size)
                    field = search_field(fresh)
                    report["replacementBefore"] = field
                    assert field.get("focused") is False and field.get("appFocusMatch") is not True
                    requested = app.point(point, window=int(ref))
            with stage("window-directed click", field_after=("independent post-click AX", "afterClick")):
                report["click"] = save_receipt(app.click(at=requested, force_pointer=True))
            after = report.get("afterClick", {})
            assert after.get("focused") or after.get("appFocusMatch"), "search field focus was not confirmed"
            with stage("window-directed text", field_after=("independent post-write AX", "afterWrite")):
                report["write"] = save_receipt(app.type_text(marker, window=int(ref)))
            assert report.get("inputVerified"), "search field text and protected documents were not confirmed"
            expected = marker
            if warm_click:
                with stage("read caret after typing"):
                    snapshot = app.read(view="image", window=int(ref), allow_foreground=False)
                    selected = facts()
                    report["beforeWarm"] = search_field(selected)
                    assert report["beforeWarm"].get("hasTestText") and report["beforeWarm"].get("selection") == [len(marker), 0]
                    with Image.open(io.BytesIO(snapshot.screenshot)) as image:
                        warm_point = app.point(capture_point(selected, *image.size), window=int(ref))
                with stage("warm window-directed click"):
                    report["warmClick"] = save_receipt(app.click(at=warm_point, force_pointer=True))
                    field = report["afterWarm"] = search_field(facts())
                    caret, length = field["selection"]
                    assert field.get("hasTestText") and 0 <= caret < len(marker) and length == 0, field
                with stage("insert at the clicked caret"):
                    insertion = uuid4().hex[:8]
                    expected = marker[:caret] + insertion + marker[caret:]
                    report["warmWrite"] = save_receipt(app.type_text(insertion, window=int(ref)))
                    field = report["afterWarmWrite"] = search_field(facts(expected))
                    assert field.get("hasTestText") and state()["parentClicks"] == state()["siblingClicks"] == 0
            if select_all:
                command = report["selectAll"] = {"mode": select_all}
                before = command["before"] = search_field(facts(expected))
                assert before.get("appFocusMatch") and before.get("hasTestText") and before["selection"][1] == 0, before
                native_start = len(report["native"])
                with watch_selection(binary, report["pid"], expected, directory):
                    with stage("select all via " + select_all):
                        if select_all == "sdk":
                            command["receipt"] = save_receipt(app.press_key("super+a", window=int(ref)))
                        else:
                            (directory / "menu-control").touch()
                            result = read_state(directory, lambda s: s.get("menuControl") is not None)
                            command["menuControl"] = result["menuControl"]
                    deadline = time.monotonic() + 0.5
                    while True:
                        after = command["after"] = search_field(facts(expected))
                        if after.get("selection") == [0, len(expected)] or time.monotonic() >= deadline:
                            break
                        time.sleep(0.025)
                samples = events(directory / "command-selection.jsonl")
                full = [s for s in samples if s["selection"] == [0, len(expected)]]
                command["selectionSamples"] = len(samples)
                command["firstFullSample"] = full[0] if full else None
                command["lastFullSample"] = full[-1] if full else None
                last = state()
                command["menuSentAtNs"] = last["menuSentAtNs"]
                command["postedKeyDowns"] = sum(
                    s.get("phase") == "didReturn" and s.get("eventType") == 10
                    and s.get("nativeInvoked") is True for s in report["native"][native_start:]
                )
                assert command["postedKeyDowns"] == (select_all == "sdk"), command
                if select_all == "menu":
                    assert command["menuControl"]["handled"] and len(command["menuSentAtNs"]) == 1, command
                assert after.get("appFocusMatch") and after.get("hasTestText") and after["selection"] == [0, len(expected)], after
                assert last["parentClicks"] == last["siblingClicks"] == 0, last
                command["verified"] = True
        assert any(r.get("phase") == "willCall" and r.get("eventType") == 1 for r in report["native"])
        assert any(r.get("phase") == "didReturn" and r.get("eventType") == 2 for r in report["native"])
        check_desktop()
    except Exception as error:
        report["failure"] = str(error)
        raise
    finally:
        try:
            if (directory / "state.json").exists():
                report["lastState"] = state()
            if monitor.processes:
                document_id = report.get("lastState", {}).get("documentCGWindowID")
                report["desktop"] = monitor.finish(target_windows=(document_id,))
                report["desktopScope"] = (
                    "Host document against the original foreground window. Service order is only sampled "
                    "at native call boundaries when the separate event window can be identified."
                )
            windows = directory / "windows.jsonl"
            rows = events(windows) if windows.is_file() else []
            if (directory / "state.json").exists():
                report["lastState"] = state()
                report["firstForegroundInterval"] = first_foreground_interval(
                    report["lastState"]["pid"], report["lastState"], rows, report["stages"], report["native"])
            desktop = report.get("desktop", {})
            if desktop.get("activation_pids") and rows and rows[0]["event"] == "start":
                desktop["activationNoticeOnly"] = not any(
                    r["event"] == "state" and r["state"].get("pid", -1) > 0 and r["state"]["pid"] != rows[0]["pid"]
                    for r in rows
                ) and not any(desktop.get(k) for k in ("system_window_ids", "target_above_overlapping_original",
                                                       "focus_differs_samples", "pointer_moved_samples"))
            report["foregroundOutcome"] = host_foreground_outcome(rows, report.get("pid"))
            report["backgroundVerdict"] = panel_verdict(report)
            report["status"] = report["backgroundVerdict"]
            if (measure_host_foreground and report.get("inputVerified") and "failure" not in report
                    and report["foregroundOutcome"] == "returnedToOriginal"):
                report["status"] = "inputVerifiedWithTemporaryForeground"
            if "failure" not in report and report["status"] not in ("inputAndHostDesktopVerified", "inputVerifiedWithTemporaryForeground"):
                raise AssertionError(f"Panel observation ended with {report['status']}")
        finally:
            (directory / "stop").touch()
            set_diagnostic_handler(None)
            if old_value is None:
                os.environ.pop(variable, None)
            else:
                os.environ[variable] = old_value
            (directory / "evidence.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new output directory on the test desktop")
    parser.add_argument("--build-only", action="store_true", help="compile the fixture and observer without showing windows")
    parser.add_argument("--measure-host-foreground", action="store_true",
                        help="Continue directed input if the owned panel takes focus, and measure whether focus returns")
    parser.add_argument("--replace-before-click", action="store_true",
                        help="Check the old image after panel completion, then click and type in the new panel")
    parser.add_argument("--warm-click", action="store_true",
                        help="Move the caret by clicking again and verify a new insertion at that position")
    parser.add_argument("--select-all", choices=("menu", "sdk"),
                        help="Install Edit → Select All and check the original field via the host menu or one SDK chord")
    dismiss = parser.add_mutually_exclusive_group()
    dismiss.add_argument("--cancel-label", help="Click the visible Cancel label in the sheet image and verify its completion")
    dismiss.add_argument("--choose-folder", action="store_true", help="Click the confirmation button and verify the fixture folder")
    dismiss.add_argument("--choose-file", action="store_true", help="Choose a named file from two and verify the returned URL")
    parser.add_argument("--without-selection-delegate", action="store_true",
                        help="Exercise file selection using the panel's model and completion callback alone")
    args = parser.parse_args()
    if (args.cancel_label or args.choose_folder or args.choose_file) and (args.select_all or args.warm_click or args.replace_before_click):
        parser.error("A dismissed sheet cannot be used for the search-field checks")
    if args.without_selection_delegate and not args.choose_file:
        parser.error("--without-selection-delegate requires --choose-file")
    run(args.output.resolve(), args.build_only, measure_host_foreground=args.measure_host_foreground,
        replace_before_click=args.replace_before_click, warm_click=args.warm_click, select_all=args.select_all,
        cancel_label=args.cancel_label, choose_folder=args.choose_folder, choose_file=args.choose_file,
        without_selection_delegate=args.without_selection_delegate)
